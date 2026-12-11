# API-Agent 开源项目调研报告

## 发布候选版的 Markdown 依赖

工作台沿用锁中已有的 `markdown-it-py==4.3.0` 并将其声明为直接依赖。解析禁用原始 HTML，表格使用解析器自带的规则。新增 `nh3==0.3.8` 对生成的 HTML 再做标签、属性及 URL 白名单清理。两者为 MIT，并已在 Windows x64、Python 3.11 的冻结环境中和 Edge 工作台通过回归。[解析器安全指南](https://markdown-it-py.readthedocs.io/en/latest/security.html) · [nh3 API 文档](https://nh3.readthedocs.io/en/latest/)

## 1. 调研范围与方法

调研快照日期：**2026-12-11（Asia/Shanghai）**。

本报告没有按项目名称或宣传语推断能力，而是交叉检查官方文档、仓库主分支、关键源码、测试、包元数据和许可证。为保证后续可复核，本次源码快照为：

| 项目 | 调研提交 | 提交时间 | 状态 |
| --- | --- | --- | --- |
| PrefectHQ/fastmcp | `fc89ea326a32e89882911e074275292966f2e57f` | 2026-12-10 UTC | 活跃；PyPI 最新版 4.2.8 |
| langchain-ai/langchain-mcp-adapters | `52a4535f3eb4b98f386836e4d9b8c4cadf99afca` | 2026-09-10 PDT | **2026-09-17 已归档**；最后源码版本 0.3.2 |
| Yifan-Song793/RestGPT | `d99012860cb45323975bf5780152d7aa44f390f5` | 2023-09-28 CST | 研究代码；未见后续发布与测试目录 |

主要证据：

- FastMCP：[仓库与 Apache-2.0 许可证](https://github.com/PrefectHQ/fastmcp)、[OpenAPI 官方文档](https://github.com/PrefectHQ/fastmcp/blob/main/docs/integrations/openapi.mdx)、[OpenAPIProvider 源码](https://github.com/PrefectHQ/fastmcp/blob/fc89ea326a32e89882911e074275292966f2e57f/fastmcp_slim/fastmcp/server/providers/openapi/provider.py)、[参数映射源码](https://github.com/PrefectHQ/fastmcp/blob/fc89ea326a32e89882911e074275292966f2e57f/fastmcp_slim/fastmcp/utilities/openapi/schemas.py#L612)、[RequestDirector 源码](https://github.com/PrefectHQ/fastmcp/blob/fc89ea326a32e89882911e074275292966f2e57f/fastmcp_slim/fastmcp/utilities/openapi/director.py#L318)、[OpenAPI 测试目录](https://github.com/PrefectHQ/fastmcp/tree/fc89ea326a32e89882911e074275292966f2e57f/tests/server/providers/openapi)。
- LangChain MCP Adapters：[已归档仓库](https://github.com/langchain-ai/langchain-mcp-adapters)、[0.3.2 包定义](https://github.com/langchain-ai/langchain-mcp-adapters/blob/52a4535f3eb4b98f386836e4d9b8c4cadf99afca/pyproject.toml)、[Tool 转换源码](https://github.com/langchain-ai/langchain-mcp-adapters/blob/52a4535f3eb4b98f386836e4d9b8c4cadf99afca/langchain_mcp_adapters/tools.py#L357)、[转换与错误测试](https://github.com/langchain-ai/langchain-mcp-adapters/blob/52a4535f3eb4b98f386836e4d9b8c4cadf99afca/tests/test_tools.py#L406)、[MIT 许可证](https://github.com/langchain-ai/langchain-mcp-adapters/blob/main/LICENSE)。
- LangChain 当前替代方案：[Python MCP 文档](https://docs.langchain.com/oss/python/mcp)、[`langchain.mcp` Tool 文档](https://github.com/langchain-ai/docs/blob/main/src/oss/langchain/mcp/tools.mdx)。官方文档明确该命名空间需要 `langchain[mcp]>=1.4.0` 且目前为 beta。
- RestGPT：[仓库 README](https://github.com/Yifan-Song793/RestGPT)、[主编排源码](https://github.com/Yifan-Song793/RestGPT/blob/d99012860cb45323975bf5780152d7aa44f390f5/model/rest_gpt.py)、[Caller 源码](https://github.com/Yifan-Song793/RestGPT/blob/d99012860cb45323975bf5780152d7aa44f390f5/model/caller.py)、[OpenAPI 精简工具](https://github.com/Yifan-Song793/RestGPT/blob/d99012860cb45323975bf5780152d7aa44f390f5/utils/oas_utils.py)、[MIT 许可证](https://github.com/Yifan-Song793/RestGPT/blob/main/LICENSE)。
- 验证 API：[GitHub 官方 OpenAPI 说明](https://github.com/github/rest-api-description/blob/main/README.md)、[Open-Meteo 官方 OpenAPI 3.1 forecast.yml](https://github.com/open-meteo/open-meteo/blob/main/openapi/forecast.yml)。
- DeepSeek：[OpenAI 兼容入口](https://api-docs.deepseek.com/)、[Tool Calls](https://api-docs.deepseek.com/guides/tool_calls/)、[Chat Completion Tool Schema 与参数校验提醒](https://api-docs.deepseek.com/api/create-chat-completion/)。

## 2. 结论摘要

最终推荐组合为 **FastMCP 4.2.8 + LangChain 1.6.0 内置 `langchain.mcp` + LangGraph 1.3.2 + `langchain-openai` 1.8.8 + DeepSeek OpenAI-compatible API**。Stage 0 已在 Windows Python 3.11.15 锁定并通过本地验证。OpenAPI Provider 以内存方式接入。DeepSeek Live 状态见 [开发进度](PROGRESS.md)。

关键修正：不再把独立 `langchain-mcp-adapters` 作为新项目依赖，因为仓库已经归档并迁移到 LangChain；仍把其 0.3.2 源码和测试作为 MCP→LangChain Tool 映射的可核查证据。RestGPT 不作为代码基座，只借鉴其迭代规划与 RestBench 的路径级评测思想。

## 3. FastMCP 调研

### 3.1 架构与核心模块

FastMCP 4 把能力拆为 Server、Client、Provider、Tool/Resource/Prompt、Transport/Auth 和工具转换层。与本项目直接相关的调用链为：

```text
OpenAPI dict
  -> OpenAPIParser
  -> HTTPRoute IR
  -> schema combiner + parameter_map
  -> OpenAPIProvider
  -> OpenAPITool
  -> RequestDirector
  -> httpx2.AsyncClient.send
```

源码证据：

- `parser.py` 根据 `openapi` 字段选择 3.0 或 3.1 Pydantic 模型，并转换为 `HTTPRoute`；只声明支持 OpenAPI 3.0.x/3.1.x。
- `models.py` 的 `HTTPRoute` 保存 method、path、parameters、request body、responses、flat schema 和 parameter map。
- `schemas.py::_combine_schemas_and_map_params` 把分散参数与 Body 合成 MCP Tool 输入 Schema，并在同名冲突时添加 `__path`、`__query`、`__header` 等后缀。
- `director.py::RequestDirector.build` 按 parameter map 将扁平参数还原到 Path、Query、Header、Cookie、Body，并生成最终 HTTP request。
- `components.py::OpenAPITool.run` 检查未知参数和缺失 Path 参数，调用 director，执行请求并把 HTTP 错误转成 Tool Error。
- `AggregateProvider.add_provider` 和 `FastMCP.add_provider` 支持运行时添加 Provider 与 namespace，可作为多 OpenAPI 来源动态注册的底层能力。

### 3.2 OpenAPI → MCP Tool

已核实流程：

1. `OpenAPIProvider(openapi_spec, client)` 校验规范并解析所有 HTTP routes。
2. 默认路由规则把 endpoint 转成 Tool；可用 `RouteMap` 按 method、path 或 tag 转成 Resource/Template 或排除。
3. Tool 名优先使用 operationId/映射名，缺失时回退到 method + path 的 slug。
4. 参数和请求体合并为 MCP `inputSchema`；响应 Schema 可作为 output schema 参与校验。
5. Tool 执行时通过显式传入的 HTTP client 发送请求。

官方文档同时提示：自动镜像复杂 OpenAPI 虽能工作，但 LLM 效果通常不如人工精选的 Tool。该限制意味着 GitHub 大型规范必须支持确定性的 operation/tag 筛选，不能把数千个 endpoint 一次性全部暴露给模型。

### 3.3 HTTP 参数映射与校验

| OpenAPI 位置 | FastMCP 行为 | 源码/测试证据 |
| --- | --- | --- |
| Path | 替换模板变量并编码，缺失必填项报错；防 dot-segment/path traversal | `RequestDirector._build_url`；`test_director.py` 1187 起的路径编码测试 |
| Query | 依据 style/explode 序列化标量、数组、对象和 deepObject | `RequestDirector` query builder；`test_query_array_defaults.py`、`test_deepobject_style.py` |
| Header | 从 parameter map 设置请求 Header，支持标量/数组/对象 | `test_header_path_serialization.py` |
| Cookie | 写入 cookie jar/header 并处理 explode | `test_cookie_parameters.py`、`test_director.py` 1532 起 |
| JSON Body | 对象属性通常扁平进入工具参数，执行时重建 JSON；标量/数组使用 whole-body 参数 | `schemas.py` 823 起；`test_json_request_bodies.py`、`test_object_request_bodies.py` |
| Form/Multipart | 按 media type 生成 form 或 multipart，不误发为 JSON | `test_director.py` 1335 起 |
| 输入校验 | MCP Tool Schema/Pydantic/JSON Schema 拒绝类型、required 和未知参数问题 | `test_undeclared_arguments.py` |
| 输出校验 | 默认按 output schema 校验，可配置关闭 | `OpenAPIProvider(validate_output=...)` 与 `test_openapi_features.py` |

测试覆盖远超本项目一天内可以可靠重写的范围，因此这里应复用而非自行实现 HTTP 序列化器。

### 3.4 已有与缺失能力

已有：OpenAPI 3.0/3.1、动态 Provider、namespace、参数 Schema 合并、HTTP 序列化、错误包装、输入/输出校验、客户端/服务端多 transport、Header 脱敏测试。

未核实或确认缺失：

- **Swagger 2.0 导入未提供。** OpenAPI parser 只分支 3.0/3.1；全仓库的 `Swagger 2.0` 命中仅是通用 JSON Schema 注释/文件名探测，不能证明可转换 Swagger 文档。
- Provider 能聚合来源，但它不是本项目需要的带来源状态、版本哈希、启停、冲突策略和 UI 元数据的工具注册表。
- 默认 client 会相信规范中的 `servers`；本项目必须在进入 FastMCP 前完成 SSRF/域名白名单校验，并显式传入受控 client。
- 自动生成的 JSON Schema 不保证完全符合 DeepSeek strict beta 支持的子集，需要独立的“模型可见 Schema”规范化层。

### 3.5 版本与许可证

2026-12-11 PyPI 元数据：FastMCP `4.2.8`，`Requires-Python >=3.11`；项目 `fastmcp-slim` 声明 Pydantic `>=2.12.0`，server extra 包含 `openapi-pydantic>=0.6.0`、`jsonschema>=4.20.0` 等。许可证 Apache-2.0。Python 3.11 满足要求。

建议直接依赖并锁定 `fastmcp==4.2.8`，不 Fork。分发时保留许可证和 NOTICE；若修改上游源码则必须清楚标注修改，但当前不计划修改。

## 4. LangChain MCP Adapters 调研

### 4.1 0.3.2 架构与转换

独立仓库主要模块：

- `tools.py`：MCP Tool/Result ↔ LangChain Tool/ToolMessage；
- `client.py`：`MultiServerMCPClient` 与多 transport 连接；
- `sessions.py`：stdio、SSE、streamable HTTP 会话；
- `interceptors.py`、`callbacks.py`：调用拦截与回调；
- prompts/resources/server_info：其他 MCP 组件适配。

`convert_mcp_tool_to_langchain_tool` 的已核实映射：

| MCP 字段 | LangChain 字段/行为 |
| --- | --- |
| `name` | `StructuredTool.name`，可选 `{server}_{tool}` 前缀 |
| `description` | `StructuredTool.description` |
| `inputSchema` | `StructuredTool.args_schema` |
| `session.call_tool` | `StructuredTool.coroutine` |
| `CallToolResult.content` | model-visible tool content |
| `structuredContent` | artifact/structured result |
| `isError=True` | 默认转成 `status="error"` 的 ToolMessage，允许 Agent 自修正 |
| annotations/meta | Tool metadata |

测试覆盖转换、structured content、HTTP transport、多 server、并行调用、名称冲突和错误回传。

### 4.2 当前状态与迁移影响

仓库页面明确显示 2026-09-17 归档。最后 `pyproject.toml` 为 0.3.2，要求 Python `>=3.10`、`langchain-core>=1.3.3,<2.0.0`、`mcp>=1.24,<2.0`，MIT 许可证。

当前 LangChain 把替代能力放入 `langchain.mcp`，官方文档要求 `langchain[mcp]>=1.4.0`，底层使用 FastMCP 4 的 Client/ClientGroup，支持多 server、tool name prefix、连接管理和错误回传。该 API 标为 beta，存在变更风险，因此本项目必须用自己的 `MCPToolAdapter` 薄封装隔离导入路径和返回形态。

结论：**不要新增 `langchain-mcp-adapters` 运行时依赖，也不要 Fork 归档仓库。** 采用 LangChain 内置实现；归档源码只作为行为对照和必要时的回归测试来源。

## 5. RestGPT 调研

### 5.1 架构

RestGPT 采用迭代 coarse-to-fine 流程：

```text
Planner（自然语言当前步骤）
  -> APISelector（从精简文档选择 endpoint）
  -> Caller（提示词生成 method/url/params/data）
  -> Parser（生成 Python 解析响应）
  -> Planner 根据结果决定继续或结束
```

`RestGPT` 和 `Caller` 都有默认 15 次 iteration 上限；RestBench 提供 TMDB/Spotify 的人工 gold solution path，适合借鉴“工具路径准确性”和任务完成率定义。

### 5.2 已核实限制

- README 安装命令无版本锁；源码使用旧版 `langchain.llms.OpenAI(text-davinci-003)` 等 API，和当前 LangChain 不兼容。
- 只支持 TMDB/Spotify 两个 scenario，核心构造函数会拒绝其他值。
- Caller 通过提示词让模型生成完整 URL，再直接交给 RequestsWrapper，存在 SSRF/越权风险；没有受控 endpoint binding。
- 执行解析是正则 + JSON 修复，不是原生 Function Calling；参数 Schema 没有确定性校验。
- `_get_response` 实际分支只覆盖 GET/POST/PUT/DELETE，尽管提示词提到 PATCH。
- POST/PUT 使用 `data=`，不能保证按 OpenAPI JSON Body 正确发送；Header 不是每个 endpoint 的 Schema 参数。
- 非 200 都直接作为文本返回，未正确覆盖其他 2xx。
- response parser 可生成并执行 Python 代码，安全边界不适合本项目。
- 仓库无 `tests/`，没有可复用的兼容性保障；配置示例直接保存 key 字段，不符合本项目环境变量约束。

### 5.3 可借鉴内容

- 每轮只规划当前下一步，利用上一步结果继续；
- 计划、选择、调用、观察的轨迹结构；
- iteration/time 上限；
- 基于 gold solution path 的任务级评测。

结论：仅参考思想和 MIT 许可下的概念，不复制实现、不依赖、不 Fork。

## 6. 横向对比

| 能力 | FastMCP 4.2.8 | 独立 LC MCP Adapters 0.3.2 | 当前 `langchain.mcp` | RestGPT | API-Agent 决策 |
| --- | --- | --- | --- | --- | --- |
| OpenAPI 3 → Tool | 强，源码/测试完整 | 无 | 无 | 只精简文档 | 复用 FastMCP |
| Swagger 2.0 | 未支持 | 无 | 无 | 未核实 | P1 基础转换 |
| Path/Query/Header/Body | 强，wire-level 测试 | 只转 MCP，不负责 HTTP | 同左 | 不完整、提示词驱动 | 复用 FastMCP |
| MCP → LLM Tool | 提供 MCP 协议对象 | 转 StructuredTool | 官方迁移后的实现 | 无 MCP | 用 `langchain.mcp`，薄封装 |
| 多来源 | Provider/ClientGroup 可聚合 | MultiServer client | ClientGroup | 单一 spec | 复用底层，自研 registry |
| 参数校验 | JSON Schema/Pydantic | args_schema 透传 | args_schema 透传 | 无确定性校验 | FastMCP + 本地二次校验 |
| 多步编排 | 不负责 | 可接 LangGraph | 可接 LangGraph | 自有循环 | LangGraph 显式有界图 |
| 错误自修正 | Tool Error 可上送 | error ToolMessage | error ToolMessage | 文本重试 | 自研有限重试策略 |
| 轨迹/评测 | 非项目级 | 非项目级 | 非项目级 | RestBench 路径 | 自研 JSONL + evaluator |
| 安全域名策略 | 非完整 SSRF 策略 | 非 HTTP API 执行层 | 同左 | 高风险 | 自研安全网关 |
| 维护状态 | 活跃 | 已归档 | 活跃但 beta | 2023 研究代码 | 锁版并封装变动点 |

## 7. 推荐依赖与兼容性

截至调研日的顶层版本快照：

| 包 | 版本 | Python | 许可证/备注 |
| --- | --- | --- | --- |
| `fastmcp` | 4.2.8 | `>=3.11` | Apache-2.0 |
| `langchain` | 1.6.0 | `>=3.11,<4` | MIT；`[mcp]` 依赖 `fastmcp>=4.0.11` |
| `langgraph` | 1.3.2 | `>=3.11` | MIT；LangChain 1.6.0 要求 `>=1.3.2,<1.4` |
| `langchain-openai` | 1.8.8 | `>=3.11,<4` | MIT；OpenAI-compatible DeepSeek client |
| `langchain-mcp-adapters` | 0.3.2 | `>=3.10` | MIT；已归档，**不安装** |
| RestGPT | 无包版本 | 旧依赖未锁定 | MIT；**不安装** |

建议在 Stage 0 使用上述精确顶层版本生成 `uv.lock`。`langchain.mcp` 仍为 beta，所以 `src/api_agent/adapters/mcp.py` 必须成为唯一直接导入点。若锁定组合安装或 smoke test 失败，降级顺序是：先使用 FastMCP `ClientGroup` + 项目内极薄 `StructuredTool` adapter；不退回已归档包。

DeepSeek 当前官方入口为 `https://api.deepseek.com`，支持 Tool Calls；模型名会变化，因此只从 `DEEPSEEK_MODEL` 读取。官方还明确提醒 tool arguments 可能无效或包含幻觉字段，必须在执行前校验。strict 模式仍在 beta 且要求 `/beta` 和受限 Schema，本项目 MVP 使用普通 Tool Calls + 本地校验，而不是把可靠性押在 strict beta 上。

## 8. 复用能力与个人贡献边界

| 功能 | 直接复用 | API-Agent 自主开发贡献 |
| --- | --- | --- |
| OpenAPI 3.x 解析 | FastMCP OpenAPIParser/Provider | 安全加载、来源元数据、规范 hash、错误报告 |
| JSON Schema/参数合并 | FastMCP | 模型可见 Schema 兼容化和转换差异报告 |
| HTTP 参数映射 | FastMCP RequestDirector | 域名策略、受控 client、超时/大小/重定向限制 |
| MCP Tool 服务/调用 | FastMCP | 生命周期编排和统一注册表 |
| MCP → LangChain Tool | `langchain.mcp` | 稳定 adapter、来源命名、冲突策略 |
| 多步循环 | LangGraph primitives/ToolNode | AgentState、路由、预算、有限纠错与终止原因 |
| 模型调用 | `langchain-openai` | DeepSeek 环境配置、兼容性测试与消息处理 |
| 轨迹与评测 | 无 | JSONL event schema、指标、数据集与报告 |
| Swagger 2.0 | 无已核实复用 | P1 有边界的基础转换器和 unsupported 报告 |
| Web UI | FastAPI/原生浏览器能力 | 单页工作台和 API |

## 9. 集成、Fork 或自主实现决策

| 项目 | 决策 | 理由 |
| --- | --- | --- |
| FastMCP | 第三方依赖集成 | 功能匹配、测试充分、活跃维护；Fork 会扩大维护面 |
| LangChain/LangGraph | 第三方依赖 + 项目薄封装 | 官方迁移路径；隔离 beta API 变化 |
| 独立 MCP Adapters | 不依赖、不 Fork | 已归档；功能已迁移 |
| RestGPT | 参考思想 | 旧 API、场景硬编码、安全和测试不足 |
| 安全导入/registry/trace/eval | 自主实现 | 属于项目差异化价值，上游不提供完整产品语义 |

## 10. 未核实事项与验证 Spike

以下事项不能仅凭源码静态阅读判定，必须在 Stage 0/1 用最小实验关闭：

1. **Stage 0 已核实。** 在 Python 3.11.15/Windows 上，通过 `MCPAdapter` 上下文枚举及调用 OpenAPI 工具。Mock 响应对应 `ToolMessage.status` 的成功或错误，成功的结构化内容位于 `artifact["structured_content"]`。
2. FastMCP 生成的复杂 JSON Schema 经 `langchain-openai` 发送给当前 DeepSeek 模型时，哪些关键字需裁剪。
3. DeepSeek thinking mode 多轮 tool call 是否由当前 LangChain 版本完整保留 `reasoning_content`；MVP 默认关闭 thinking，验证后再启用。
4. GitHub 完整 bundled spec 的导入耗时、内存和生成 Tool 数量；需要配置级 operation/tag 筛选阈值。
5. Open-Meteo 3.1 的数组 query 序列化和实际服务器接受方式是否与规范一致。
6. `httpx2` 的自定义 transport/event hook 能否覆盖 DNS rebinding 检查；若不能，在 URL 校验后使用固定解析/IP 策略或受控代理。
7. Swagger 2.0 基础转换的最小支持集合是否足以覆盖本地 fixture；复杂 discriminator、file upload 和非 body formData 暂不承诺。

其余事项保持 `Open`，分别由后续阶段的测试关闭。
