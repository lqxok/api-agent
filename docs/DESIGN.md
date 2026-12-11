# API-Agent 技术设计

## 1. 设计决策

### 1.1 推荐技术栈

- Runtime：CPython 3.11，`uv` 管理环境和 lockfile；
- OpenAPI/MCP：FastMCP 4.2.8；
- MCP→模型工具：LangChain 1.6.0 内置 `langchain.mcp`，项目薄 adapter；
- Agent orchestration：LangGraph 1.3.2 显式 `StateGraph`；
- Model client：`langchain-openai` 1.8.8 `ChatOpenAI`，指向 DeepSeek OpenAI-compatible URL；
- Validation/config：Pydantic v2、JSON Schema；
- Trace：append-only JSONL；
- API/UI（P1）：复用 FastMCP 已锁定的 Starlette 与 Uvicorn，页面使用 HTML/CSS/原生 JS。回答经脱敏后，由 markdown-it-py 解析并经 nh3 白名单清理。静态资产随 Python 包打包；
- Test：pytest、pytest-asyncio、HTTP mock/本地 ASGI 服务。

采用单进程、单 Agent、无数据库架构。OpenAPI Provider 和 MCP client 优先 in-process 使用，避免为了协议形式增加独立服务进程。

### 1.2 关键 ADR 摘要

| 决策 | 选择 | 原因 |
| --- | --- | --- |
| OpenAPI 执行 | FastMCP OpenAPIProvider | 参数序列化与测试成熟，避免重复造轮子 |
| MCP adapter | `langchain.mcp` | 独立 adapters 已归档；官方迁移路径 |
| Agent | 显式 LangGraph graph | 能表达校验错误、预算与终止原因；比无限 ReAct loop 更可控 |
| Registry | 项目内存 registry | 需要来源、hash、状态、冲突和审计语义；不引入 DB |
| Schema | 执行 Schema 与模型 Schema 分离 | 上游完整 JSON Schema 与模型支持子集并不相同 |
| Trace | JSONL | 一天内可运行、可 diff、可评测，无 DB 运维 |
| Swagger | P1 基础转换 | FastMCP 未支持；完整转换超出一天范围 |
| UI | 原生单页 | 避免大型前端框架，P0 先 CLI/API |

## 2. 整体架构

```mermaid
flowchart LR
    U[CLI / Web Workbench] --> APP[Application Service]

    subgraph Import[Secure Import Plane]
      L[Spec Loader] --> SEC[URL + Size + Ref Policy]
      SEC --> DET[Version Detector]
      DET -->|OpenAPI 3.x| OAS[OpenAPI Normalizer]
      DET -->|Swagger 2.0 P1| SW[Basic Swagger Converter]
      SW --> OAS
    end

    APP --> L
    OAS --> FM[FastMCP OpenAPIProvider]
    MCP[Trusted MCP Servers P1] --> MCA[langchain.mcp Adapter]
    FM --> CAT[Unified Tool Registry]
    MCA --> CAT
    CAT --> POL[Exposure + Safety Policy]
    POL --> LG[LangGraph Single-Agent Runtime]
    DS[DeepSeek API] <--> LG
    LG --> EXEC[Tool Executor]
    EXEC --> FM
    EXEC --> MCA
    FM --> EXT[Allowlisted REST APIs]
    LG --> TRACE[JSONL Trace Recorder]
    EXEC --> TRACE
    TRACE --> EVAL[Evaluation Runner]
    APP --> CAT
    APP --> TRACE
```

系统分为两条平面：

- Import plane 负责把不可信文档转成受控、可审计的 Tool binding；
- Runtime plane 只执行 registry 中已经通过策略检查的 binding，模型不能提交任意 URL。

## 3. 运行数据流

```mermaid
sequenceDiagram
    participant User
    participant App
    participant Importer
    participant Registry
    participant Graph as LangGraph
    participant Model as DeepSeek
    participant Tool as FastMCP/MCP Tool
    participant API as Remote API
    participant Trace

    User->>App: 导入 spec + source config
    App->>Importer: load_and_validate()
    Importer->>Importer: allowlist / size / version / local refs
    Importer->>Registry: atomic register ToolSpec[]
    Registry-->>App: source_id, tool_count, schema_hash

    User->>App: run(task, selected_sources)
    App->>Registry: snapshot exposed tools
    App->>Graph: AgentState(task, tools, budgets)
    Graph->>Model: messages + model_tool_schema[]
    Model-->>Graph: tool_calls(name, args)
    Graph->>Trace: model_decision
    Graph->>Graph: validate args + policy + budget
    Graph->>Tool: invoke(execution_schema args)
    Tool->>API: controlled HTTP request
    API-->>Tool: response/error
    Tool-->>Graph: ToolMessage/result
    Graph->>Trace: tool_call_completed
    Graph->>Model: observation
    Model-->>Graph: next tool call or final answer
    Graph-->>App: final result + termination reason
```

