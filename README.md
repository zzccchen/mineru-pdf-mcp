# mineru-pdf-mcp · 本地 PDF 转 Markdown

在 Windows x64 上使用 MinerU 4.3.0 Standard。小模型使用 Torch，视觉模型为 MinerU2.5-Pro-2605-1.2B，推理引擎为 LMDeploy 0.18.0。程序直接调用官方 `parse_async(tier="standard", ocr_mode="auto")`，由 MinerU 判断如何使用 PDF 文字层和 OCR。

## 安装和检查

本机目标环境为 RTX 5090、CUDA Toolkit、Python 3.12 和 uv。已有仓库请在 `mineru-pdf-mcp` 目录运行以下 PowerShell 命令。首次安装可先用 `git clone https://github.com/zzccchen/mineru-pdf-mcp.git` 获取代码。

```powershell
.\scripts\setup.ps1
.\scripts\doctor.ps1
.\scripts\smoke-pdf-mcp.ps1
.\.venv-standard\Scripts\python.exe -m unittest discover -s tests -v
```

安装脚本按 `uv.lock` 同步独立的 `.venv-standard`，然后使用官方 `mineru-kit models download` 直接下载并核验模型。模型目录为 `E:\PDFData\models\mineru-4.3`，定义见 [mineru_backend.py](scripts/mineru_backend.py)。下载阶段需要联网。转换时固定使用本地模型，缺失时运行安装脚本修复。诊断检查软件、显卡和模型清单，实际推理需另用测试 PDF。

本机核验的模型快照如下。安装脚本按官方仓库当前版本下载，后续更新需重新检查。

| 模型仓库 | Hugging Face 修订号 |
| --- | --- |
| MinerU-4_models_torch | `5b0dc6a7012ecc77ab8db30fe9b899d61fbdc86e` |
| MinerU2.5-Pro-2605-1.2B | `08aaea840498d49ce16247b6263196cf02814885` |

## 本机目录管理

在 C 盘仓库中仅保留一套 Python 环境。安装和更新请使用 `scripts/setup.ps1`，直接调用 `uv sync` 可能额外创建默认的 `.venv`。已有模型和语料位置保持不变。

| 目录 | 用途与清理范围 |
| --- | --- |
| `.venv-standard/` | 当前 MCP 和 GPU 推理共用的环境，保留 |
| `scripts/`、`tests/` | 代码与测试，保留 |
| `output/pdf/`、`output/translation/` | 历史转换和翻译结果，保留 |
| `output/archive/pre-standard/` | 升级前补丁、去重后的历史测试输入和验证记录，保留 |
| `output/standard-worker.*`、`output/standard.lock` | 模型进程状态、日志和锁，运行期间不要移动 |
| `tmp/` | 仅用于可重建的临时文件和冒烟测试，禁止存放唯一原件 |
| `.ruff_cache/`、`__pycache__/` | 可重新生成的工具缓存 |

清理前用 `.\scripts\convert-pdf.ps1 -Release` 等待推理结束，确认没有正在执行的转换。清理后用 `.\scripts\doctor.ps1` 和 `.\scripts\smoke-pdf-mcp.ps1` 检查当前环境及两个工具入口。共享 uv 缓存可能被其他项目引用，独立管理。

## 使用

```powershell
.\scripts\convert-pdf.ps1 -InputPdf "E:\资料\示例.pdf" -OutputDirectory "E:\PDFData\ocr\示例"
.\scripts\smoke-pdf-mcp.ps1 -InputPdf "E:\资料\示例.pdf"
```

首次接入 Codex 时运行 `.\scripts\register-codex.ps1`，已有注册需更新时加 `-Force` 并重启客户端。服务名为 `mineru-pdf-mcp`，在本机离线解析电子版、扫描版和混合 PDF，保留页码和图片。原有 `pdf_to_markdown(input_pdf, output_directory=None)` 单文件调用保持不变。新工具 `pdf_batch_to_markdown(input_pdfs, output_directory=None)` 接受本地路径列表，按输入顺序返回各文件的状态、耗时和 Markdown 路径或错误。一个文件失败会继续处理后续文件。

## 批量转换和显存释放

```powershell
$files = (Get-ChildItem 'E:\资料' -File -Filter '*.pdf').FullName
.\scripts\convert-pdf.ps1 -InputPdf $files -OutputDirectory 'E:\PDFData\ocr\教材'
.\scripts\convert-pdf.ps1 -Release
```

