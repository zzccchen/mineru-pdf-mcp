# 参与贡献 / Contributing

欢迎使用中文或英文提交 Issue 和 Pull Request。报告问题时请附版本、最小复现步骤、期望行为和脱敏后的实际输出。请用合成 PDF 复现，不要上传私人文件、业务数据、模型或凭据。敏感问题请参阅 [SECURITY.md](SECURITY.md)。

Issues and pull requests are welcome in Chinese or English. Include the version, a minimal reproduction, expected behavior and redacted output. Use synthetic data. See [SECURITY.md](SECURITY.md) for sensitive reports.

## 无 GPU 的本地检查 / Tests without a GPU

在 Windows x64 的仓库根目录运行以下 PowerShell 命令。测试组与实际推理环境分开，避免移除 `.venv-standard` 中的模型依赖。

Run these PowerShell commands at the repository root on Windows x64. The test environment is separate so synchronizing only the test group leaves the GPU runtime intact.

```powershell
$previous = $env:UV_PROJECT_ENVIRONMENT
try {
    $env:UV_PROJECT_ENVIRONMENT = '.venv-test'
    uv sync --locked --only-group test --python 3.12
    if ($LASTEXITCODE) { throw 'Test setup failed' }
} finally {
    $env:UV_PROJECT_ENVIRONMENT = $previous
}
.\.venv-test\Scripts\ruff.exe check scripts tests
.\.venv-test\Scripts\ruff.exe format --check scripts tests
.\.venv-test\Scripts\python.exe -m unittest discover -s tests -v
.\.venv-test\Scripts\python.exe scripts\smoke_pdf_mcp.py
```

单元测试覆盖配置优先级、缓存、并发调度、显存不足重试、Windows 命名管道和 MCP 参数。模型调用由测试替身代替。最后一条命令通过真实 stdio 连接检查两个工具。Windows CI 还会解析所有 PowerShell 脚本。

Tests cover configuration precedence, caching, scheduling, memory pressure, Windows named pipes and MCP schemas. Inference is stubbed. The last command checks both tools through an actual stdio connection. Windows CI also parses the PowerShell scripts.

## 推理改动 / Changes to inference

按 [README](README.md) 或 [English instructions](README.en.md) 安装完整环境。在可以使用 GPU 的机器上，用一份自制的带文字层 PDF 和一份纯图片 PDF 做验证。

With the full environment installed, use a digital PDF and an image-only PDF you created. On a GPU machine, check both entry points and compare the exported pages with the inputs.

```powershell
.\scripts\doctor.ps1
.\scripts\smoke-pdf-mcp.ps1 -InputPdf '.\digital.pdf'
.\scripts\convert-pdf.ps1 -InputPdf @('.\digital.pdf', '.\scan.pdf') -OutputDirectory '.\tmp\batch'
.\scripts\convert-pdf.ps1 -Release
```

核对页码和相对图片链接。再次运行相同批次，确认缓存命中时不会启动进程。若未执行 GPU 测试，请在 PR 中说明。

Check page markers and relative image links. Repeat the batch after releasing the worker and verify that a cache hit does not start it. State in your PR whether you ran GPU tests.

## 提交变更 / Sending changes

- 每个 PR 聚焦一个问题，附测试结果。接口或安装方式变化时同步更新两份 README。Keep each PR focused and include test results. Update both READMEs for interface or installation changes.
- 修改依赖时使用 `uv lock` 并检查 `uv.lock` 的差异。Use `uv lock` for dependency changes and review the resulting diff.
- 提交前检查 `git diff --cached` 和提交邮箱。Review the staged diff and your Git email before pushing.
- 贡献应符合项目的 [Apache-2.0 许可](LICENSE)，新增依赖应更新[第三方说明](THIRD_PARTY_NOTICES.md)。Submit contributions under the project license and document new runtime dependencies.