## 4. 项目目录结构

```text
api-agent/
├─ AGENTS.md
├─ README.md
├─ pyproject.toml                  # Stage 0
├─ uv.lock                        # Stage 0
├─ .env.example                   # 仅变量名和安全默认值
├─ configs/
│  ├─ settings.example.yaml
│  └─ sources.example.yaml
├─ docs/
│  ├─ RESEARCH.md
│  ├─ PRD.md
│  ├─ DESIGN.md
│  ├─ PLANS.md
│  ├─ EVALUATION.md
│  └─ PROGRESS.md
├─ src/api_agent/
│  ├─ __init__.py
│  ├─ cli.py
│  ├─ config.py
│  ├─ models.py
│  ├─ importers/
│  │  ├─ loader.py                # file/URL，大小和内容类型
│  │  ├─ openapi.py               # 检测、规范化、FastMCP provider
│  │  └─ swagger2.py              # P1 基础转换
│  ├─ adapters/
│  │  ├─ fastmcp.py               # FastMCP 版本隔离
│  │  ├─ mcp.py                   # langchain.mcp beta 隔离
│  │  └─ deepseek.py              # ChatOpenAI 配置与兼容选项
│  ├─ registry/
│  │  ├─ models.py
│  │  ├─ registry.py
│  │  └─ exposure.py              # namespace/filter/tool count limit
│  ├─ execution/
│  │  ├─ executor.py
│  │  ├─ validation.py
│  │  ├─ errors.py
│  │  └─ security.py
│  ├─ agent/
│  │  ├─ state.py
│  │  ├─ graph.py
│  │  ├─ nodes.py
│  │  └─ prompts.py
│  ├─ observability/
│  │  ├─ events.py
│  │  ├─ redaction.py
│  │  └─ trace.py
│  ├─ evaluation/
│  │  ├─ dataset.py
│  │  ├─ metrics.py
│  │  └─ runner.py
│  └─ api/                        # P1
│     ├─ app.py
│     ├─ schemas.py
│     └─ routes.py
├─ web/                           # P1: index.html/app.js/styles.css
├─ tests/
│  ├─ unit/
│  ├─ integration/
│  ├─ live/
│  └─ fixtures/
│     ├─ openapi/
│     ├─ swagger/
│     └─ evaluation/
└─ data/
   ├─ traces/.gitkeep
   └─ evaluations/.gitkeep
```

## 5. 核心模块职责

| 模块 | 职责 | 不负责 |
| --- | --- | --- |
| `importers.loader` | 读取 file/URL，限制大小/超时，YAML/JSON 解析 | OpenAPI 语义转换 |
| `importers.openapi` | 版本检查、server policy、构造 Provider、枚举工具 | 自行序列化 HTTP |
| `importers.swagger2` | 常见 Swagger 2.0 → OAS3 映射与 unsupported report | 完整规范兼容 |
| `registry` | source/tool 原子注册、namespace、hash、启停、快照 | 网络执行 |
| `registry.exposure` | operation/tag/source 白名单和模型工具数量上限 | 语义向量检索 |
| `adapters.mcp` | 统一 LangChain beta MCP 接口，转 ToolSpec | 任意 command 执行 |
| `adapters.deepseek` | 环境变量、ChatOpenAI、thinking 开关和 smoke test | 保存 API key |
| `execution.validation` | 使用 execution schema 验证 args，格式化纠错信息 | 修改模型参数 |
| `execution.security` | allowlist、IP/DNS、redirect、method/size/time policy | 企业认证 |
| `execution.executor` | binding 路由、超时、错误归一、幂等重试策略 | 选择工具 |
| `agent.graph` | model→validate→execute→observe→end 有界循环 | 多 Agent |
| `observability` | 结构化事件、脱敏、JSONL | 保存完整秘密/无限响应体 |
| `evaluation` | 对轨迹和 gold dataset 计算指标 | 生成伪造评测数据 |

## 6. 统一工具 Schema

### 6.1 ToolSpec

```python
class ToolSpec(BaseModel):
    tool_id: str                    # "{source_id}:{stable_name}"
    name: str                       # 模型可见，符合 provider 命名限制
    display_name: str
    description: str
    source_id: str
    source_type: Literal["openapi", "mcp"]
    execution_schema: dict          # 完整校验 Schema
    model_schema: dict              # 给 DeepSeek 的兼容子集
    schema_hash: str
    binding: OpenAPIBinding | MCPBinding
    tags: list[str] = []
    read_only: bool | None = None
    idempotent: bool | None = None
    enabled: bool = True
```

