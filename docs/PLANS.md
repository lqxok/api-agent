# API-Agent 分阶段开发计划

## 1. 执行规则

- 后续任务开始前必须先读 `AGENTS.md`、本文件和 `docs/PROGRESS.md`。
- 每一阶段必须满足验收标准、运行指定测试、更新 `docs/PROGRESS.md` 并创建 Git 检查点，才能进入下一阶段。
- 未运行的 Live 测试只能记为 `Skipped/Not run`，不能视为通过。
- 发现上游行为与调研不一致时，先做最小复现，再更新 `docs/RESEARCH.md`/设计；不要用业务层 hack 掩盖。
- 本计划中的文件路径是预期目标；若实施时需调整目录，先同步本文件。

## 2. 一天 MVP 路线

| 时间盒 | 阶段 | 必须产出 |
| --- | --- | --- |
| 0:00–0:45 | Stage 0 | 可安装、可导入、版本 smoke 通过 |
| 0:45–2:30 | Stage 1 | 安全加载 + OpenAPI 导入 + schema/registry |
| 2:30–3:45 | Stage 2 | FastMCP 真实 HTTP 执行和参数映射验证 |
| 3:45–5:30 | Stage 3 | DeepSeek + LangGraph 多步 loop |
| 5:30–6:30 | Stage 4 | trace、错误归一和有限纠错 |
| 6:30–8:00 | Stage 5 | 单元/Mock/Live 验收、文档与演示脚本 |

Stage 6 是 P1。Stage 0–5 全部通过后，按用户审核确定的顺序先做 Web 工作台，再做 Swagger 2.0 和原生 MCP。每项扩展独立测试和提交。

---

## Stage 0：工程基线与兼容性 Spike

### 阶段目标

建立 Python 3.11 可复现环境，验证推荐版本组合在 Windows 上能够 import，并关闭三个最高风险兼容性问题：FastMCP OpenAPI in-process、`langchain.mcp` 转换、DeepSeek Tool Calls 基本连通性。

### 前置依赖

- 用户审核并批准第一阶段规划；
- Python 3.11、uv、Git 可用；
- DeepSeek smoke 可在无 key 时跳过。

### 创建或修改文件

- `pyproject.toml`
- `uv.lock`
- `.gitignore`
- `.env.example`
- `src/api_agent/__init__.py`
- `src/api_agent/config.py`
- `src/api_agent/adapters/{fastmcp,mcp,deepseek}.py`
- `tests/unit/test_imports.py`
- `tests/integration/test_dependency_smoke.py`
- `tests/live/test_deepseek_smoke.py`
- `docs/PROGRESS.md`

### 具体开发任务

1. 若目录仍非 Git 仓库，执行 `git init`；配置忽略 `.env`、`.venv`、data 运行产物、缓存和调研临时目录。
2. 锁定顶层版本：`fastmcp==4.2.8`、`langchain[mcp]==1.6.0`、`langgraph==1.3.2`、`langchain-openai==1.8.8`；添加 pytest/ruff 等开发依赖并生成 lock。
3. 创建严格 Settings；API key 使用 `SecretStr`，禁止 repr 输出。
4. 用最小 OpenAPI 3 fixture 创建 FastMCP Provider、枚举并 in-process 调用一个 tool。
5. 通过项目 `adapters/mcp.py` 调用当前 `langchain.mcp`，确认 name/description/args schema/result/error 形态。
6. DeepSeek Live smoke：一个无副作用本地函数 tool，确认返回原生 `tool_calls`；默认 non-thinking。
7. 记录实际安装版本、Windows/Python 信息和发现的 API 差异。

### 验收标准

- `uv sync` 可重复成功；
- Python 3.11 import smoke 通过；
- in-process OpenAPI tool 被发现并调用；
- MCP adapter 转换字段断言通过；
- 无 DeepSeek key 时 Live 用例为 skipped，有 key 时产生真实 tool call；
- adapter 是项目内唯一直接引用 beta MCP API 的位置。

### 测试命令

```powershell
uv sync --frozen
uv run ruff check .
uv run pytest tests/unit/test_imports.py tests/integration/test_dependency_smoke.py -q
$env:RUN_LIVE_TESTS='1'; uv run pytest tests/live/test_deepseek_smoke.py -q -m live
```