- 批量工具在一个 GPU 进程中共享模型，按输入顺序返回结果。每个文件单独缓存，输出根目录下按文件名和内容散列分目录，允许不同目录的同名 PDF。PowerShell 只传一个路径时保留原单文件输出规则。批次有失败时命令行返回非零退出码。MCP 单次调用超时为 24 小时，更长的批次建议用 PowerShell。
- 命令行与 MCP 通过 Windows 本机命名管道共用模型。首次未命中缓存时启动，最后一次推理结束后默认空闲 **300 秒**退出。读取缓存不会启动进程或延长保留时间。关闭宿主后进程也可能提前退出，下次按需启动。运行时状态和诊断日志保存在已忽略的 `output` 目录。
- 训练前运行上面的 `-Release`，等待当前推理完成后请求释放。可用 `nvidia-smi` 确认显存已归还。命令行可在转换前设置 `$env:PDF_MCP_IDLE_SECONDS = "120"`。MCP 需在启动环境中设置。范围为 0 到 86400 秒，0 表示每次后台请求处理完毕后立即退出。
- 本机验证使用 RTX 5090 和四份不同的两页教材片段。两次冷启动分别耗时 12.391 和 12.453 秒，同一进程处理下一份分别为 1.906 和 1.813 秒，其中一次由 MCP 切换到命令行。临时设置空闲 12 秒，退出后可用显存由 22502 MiB 恢复到 32187 MiB。样本内容不同，耗时仅供估算短文档的启动开销。

### 并发和长文档

- 同一批次最多并发 4 份短 PDF，合计不超过 16 页。超过 16 页的文件独占推理进程。该上限只控制文件调度，批量处理优先用 `pdf_batch_to_markdown`。不同命令行和 MCP 请求之间仍共用一把锁。
- 每份 PDF 整本调用一次官方 `parse_async`，由 MinerU 4.3.0 按默认 64 页窗口处理，最后统一导出。后台启动时会清除继承的 `MINERU_PROCESSING_WINDOW_SIZE`。整本解析的系统内存占用受源文件大小、页数和图片数量影响。
- 在本机 RTX 5090 上，冷启动前要求至少有 13 GiB 可用显存，复用模型时要求至少 3 GiB。这是 MCP 的经验阈值。捕获 CUDA 显存不足后，等待同组任务完成，清理缓存。若仍有至少 3 GiB 可用，则仅对失败的文件单独以 8 页窗口从头重试一次，随后恢复官方默认值。大图、其他 GPU 负载或驱动异常仍可能导致失败。
- 后台每次请求的超时为 24 小时，Codex 单次工具调用也有 24 小时总时限。失败时不发布部分 Markdown。整本模式使用新版缓存标识，首次处理会重新解析旧缓存对应的 PDF。如需保留旧结果，请指定不同输出目录。

### 本机吞吐与显存抽测

RTX 5090 32 GB，MinerU 4.3.0 Standard，使用本地 MCP，绕过结果缓存。显存用 `nvidia-smi` 约每 0.65 秒采样一次，峰值可能遗漏瞬时尖峰。

| 输入 | 运行条件 | 原生 64 页窗口耗时 | 显存峰值 | 后台进程工作集峰值 | 旧方案耗时 |
| --- | --- | ---: | ---: | ---: | ---: |
| 4 份两页教材片段 | 热启动，四份并发 | 3.98 秒 | 10,694 MiB | 5,816 MiB | 4.45 秒 |
| 68 页教材片段拼接样本 | 热启动 | 24.39 秒 | 11,108 MiB | 8,756 MiB | 27.83 秒 |
| 2,049 页合成 PDF | 冷启动 | 304.53 秒 | 10,756 MiB | 6,631 MiB | 315.66 秒 |

旧方案由 MCP 每 64 页分段，内部使用 16 页窗口。两次测试各跑一次，热启动前的任务不同，耗时仅供参考。整本模式在 68 页样本中使用更多系统内存，旧方案的后台进程工作集峰值为 4,896 MiB。

合成 PDF 从第 1 页起每隔 64 页放置一页教材，其余留白。原生模式共 33 个窗口，按时间四等分的显存峰值均为 10,756 MiB。已核对 2,049 个页码和 33 个图片链接。该样本用于检验长时间窗口轮换，无法据此推算密集扫描教材的耗时或显存上界。LMDeploy 启动日志记录了 8,320 token 预热失败，实际解析与导出均完成。

## 输出与追溯

- 默认写入 `E:\PDFData\ocr\mineru-4.3\文件名-散列前缀\`。显式指定同一目录时，同名文件共用输出路径。为不同版本分配独立目录。
- MCP 返回 Markdown 绝对路径和 `ready`。这表示导出与页码检查通过，工艺参数、单位和表头对应关系仍需对照原页核实。
- 采用官方完整分页视图，保留图片资源，每页添加用于来源追溯的 `<!-- pdf-page: 1; page-label: 1 -->`。页码对应输入 PDF 的物理顺序。截取的 PDF 仍需记录原书起始页。分页视图保留各页内容，跨页表格可能分开呈现。
- `.pdf_mcp` 存放来源 SHA-256、解析配置、页数、图片清单和 Markdown 散列。命中缓存前检查输入、配置、页码、正文散列和图片存在性。失败时查看该目录中的日志。旧版缓存不参与命中。
- 本地代码不更改识别文字、公式、表格或识别结果的排序，也不自动重跑其他模型。历史样本应保留原 OCR 文件，避免新版输出覆盖。

[官方解析档位](https://opendatalab.github.io/MinerU/usage/tiers/) · [MinerU 4.3.0](https://pypi.org/project/mineru/4.3.0/)
