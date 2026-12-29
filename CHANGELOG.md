# Changelog / 变更记录

## [1.0.0](https://github.com/zzccchen/mineru-pdf-mcp/releases/tag/v1.0.0) · 2026-12-29

### First public release

- Convert digital, scanned and mixed PDFs to Markdown locally on Windows x64 with MinerU 4.3.0 Standard. Exports include page markers, tables, formulas and relative image links.
- Convert one file or a batch from PowerShell or an MCP client. Batch results preserve input order and report failures per file.
- Reuse a GPU worker across requests. It processes short documents concurrently, parses long documents in windows, retries after memory pressure and exits when idle.
- Configure model and output paths, the download source, VRAM thresholds and the idle timeout. Reuse existing model weights or download them with your proxy settings.
- Run the Windows test suite and verify MCP tool discovery without a GPU.

If you used an earlier build, set `model_dir` and `output_dir` in `config.local.toml` to reuse your storage locations. Native windowing changes the cache profile. Choose a new output directory to keep earlier exports.

### 首个公开版本

- 在 Windows x64 上使用 MinerU 4.3.0 Standard 本地解析电子版、扫描版和混合 PDF，导出带页码标记、表格、公式和相对图片链接的 Markdown。
- 支持 PowerShell 和 MCP 单文件及批量转换。批量结果保留输入顺序，单独报告每个文件的失败原因。
- 复用 GPU 进程，支持短文档并发、长文档窗口解析、显存不足重试和空闲释放。
- 可配置模型与输出路径、下载源、显存阈值和空闲超时。支持使用已有模型，下载默认沿用代理。
- Windows 测试和 MCP 工具发现检查无需 GPU。

若之前使用自定义存储目录，升级前把已有模型与输出根目录写入 `config.local.toml`。原生窗口解析使用新的缓存配置标识。如需保留旧结果，请为新版指定新的输出目录。