### Git 检查点

```powershell
git status --short
git diff --check
git add .
git commit -m "stage-0: establish compatible project baseline"
```

### 风险和降级

- `langchain.mcp` API 与文档不同：用 FastMCP ClientGroup + 极薄 `StructuredTool` adapter，仍不安装归档包。
- DeepSeek thinking 消息不兼容：保持 non-thinking；不阻塞其余 Stage 0。
- 最新锁版在 Windows 安装失败：记录最小冲突，选择相邻已发布补丁版并更新调研/lock，不放宽为无上限版本。

---

## Stage 1：安全规范导入、双 Schema 与统一注册表

### 阶段目标

把本地/受控 URL 的 OpenAPI 3.0/3.1 文档安全地转换为带来源信息的 ToolSpec，并原子注册到内存 registry。

### 前置依赖

- Stage 0 全部非 Live 测试通过；
- FastMCP provider 和 adapter 形态已记录。

### 创建或修改文件

- `src/api_agent/models.py`
- `src/api_agent/importers/{loader,openapi}.py`
- `src/api_agent/registry/{models,registry,exposure}.py`
- `src/api_agent/execution/{security,validation,errors}.py`
- `tests/fixtures/openapi/{minimal,parameters,collisions,invalid}.yaml`
- `tests/unit/test_loader.py`
- `tests/unit/test_openapi_import.py`
- `tests/unit/test_registry.py`
- `tests/unit/test_schema_normalization.py`
- `tests/unit/test_security.py`
- `docs/PROGRESS.md`

### 具体开发任务

1. 实现文件/URL loader：safe YAML、JSON、max bytes、content type、timeout。
2. 实现 URL policy：exact-host allowlist、HTTPS、端口、userinfo、IP 分类、redirect policy；测试模式的 loopback 例外只供 fixture。
3. 检测 OpenAPI 3.0/3.1；拒绝 Swagger/未知版本并给出稳定错误码。
4. 拒绝外部 `$ref`；校验 `servers` 与来源 allow_hosts。
5. 显式构造受控 HTTP client 和 FastMCP OpenAPIProvider，不使用未经校验的默认 base URL。
6. 构造 SourceSpec/ToolSpec，生成确定性 tool id、namespace、document/schema hash。
7. 实现 model schema 兼容化纯函数与 warnings；execution schema 保持完整。
8. 实现 include/exclude operation/tag filter、每 source/run 工具上限和 validate-then-swap。
9. 测试名称冲突、重复导入、失败回滚和新增来源无需改 Agent 代码。

### 验收标准

- OpenAPI 3.0/3.1 fixture 导入结果稳定；
- 同一文档重复导入幂等，变更文档原子替换；失败不污染已有 registry；
- allowlist 外 URL、private IP、外部 ref、过大文档被拒绝；
- execution/model schema 差异可审计，不能表达的关键字产生 warning；
- 冲突不静默覆盖，tool 数量上限生效。

### 测试命令

```powershell
uv run pytest tests/unit/test_loader.py tests/unit/test_openapi_import.py tests/unit/test_registry.py tests/unit/test_schema_normalization.py tests/unit/test_security.py -q
uv run ruff check src tests
```

### Git 检查点

```powershell
git diff --check
git status --short
git add src tests docs/PROGRESS.md
git commit -m "stage-1: add secure OpenAPI import and registry"
```

### 风险和降级

- DNS pinning 无法通过 FastMCP client 保证：限制为 exact public host + no redirect + 本机开发，并在 P1 前保持公网部署不支持。
- Schema 过复杂：注册成功但标记 `model_compatible=false`，默认不暴露；不得静默删掉 required 语义。
- GitHub spec 太大：先用小 fixture，真实 GitHub 在 Stage 5 配置 operation filter。

---

## Stage 2：HTTP 工具执行与参数映射

### 阶段目标

通过 FastMCP 执行注册工具，并用 wire-level Mock 证明 Path、Query、Header、Body 的映射正确；项目层负责策略和错误归一，不重写 RequestDirector。

### 前置依赖

- Stage 1 测试和注册验收通过；
- 受控 client 可注入 Provider。

### 创建或修改文件