`binding` 是 discriminated union：

```text
OpenAPIBinding
  provider_id, component_name, method, path, base_host

MCPBinding
  server_id, remote_tool_name, transport_ref
```

Registry 不保存 API key。`transport_ref` 指向受信配置中的 credential profile 名称。

### 6.2 SourceSpec

```text
source_id, source_type, display_name, namespace,
document_uri(redacted), document_hash, imported_at,
status, tool_count, allow_hosts, include/exclude filters,
warnings[], unsupported_features[]
```

### 6.3 名称与冲突

- stable name 优先 operationId；缺失时使用 FastMCP 生成名；
- 模型可见名为 `{namespace}_{stable_name}`，只保留 `[A-Za-z0-9_-]` 并限制长度；
- `tool_id` 在内部唯一，显示名冲突在注册阶段失败，不静默覆盖；
- 相同 source_id + document_hash 的重复导入为幂等；hash 变化采用 validate-then-swap。

### 6.4 双 Schema 策略

`execution_schema` 保留 FastMCP/MCP 的完整 JSON Schema，用于本地验证。`model_schema` 通过纯函数转换：

1. 展开或安全保留本地 `$ref`；
2. 仅保留 DeepSeek/Chat Completions 可接受关键词；
3. 规范 object 的 `properties`、`required` 和 `additionalProperties`；
4. 保留 enum、description、default（仅提示，不自动补敏感值）；
5. 为 union/nullable 生成确定的兼容表示；无法无损表达时写 warning；
6. 对转换前后生成 diff/assertions，执行时始终以完整 Schema 为准。

MVP 不启用 DeepSeek strict beta；即使模型输出了 JSON，仍进行本地校验。

## 7. API 导入设计

```mermaid
flowchart TD
    A[Import request] --> B{File or URL?}
    B -->|File| C[Resolve inside allowed roots]
    B -->|URL| D[Validate scheme/host/port/DNS]
    D --> E[Fetch: timeout, max bytes, no unsafe redirects]
    C --> F[Parse YAML/JSON]
    E --> F
    F --> G{Version}
    G -->|OAS 3.0/3.1| H[Validate local refs + servers]
    G -->|Swagger 2.0, P1| I[Basic converter + report]
    I --> H
    G -->|Other| X[Reject]
    H --> J[Create controlled HTTP client]
    J --> K[Create FastMCP OpenAPIProvider]
    K --> L[Enumerate MCP tools]
    L --> M[Build ToolSpec + schema hashes]
    M --> N{All policies pass?}
    N -->|Yes| O[Atomic registry swap]
    N -->|No| X
```

导入 URL 与规范内 `servers[].url` 是两个独立信任边界，必须分别校验。导入成功不代表 endpoint 可访问；执行只允许 `SourceSpec.allow_hosts` 与全局 allowlist 的交集。

## 8. 参数转换与工具调用时序

1. DeepSeek 返回 `tool_calls[].function.arguments`。
2. adapter 解析 JSON；解析失败返回 `ARGUMENT_JSON_INVALID`，不执行网络请求。
3. 按 `execution_schema` 校验 required/type/enum/additionalProperties；把最多若干条错误压缩为可修正 ToolMessage。
4. Registry 由 tool name 找到不可变 binding；模型参数中不接受 URL、method 或 credential override。
5. Executor 检查 run/step budget、read-only/idempotency 策略和 source 状态。
6. FastMCP OpenAPITool 根据 parameter map 重建请求：
   - Path：替换和安全编码；
   - Query：style/explode；
   - Header：仅规范声明且非受保护 Header；
   - Body：JSON/form/multipart；
   - Cookie：默认禁用模型设置敏感 cookie，可按 source 策略开启非敏感项。
7. 受控 client 再次验证目标并发送；redirect 每一跳都重新校验或直接禁用。
8. 响应限制大小，解析 content type；FastMCP 完成 output validation。
9. Executor 生成归一化 ToolResult 和 trace event；大响应只给模型受限摘要/结构化必要字段。

## 9. LangGraph 状态机

### 9.1 AgentState

```python
class AgentState(TypedDict):
    run_id: str
    task: str
    messages: list[BaseMessage]
    tool_snapshot_id: str
    step_count: int
    max_steps: int
    correction_count: int
    max_corrections: int
    pending_calls: list[ToolCall]
    last_error: NormalizedError | None
    termination_reason: str | None
```

