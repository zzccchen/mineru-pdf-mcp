# 安全与隐私 / Security and privacy

## 报告敏感问题 / Reporting a security issue

如仓库的 Security 页面提供 **Report a vulnerability**，请通过该入口私下报告。如果入口不可用，请仅创建请求私下联系维护者的 Issue，等取得私密联系渠道后再发送细节。请勿在公开讨论、附件或 PR 中披露可利用细节、个人信息或真实文档。

If **Report a vulnerability** is available on the repository's Security tab, use it to report privately. Otherwise, open an issue asking for a private contact channel and wait for that channel before sending details. Keep sensitive details, personal information and real documents out of public discussions, attachments and pull requests.

私下报告时请提供受影响的版本、触发条件、影响和基于合成数据的复现步骤。Include the affected version, prerequisites, impact and a reproduction using synthetic data in the private report.

## 本地数据边界 / Local data boundaries

- 服务通过 stdio 接收客户端指定的文件路径，并以当前用户权限读写。仅接入可信的客户端。为不可信 PDF 使用隔离、低权限的环境。The server accepts paths over stdio and runs with the current user's file permissions. Connect only trusted clients. Process untrusted PDFs in an isolated, least-privileged environment.
- 安装阶段会访问软件包与模型源。转换使用本地权重。MCP 客户端或其他工具仍可读取、记录或发送路径及导出内容，请检查其设置。Setup contacts package and model hosts. Conversion uses local weights. Review how your MCP client and other tools handle paths and exported text.
- 建议将模型、输出和运行目录放在仅限本机用户访问的位置。输出目录可能包含原文、图片、文档散列和完整路径。Keep models, runtime files and outputs in private directories. Exports and logs may contain document text, images, hashes and absolute paths.
- 不要分享 `config.local.toml`、`.env`、`.pdf_mcp/`、原始日志或 `output/standard-worker.json`。最后一个文件包含本机进程间通信密钥。Do not share these files. Worker state includes the authentication key for the local pipe.
- 在自定义位置导出时，请确认目录内没有需要保留的同名结果。清理前请运行 `.\scripts\convert-pdf.ps1 -Release`。Check for existing same-name exports before choosing an output folder. Release the worker before cleaning local files.