- `src/api_agent/execution/executor.py`
- `src/api_agent/adapters/fastmcp.py`
- `tests/fixtures/local_api/app.py`
- `tests/fixtures/openapi/local_api.yaml`
- `tests/integration/test_http_mapping.py`
- `tests/integration/test_dynamic_source.py`
- `tests/integration/test_http_errors.py`
- `docs/PROGRESS.md`

### 具体开发任务

1. 实现 executor：tool id→binding→FastMCP call，统一 timeout/result/error。
2. 在发送前使用 execution schema 校验；保护 Authorization/Cookie 等 Header 不被模型覆盖。
3. 本地 ASGI fixture 提供：path/query/header、JSON body、数组、参数同名冲突、400/422/500、慢响应。
4. 捕获最终请求并断言 URL 编码、query explode、Header、Body media type 和值。
5. 验证新增第二个 provider 后无需修改 executor/agent 代码即可调用。
6. 确认非 2xx 错误不会泄露敏感 Header，错误体被限制长度。

### 验收标准

- 参数映射 Mock 测试全通过；
- 模型/调用方不能覆盖受保护 Header、method、host；
- 4xx/5xx/timeout 形成稳定 NormalizedError；
- 动态新增来源可立即在下一 registry snapshot 调用；
- 没有项目自写的通用 HTTP 参数序列化器。

### 测试命令

```powershell
uv run pytest tests/integration/test_http_mapping.py tests/integration/test_dynamic_source.py tests/integration/test_http_errors.py -q
uv run pytest -m "not live" -q
```

### Git 检查点

```powershell
git diff --check
git add src tests docs/PROGRESS.md
git commit -m "stage-2: execute registered API tools safely"
```

### 风险和降级

- FastMCP public API 无法访问最终 request 供断言：由本地 server 记录接收值，不使用私有上游函数。
- Multipart 边角耗时：P0 保留 JSON Body/Header；multipart 作为扩展测试，不阻塞一天 MVP。

---

## Stage 3：DeepSeek Function Calling 与 LangGraph 多步 Agent

### 阶段目标

构建显式、有界的单 Agent 状态机，真实 DeepSeek 根据任务选择注册工具，并能把前序响应值用于后续调用。

### 前置依赖

- Stage 2 所有非 Live 测试通过；
- DeepSeek smoke 至少在可用凭据环境运行一次，或明确记录为待 Live 验收。

### 创建或修改文件

- `src/api_agent/agent/{state,nodes,graph,prompts}.py`
- `src/api_agent/adapters/deepseek.py`
- `src/api_agent/cli.py`
- `tests/unit/test_agent_routing.py`
- `tests/integration/test_agent_with_fake_model.py`
- `tests/live/test_deepseek_multistep.py`
- `docs/PROGRESS.md`

### 具体开发任务

1. 实现 Prepare/CallModel/Validate/Execute/Observe/Finalize/Abort 节点。
2. run 开始时冻结 tool snapshot；模型只看到筛选后的 ≤32 Tools。
3. 使用 `ChatOpenAI(api_key, base_url, model)`，所有值来自 Settings；默认关闭 thinking。
4. 正确配对 assistant tool_calls 和 ToolMessage；保留 tool_call_id。
5. Mock chat model 产生确定性两步调用，验证第一步结果进入第二步参数。
6. 添加 max steps、unknown tool、no final answer 和 cancellation 路由测试。
7. Live 用自然语言任务让 DeepSeek 自主选择，不写死 tool call；只验证客观轨迹和最终输出结构。

### 验收标准

- Fake model 两步集成测试通过；
- Graph 无无限边，每条循环都增加 step/correction 预算；
- unknown tool 和 step limit 确定性终止；
- DeepSeek Live 在有 key 时产生原生 tool calls 和至少两次 tool execution；
- Agent 核心不包含 GitHub/Open-Meteo endpoint 名称或 gold 路径。

### 测试命令

```powershell
uv run pytest tests/unit/test_agent_routing.py tests/integration/test_agent_with_fake_model.py -q
$env:RUN_LIVE_TESTS='1'; uv run pytest tests/live/test_deepseek_multistep.py -q -m live
```

### Git 检查点

