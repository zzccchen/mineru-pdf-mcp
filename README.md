# 自动适配 CPU/GPU 的本地 PDF MCP

这个项目供 Codex 通过 STDIO MCP 在本机将 PDF 转换为 Markdown。同一份代码会自动检测本地推理能力：可用 NVIDIA GPU 走 MinerU Hybrid + LMDeploy 高精度路线，CPU 设备走轻量的 MinerU Pipeline 路线；已安装的 PaddleOCR-VL-1.6 保留为 GPU 备用后端。

## 架构

```text
Codex
  └─ STDIO → paddleocr_pdf_local
                └─ 文字层预检
                     ├─ NVIDIA GPU → MinerU Hybrid
                     │           ├─ 电子页 → 原生正文 + 布局/OCR/VLM 按需融合
                     │           └─ 扫描/复杂区域 → LMDeploy 并发 VLM
                     ├─ 纯 CPU → MinerU Pipeline
                     │           └─ 传统布局/OCR/公式/表格模型
                     └─ GPU 备用 → PaddleOCR-VL-1.6 + PP-FormulaNet_plus-L
                                      └─ 最终 Markdown + 缓存 + 内部质量审计
```

- 原生 Windows，不依赖 WSL 或 Docker。
- Python 固定为 3.12。
- 安装器默认检查 `nvidia-smi` 与 CUDA Toolkit：满足 GPU 运行条件时安装 GPU 运行时，否则只安装 CPU Pipeline 所需依赖。
- MinerU 在独立 `.venv-mineru` 中运行；CPU 配置不安装 LMDeploy，RTX 50 系列 GPU 配置使用 CUDA 12.8 的 PyTorch 和 LMDeploy wheel。
- GPU 配置中的 PaddlePaddle 备用环境使用 CUDA 12.9 软件包源；CPU 配置不安装 PaddleOCR-VL 和 NVIDIA 运行库。
- 相同输入、后端、执行引擎、设备和选项会命中内容指纹缓存，CPU/GPU 结果不会互相覆盖。
- GPU 路线的首个未缓存请求会惰性启动并预热 MinerU API；连续请求复用已加载模型，省去重复初始化。
- GPU 模型默认空闲 5 分钟后自动关闭并释放显存；CPU Pipeline 不预加载 VLM，也不维持 GPU 服务。
- 首次实际识别可能下载模型，冷启动耗时取决于网络和模型缓存状态。

## 安装

在 PowerShell 中运行：

```powershell
.\scripts\setup.ps1
.\scripts\doctor.ps1
```

`setup.ps1` 会自动选择 CPU 或 GPU 配置，并一并创建 MinerU 独立环境。也可以显式固定安装配置：

```powershell
.\scripts\setup.ps1 -Device cpu
.\scripts\setup.ps1 -Device gpu
```

切换配置时会重建 `.venv-mineru`，模型权重仍保存在用户缓存中。`setup-mineru.ps1 -Device cpu|gpu` 可用于只重建 MinerU 环境。

首次安装后可执行 MCP 协议与工具发现测试（不会下载模型）：

```powershell
.\scripts\smoke-pdf-mcp.ps1
```

如需进一步执行一次真实 PDF 转换测试（首次运行会下载对应路线的模型）：

```powershell
.\scripts\smoke-pdf-mcp.ps1 -InputPdf "C:\path\paper.pdf"
```

`smoke-mcp.ps1` 与 `e2e-test.ps1` 只测试可选的 PaddleOCR GPU 备用后端，CPU 轻量安装不会包含该后端。

安装完成后注册到 Codex：

```powershell
.\scripts\register-codex.ps1
```

如果已存在同名 MCP，显式覆盖：

```powershell
.\scripts\register-codex.ps1 -Force
```

注册后重启 Codex，使新 MCP 出现在可用工具列表中。

服务只提供一个 `pdf_to_markdown` 工具，调用方无需选择设备、后端、OCR 或混合模式。GPU 设备会优先使用 Hybrid，只把需要视觉理解的布局、公式、表格和图像区域送入 GPU；CPU 设备使用低资源的 Pipeline。若 MinerU 环境不存在但本地 PaddleOCR 可用，则使用 PaddleOCR 备用流程。

MCP 返回保持精简：正常情况下只返回最终 Markdown 路径和 `ready` 状态；只有自动流程仍存在实质歧义时，才额外返回一个统一复核文件。字符数、模型名称、公式数量和中间文件等诊断信息不会暴露给常规调用端。

## 手动启动

```powershell
.\scripts\run-mcp.ps1
```

该命令使用 STDIO 协议；启动后终端看起来没有输出是正常现象，通常由 Codex 自动拉起，不需要日常手动运行。

也可以从项目中直接转换 PDF，并把 Markdown 与图片保存到 `output/pdf/`：

```powershell
.\scripts\convert-pdf.ps1 -InputPdf "C:\path\paper.pdf"
```

转换命令默认自动选择设备与引擎，并继续执行文字层质量校验。只有 GPU Paddle 备用流程会额外执行 `PP-FormulaNet_plus-L` 二阶段公式处理。CPU Pipeline 自带公式与表格识别，但不会运行 VLM 图表理解。只有仍有歧义的内容才会生成 `conversion_review.md`。

输出目录中的主要文件为：

- `<名称>.md`：最终 Markdown，也是 MCP 返回的结果。
- `images/`：只保存最终 Markdown 实际引用的本地图片。
- `conversion_review.md`：仅在确实需要人工复核时生成。

