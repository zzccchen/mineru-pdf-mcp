# 第三方组件与模型 / Third-party components and models

本仓库的 [Apache-2.0 许可证](LICENSE)适用于项目自身的代码和文档。安装时，uv 单独安装依赖，MinerU 的下载工具单独获取模型。仓库不附带这些软件包、模型权重、输入 PDF 或转换结果。

The [Apache-2.0 license](LICENSE) covers this project's own code and documentation. The installer obtains software packages and model weights separately. Each dependency and model retains its own terms. No input PDFs or conversion results are distributed here.

## MinerU 4.3.0

本项目使用 [MinerU 4.3.0 Standard](https://pypi.org/project/mineru/4.3.0/) 解析 PDF。MinerU 采用 Apache-2.0 并附有额外条款。按该版本协议，使用方及关联方合并月活超过 1 亿，或月总收入超过 2,000 万美元时，继续商业使用前须取得单独许可。向第三方提供基于 MinerU 的在线服务时，还需在界面或公开文档显著标明使用了 MinerU。完整条件及终止条款见[该版本的官方中英双语许可协议](https://github.com/opendatalab/MinerU/blob/7f5803a1fe612d16f6db668a20324e5f21ece1e9/LICENSE.md)。

This project parses PDFs with [MinerU 4.3.0 Standard](https://pypi.org/project/mineru/4.3.0/). Its [license for this release](https://github.com/opendatalab/MinerU/blob/7f5803a1fe612d16f6db668a20324e5f21ece1e9/LICENSE.md) adds conditions to Apache-2.0. A separate commercial license is required before continuing commercial use if the user and its affiliates together exceed 100 million monthly active users or USD 20 million in total monthly revenue. Online services for third parties must prominently identify MinerU in their interface or public documentation. See the linked license for definitions and termination terms.

## 运行依赖 / Runtime dependencies

| 组件 / Component | 锁定版本 / Locked version | 上游许可 / Upstream terms |
| --- | --- | --- |
| MinerU | 4.3.0 | [MinerU Open Source License](https://github.com/opendatalab/MinerU/blob/7f5803a1fe612d16f6db668a20324e5f21ece1e9/LICENSE.md) |
| DocVortex | 0.7.2 | [MIT AND Apache-2.0 AND BSD-3-Clause](https://pypi.org/project/docvortex/0.7.2/) |
| LMDeploy | 0.18.0 | [Apache-2.0](https://github.com/InternLM/lmdeploy/blob/v0.18.0/LICENSE) |
| PyTorch | 2.10.0+cu128 | [BSD-3-Clause and bundled notices](https://github.com/pytorch/pytorch/blob/v2.10.0/LICENSE) |
| TorchVision | 0.25.0+cu128 | [BSD-3-Clause](https://github.com/pytorch/vision/blob/v0.25.0/LICENSE) |
| MCP Python SDK | 1.30.0 | [MIT](https://pypi.org/project/mcp/1.30.0/) |
| pypdf | 7.3.0 | [BSD-3-Clause](https://pypi.org/project/pypdf/7.3.0/) |
| filelock | 4.3.3 | [MIT](https://pypi.org/project/filelock/4.3.3/) |

## 模型 / Models

| 模型仓库 / Model card | 标注许可 / Declared license | 已测试的 Hugging Face 快照 / Tested revision |
| --- | --- | --- |
| [MinerU-4_models_torch](https://huggingface.co/opendatalab/MinerU-4_models_torch) | Apache-2.0 | `5b0dc6a7012ecc77ab8db30fe9b899d61fbdc86e` |
| [MinerU2.5-Pro-2605-1.2B](https://huggingface.co/opendatalab/MinerU2.5-Pro-2605-1.2B) | Apache-2.0 | `08aaea840498d49ce16247b6263196cf02814885` |

表中列出直接运行依赖和测试时的模型快照。完整 Python 依赖版本见 [uv.lock](uv.lock)。安装工具从所选模型源获取可用版本，未将模型锁定到上表中的修订号。分发预装环境、容器或模型时，请另行核对所含组件的许可与声明。

The tables cover direct runtime dependencies and previously tested model snapshots. [uv.lock](uv.lock) records the Python dependency graph. Model downloads follow the selected source and may differ from the snapshots above. If you redistribute an environment, container or weights, review the terms and notices for the components you include.