```powershell
git diff --check
git add src tests docs/PROGRESS.md
git commit -m "stage-3: add bounded DeepSeek tool-calling graph"
```

### 风险和降级

- 当前模型 tool selection 波动：缩小工具集、改善描述，不硬编码答案；Live 采用多次运行并报告成功率。
- thinking mode 需要 reasoning_content：MVP 继续 non-thinking。
- LangGraph prebuilt 行为不透明：保留显式 StateGraph 节点，不切换到高层多 Agent abstraction。

---

## Stage 4：轨迹、错误反馈与有限自修正

### 阶段目标

把运行过程写成脱敏、可评测的 JSONL，并允许模型对可修正参数错误最多纠正一次。

### 前置依赖

- Stage 3 graph 路由通过；
- NormalizedError 已稳定。

### 创建或修改文件

- `src/api_agent/observability/{events,redaction,trace}.py`
- `src/api_agent/agent/nodes.py`
- `src/api_agent/execution/errors.py`
- `tests/unit/test_redaction.py`
- `tests/unit/test_trace.py`
- `tests/integration/test_correction_loop.py`
- `tests/integration/test_non_idempotent_retry.py`
- `docs/PROGRESS.md`

### 具体开发任务

1. 定义 versioned event models 和 append-only writer；flush/异常不破坏主 run。
2. 递归脱敏 Header、query 和 JSON 常见 secret 字段；限制 response/error 摘要。
3. 记录 import、model、validation、tool、run latency 和 termination reason。
4. 将字段级 validation error 转成短 ToolMessage，最多一次 correction。
5. 401/403/policy/unknown tool 不纠错；POST/PUT/PATCH/DELETE timeout 不自动重放。
6. 对损坏的最后一行、并发 append（若支持）和 trace reader 做容错测试。

### 验收标准

- 完整 run 轨迹可被 reader 解析并重建 step 序列；
- API key、Authorization、Cookie 和测试 secret 不出现在 trace 原文；
- 一次参数修正成功，第二次错误以 `correction_limit` 终止；
- 非幂等 timeout 不发生第二次网络请求；
- trace 写入失败不会导致重复执行工具。

### 测试命令

```powershell
uv run pytest tests/unit/test_redaction.py tests/unit/test_trace.py tests/integration/test_correction_loop.py tests/integration/test_non_idempotent_retry.py -q
uv run pytest -m "not live" -q
```

### Git 检查点

```powershell
git diff --check
git add src tests docs/PROGRESS.md
git commit -m "stage-4: add safe traces and limited correction"
```

### 风险和降级

- 响应中出现未知秘密字段：默认仅保存 allowlisted 摘要字段或 hash/length；不保存完整 body。
- JSONL 并发锁跨平台复杂：MVP 单进程串行 writer，记录限制。

---

## Stage 5：真实 API、评测基线与 P0 发布验收

### 阶段目标

完成 GitHub、Open-Meteo、本地服务和 DeepSeek 的真实验证，建立可重复评测入口，形成一天 MVP 可演示闭环。

### 前置依赖

- Stage 0–4 全部非 Live 测试通过；
- 网络与 API key 可用；若某外部服务不可用，保留明确未验收状态。

### 创建或修改文件

- `configs/sources.example.yaml`
- `src/api_agent/evaluation/{dataset,metrics,runner}.py`
- `tests/fixtures/evaluation/*.jsonl`
- `tests/live/test_open_meteo.py`
- `tests/live/test_github.py`
- `tests/live/test_deepseek_multistep.py`
- `tests/unit/test_metrics.py`
- `README.md`
- `docs/EVALUATION.md`
- `docs/PROGRESS.md`

### 具体开发任务

1. 固定 Open-Meteo 官方规范 URL/commit 信息，验证 query array 和 400 错误；不把响应值写死。
2. 固定 GitHub bundled 3.0 spec 版本，并通过 include operations 只暴露只读、小集合工具；认证可选，token 不入轨迹。
3. 运行 GitHub 与 Open-Meteo 的至少一个真实请求；记录时间、版本、状态，不提交大响应。
4. 用本地 fixture 或只读真实 API 完成两步 DeepSeek run。
5. 实现 `docs/EVALUATION.md` 的纯指标函数和最小 gold dataset；先用确定性轨迹验证计算。
6. 运行完整非 Live suite、选择性 Live suite、README 演示命令；审查 Planned/Implemented 标记。
7. 输出 P0 验收表，未通过项不得标 completed。

