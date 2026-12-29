# mineru-pdf-mcp

[English](README.md) · 简体中文 · [手动安装](#手动安装) · [版本下载](https://github.com/zzccchen/mineru-pdf-mcp/releases) · [参与贡献](CONTRIBUTING.md)

在 Windows 上用 AI 助手或 PowerShell 把 PDF 转成 Markdown。**MinerU 4.3.0 Standard** 支持电子版、扫描版和混合 PDF，自动选择文字层或 OCR，保留页码、表格、公式和图片。

> 需要 Windows x64 和 NVIDIA 显卡。默认首次转换需要 **13 GiB 可用显存**。[查看完整运行条件](#运行条件)

## 快速开始

### 1. 让 AI 助手帮你安装

选择你信任的 AI 助手（AI Agent），确认它能在本机运行 PowerShell。直接把下面这段话发给它，无需提前下载项目。使用其他 MCP 客户端时，把 `Codex` 换成客户端名称即可。

```text
请帮我在这台 Windows 电脑上安装这个项目的最新稳定版，并接入 Codex。
https://github.com/zzccchen/mineru-pdf-mcp

按 README 先检查显卡、可用显存、CUDA 和 uv，满足条件后再下载模型。
已有模型请复用。保留其他 MCP 配置，替换同名服务前先问我。
装好后运行项目里的 doctor.ps1 和 smoke-pdf-mcp.ps1。
请告诉我装在哪里、检测到了哪些工具，以及要重启哪个客户端。
```

自检通过时，两组模型都会显示 `ready`，工具列表中会出现 `pdf_to_markdown` 和 `pdf_batch_to_markdown`。如果助手无法在本机执行命令，可以[手动安装](#手动安装)。

### 2. 转换第一份 PDF

重启 Codex 或重新加载客户端的 MCP 服务。把下面的路径换成你电脑上 PDF 的完整路径，再发给 AI 助手。

```text
请用 mineru-pdf-mcp 在本机把「D:\资料\示例.pdf」转成 Markdown。
只告诉我转换状态和生成的 Markdown 文件完整路径。
```

以 `示例.pdf` 为例，转换成功后会返回 `ready` 和 `示例.md` 的完整路径。用 Markdown 阅读器打开这个文件即可查看结果，请保留同目录下的 `assets-*/` 图片文件夹。如果助手找不到工具，请检查[客户端设置](#接入-mcp)。

转换在本机完成，无需 API 密钥。AI 助手可能会把文件路径或读取到的正文发送给服务提供方。处理敏感文件前，请先检查客户端设置，参阅[安全与隐私说明](SECURITY.md)。

## 运行条件

- Windows x64、64 位 PowerShell 和 [uv](https://docs.astral.sh/uv/getting-started/installation/)。安装脚本使用 Python 3.12 和独立环境 `.venv-standard`。
- NVIDIA GPU、兼容 CUDA 12.8 的驱动和 CUDA Toolkit。当前版本仅支持 CUDA 推理，使用 PyTorch 2.10.0+cu128、TorchVision 0.25.0+cu128、LMDeploy 0.18.0。
- 默认冷启动需要 13 GiB 可用显存，复用模型需要 3 GiB。[阈值可调整](#本地配置)。实测环境为 RTX 5090，实际显存需求还取决于文档内容和其他 GPU 负载。

可在 PowerShell 中运行以下命令，检查显卡、CUDA Toolkit 和 uv。第一条命令的 `memory.free` 列显示当前可用显存，默认冷启动门槛是 13,312 MiB。

```powershell
nvidia-smi --query-gpu=name,memory.free --format=csv
nvcc --version
uv --version
```

## 手动安装

### 1. 获取项目

下载 [v1.0.0 Windows x64 压缩包](https://github.com/zzccchen/mineru-pdf-mcp/releases/download/v1.0.0/mineru-pdf-mcp-1.0.0-windows-x64.zip)，解压到可写目录，在解压后的 `mineru-pdf-mcp-1.0.0` 文件夹中打开 PowerShell。客户端会记录绝对路径，请先把项目放到打算长期使用的位置。

也可以用 Git 克隆仓库。

```powershell
git clone https://github.com/zzccchen/mineru-pdf-mcp.git
Set-Location mineru-pdf-mcp
```

### 2. 安装并检查环境

在包含 `scripts` 和 `uv.lock` 的目录运行以下命令。安装时需要联网获取缺少的依赖和模型。若[已有模型](#本地配置)，请先配置 `model_dir`，并把第一条命令换成 `.\scripts\setup.ps1 -SkipModelDownload`。

```powershell
.\scripts\setup.ps1
.\scripts\doctor.ps1
.\scripts\smoke-pdf-mcp.ps1
```

- `setup.ps1` 按 [uv.lock](uv.lock) 安装依赖，并通过官方 `mineru-kit` 下载模型。
- `doctor.ps1` 检查显卡、配置和两组模型清单。通过后会看到两行 `ready`。
- `smoke-pdf-mcp.ps1` 启动本地 MCP 服务并检查两个工具，默认不会加载模型。

接下来可以[接入 MCP 客户端](#接入-mcp)，也可以[直接在 PowerShell 中转换](#用-powershell-转换)。

## 用 PowerShell 转换

把 `.\sample.pdf` 换成你的 PDF 路径。使用命令行无需注册 MCP 服务。

```powershell
.\scripts\convert-pdf.ps1 -InputPdf '.\sample.pdf'
```

成功后，输出 JSON 中的 `markdown` 是 Markdown 的绝对路径。默认结果写到 `output/markdown/<文件名>-<内容散列前12位>/`。例如，原 PDF 第 2 个物理页的页签为 `iv` 时，正文中会出现以下标记。

```html
<!-- pdf-page: 2; page-label: iv -->
```

`ready` 表示导出及页码校验通过。重要数值、单位、表头、公式仍需与原页核对。跨页表格可能分开呈现，截取的 PDF 从第 1 页重新编号。

## 批量转换

可以直接让 AI 助手一次处理多份文件。

```text
请用 mineru-pdf-mcp 批量转换「D:\资料\五月.pdf」和「D:\资料\六月.pdf」。
逐份列出生成的 Markdown 路径，失败的文件请注明原因。
```

用 PowerShell 转换一个文件夹里的全部 PDF 时，把 `.\papers` 换成你的文件夹路径。

```powershell
$files = @(Get-ChildItem -LiteralPath '.\papers' -File -Filter '*.pdf' |
    Select-Object -ExpandProperty FullName)
.\scripts\convert-pdf.ps1 -InputPdf $files -OutputDirectory '.\output\papers'
.\scripts\convert-pdf.ps1 -Release
```

- 单文件指定 `-OutputDirectory` 时，Markdown 直接写入该目录。同名文件的不同版本请分开存放，避免覆盖。PowerShell 数组只有一条路径时也按单文件处理。
- 多文件指定输出根目录后，每份 PDF 进入独立的文件名与散列子目录。结果按输入顺序返回，某个文件失败后其余文件继续，部分失败时命令行退出码非零。
- CLI 与 MCP 通过 Windows 命名管道复用本地进程。同一批请求最多同时处理 4 份短文档，合计不超过 16 页。长文档独占进程，MinerU 按默认 64 页窗口解析。若发生 CUDA 显存不足且清理后达到热启动阈值，只有失败文件会以 8 页窗口从头重试一次。
- 最后一次推理结束后默认空闲 300 秒退出。`-Release` 等待当前推理完成后释放进程。读取缓存不会启动或续期进程。模型推理请求和 Codex 工具调用的超时均为 24 小时，超长批次请拆分。

## 接入 MCP

### Codex

如果 AI 助手已经完成注册，直接重启 Codex 即可。手动注册需要先安装 Codex CLI，然后在项目根目录运行以下命令。

```powershell
.\scripts\register-codex.ps1
codex mcp get mineru-pdf-mcp
```

检查输出中的 Python 和 `pdf_mcp_server.py` 路径是否指向当前项目。重启 Codex 后，按[快速开始](#快速开始)中的示例转换一份 PDF。

若提示同名服务已存在，请先用 `codex mcp get mineru-pdf-mcp` 核对路径。只有确定要替换旧配置时才运行 `.\scripts\register-codex.ps1 -Force`。脚本遵循 `CODEX_HOME`，默认启动超时为 30 秒，工具超时为 86,400 秒。

### 其他 MCP 客户端

在客户端的 MCP 设置中选择 stdio，按下方示例填写命令和参数，把两个路径都换成本机绝对路径。如果客户端使用 `mcpServers`，请在已有服务旁边添加 `mineru-pdf-mcp` 条目。保存后重新加载客户端。也可以用 `.\scripts\run-mcp.ps1` 启动 stdio 服务。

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

### 可用工具

| 工具 | 参数 | 成功或失败时的返回值 |
| --- | --- | --- |
| `pdf_to_markdown` | `input_pdf` 为本地 PDF 路径，`output_directory` 可选 | 成功返回 `markdown`、`status`。失败时工具报错 |
| `pdf_batch_to_markdown` | `input_pdfs` 为非空路径列表，`output_directory` 可选 | `results` 中每项含 `input_pdf`、`status`、`seconds`，以及 `markdown` 或 `error` |

建议给 MCP 传绝对路径。批量工具即使只收到一份 PDF，也使用批量子目录规则。用 `.\scripts\smoke-pdf-mcp.ps1 -InputPdf '.\sample.pdf'` 可通过真实 MCP 会话测试转换，结果位于 `tmp/pdfs/mcp-smoke-output/`。

## 本地配置

如果你已经下载了两组模型，可以在安装时给 AI 助手补充一句。把示例路径换成你自己的目录。

> 我的 MinerU 模型在 `D:\Models\mineru-4.3`，请核验后直接复用，以后转换的文件默认放到 `D:\Markdown`。

无需配置即可使用默认值。如需更改，将 [config.example.toml](config.example.toml) 复制为根目录的 `config.local.toml`，只保留要覆盖的项。该文件由 Git 忽略。相对配置路径以仓库根目录为准，Windows 路径建议使用 TOML 单引号。参数优先于环境变量，环境变量优先于本地配置。

| TOML 项 | 环境变量 | 默认值 | 用途 |
| --- | --- | --- | --- |
| `model_dir` | `PDF_MCP_MODEL_DIR` | `models/mineru-4.3` | 两个模型仓库的共同父目录 |
| `output_dir` | `PDF_MCP_OUTPUT_DIR` | `output/markdown` | 未传输出路径时使用的根目录 |
| `model_source` | `PDF_MCP_MODEL_SOURCE` | `huggingface` | 仅安装时使用，可选 `modelscope`、`auto` |
| `cold_gib` | `PDF_MCP_COLD_GIB` | `13` | 首次推理前的可用显存阈值 |
| `warm_gib` | `PDF_MCP_WARM_GIB` | `3` | 复用和显存不足重试阈值，范围为 0 到 `cold_gib` |
| `idle_seconds` | `PDF_MCP_IDLE_SECONDS` | `300` | 0 到 86,400 秒，0 表示每次请求结束即退出 |

已有模型的用户请将 `model_dir` 指向包含 `MinerU-4_models_torch` 和 `MinerU2.5-Pro-2605-1.2B` 的目录，再运行 `.\scripts\setup.ps1 -SkipModelDownload`。它仍会同步 Python 依赖。模型下载默认沿用代理，只有显式使用 `-DirectDownload` 才会对模型下载子进程取消代理。

模型源更新独立于 Python 锁文件。见[测试快照和上游许可](THIRD_PARTY_NOTICES.md)。修改环境变量后，请让 MCP 宿主加载新环境并重启服务。

## 缓存和排障

结果目录中的 `.pdf_mcp/` 保存输入散列、配置标识、模型清单摘要、页数、正文校验值、图片列表和失败日志。再次转换会检查它们及图片是否存在。复制导出结果时，请一并复制 `assets-*/` 目录。运行日志在 `output/standard-worker.log`，不要分享含管道密钥的 `output/standard-worker.json`。

| 现象 | 处理方法 |
| --- | --- |
| 安装时模型下载失败 | 检查代理、磁盘空间和 `model_source`，重跑安装脚本 |
| 诊断提示模型缺失 | 核对 `doctor.ps1` 打印的模型目录与模型清单，确认安装和 MCP 使用相同配置 |
| 可用显存不足 | 用 `nvidia-smi` 查看占用，释放其他负载，必要时减小批次。降低阈值不会增加实际可用显存 |
| LMDeploy 提示 `Warm-up for 8320 tokens failed` | 在测试机上该日志之后仍能完成解析。请检查实际工具结果、页码和失败日志，见[实测记录](docs/benchmarks.md) |

[贡献与测试](CONTRIBUTING.md) · [安全与隐私](SECURITY.md) · [变更记录](CHANGELOG.md)

项目代码采用 [Apache-2.0](LICENSE)。MinerU 4.3.0 有额外商业许可门槛和在线服务标识条款，详见[第三方说明](THIRD_PARTY_NOTICES.md)。
