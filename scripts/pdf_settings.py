"""Shared settings for setup, the MCP server, the CLI and the GPU worker."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import math
import os
from pathlib import Path
import tomllib

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Settings:
    model_dir: Path
    output_dir: Path
    model_source: str = "huggingface"
    cold_gib: float = 13
    warm_gib: float = 3
    idle_seconds: int = 300


def load_settings(
    root: Path = ROOT, environ: Mapping[str, str] | None = None
) -> Settings:
    """Environment variables take priority over the optional per-checkout file."""
    env = os.environ if environ is None else environ
    path = root / "config.local.toml"
    try:
        values = tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        values = {}
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"Invalid {path.name}: {exc}") from exc

    defaults = Settings(Path("models/mineru-4.3"), Path("output/markdown"))
    unknown = values.keys() - vars(defaults).keys()
    if unknown:
        raise ValueError(f"Unknown {path.name} settings: {', '.join(sorted(unknown))}")

    def value(name):
        return env.get(
            "PDF_MCP_" + name.upper(), values.get(name, getattr(defaults, name))
        )

    def directory(name: str) -> Path:
        raw = value(name)
        if not isinstance(raw, (str, Path)) or not str(raw).strip():
            raise ValueError(f"{name} must be a non-empty path")
        folder = Path(raw).expanduser()
        if folder.anchor and not folder.is_absolute():
            raise ValueError(f"{name} must be absolute or relative to the repository")
        # Keep junctions as configured so callers get stable Markdown paths.
        return Path(os.path.abspath(root / folder))

    def threshold(name: str) -> float:
        raw = value(name)
        try:
            if isinstance(raw, bool):
                raise ValueError
            result = float(raw)
            if not math.isfinite(result) or result < 0:
                raise ValueError
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValueError(f"{name} must be a non-negative number in GiB") from exc
        return result

    source = value("model_source")
    if source not in ("huggingface", "modelscope", "auto"):
        raise ValueError("model_source must be huggingface, modelscope or auto")
    cold, warm = threshold("cold_gib"), threshold("warm_gib")
    if warm > cold:
        raise ValueError("warm_gib cannot exceed cold_gib")
    raw_idle = str(value("idle_seconds"))
    if not raw_idle.isdecimal() or not 0 <= int(raw_idle) <= 86400:
        raise ValueError("idle_seconds (PDF_MCP_IDLE_SECONDS) must be 0 to 86400")
    return Settings(
        model_dir=directory("model_dir"),
        output_dir=directory("output_dir"),
        model_source=source,
        cold_gib=cold,
        warm_gib=warm,
        idle_seconds=int(raw_idle),
    )
