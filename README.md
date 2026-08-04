# GPU 优化的本地 PDF MCP

这个项目供 Codex 通过 STDIO MCP 在本机将 PDF 转换为 Markdown。默认使用 MinerU Hybrid + LMDeploy 充分利用 RTX GPU；未安装 MinerU 时自动回退到 PaddleOCR-VL-1.6。

## 架构

```text
Codex
  └─ STDIO → paddleocr_pdf_local
                └─ 文字层预检
                     ├─ 默认 → MinerU Hybrid
                     │           ├─ 电子页 → 原生正文 + 布局/OCR/VLM 按需融合
                     │           └─ 扫描/复杂区域 → LMDeploy 并发 VLM
                     └─ 回退 → PaddleOCR-VL-1.6 + PP-FormulaNet_plus-L
                                  └─ 最终 Markdown + 缓存 + 内部质量审计
```

- 原生 Windows，不依赖 WSL 或 Docker。
- Python 固定为 3.12。
- MinerU 在独立 `.venv-mineru` 中运行，RTX 50 系列使用 CUDA 12.8 的 PyTorch 和 LMDeploy wheel。
- PaddlePaddle 回退环境使用 CUDA 12.9 软件包源。
- cuDNN 9 与 cuBLAS 12 安装在项目虚拟环境中，由启动器加入 DLL 搜索路径，不修改系统环境变量。
- 相同输入、后端和选项会命中内容指纹缓存，不会启动模型或重复推理。
- 首个未缓存请求会惰性启动并预热 MinerU API；连续请求复用已加载模型，省去每次约 12 秒的初始化。
- 默认空闲 5 分钟后自动关闭 MinerU API 并释放显存，下一次未缓存请求再自动预热。
- 首次实际识别可能下载模型，冷启动耗时取决于网络和模型缓存状态。

## 安装

在 PowerShell 中运行：

```powershell
.\scripts\setup.ps1
.\scripts\setup-mineru.ps1
.\scripts\doctor.ps1
```

`setup-mineru.ps1` 会创建独立环境并安装适配 RTX 50 系列的 CUDA 12.8 wheel；不会改动 Paddle 环境。

首次安装后可执行完整 MCP 启动测试（会下载并加载模型）：

```powershell
.\scripts\smoke-mcp.ps1
```

如需进一步执行一次真实的图片识别端到端测试：

```powershell
.\scripts\e2e-test.ps1
```

安装完成后注册到 Codex：

```powershell
.\scripts\register-codex.ps1
```

如果已存在同名 MCP，显式覆盖：

```powershell
.\scripts\register-codex.ps1 -Force
```

注册后重启 Codex，使新 MCP 出现在可用工具列表中。

服务只提供一个 `pdf_to_markdown` 工具，调用方无需选择后端、OCR 或混合模式。安装 MinerU 后，电子 PDF 会优先复用原生文字层，只把需要视觉理解的布局、公式、表格和图像区域送入 GPU；扫描文档自动使用 OCR/VLM。若 MinerU 环境不存在，则使用原有 PaddleOCR 两阶段流程。

MCP 返回保持精简：正常情况下返回最终 Markdown 路径、页码映射路径和 `ready` 状态；只有自动流程仍存在实质歧义时，才额外返回一个统一复核文件。字符数、模型名称、公式数量和中间文件等诊断信息不会暴露给常规调用端。Paddle 回退后端缺少可靠的内容分页边界，因此不会返回页码映射。

## 手动启动

```powershell
.\scripts\run-mcp.ps1
```

该命令使用 STDIO 协议；启动后终端看起来没有输出是正常现象，通常由 Codex 自动拉起，不需要日常手动运行。

也可以从项目中直接转换 PDF，并把 Markdown 与图片保存到 `output/pdf/`：

```powershell
.\scripts\convert-pdf.ps1 -InputPdf "C:\path\paper.pdf"
```

转换命令默认自动选择 MinerU，并继续执行文字层质量校验。Paddle 回退流程才会额外执行 `PP-FormulaNet_plus-L` 二阶段公式处理。只有仍有歧义的内容才会生成 `conversion_review.md`。

