# PaddleOCR-VL-1.6 本地 MCP

这个项目提供一个与其他项目解耦的 PaddleOCR-VL-1.6 运行环境，供 Codex 通过 STDIO MCP 在本机将 PDF 或图片转换为 Markdown。

## 架构

```text
Codex
  └─ STDIO → paddleocr_pdf_local
                └─ 文字层预检
                     ├─ 扫描页 → PaddleOCR-VL-1.6
                     └─ 电子页 → 原生正文 + OCR 结构
                                  └─ PP-FormulaNet_plus-L 公式核验
                                       └─ 最终 Markdown + 内部质量审计
```

- 原生 Windows，不依赖 WSL 或 Docker。
- Python 固定为 3.12。
- PaddlePaddle 使用 CUDA 12.9 软件包源。
- cuDNN 9 与 cuBLAS 12 安装在项目虚拟环境中，由启动器加入 DLL 搜索路径，不修改系统环境变量。
- 首次实际识别会下载模型，耗时取决于网络和模型缓存状态。

## 安装

在 PowerShell 中运行：

```powershell
.\scripts\setup.ps1
.\scripts\doctor.ps1
```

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

服务只提供一个 `pdf_to_markdown` 工具，调用方无需选择 OCR、原生提取或混合模式。工具会逐页检查文字层：扫描文档使用完整 OCR；文字层可靠的电子文档使用原生正文自动校验和纠正有证据的差异，同时由 OCR 保留标题、表格、图片和公式结构；混合文档自动按可用信息处理。

MCP 返回保持精简：正常情况下只有最终 Markdown 路径和 `ready` 状态；只有自动流程仍存在实质歧义时，才额外返回一个统一复核文件。字符数、模型名称、公式数量和中间文件等诊断信息不会暴露给常规调用端。

## 手动启动

```powershell
.\scripts\run-mcp.ps1
```

该命令使用 STDIO 协议；启动后终端看起来没有输出是正常现象，通常由 Codex 自动拉起，不需要日常手动运行。

也可以从项目中直接转换 PDF，并把 Markdown 与图片保存到 `output/pdf/`：

```powershell
.\scripts\convert-pdf.ps1 -InputPdf "C:\path\paper.pdf"
```

转换命令默认执行自动文字层校验和二阶段公式处理。`PP-FormulaNet_plus-L` 重新识别显示公式后，只有候选匹配、内容相似度和数字/运算符一致性同时满足安全条件时才允许自动修复；其他情况保留主识别结果。只有仍有歧义的内容才会生成 `conversion_review.md`。

输出目录中的主要文件为：

- `<名称>.md`：最终 Markdown，也是 MCP 返回的结果。
- `conversion_review.md`：仅在确实需要人工复核时生成。
- `<名称>.ocr.raw.md`、`<名称>.native.txt`、`<名称>.pre_formula.md`：用于诊断和追溯的内部中间结果，不由 MCP 常规返回。
- `text_quality_report.json`、`formula_repair_report.json`：机器可读的内部审计数据。

学术论文若需要保留曲线图原图而不是转成 HTML 数据表：

```powershell
.\scripts\convert-pdf.ps1 -InputPdf "C:\path\paper.pdf" -PreserveCharts
```

需要复现未经二阶段处理的原始输出时：

```powershell
.\scripts\convert-pdf.ps1 -InputPdf "C:\path\paper.pdf" -SkipFormulaRepair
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

图表保留和公式二审不是 MCP 参数，而是固定流程。仅在命令行诊断时才使用 `-SkipFormulaRepair` 等开关。

返回示例：

```json
{"markdown": "C:\\output\\paper.md", "status": "ready"}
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

`local` 模式的推理在本机执行。第一次运行仍需要联网下载 Python 包和模型；模型缓存完成后，输入 PDF 不需要发送到 PaddleOCR 官方 API。

## 目录约定

- `output/`：可用于保存转换结果，默认被 Git 忽略。
- `models/`：可用于放置手动管理的模型，默认被 Git 忽略。
- `.venv/`：由 `uv` 管理的隔离环境。

增强 PDF MCP 是一层轻量包装；每次调用在独立子进程中完成 GPU 推理，结束后释放显存。若后续需要批量队列、任务取消或缓存，可以继续在这一层扩展。
