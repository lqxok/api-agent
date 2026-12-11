# API-Agent 开发进度

最后更新：**2026-12-11**

## 1. 当前状态

阶段：**P0 与 P1 已验收，安全清理和发布候选版已完成，GitHub 发布待确认。**

Stage 6d 的回归为 50 项非 Live、5 项 Live 全部通过，离线覆盖率 76%，Ruff 通过。最终交付验收的独立结果见下文。

## 2. 已完成

- [x] 检查初始工作区（空目录、未初始化 Git）。
- [x] 核对 FastMCP 官方文档、主干源码、OpenAPI 测试、包元数据与 Apache-2.0 许可证。
- [x] 核对独立 LangChain MCP Adapters 0.3.2 源码、测试、MIT 许可证和归档状态。
- [x] 核对当前 LangChain 内置 `langchain.mcp` 迁移路径与 beta 状态。
- [x] 核对 RestGPT planner/selector/caller/parser 代码、迭代上限、依赖方式、测试缺失与 MIT 许可证。
- [x] 核对 DeepSeek 当前 OpenAI-compatible Tool Calls 文档及参数仍需本地校验的要求。
- [x] 核对 GitHub 官方 OpenAPI 描述和 Open-Meteo 官方 OpenAPI 3.1 规范。
- [x] 完成 PRD、技术设计、阶段计划、评测公式和仓库协作规范。
- [x] 建立 Stage 0 Python 项目、依赖锁文件、适配层和测试。
- [x] 验证 OpenAPI 3.0 fixture 经 FastMCP 转为 LangChain Tool 后能通过 Mock HTTP 请求返回成功结果和脱敏错误。
- [x] 用实际 DeepSeek 凭据验证原生 Tool Call 和 `tool_call_id` 回传，1 项 Live 测试通过。
- [x] Stage 1 完成规范资源限制、URL 策略、双 Schema 和 Registry。Ruff 通过，非 Live 共 23 项通过。
- [x] Stage 2 通过请求层断言验证 Path、Query、Header 和 JSON Body 映射。新增第二份规范后，同一执行器经真实 loopback HTTP 调用新接口。非 Live 共 30 项通过。
- [x] Stage 3 的 5 项指定本地测试通过。DeepSeek 两步 Live 用例通过 1 项，模型将第一个 HTTP 服务生成的随机 ID 用于第二个独立 HTTP 服务，两个服务均为真实 loopback 连接。
- [x] Stage 4 的非 Live 套件 40 项通过。一次参数纠错可继续运行，第二次失败触发上限，写请求超时不会重发。两步 DeepSeek Live 复测通过，生成脱敏 JSONL 轨迹。
- [x] Stage 5 完整验收为 43 项非 Live 测试通过，覆盖率 78%，5 项 Live 测试通过。真实 GitHub 只读查询、Open-Meteo 数组查询和 HTTP 400、DeepSeek 原生 Function Calling 及多步调用均已执行。
- [x] 在同一 Agent 实例创建之后，向 Registry 新增天气源。模型把地理编码 API 的经纬度传给新注册的预报 API 并获得真实结果。首轮 pilot 的工具选择 2/2、参数 4/4、Schema 断言 5/5。每轮各自产生可追溯报告，数据规模不足以作排名或稳定性能推断。
- [x] 本地 Web 工作台支持上传规范、选择来源、执行任务和展开轨迹。ASGI 集成测试覆盖完整操作链、跨站 POST 拒绝和非法 Host 拒绝。全量非 Live 44 项通过。
- [x] Swagger 2.0 JSON 子集已接入 CLI 和工作台。Mock 测试验证 basePath、Path、重复 Query、Header、带本地引用的 JSON Body。formData/file 明确拒绝，非 Live 46 项通过。
- [x] 原生 MCP 接入同一 Registry 和执行器。受信 Python stdio 与真实本机 Streamable HTTP 各通过 1 项；全量非 Live 48 项通过。MCP 工具重连后校验 Schema 漂移，远程 transport 拒绝重定向。
- [x] 数据集评测命令支持已有轨迹复算及显式 Live 执行，输出 JSON 与 Markdown。实跑汇总：两条已有 Live 轨迹回放为工具 4/4、参数 8/8、任务 2/2；单案例 CLI Live 为工具 2/2、参数 4/4、任务 1/1、Schema 3/3、端到端 6.893 秒。