工具 catalog 在 run 开始时快照，运行中导入新来源不会改变当前 run 的语义；下一次 run 使用新快照。

### 9.2 Graph

```mermaid
stateDiagram-v2
    [*] --> Prepare
    Prepare --> CallModel
    CallModel --> Finalize: no tool_calls
    CallModel --> ValidateCalls: tool_calls
    ValidateCalls --> ExecuteTools: valid and budget available
    ValidateCalls --> Feedback: correctable argument error
    ValidateCalls --> Abort: policy error / unknown tool / budget exceeded
    ExecuteTools --> Observe: success or tool error
    Observe --> CallModel: more work and step budget
    Observe --> Abort: non-retryable / step limit
    Feedback --> CallModel: correction budget available
    Feedback --> Abort: correction limit
    Finalize --> [*]
    Abort --> [*]
```

### 9.3 终止原因

`completed`、`model_no_answer`、`step_limit`、`correction_limit`、`tool_not_found`、`validation_failed`、`policy_denied`、`tool_timeout`、`upstream_error`、`model_error`、`cancelled`。

MVP 默认串行执行 tool calls，以保证轨迹清晰和避免并行副作用。P1 可仅对明确 read-only 的 calls 开启并行。

## 10. 错误处理与有限自修正

### 10.1 错误模型

```text
NormalizedError
  code: stable enum
  stage: import | model | validation | policy | tool | upstream
  message: safe user/model-visible text
  retryable: bool
  details: redacted bounded dict
  cause_type: internal-only class name
```

### 10.2 策略

| 错误 | 给模型反馈 | 自动再调用同工具 |
| --- | --- | --- |
| JSON/required/type/enum | 是，字段级短错误 | 允许模型重新生成，最多 1 次 |
| 404/422 等可修正 4xx | 是，脱敏且截断 | 由模型决定新参数，计入 step/correction |
| 401/403 | 只说明认证/权限失败 | 否，不暴露 credential |
| 429 | 记录 Retry-After | MVP 不自动重放；用户可重试 run |
| 5xx/连接错误 | 简短 upstream failure | GET 可选一次退避；默认关闭 |
| POST/PUT/PATCH/DELETE 超时 | 不确定是否已执行 | **绝不自动重放** |
| policy denied | 是 | 否，立即终止 |
| step/correction limit | 最终说明 | 否 |

## 11. 安全设计

### 11.1 SSRF 与 URL

- 全局 `API_ALLOWED_HOSTS` 默认空，示例只包含明确验证域名；
- scheme 默认仅 `https`；测试模式可显式允许 `http://127.0.0.1:<ephemeral>`；
- 解析 hostname 后拒绝 loopback、private、link-local、multicast、unspecified、reserved IP；IPv4/IPv6 都检查；
- 禁止 URL userinfo，限制端口；
- 默认 `follow_redirects=False`；若开启，每跳重新走相同策略；
- 导入规范 URL 和执行 server URL 分别检查；
- 规范中的相对 server URL 只允许在显式 base origin 下解析；
- external `$ref` MVP 拒绝，防止二次网络访问。

DNS rebinding 的完全防护依赖底层 transport 能否固定已验证地址，是 Stage 1 spike。不能证明时，公网部署不在支持范围内，工作台只监听 loopback。

### 11.2 凭据与 Header

- `DEEPSEEK_API_KEY`、GitHub token 等只从环境变量/credential profile 读取；
- Authorization、Proxy-Authorization、Cookie、Set-Cookie、X-API-Key 等受保护字段不能由模型覆盖；
- FastMCP `forward_client_headers=False`，只通过项目配置显式注入允许 Header；
- trace 在序列化前递归脱敏常见 key；异常 traceback 不回传模型。

### 11.3 资源限制

- 规范/响应最大字节数；
- 连接、读取、写入、总超时；
- 最大 tools/source、tools/run、steps/run、corrections/run；
- Tool result 模型可见长度上限；
- YAML 使用 safe loader；不执行规范中的代码或任意本地 command。

## 12. Trace 设计

每行一个 JSON event：

```json
{
  "schema_version": 1,
  "event_id": "uuid",
  "run_id": "uuid",
  "timestamp": "RFC3339",
  "event_type": "tool_call_completed",
  "step": 2,
  "tool_id": "weather:get_forecast",
  "arguments": {"latitude": 31.23, "longitude": 121.47},
  "request": {"method": "GET", "host": "api.open-meteo.com", "path": "/v1/forecast"},
  "status": "success",
  "latency_ms": 182,
  "error": null
}
```

