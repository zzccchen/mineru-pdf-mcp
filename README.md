# mineru-pdf-mcp

English · [简体中文](README.zh-CN.md) · [Manual setup](#manual-setup) · [Releases](https://github.com/zzccchen/mineru-pdf-mcp/releases) · [Contributing](CONTRIBUTING.md)

Convert PDFs to Markdown on your Windows PC with an AI agent or PowerShell. **MinerU 4.3.0 Standard** uses native text or OCR for digital, scanned and mixed PDFs. It preserves page numbers, tables, formulas and images.

> You need Windows x64 and an NVIDIA GPU. By default, the first conversion requires **13 GiB of free VRAM**. [Check all requirements](#requirements).

## Quick start

### 1. Ask your AI agent to install it

Paste this into a trusted AI agent that can run PowerShell on your PC. The agent can download the project for you. If you use a different MCP client, replace `Codex` with its name.

```text
Install the latest stable release of this project on my Windows PC
and connect it to Codex.
https://github.com/zzccchen/mineru-pdf-mcp

Follow the README. Check my GPU, free VRAM, CUDA and uv first.
If my PC meets the requirements, reuse existing models or download them.
Keep my other MCP settings. Ask before replacing an existing entry.
Run the project's doctor.ps1 and smoke-pdf-mcp.ps1 checks.
Tell me the install location, which tools you found and what to restart.
```

Look for two `ready` lines and both tools, `pdf_to_markdown` and `pdf_batch_to_markdown`. These checks verify the local server. If your agent can't run commands on your PC, follow the [manual setup](#manual-setup).

### 2. Convert your first PDF

Restart Codex or reload your client's MCP servers. Replace the example path with the full path to a PDF on your PC, then ask your agent.

```text
Use mineru-pdf-mcp to convert "D:\Papers\sample.pdf" to Markdown locally.
Return only the status and the full path to the Markdown file.
```

For `sample.pdf`, a successful conversion returns `ready` and the full path to `sample.md`. Open the file in a Markdown viewer. Keep any `assets-*/` folder next to it so the images load. If the agent can't find the tool, check [client setup](#mcp-clients).

Conversion runs locally without an API key. Your agent may send paths or document text to its provider. Review your client's settings before using sensitive files. See [security and privacy](SECURITY.md).

## Requirements

- Windows x64, 64-bit PowerShell and [uv](https://docs.astral.sh/uv/getting-started/installation/). Setup uses Python 3.12 in `.venv-standard`.
- An NVIDIA GPU, a CUDA 12.8-compatible driver and CUDA Toolkit. This build supports CUDA inference only. The locked environment uses PyTorch 2.10.0+cu128, TorchVision 0.25.0+cu128 and LMDeploy 0.18.0.
- By default, the worker checks for 13 GiB of free VRAM on a cold start and 3 GiB with a loaded model. These [configurable thresholds](#local-settings) were tested on an RTX 5090. Actual memory use varies with the PDF and other GPU workloads.

To check your GPU, CUDA Toolkit and uv in PowerShell, run the following commands. The default cold-start threshold is 13,312 MiB in the `memory.free` column.

```powershell
nvidia-smi --query-gpu=name,memory.free --format=csv
nvcc --version
uv --version
```

## Manual setup

### 1. Get the project

Download the [v1.0.0 Windows x64 ZIP](https://github.com/zzccchen/mineru-pdf-mcp/releases/download/v1.0.0/mineru-pdf-mcp-1.0.0-windows-x64.zip), extract it to a writable folder and open PowerShell in `mineru-pdf-mcp-1.0.0`. Keep the folder in its permanent location because MCP clients use absolute paths.

If you prefer Git, clone the repository instead.

```powershell
git clone https://github.com/zzccchen/mineru-pdf-mcp.git
Set-Location mineru-pdf-mcp
```

### 2. Install and verify

Run these commands from the folder containing `scripts` and `uv.lock`. Setup needs internet access to fetch missing dependencies and models. If you already have the [model files](#local-settings), set `model_dir` first and replace the first command with `.\scripts\setup.ps1 -SkipModelDownload`.

```powershell
.\scripts\setup.ps1
.\scripts\doctor.ps1
.\scripts\smoke-pdf-mcp.ps1
```

- `setup.ps1` installs the versions in [uv.lock](uv.lock) and uses the official `mineru-kit` downloader for the models.
- `doctor.ps1` checks GPU access, configuration and both model manifests. Look for two `ready` lines.
- `smoke-pdf-mcp.ps1` starts the MCP server and checks both tools without loading the models.

Next, [connect your MCP client](#mcp-clients) or [convert directly in PowerShell](#convert-in-powershell).

## Convert in PowerShell

Replace `.\sample.pdf` with the path to your PDF. You can use the CLI without registering an MCP server.

```powershell
.\scripts\convert-pdf.ps1 -InputPdf '.\sample.pdf'
```

The `markdown` field in the JSON result gives an absolute path. By default, output goes under `output/markdown/<stem>-<first 12 hash digits>/`. A physical second page labeled `iv` has this marker.

```html
<!-- pdf-page: 2; page-label: iv -->
```

`ready` means export and page checks passed. Verify important numbers, units, table headers and formulas against the source. Multi-page tables may remain split. Extracted PDFs start at physical page 1.

## Batch processing

You can ask your agent to process several files in one call.

```text
Use mineru-pdf-mcp to convert "D:\Papers\May.pdf" and "D:\Papers\June.pdf"
in one batch. For each file, show the Markdown path or the error.
```

To convert every PDF in a folder from PowerShell, replace `.\papers` with your folder.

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

### Codex

If your agent already registered the server, just restart Codex. To register it yourself, install the Codex CLI and run these commands from the project folder.

```powershell
.\scripts\register-codex.ps1
codex mcp get mineru-pdf-mcp
```

Check that the Python and `pdf_mcp_server.py` paths point to this installation. Restart Codex and try the PDF conversion in the [quick start](#quick-start).

If the server already exists, inspect it with `codex mcp get mineru-pdf-mcp`. Run `.\scripts\register-codex.ps1 -Force` only if you want to replace that entry. The script honors `CODEX_HOME` and sets default startup and tool timeouts of 30 and 86,400 seconds.

### Other MCP clients

Choose stdio in your client's MCP settings and use the command and argument below. Replace both example paths with absolute paths on your PC. If the client uses `mcpServers`, add the `mineru-pdf-mcp` entry alongside your existing servers. Save and reload the client. You can also start the server with `.\scripts\run-mcp.ps1`.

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

### Available tools

| Tool | Inputs | Result |
| --- | --- | --- |
| `pdf_to_markdown` | `input_pdf` path and optional `output_directory` | `markdown` and `status` on success, a tool error on failure |
| `pdf_batch_to_markdown` | Nonempty `input_pdfs` list and optional `output_directory` | `results` in input order, each with `input_pdf`, `status`, `seconds` and either `markdown` or `error` |

Use absolute paths in tool calls. The batch tool uses subdirectories even for a one-item list. To run a real MCP conversion, use `.\scripts\smoke-pdf-mcp.ps1 -InputPdf '.\sample.pdf'`. The smoke test writes to `tmp/pdfs/mcp-smoke-output/`.

## Local settings

If you already have both models, you can add a line like this to the installation prompt. Replace the paths with your own.

> My MinerU models are in `D:\Models\mineru-4.3`. Verify and reuse them, and save new conversions under `D:\Markdown`.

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