缓存和溯源信息保存在隐藏的 `.pdf_mcp/` 目录中。进行内容搜索或建立向量索引时只需摄取 Markdown 与其中引用的图片，并排除 `.pdf_mcp/`，避免元数据产生无关命中。

成功转换默认会清理 MinerU 工作目录、日志、原始 OCR 对照、原生文本对照和文字质量报告。失败转换仍保留已有日志和中间产物，便于排错。需要完整调试产物时，在启动 MCP 或手动转换前设置：

```powershell
$env:PDF_MCP_KEEP_DEBUG_ARTIFACTS = "1"
```

调试模式会额外保留 `mineru_work/`、MinerU 日志、`<名称>.ocr.raw.md`、`<名称>.native.txt` 和 `text_quality_report.json`。关闭调试模式可设为 `0` 或删除该环境变量。

MinerU 输出的 Markdown 会在每个 PDF 页边界加入不影响渲染的 HTML 注释，例如：

```html
<!-- pdf-page: 11; page-label: 1 -->
```

`pdf-page` 是从 1 开始的 PDF 文件页序号；`page-label` 优先使用 PDF 内嵌的原始页标签（如 `iii` 或 `1`），缺失时回退到文件页序号。页标记是唯一公开的页码来源，程序化按页处理时可在分块前解析这些注释。

学术论文若需要保留曲线图原图而不是转成 HTML 数据表：

```powershell
.\scripts\convert-pdf.ps1 -InputPdf "C:\path\paper.pdf" -PreserveCharts
```

需要复现未经二阶段处理的原始输出时：

```powershell
.\scripts\convert-pdf.ps1 -InputPdf "C:\path\paper.pdf" -SkipFormulaRepair
```

命令行诊断时可固定后端：

```powershell
.\scripts\convert-pdf.ps1 -InputPdf "C:\path\paper.pdf" -Backend mineru
.\scripts\convert-pdf.ps1 -InputPdf "C:\path\paper.pdf" -Backend paddle
```

也可固定设备；省略时使用 `auto`：

```powershell
.\scripts\convert-pdf.ps1 -InputPdf "C:\path\paper.pdf" -Device cpu
.\scripts\convert-pdf.ps1 -InputPdf "C:\path\paper.pdf" -Device gpu
```

## MCP 配置

自适应运行时使用以下核心环境变量：

```text
PDF_MCP_BACKEND=auto
PDF_MCP_DEVICE=auto
```

`PDF_MCP_DEVICE` 支持 `auto|cpu|gpu`，`PDF_MCP_BACKEND` 支持 `auto|mineru|paddle`。强制 `cpu` 时 MinerU 固定使用 Pipeline；强制 `gpu` 但 CUDA 运行时不可用时会明确报错，不会静默降级。PaddleOCR 备用进程仍由程序内部设置 `PaddleOCR-VL-1.6`、`local` 和实际设备。

注册脚本会把 Codex 的启动超时设为 30 秒、工具调用超时设为 1800 秒，以容纳首次模型下载和较长 PDF 的识别。

Codex 中只注册 `paddleocr_pdf_local`。其 `pdf_to_markdown` 参数为：

- `input_pdf`：必填，本地 PDF 绝对路径。
- `output_directory`：可选；省略时写入本项目的 `output/pdf/`。

图表保留、Hybrid effort、设备和后端选择不是 MCP 参数，而是服务的自动流程。可通过服务进程环境变量覆盖默认值，命令行诊断也可使用 `-Device` 和 `-Backend`。GPU 路线默认在回环地址上管理一个惰性启动、预热后的 MinerU API；也可用 `PDF_MCP_MINERU_API_URL=http://127.0.0.1:8000` 复用自行管理的服务。`PDF_MCP_MINERU_IDLE_TIMEOUT_SECONDS` 可调整 GPU 模型空闲回收时间，默认 `300` 秒，设为 `0` 表示在 MCP 生命周期内保持常驻；CPU Pipeline 不使用该常驻服务。`PDF_MCP_KEEP_DEBUG_ARTIFACTS=1` 可在成功后保留完整诊断产物，默认不保留。

返回示例：

```json
{
  "markdown": "C:\\output\\paper.md",
  "status": "ready"
}
```

若自动检查仍发现歧义：

```json
{
  "markdown": "C:\\output\\paper.md",
  "status": "review_required",
  "review": "C:\\output\\conversion_review.md"
}
```

## 数据与隐私

MinerU Hybrid、MinerU Pipeline 与 PaddleOCR `local` 模式都在本机执行。第一次运行仍需要联网下载 Python 包和模型；模型缓存完成后，输入 PDF 不会发送到外部 API。

## 目录约定

- `output/`：可用于保存转换结果，默认被 Git 忽略。
- `models/`：可用于放置手动管理的模型，默认被 Git 忽略。
- `.venv/`：由 `uv` 管理的隔离环境。

增强 PDF MCP 是一层轻量包装；转换仍在独立子进程中运行。GPU 路线会复用 MinerU API 和已预热模型，RTX 5090 上热模型约占 20 GB 显存，默认空闲 5 分钟后释放。CPU 路线不加载 VLM，安装体积和运行资源更低，但复杂页面处理速度与图表理解能力弱于 GPU Hybrid。正在处理或排队的请求不会被空闲定时器中断；同一输出目录的并发请求会串行合并，已完成的相同转换直接命中对应设备路线的缓存。