## 3. 关键技术决策

| ID | 决策 | 状态 | 依据 |
| --- | --- | --- | --- |
| D-001 | FastMCP 4.2.8 作为 OpenAPI 3.x→MCP 与 HTTP 参数映射底座 | Stage 0 已验证 | Python 3.11 Windows 进程内调用通过，完整映射留给 Stage 2 |
| D-002 | 使用 LangChain 1.6.0 内置 `langchain.mcp` | Stage 0 已验证 | 实测 `args_schema`、`ToolMessage.status`、调用 ID 与结构化结果字典 |
| D-003 | LangGraph 1.3.2 显式有界 StateGraph | Accepted | 需要精确错误/预算/终止路由 |
| D-004 | `langchain-openai` 连接 DeepSeek，所有模型配置走环境变量 | Accepted for spike | DeepSeek 官方 OpenAI-compatible API |
| D-005 | 执行 Schema 与模型 Schema 分离 | Accepted | DeepSeek strict/schema 支持子集与完整 OAS Schema 不等价 |
| D-006 | 内存 registry + JSONL trace，不引入数据库 | Accepted | 一天 MVP、单进程、可评测 |
| D-007 | RestGPT 仅作思想参考，不依赖/Fork | Accepted | 旧依赖、硬编码场景、非结构化调用、安全/测试不足 |
| D-008 | Swagger 2.0 降为 P1 基础转换 | Accepted | FastMCP 无已核实原生支持；完整转换超出一天 |
| D-009 | P0 使用 CLI；Web 工作台在 P1 | Accepted | 优先保证真实调用、安全和测试 |

## 4. Stage 0 依赖与测试结果

| 包 | 实际版本 | 状态 |
| --- | --- | --- |
| Python | 3.11.15 | Windows 10 x64，构建号 19045 |
| fastmcp | 4.2.8 | 已安装并验证 |
| langchain[mcp] | 1.6.0 | 已安装并验证进程内适配 |
| langgraph | 1.3.2 | `StateGraph` import 通过 |
| langchain-openai | 1.8.8 | 本地配置检查通过，Live 待验证 |

`uv sync --frozen --offline`、`uv lock --check --offline` 和 Ruff 均通过。`pytest -m 'not live' -q` 为 4 项确定性测试、1 项 Mock 集成测试通过，1 项 Live 用例未选中。启用 Live 后，DeepSeek 用例因缺少 `DEEPSEEK_API_KEY` 跳过，未发出模型请求。`langchain.mcp` 发出预期的 beta 警告。

Windows 中文路径下，普通 editable `.pth` 未能加载项目包。Stage 0 使用 Hatch 的 exact editable 模式和 `editables==0.5` 导入钩子修复，冻结环境下已复测。凭据就绪后重新运行 Stage 0 Live，1 项通过。

## 5. 待解决/未核实问题

| ID | 问题 | 关闭条件 | 计划阶段 |
| --- | --- | --- | --- |
| O-001 | FastMCP 4.2.8 与 `langchain.mcp` 的 Windows in-process 生命周期和结果形态 | 已通过 Mock 集成测试 | Stage 0 |
| O-002 | FastMCP Tool Schema 发给当前 DeepSeek 时的关键词兼容范围 | 多种最小 Schema bind_tools Live/contract test | Stage 0–1 |
| O-003 | DeepSeek thinking tool calls 的 `reasoning_content` 是否被当前 LangChain 完整回传 | thinking Live 两轮通过；否则保持关闭 | Stage 0/后续 |
| O-004 | 受控 `httpx2` client 能否做到 DNS pinning/每跳校验 | transport spike 与恶意解析测试 | Stage 1 |
| O-005 | GitHub bundled spec 的导入耗时/内存/Tool 数 | 已验证固定版本的筛选导入与真实调用；全量性能基准未执行 | Stage 5 |
| O-006 | Open-Meteo query 数组实际序列化与规范一致性 | Live 查询双变量与 HTTP 400 均已实测 | Stage 5 |
| O-007 | Swagger 2.0 基础转换支持范围 | JSON 夹具通过，unsupported 明示 | Stage 6b |
| O-008 | 项目自身许可证 | 已采用 MIT。Wheel 包含 `LICENSE` 和 `NOTICE.md` | 已关闭 |

