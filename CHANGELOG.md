# 变更记录 / Changelog

## 1.0.0 · 未发布 / Unreleased

- 在 Windows x64 上使用 MinerU 4.3.0 Standard、Torch 和 LMDeploy 进行本地 PDF 解析。Local Windows x64 inference with MinerU Standard, Torch and LMDeploy.
- 支持命令行、单文件和批量 MCP 调用，保留页码、表格、公式和图片。CLI and MCP single-file and batch conversion with page markers, tables, formulas and images.
- 复用 GPU 进程，支持短文档并发、长文档窗口解析、显存不足重试和空闲释放。Shared GPU worker with short-document concurrency, windowed long-document parsing, memory-pressure retries and idle release.
- 将模型与输出路径、下载源、显存阈值和空闲超时移到本地配置。Local settings for storage, model sources, VRAM thresholds and idle timeout.
- 支持使用已有模型安装，下载默认沿用代理。Reuse existing models and honor proxy settings during downloads.
- 添加无需 GPU 的 Windows 测试和 MCP 工具发现检查。Windows tests and stdio tool discovery run without a GPU.

### 迁移提示 / Migration

若之前使用自定义存储目录，升级前把已有模型和输出根目录写入 `config.local.toml`。新版按原生窗口解析的配置标识与更早的分段解析不同。需要保留旧结果时，请为新版指定新的输出路径。

Set `model_dir` and `output_dir` in `config.local.toml` to reuse previous storage locations. The native windowing profile differs from older segmented parsing. Choose a new output directory to retain earlier exports.
