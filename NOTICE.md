# 第三方组件与数据来源

本清单记录直接运行时依赖。安装包和传递依赖的精确版本见 [uv.lock](uv.lock)。依赖的原始许可证和版权声明随各包分发，重新打包并分发依赖时应一并保留对应声明。

| 组件 | 锁定版本 | 已安装包许可证 | 用途 |
| --- | --- | --- | --- |
| [FastMCP](https://github.com/PrefectHQ/fastmcp) | 4.2.8 | Apache-2.0 | OpenAPI 生成 MCP 工具和 HTTP 参数映射 |
| [LangChain、LangChain Core、LangChain OpenAI](https://github.com/langchain-ai/langchain) | 1.6.0、1.9.4、1.8.8 | MIT | MCP 工具桥接、消息与 DeepSeek 兼容接口 |
| [LangGraph](https://github.com/langchain-ai/langgraph) | 1.3.2 | MIT | 状态图运行 |
| [httpx2](https://pypi.org/project/httpx2/2.18.1/) | 2.18.1 | BSD-3-Clause | 受控 HTTP transport |
| [jsonschema](https://github.com/python-jsonschema/jsonschema) | 4.26.0 | MIT | 工具执行参数校验 |
| [Pydantic、Pydantic Settings](https://github.com/pydantic) | 2.14.4、2.16.4 | MIT | 配置和数据模型 |
| [PyYAML](https://github.com/yaml/pyyaml) | 6.0.4 | MIT | 读取受限 YAML |
| [Starlette](https://github.com/encode/starlette)、[Uvicorn](https://github.com/Kludex/uvicorn) | 1.10.0、0.56.0 | BSD-3-Clause | 本地 Web 工作台 |
| [markdown-it-py](https://pypi.org/project/markdown-it-py/4.3.0/) | 4.3.0 | MIT，随包附原版 markdown-it 的许可 | 解析工作台回答的 Markdown |
| [nh3](https://github.com/messense/nh3) | 0.3.8 | MIT | 清理工作台回答的 HTML |

GitHub 官方 REST 描述和 Open-Meteo 官方预报描述在运行时按固定提交下载，来源见 [示例配置](configs/sources.example.yaml)。[GitHub 演示规范](configs/github-video-demo.yaml) 与 [地理编码规范](configs/open-meteo-geocoding.yaml) 是基于公开 API 文档编写的最小契约。工作台截图中的 GitHub 值属于公开查询的实测示例。RestGPT 仅作为设计调研参考。Playwright 仅用于隔离浏览器验收，未进入项目运行时锁文件。

项目代码采用 [MIT 许可证](LICENSE)。第三方组件保留其原有许可证。