### 验收标准

- 全部 P0 产品验收逐项有测试或真实 trace 证据；
- GitHub/Open-Meteo Live 各至少一次通过，或明确外部阻塞且 P0 不宣称完成；
- DeepSeek 多步 Live 不是预写调用路径；
- 指标函数对人工小样本得到可手算结果；
- `README` 使用准确完成状态；仓库无 key、真实响应 dump 或研究克隆。

### 测试命令

```powershell
uv run ruff check .
uv run pytest -m "not live" --cov=api_agent --cov-report=term-missing
$env:RUN_LIVE_TESTS='1'; uv run pytest tests/live -m live -q
git diff --check
git status --short
```

### Git 检查点

```powershell
git add .
git commit -m "stage-5: validate the runnable P0 MVP"
git tag mvp-p0
```

### 风险和降级

- GitHub rate limit：使用无认证只读低频 endpoint 或显式 token；不自动重试消耗配额。
- Open-Meteo 规范/服务变化：固定 spec commit，Live 只断言稳定字段。
- 模型评测波动：记录模型名、时间和每次轨迹，报告 N 次真实结果，不挑选后伪装单次必胜。

---

## Stage 6：P1 扩展（P0 后执行）

### 阶段目标

增加 Swagger 2.0 基础适配、原生 MCP、多来源工作台和完整评测命令，同时保持 P0 行为不回归。

### 前置依赖

- Stage 5 P0 全部通过并打 tag；
- 已确认顺序为工作台、Swagger 2.0、原生 MCP。

### 创建或修改文件

- `src/api_agent/importers/swagger2.py`
- `src/api_agent/adapters/mcp.py`
- `src/api_agent/api/{app,schemas,routes}.py`
- `web/{index.html,app.js,styles.css}`
- `tests/unit/test_swagger2.py`
- `tests/integration/test_native_mcp.py`
- `tests/integration/test_api.py`
- `tests/e2e/test_workbench.py`（若采用浏览器测试）
- `README.md`、`docs/*` 状态更新

### 具体开发任务

1. Swagger 常见字段转换：`swagger`、host/basePath/schemes、definitions/refs、body、parameters、securityDefinitions；输出 unsupported report。
2. 以 fixture 覆盖 JSON Body/Header/异常；复杂 formData/file/discriminator 明确拒绝或 warning。
3. 原生 MCP：trusted in-process/stdio/streamable HTTP 配置，server namespace，错误进入统一 trace。
4. 工作台 API 与静态 UI：Sources/Tools/Run/Trace；只监听 loopback，不处理任意 command 或 raw secret。
5. 评测 runner 输出 JSON + Markdown，并区分 deterministic/mock/live。
6. 回归全部 P0 suite。

### 验收标准

- Swagger fixture 的目标字段转换和真实请求通过；unsupported 不被静默吞掉；
- native MCP tool 与 OpenAPI tool 在同一 registry/trace 中可见；
- UI 完成导入→查看→执行→轨迹闭环；
- 零评测样本输出 N/A，真实数值可追溯到 run ids；
- 全部 P0 测试继续通过。

### 测试命令

```powershell
uv run pytest tests/unit/test_swagger2.py tests/integration/test_native_mcp.py tests/integration/test_api.py -q
uv run pytest -m "not live" -q
uv run ruff check .
```

### Git 检查点

```powershell
git diff --check
git add .
git commit -m "stage-6: add P1 source adapters and workbench"
```

### 风险和降级

- Swagger 转换范围膨胀：只支持已列清单，其余拒绝并给出原因；不追求无损全规范。
- stdio MCP 可执行任意命令：只允许配置文件中的 trusted command，Web API 不接收 command 字符串。
- UI 延误：保留 FastAPI/CLI 完整功能，静态页面后移。

## 3. P2 Backlog（不排期）

多 Agent、语义工具检索、数据库、多租户、复杂认证、GraphQL/SOAP/gRPC、多模态和分布式运行。任何 P2 工作开始前必须新增设计评审，不能以“顺手实现”为由进入当前阶段。
