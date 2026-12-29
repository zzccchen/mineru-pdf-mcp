# 推理实测 / Inference measurements

下表保留了 RTX 5090 32 GB、MinerU 4.3.0 Standard、LMDeploy 0.18.0 在本地 MCP 上的单次抽测。测试绕过结果缓存，每约 0.65 秒使用 `nvidia-smi` 采样。旧方案每 64 页切段，每段内使用 16 页窗口。当前版本整本调用 MinerU，使用原生 64 页窗口。

These observations used a single RTX 5090 (32 GB) with MinerU 4.3.0 Standard and LMDeploy 0.18.0. Each workload ran once through the local MCP without the result cache. GPU sampling every 0.65 seconds may miss short spikes. The previous implementation split files into 64-page segments and used 16-page windows internally.

| 输入 / Input | 状态 / Start | 耗时 / Time | 显存峰值 / VRAM | 进程工作集峰值 / Worker peak | 旧方案 / Previous |
| --- | --- | ---: | ---: | ---: | ---: |
| 4 × 2 页 / pages | 热启动并发 / Warm, concurrent | 3.98 s | 10,694 MiB | 5,816 MiB | 4.45 s |
| 68 页 / pages | 热启动 / Warm | 24.39 s | 11,108 MiB | 8,756 MiB | 27.83 s |
| 2,049 页 / pages | 冷启动 / Cold | 304.53 s | 10,756 MiB | 6,631 MiB | 315.66 s |

2,049 页的合成样本从第 1 页起每 64 页填充一页，其余为空白。已核对 2,049 个页码和 33 个图片链接。该样本检验了 33 个窗口的切换，无法代表密集扫描件的吞吐或显存上限。两轮热启动之前的任务不同。旧方案处理 68 页样本时工作集峰值为 4,896 MiB，整本模式需要更多主机内存。

The synthetic 2,049-page PDF had one populated page every 64 pages, starting at page 1. All page markers and 33 image links were checked. This exercises 33 window transitions. Dense scans may use substantially more time and memory. Prior warm-up workloads differed. The previous worker used 4,896 MiB on the 68-page sample.

## 预热日志 / Warm-up log

在该测试机上，LMDeploy 曾记录 `Warm-up for 8320 tokens failed with status 6`。长文档抽测和另一次包含原生文字页、表格、图表、纯图片页的混合 PDF 转换均完成。遇到这条日志时，请分别核对该次请求的返回状态、页码和资源文件。失败详情请查看输出目录中的 `.pdf_mcp/` 日志。

LMDeploy logged the warm-up message above on the test system. Both the long-document run and a separate mixed PDF with text, a table, a chart and an image-only page completed. Check each request's status, page markers and linked files. Inspect the output directory's `.pdf_mcp/` log if conversion fails.