事件类型至少包括 `run_started`、`model_requested`、`model_responded`、`tool_validation_failed`、`tool_call_started`、`tool_call_completed`、`run_completed`。不默认保存完整模型 reasoning；只保存工具决策和必要文本摘要。

## 13. 前后端接口（P1）

### 13.1 HTTP API

| Method | Path | 用途 |
| --- | --- | --- |
| `POST` | `/api/sources/import` | 导入 file/url spec；返回 source 摘要和 warnings |
| `GET` | `/api/sources` | 列出来源、状态、hash 和 tool count |
| `DELETE` | `/api/sources/{id}` | 从内存 registry 移除；不删除用户文件 |
| `GET` | `/api/tools` | 按 source/tag/enabled 查询 ToolSpec 摘要 |
| `POST` | `/api/runs` | 提交 task 和 source/tool filters，返回 run result |
| `GET` | `/api/runs/{id}/trace` | 返回脱敏事件 |
| `POST` | `/api/evaluations` | P1 运行指定 dataset；Live 需显式开关 |
| `GET` | `/health` | 进程与依赖配置健康，不测试外网 |

导入请求不接受原始 Authorization 值；只接受预配置的 `credential_profile` 名称。

### 13.2 UI

单页四个区域：Sources、Tools、Run、Trace。只调用上述 API，不在浏览器存储 API key。默认 `127.0.0.1`，不包含用户账户系统。

已实现的工作台入口为 `api-agent --config … serve`。规范导入只接收浏览器提交的文件内容。操作者在服务启动配置里指定远程来源与可信域名。服务拒绝非 loopback Host 和跨站 POST。工作台使用 `GET /health` 检查模型配置，使用 JSONL 文件提供脱敏轨迹。

## 14. 配置

环境变量建议：

```text
DEEPSEEK_API_KEY              required for model Live runs
DEEPSEEK_BASE_URL             default documented value, configurable
DEEPSEEK_MODEL                required or explicit safe example
DEEPSEEK_THINKING_ENABLED     default false
API_ALLOWED_HOSTS             comma-separated exact hosts
API_CONNECT_TIMEOUT_SECONDS
API_READ_TIMEOUT_SECONDS
API_MAX_RESPONSE_BYTES
SPEC_MAX_BYTES
AGENT_MAX_STEPS
AGENT_MAX_CORRECTIONS
TRACE_DIR
RUN_LIVE_TESTS                default 0
```

`.env.example` 只放占位符。启动日志只报告变量是否配置，不打印值。

## 15. 开源复用与自主开发边界

```mermaid
flowchart TB
    subgraph Upstream[直接复用]
      F1[FastMCP OpenAPI parser/provider]
      F2[FastMCP HTTP serialization/validation]
      L1[LangChain MCP adapter]
      L2[LangGraph primitives]
      D1[DeepSeek Tool Calls API]
    end
    subgraph Project[个人核心贡献]
      P1[Secure spec ingestion]
      P2[Unified registry + provenance]
      P3[Dual schema normalization]
      P4[Bounded agent/error policy]
      P5[Trace schema + evaluator]
      P6[Dynamic source workflow + UI]
    end
    F1 --> P2
    F2 --> P4
    L1 --> P2
    L2 --> P4
    D1 --> P4
    P1 --> P2
    P2 --> P3
    P3 --> P4
    P4 --> P5
    P2 --> P6
```

简历与 README 应用同一口径：项目贡献是安全接入、统一工具管理、受控编排、轨迹与评测；OpenAPI 解析和底层参数序列化明确归功于 FastMCP。

## 16. 主要风险与降级

| 风险 | 影响 | 应对/降级 |
| --- | --- | --- |
| `langchain.mcp` beta 变化 | import/结果形态破坏 | 单一 adapter；锁版；smoke test；必要时直接用 FastMCP ClientGroup |
| DeepSeek Schema 子集差异 | bind_tools 请求 400 | 双 Schema、兼容化、最小 smoke fixtures；关闭 strict beta |
| thinking tool calls 消息兼容 | 后续轮次 400 | MVP 默认 non-thinking；验证 reasoning_content 后再开 |
| GitHub spec 工具过多 | 上下文大、选择差 | tag/operation include filter；每 run ≤32 tools |
| FastMCP 默认 server URL 信任 | SSRF | 导入前验证并显式受控 client；不使用任意默认 client |
| DNS rebinding | 策略绕过 | transport spike；MVP 仅本机开发且 exact host allowlist |
| Live API 波动/限流 | 测试不稳定 | marker 隔离；只断言稳定结构；记录 skipped，不伪造 |
| 一天时间不足 | P1 延误 | 先 CLI/P0；UI、Swagger、native MCP 顺延 |
