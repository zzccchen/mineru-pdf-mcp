# mineru-pdf-mcp

[English](README.md) · 简体中文 · [版本下载](https://github.com/zzccchen/mineru-pdf-mcp/releases) · [配置示例](config.example.toml) · [参与贡献](CONTRIBUTING.md)

在 Windows 上把本地 PDF 转成 Markdown。可以直接运行 PowerShell 命令，也可以让 Codex 或其他支持 stdio 的 MCP 客户端调用。解析使用 **MinerU 4.3.0 Standard**，自动处理电子版、扫描版和混合 PDF，保留表格、公式、相对图片链接和原始页码。

安装时需要获取依赖和模型。转换时使用本地模型，无需 API 密钥。MCP 工具返回文件路径，客户端可以按需读取内容。请仅向可信客户端开放本地文件访问权限。

## 运行条件

- Windows x64、64 位 PowerShell 和 [uv](https://docs.astral.sh/uv/getting-started/installation/)。安装脚本使用 Python 3.12 和独立环境 `.venv-standard`。
- NVIDIA GPU、兼容 CUDA 12.8 的驱动和 CUDA Toolkit。运行栈固定为 PyTorch 2.10.0+cu128、TorchVision 0.25.0+cu128、LMDeploy 0.18.0。当前版本仅支持 CUDA 推理。
- 默认冷启动前需要 **13 GiB 可用显存**，复用模型需要 3 GiB。阈值可调整。实测环境为 RTX 5090，显存需求还取决于文档内容和其他 GPU 负载。

## 快速开始

下载 [v1.0.0 Windows x64 压缩包](https://github.com/zzccchen/mineru-pdf-mcp/releases/download/v1.0.0/mineru-pdf-mcp-1.0.0-windows-x64.zip)，解压到可写目录，在解压后的 `mineru-pdf-mcp-1.0.0` 文件夹中打开 PowerShell。压缩包包含源码和安装脚本，依赖与模型由安装脚本下载。

也可以使用 Git 克隆仓库。

```powershell
git clone https://github.com/zzccchen/mineru-pdf-mcp.git
Set-Location mineru-pdf-mcp
```

两种方式都使用以下命令安装和检查环境。若要指定模型存放位置，请先完成[本地配置](#本地配置)。

```powershell
.\scripts\setup.ps1
.\scripts\doctor.ps1
.\scripts\smoke-pdf-mcp.ps1
```

安装脚本按 [uv.lock](uv.lock) 同步依赖，调用官方 `mineru-kit` 下载并核验两组模型。`doctor.ps1` 检查配置、GPU 和模型清单。默认冒烟测试只检查 MCP 启动和工具参数，不加载模型。将下面的文件名替换成已有 PDF 即可开始转换。

```powershell
.\scripts\convert-pdf.ps1 -InputPdf '.\sample.pdf'
```

成功后，输出 JSON 中的 `markdown` 是 Markdown 的绝对路径。默认结果写到 `output/markdown/<文件名>-<内容散列前12位>/`。例如，原 PDF 第 2 个物理页的页签为 `iv` 时，正文中会出现以下标记。

```html
<!-- pdf-page: 2; page-label: iv -->
```

`ready` 表示导出及页码校验通过。重要数值、单位、表头、公式仍需与原页核对。跨页表格可能分开呈现，截取的 PDF 从第 1 页重新编号。

## 批量转换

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

已安装 Codex CLI 的用户可运行 `.\scripts\register-codex.ps1`，随后重启客户端。更新已有注册时使用 `-Force`，它会替换同名服务的配置。注册脚本遵循 `CODEX_HOME`，默认启动超时为 30 秒，工具超时为 86,400 秒。

其他 stdio 客户端可使用下方示例，把两个路径都改为本机绝对路径。也可以用 `.\scripts\run-mcp.ps1` 启动 stdio 服务。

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

| 工具 | 参数 | 成功或失败时的返回值 |
| --- | --- | --- |
| `pdf_to_markdown` | `input_pdf` 为本地 PDF 路径，`output_directory` 可选 | 成功返回 `markdown`、`status`。失败时工具报错 |
| `pdf_batch_to_markdown` | `input_pdfs` 为非空路径列表，`output_directory` 可选 | `results` 中每项含 `input_pdf`、`status`、`seconds`，以及 `markdown` 或 `error` |

建议给 MCP 传绝对路径。批量工具即使只收到一份 PDF，也使用批量子目录规则。用 `.\scripts\smoke-pdf-mcp.ps1 -InputPdf '.\sample.pdf'` 可通过真实 MCP 会话测试转换，结果位于 `tmp/pdfs/mcp-smoke-output/`。

## 本地配置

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
