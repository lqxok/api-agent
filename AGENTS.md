# API-Agent 协作约定

## 1. 必读顺序

任何后续 Codex、人工开发者或自动化任务在修改项目之前，必须依次完整阅读：

1. 本文件 `AGENTS.md`；
2. `docs/PLANS.md`；
3. `docs/PROGRESS.md`；
4. 与任务相关的 `docs/PRD.md`、`docs/DESIGN.md`、`docs/EVALUATION.md`、`docs/RESEARCH.md`。

若文档与代码事实冲突，以可复现的测试结果为事实依据，并在同一提交中更新文档。不得跳过 `docs/PLANS.md` 的阶段门禁；当前阶段验收通过前，不进入下一阶段。

## 2. 项目目标与边界

API-Agent 是面向异构 REST API 和 MCP 工具的自主工具调用与任务编排平台。核心价值不是重新实现 OpenAPI 或 MCP，而是把成熟组件可靠地组合成可动态导入、可安全执行、可观测和可评测的单 Agent 系统。

当前边界：

- Python 3.11，Windows + VS Code 优先；
- DeepSeek API 通过环境变量配置，真实 Function Calling，不伪造模型或 API 结果；
- P0 聚焦 OpenAPI、动态注册、参数映射、多步执行、轨迹与验证；
- P1 才包含 Swagger 2.0 基础适配、原生 MCP、多来源统一管理和简洁 Web 工作台；
- 不实现多 Agent、RAG、GPU 训练、复杂认证、多租户、GraphQL、SOAP 或 gRPC；
- 未完成能力必须标为 `Planned`，不得用完成时态描述。

## 3. 目录约定

计划目录以 `docs/DESIGN.md` 为准，主要约定如下：

- `src/api_agent/`：业务包；
- `src/api_agent/importers/`：规范加载、验证与 Swagger 基础转换；
- `src/api_agent/registry/`：统一工具描述、来源与动态注册；
- `src/api_agent/agent/`：模型适配、LangGraph 状态机与有限纠错；
- `src/api_agent/execution/`：调用策略、安全策略与错误归一化；
- `src/api_agent/observability/`：JSONL 轨迹；
- `src/api_agent/api/`：后端接口；
- `web/`：无大型框架的静态页面；
- `tests/unit/`、`tests/integration/`、`tests/live/`、`tests/fixtures/`：分层测试；
- `data/traces/`、`data/evaluations/`：本地运行产物，默认不提交。

禁止把第三方仓库源码复制进 `src/`。研究用临时克隆、密钥、日志和真实响应不得提交。

## 4. 开发规范

- 使用类型注解、Pydantic v2 模型和异步 I/O；公共接口写简短 docstring。
- 顶层依赖必须锁定版本并记录选型原因；升级依赖必须运行兼容性测试并更新 `docs/RESEARCH.md` 与 `docs/PROGRESS.md`。
- 优先使用 FastMCP、LangChain/LangGraph 已有能力。只有安全边界、统一注册、模型 Schema 兼容、轨迹和评测等项目差异化能力允许自主实现。
- Agent 核心不得写死 API 名称、endpoint、模型回答或任务路径。API 特定筛选只能出现在配置或测试夹具中。
- 配置全部来自环境变量或显式配置文件；提交 `.env.example`，绝不提交 `.env`、Token、Cookie 或 Authorization 值。
- 错误使用稳定的内部错误码；给模型的错误信息应短、可修正且不含敏感数据。
- 任何行为变化都要同步补测试和文档。避免与当前任务无关的重构。

## 5. 测试规范

测试按三类隔离：

- 确定性单元测试：Schema 转换、参数映射、注册冲突、安全策略、状态转移；不得联网或调用模型。
- Mock 集成测试：使用本地 ASGI 服务或 HTTP Mock，验证实际 wire-level URL、Query、Header、JSON Body、错误与重试。
- Live 测试：GitHub、Open-Meteo 和 DeepSeek；必须由 `RUN_LIVE_TESTS=1` 显式开启，自动跳过缺失密钥的用例，严禁伪造结果。

每个阶段至少运行该阶段在 `docs/PLANS.md` 指定的命令。默认质量门禁：

```powershell
uv run ruff check .
uv run pytest -m "not live"
```

Live 测试只在限流、成本和凭据条件明确时运行。测试失败时不得进入下一阶段，也不得通过放宽断言或硬编码响应绕过。

## 6. 第三方组件原则

- FastMCP：依赖集成，不 Fork；复用 OpenAPI 3.x 解析、MCP Provider、HTTP 参数序列化和校验。
- LangChain/LangGraph：依赖集成；使用当前 `langchain.mcp`，不新增已归档的 `langchain-mcp-adapters` 依赖。
- RestGPT：仅参考论文与架构思想，不直接依赖或复制实现。
- 许可证：保留 `NOTICE`/依赖清单；分发时满足 FastMCP Apache-2.0 NOTICE 要求及 MIT 版权声明。
- 如需 patch 上游，先用项目侧 adapter 隔离；只有补丁无法维护且上游不接受修复时才评估 Fork，并写 ADR。

## 7. 安全约束

- 默认仅允许配置白名单中的 `https` 主机；本地测试服务只能在测试配置中显式允许 loopback。
- 导入规范和执行 API 调用都要校验 scheme、主机、端口、DNS 解析结果和重定向目标；拒绝凭据型 URL、私网/链路本地/保留地址及不受信任外部 `$ref`。
- 禁止让模型直接决定任意 URL。执行目标必须来自已注册工具的已验证 binding。
- 设置连接/读取/总超时、最大响应体、最大规范体、最大工具数、最大调用步数和最大纠错次数；默认禁用跨域重定向。
- 认证 Header 由受信配置注入，不作为模型参数暴露。日志中对 Authorization、Cookie、API Key 和常见密钥字段脱敏。
- 工具错误可反馈给模型，但最多进行有限次数纠错；超限必须以明确终止原因结束。

## 8. Git 与阶段验收

- 当前工作区在规划阶段开始时尚未初始化 Git；正式开发的 Stage 0 负责初始化。
- 一个阶段对应一个可回退检查点。提交前查看 `git status` 和 `git diff --check`，不得混入密钥、运行数据或第三方临时仓库。
- 推荐提交格式：`stage-N: <可验证结果>`。
- 阶段完成条件：任务清单完成、指定测试通过、文档和 `docs/PROGRESS.md` 更新、风险有结论或降级方案、Git 检查点创建。
- 若测试因外部服务不可用而无法完成，阶段状态保持阻塞或部分完成；不得把未运行写成通过。

## 9. 当前阶段规则

规划已获审核，正式开发按 `docs/PLANS.md` 的测试门禁和独立提交推进。P0 验收后先实现简洁 Web 工作台，再做 Swagger 2.0 和原生 MCP 接入。遇到缺少 API 凭据、重大架构变更、持续依赖冲突或范围扩大时，记录具体阻碍并向用户汇报。
