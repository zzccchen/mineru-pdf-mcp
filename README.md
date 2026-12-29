# mineru-pdf-mcp

English · [简体中文](README.zh-CN.md) · [Releases](https://github.com/zzccchen/mineru-pdf-mcp/releases) · [Example configuration](config.example.toml) · [Contributing](CONTRIBUTING.md)

Convert PDFs to Markdown on a Windows workstation from PowerShell, Codex or another stdio MCP client. **MinerU 4.3.0 Standard** selects native text or OCR for digital, scanned and mixed PDFs. Output includes tables, formulas, relative image links and physical page markers.

Setup fetches packages and model weights. Conversion uses local models and needs no API key. MCP tools return paths that a client may use to read the results. Grant file access only to trusted clients.

## Requirements

- Windows x64, 64-bit PowerShell and [uv](https://docs.astral.sh/uv/getting-started/installation/). Setup uses Python 3.12 in `.venv-standard`.
- An NVIDIA GPU, a CUDA 12.8-compatible driver and CUDA Toolkit. The locked environment uses PyTorch 2.10.0+cu128, TorchVision 0.25.0+cu128 and LMDeploy 0.18.0. This build supports CUDA inference only.
- The default **free VRAM** checks require 13 GiB on a cold start and 3 GiB with a loaded model. These configurable thresholds were tested on an RTX 5090. Actual memory use varies with the PDF and other GPU workloads.

## Quick start

Download the [v1.0.0 Windows x64 ZIP](https://github.com/zzccchen/mineru-pdf-mcp/releases/download/v1.0.0/mineru-pdf-mcp-1.0.0-windows-x64.zip), extract it to a writable directory and open PowerShell in the extracted `mineru-pdf-mcp-1.0.0` folder. The ZIP contains the source and setup scripts. Setup downloads the dependencies and models.

You can also clone the repository with Git.

```powershell
git clone https://github.com/zzccchen/mineru-pdf-mcp.git
Set-Location mineru-pdf-mcp
```

For either installation method, [configure any custom paths](#local-settings) before running these commands.

```powershell
.\scripts\setup.ps1
.\scripts\doctor.ps1
.\scripts\smoke-pdf-mcp.ps1
```

Setup synchronizes [uv.lock](uv.lock) and uses the official `mineru-kit` downloader. The doctor checks configuration, GPU access and both model manifests. The smoke test starts a client and verifies tool discovery without loading a model.

Replace `sample.pdf` with your PDF to run inference.

```powershell
.\scripts\convert-pdf.ps1 -InputPdf '.\sample.pdf'
```

The `markdown` field in the JSON result gives an absolute path. By default, output goes under `output/markdown/<stem>-<first 12 hash digits>/`. A physical second page labeled `iv` has this marker.

```html
<!-- pdf-page: 2; page-label: iv -->
```

`ready` means export and page checks passed. Verify important numbers, units, table headers and formulas against the source. Multi-page tables may remain split. Extracted PDFs start at physical page 1.

## Batch processing

```powershell
$files = @(Get-ChildItem -LiteralPath '.\papers' -File -Filter '*.pdf' |
    Select-Object -ExpandProperty FullName)
.\scripts\convert-pdf.ps1 -InputPdf $files -OutputDirectory '.\output\papers'
.\scripts\convert-pdf.ps1 -Release
```

- A single input writes directly to the specified output directory. Use separate directories for different versions of the same filename. A one-element PowerShell array follows single-input rules.
- Multiple inputs get individual subdirectories based on filename and content hash. Results preserve input order. The CLI continues after individual failures and exits nonzero for a partially failed batch.
- CLI and MCP share a worker through a Windows named pipe. Up to four short PDFs totaling at most 16 pages can run together. Longer documents run alone. MinerU processes each document with its native 64-page windows. After a CUDA out-of-memory error, a failed file retries once alone with 8-page windows if enough free VRAM returns.
- The worker exits after 300 idle seconds by default. `-Release` waits for current work to finish and requests shutdown. Cache hits neither start the worker nor extend its lifetime. Worker requests and Codex tool calls each have a 24-hour timeout. Split longer jobs into batches.

## MCP clients

With the Codex CLI installed, run `.\scripts\register-codex.ps1` and restart the client. Use `-Force` to replace a previous registration. The script honors `CODEX_HOME` and sets default startup and tool timeouts of 30 and 86,400 seconds.

For other stdio clients, replace both example paths with absolute local paths. You can also start the server with `.\scripts\run-mcp.ps1`.

```json
{
  "mcpServers": {
    "mineru-pdf-mcp": {
      "command": "C:/tools/mineru-pdf-mcp/.venv-standard/Scripts/python.exe",
      "args": ["C:/tools/mineru-pdf-mcp/scripts/pdf_mcp_server.py"]
    }
  }
}
```

| Tool | Inputs | Result |
| --- | --- | --- |
| `pdf_to_markdown` | `input_pdf` path and optional `output_directory` | `markdown` and `status` on success, a tool error on failure |
| `pdf_batch_to_markdown` | Nonempty `input_pdfs` list and optional `output_directory` | `results` in input order, each with `input_pdf`, `status`, `seconds` and either `markdown` or `error` |

Use absolute paths in tool calls. The batch tool uses subdirectories even for a one-item list. To run a real MCP conversion, use `.\scripts\smoke-pdf-mcp.ps1 -InputPdf '.\sample.pdf'`. The smoke test writes to `tmp/pdfs/mcp-smoke-output/`.

## Local settings

Defaults work without a configuration file. To override them, copy [config.example.toml](config.example.toml) to `config.local.toml` at the repository root and keep only the settings you need. Git ignores this file. Relative configuration paths start at the repository root. Use single quotes for Windows paths in TOML. An explicit output argument takes priority over environment variables, which override the file.

| TOML key | Environment variable | Default | Purpose |
| --- | --- | --- | --- |
| `model_dir` | `PDF_MCP_MODEL_DIR` | `models/mineru-4.3` | Parent of both model repositories |
| `output_dir` | `PDF_MCP_OUTPUT_DIR` | `output/markdown` | Root used when no output argument is set |
| `model_source` | `PDF_MCP_MODEL_SOURCE` | `huggingface` | Setup only. Also accepts `modelscope` and `auto` |
| `cold_gib` | `PDF_MCP_COLD_GIB` | `13` | Minimum free VRAM before first inference |
| `warm_gib` | `PDF_MCP_WARM_GIB` | `3` | Minimum free VRAM for reuse and retry, from 0 to `cold_gib` |
| `idle_seconds` | `PDF_MCP_IDLE_SECONDS` | `300` | 0 through 86,400. Zero exits after each request |

To reuse weights, point `model_dir` at the folder containing `MinerU-4_models_torch` and `MinerU2.5-Pro-2605-1.2B`, then run `.\scripts\setup.ps1 -SkipModelDownload`. This still synchronizes Python dependencies. Downloads honor your proxy settings by default. `-DirectDownload` bypasses proxies only for the model downloader.

Model updates are independent of the Python lockfile. See [tested snapshots and upstream terms](THIRD_PARTY_NOTICES.md). Restart the MCP host with the new environment after changing environment variables.

## Cache and troubleshooting

The output's `.pdf_mcp/` directory holds the source hash, conversion profile, model manifest hashes, page count, Markdown checksum, asset list and failure logs. A cache hit checks this metadata, page markers, the Markdown and the presence of listed assets. Keep the `assets-*/` directory alongside the Markdown when moving an export. The worker logs to `output/standard-worker.log`. Keep `output/standard-worker.json` private because it contains the pipe key.

| Symptom | What to check |
| --- | --- |
| Model download fails | Check proxy settings, free disk space and `model_source`, then rerun setup |
| Missing models | Compare the model directory printed by the doctor with your local files and MCP settings |
| Insufficient free VRAM | Check `nvidia-smi` and release other workloads. Lowering thresholds cannot create more memory |
| `Warm-up for 8320 tokens failed` | Test conversions completed after this LMDeploy message. Check the result, page markers and failure log for your actual request. See [measurements](docs/benchmarks.md) |

[Contributing and tests](CONTRIBUTING.md) · [Security and privacy](SECURITY.md) · [Changelog](CHANGELOG.md)

The project code is licensed under [Apache-2.0](LICENSE). MinerU 4.3.0 adds conditions on commercial licensing and online service attribution. See [third-party notices](THIRD_PARTY_NOTICES.md).