## 6. 当前安全边界

公网工具只开放明确允许的 HTTPS 域名和只读方法，调用前检查 DNS，关闭代理继承和重定向。仅显式测试配置允许特定 loopback origin 及写方法。规范引用限定在同一文档。当前 DNS 校验与底层实际连接之间仍有重新解析窗口，因此仅面向受信配置的本地运行，公网部署不在支持范围内。

## 7. 阶段看板

| Stage | 状态 | 测试 | Git 检查点 |
| --- | --- | --- | --- |
| 第一阶段：调研与规划 | 已审核 | 文档链接与交付清单已核查 | 纳入 Stage 0 基线 |
| Stage 0：基线/Spike | 通过 | 本地 5 passed，DeepSeek Live 1 passed | `e5e9194`；Live 验证补记于 Stage 1 |
| Stage 1：安全导入/Registry | 通过 | 非 Live 23 passed，Ruff 通过 | `stage-1: add secure OpenAPI import and registry` |
| Stage 2：HTTP 执行 | 通过 | 非 Live 30 passed，含 Mock 与真实 loopback HTTP | `e8f9e2b` |
| Stage 3：DeepSeek/LangGraph | 通过 | 指定非 Live 5 passed，DeepSeek Live 1 passed | `2ff2793` |
| Stage 4：Trace/纠错 | 通过 | 非 Live 40 passed，两步 DeepSeek Live 复测 1 passed | `21f2bcb` |
| Stage 5：P0 Live/评测 | 通过 | 非 Live 43 passed，覆盖率 78%；Live 5 passed | `mvp-p0` |
| Stage 6a：Web 工作台 | 通过 | 非 Live 44 passed | `2f99c0c` |
| Stage 6b：Swagger 2.0 | 通过 | 非 Live 46 passed | `fc0d10a` |
| Stage 6c：原生 MCP | 通过 | stdio 和 Streamable HTTP 各 1 项，非 Live 48 passed | `dbf9d2a` |
| Stage 6d：完整评测入口 | 通过 | 最终非 Live 50 passed，Live 5 passed；另执行回放 2 条和新增 Live 1 条 | `stage-6d: add dataset evaluation and replay` |
| 最终交付验收 | 本地交付 | 真实浏览器 GitHub 两步均为 200。非 Live 55 passed，离线覆盖率 74%。冻结 Live 完成 29/30 | `9431f37` 冻结评测，后续 `release: finalize acceptance and portfolio docs` |
| 安全清理与发布准备 | 本地交付 | 非 Live 57 passed，覆盖率 75%，Edge Markdown、依赖锁和 Wheel 检查通过 | `release: sanitize workbench markdown and prepare MIT release` |

## 8. 真实性声明

- 初次公开验收保留了 GitHub `result` 包装和 Open-Meteo 连接失败的轨迹。修复结果包装兼容后全量复跑通过，HTTP 400 是实测上游响应。
- 脱敏 Live 轨迹位于 `data/traces/live/`，逐次 pilot 报告位于 `data/evaluations/`。
- 本轮最终 CLI Live 报告为 `data/evaluations/suite-20261211T035926592201Z-edc4e3b2.md`，对应运行 `aaaa9a55-0805-4a60-a560-ebe744478277`。单案例小样本仅用于验收。
- 设计文档的性能预算与 [正式实测结果](RELEASE_EVALUATION.md) 单独记录。正式 Live 工具 51/51、参数 148/148，平均 7.88 秒、P95 10.98 秒。唯一失败 `cross-berlin` 的上游超时留在分母和原始轨迹。
- 非 Live 回归为单元 36/36、集成 19/19。独立 Mock 评测完成 1/1。Live 冒烟首轮 4/5，`model_error` 的用例独立复测 1/1 通过。
- 精确删除未引用的旧 `.env` blob 和引用它的不可达树，保留其余 Git 对象和正常提交历史。复扫和两张截图的离线 OCR 检查未命中凭据。
- [最终审计](FINAL_AUDIT.md) 记录浏览器截图、动态注册证据、安全修正与剩余边界。[面试手册](INTERVIEW.md) 和 [简历描述](RESUME.md) 使用实际实现与实测数据。
- 调研用临时克隆已清理。
