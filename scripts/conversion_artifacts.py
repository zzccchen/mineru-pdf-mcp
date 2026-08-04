from __future__ import annotations

from pathlib import Path, PurePosixPath
import re
import shutil
from urllib.parse import unquote, urlsplit


IMAGE_REFERENCE_PATTERN = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")


def markdown_image_references(markdown: str) -> set[str]:
    """Return normalized local image targets from Markdown image syntax."""
    references: set[str] = set()
    for match in IMAGE_REFERENCE_PATTERN.finditer(markdown):
        target = match.group(1).strip()
        if target.startswith("<") and ">" in target:
            target = target[1 : target.index(">")]
        else:
            target = target.split(maxsplit=1)[0]
        parsed = urlsplit(target)
        if parsed.scheme or parsed.netloc:
            continue
        path = PurePosixPath(unquote(parsed.path))
        if not path.parts:
            continue
        if path.is_absolute() or ".." in path.parts:
            raise ValueError(f"Unsafe local image reference: {target}")
        references.add(path.as_posix())
    return references


def referenced_images_exist(markdown_path: Path) -> bool:
    """Check that every local image reference stays local and exists."""
    try:
        markdown = markdown_path.read_text(encoding="utf-8")
    except OSError:
        return False
    root = markdown_path.parent.resolve()
    try:
        references = markdown_image_references(markdown)
    except ValueError:
        return False
    for reference in references:
        candidate = (root / Path(PurePosixPath(reference))).resolve()
        try:
            candidate.relative_to(root)
        except ValueError:
            return False
        if not candidate.is_file():
            return False
    return True


def _contained_path(root: Path, reference: str) -> Path:
    resolved_root = root.resolve()
    candidate = (resolved_root / Path(PurePosixPath(reference))).resolve()
    try:
        candidate.relative_to(resolved_root)
    except ValueError as exc:
        raise ValueError(
            f"Image reference escapes its output root: {reference}"
        ) from exc
    return candidate


def _clear_generated_images(output_root: Path) -> None:
    images_root = output_root / "images"
    if not images_root.exists() and not images_root.is_symlink():
        return
    if images_root.is_symlink():
        raise ValueError(
            f"Refusing to replace symlinked image directory: {images_root}"
        )
    resolved_output = output_root.resolve()
    resolved_images = images_root.resolve()
    if resolved_images.parent != resolved_output or resolved_images.name != "images":
        raise ValueError(f"Unsafe generated image directory: {images_root}")
    shutil.rmtree(images_root)


def sync_referenced_images(
    markdown: str,
    source_root: Path,
    output_root: Path,
) -> int:
    """Replace generated images with only files referenced by Markdown."""
    references = markdown_image_references(markdown)
    copies: list[tuple[Path, str]] = []
    for reference in sorted(references):
        source = _contained_path(source_root, reference)
        if not source.is_file():
            raise FileNotFoundError(f"Referenced MinerU image not found: {source}")
        copies.append((source, reference))

    _clear_generated_images(output_root)
    for source, reference in copies:
        destination = _contained_path(output_root, reference)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
    return len(references)