输出目录中的主要文件为：

- `<名称>.md`：最终 Markdown，也是 MCP 返回的结果。
- `images/`：只保存最终 Markdown 实际引用的本地图片。
- `page_map.json`：PDF 文件页序号、原始页标签和 Markdown 页边界标记。
- `conversion_review.md`：仅在确实需要人工复核时生成。
- `conversion_manifest.json`：输入内容指纹、后端版本和缓存结果。

成功转换默认会清理 MinerU 工作目录、日志、原始 OCR 对照、原生文本对照和文字质量报告。失败转换仍保留已有日志和中间产物，便于排错。需要完整调试产物时，在启动 MCP 或手动转换前设置：

```powershell
$env:PDF_MCP_KEEP_DEBUG_ARTIFACTS = "1"
```

调试模式会额外保留 `mineru_work/`、MinerU 日志、`<名称>.ocr.raw.md`、`<名称>.native.txt` 和 `text_quality_report.json`。关闭调试模式可设为 `0` 或删除该环境变量。

MinerU 输出的 Markdown 会在每个 PDF 页边界加入不影响渲染的 HTML 注释，例如：

```html
<!-- pdf-page: 11; page-label: 1 -->
```

`pdf-page` 是从 1 开始的 PDF 文件页序号；`page-label` 优先使用 PDF 内嵌的原始页标签（如 `iii` 或 `1`），缺失时回退到文件页序号。程序化按页处理时应读取 `page_map.json`，不要依赖 OCR 识别的页脚文本。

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

## MCP 配置

底层 PaddleOCR-VL 进程使用以下核心环境变量：

```text
PADDLEOCR_MCP_MODEL=PaddleOCR-VL-1.6
PADDLEOCR_MCP_PPOCR_SOURCE=local
PADDLEOCR_MCP_DEVICE=gpu:0
PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True
```

注册脚本会把 Codex 的启动超时设为 120 秒、工具调用超时设为 1800 秒，以容纳首次模型下载和较长 PDF 的识别。

Codex 中只注册 `paddleocr_pdf_local`。其 `pdf_to_markdown` 参数为：

- `input_pdf`：必填，本地 PDF 绝对路径。
- `output_directory`：可选；省略时写入本项目的 `output/pdf/`。

图表保留、Hybrid effort 和后端选择不是 MCP 参数，而是固定流程。可通过服务进程环境变量 `PDF_MCP_BACKEND=mineru|paddle|auto` 覆盖默认的 `auto`；命令行诊断也可使用 `-Backend`。MCP 默认在回环地址上管理一个惰性启动、预热后的 MinerU API；也可用 `PDF_MCP_MINERU_API_URL=http://127.0.0.1:8000` 复用自行管理的服务。`PDF_MCP_MINERU_IDLE_TIMEOUT_SECONDS` 可调整空闲回收时间，默认 `300` 秒，设为 `0` 表示在 MCP 生命周期内保持常驻；该设置不影响外部 API。`PDF_MCP_KEEP_DEBUG_ARTIFACTS=1` 可在成功后保留完整诊断产物，默认不保留。

返回示例：

```json
{
  "markdown": "C:\\output\\paper.md",
  "page_map": "C:\\output\\page_map.json",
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

MinerU Hybrid 与 PaddleOCR `local` 模式都在本机执行。第一次运行仍需要联网下载 Python 包和模型；模型缓存完成后，输入 PDF 不会发送到外部 API。

## 目录约定

- `output/`：可用于保存转换结果，默认被 Git 忽略。
- `models/`：可用于放置手动管理的模型，默认被 Git 忽略。
- `.venv/`：由 `uv` 管理的隔离环境。

增强 PDF MCP 是一层轻量包装；转换仍在独立子进程中运行，但连续请求会复用 MinerU API 和已预热模型。RTX 5090 上热模型约占 20 GB 显存，默认空闲 5 分钟后释放，关闭或重启 MCP 时也会立即释放。正在处理或排队的请求持有服务租约，不会被空闲定时器中断。同一输出目录的并发请求会串行合并，已完成的相同转换直接命中缓存且不会启动 GPU 服务。
