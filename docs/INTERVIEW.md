# API-Agent 面试手册

API-Agent 将 OpenAPI、Swagger 和原生 MCP 接入同一个工具目录。DeepSeek 根据自然语言任务产生结构化 Function Call，项目负责确定哪些调用可以执行、请求如何被验证，以及怎样保留可复查的证据。

## 十分钟演示路线

1. 启动 [README 中的工作台](../README.md#运行与现场演示)，上传 [GitHub 演示规范](../configs/github-video-demo.yaml)，来源 ID 填 `demo_video`，查看新增的两个工具和搜索 Schema。
2. 仅选择 `demo_video`。让 Agent 用 `topic:video-generation license:mit` 查找 AI 视频生成开源项目，按 stars 降序只取一项，再取该结果的 owner 和 repository name 查询仓库详情。
3. 打开两条 `tool_call_started` 轨迹，比较第一条的 Query 和第二条的 Path 参数。第一条真实响应的 `items[0].owner.login` 与 `items[0].name` 分别对应第二条的 `owner` 与 `repo`。结果随 GitHub 搜索排序变化。
4. 用 [30 条冻结用例](../tests/fixtures/evaluation/release-v1.jsonl) 和 [评测口径](EVALUATION.md) 解释如何验证可用性，再讨论允许名单、请求上限和模型错误。

## 顺着代码讲完整调用链

| 技术点 | 按实现讲 |
| --- | --- |
| 导入入口 | Web 从上传文件读取 UTF-8 内容，调用同一规范导入层，调用 `Registry.register` 后前端刷新目录。[app.py](../src/api_agent/api/app.py#L88) |
| OpenAPI 转工具 | `prepare_source` 识别版本、检查引用，按 operation ID 筛选，只允许对公共 API 执行读取。交由 FastMCP 生成工具，再封装为带来源和 binding 的记录。[openapi.py](../src/api_agent/importers/openapi.py#L88) · [fastmcp.py](../src/api_agent/adapters/fastmcp.py#L9) |
| 双层 Schema | execution 保留用于校验的 JSON Schema。model 是给模型的受限投影，保留字段名和必要约束，展开可安全展开的本地引用。模型看到的投影不能作为执行许可。[validation.py](../src/api_agent/execution/validation.py#L18) |
| 动态 Registry | 同一来源同一 revision 导入幂等。新版本经容量与冲突检查后整体替换。运行开始时取得独立快照，因此运行期间导入只影响下一次运行。[registry.py](../src/api_agent/registry/registry.py#L17) · [graph.py](../src/api_agent/agent/graph.py#L58) |
| Function Calling | 模型适配器使用 DeepSeek 的 OpenAI 兼容 Chat Completions 协议。运行时绑定快照中的工具，读取结构化 `tool_calls` 和唯一调用 ID。[deepseek.py](../src/api_agent/adapters/deepseek.py#L8) · [graph.py](../src/api_agent/agent/graph.py#L98) |
| 参数映射与出站 | 执行前校验参数类型、字段和格式。FastMCP 根据规范映射 Path、Query、Header、Body；项目在发送前核对注册的方法、origin 和路由形状，在读取时限制响应。[validation.py](../src/api_agent/execution/validation.py#L66) · [executor.py](../src/api_agent/execution/executor.py#L87) |
| LangGraph 状态机 | `call_model → execute → call_model`。没有下一项调用或已出现终止原因时到 END。配置最大步数、总超时和纠错预算，工具串行执行。[graph.py](../src/api_agent/agent/graph.py#L148) · [graph.py](../src/api_agent/agent/graph.py#L194) |
| MCP | OpenAPI 方式和原生 MCP 都经 LangChain MCP 适配器暴露给模型。原生 MCP 支持显式批准的 Python stdio 或固定 Streamable HTTP 端点。重连后核对工具 Schema 哈希。[mcp.py](../src/api_agent/adapters/mcp.py#L12) · [native_mcp.py](../src/api_agent/adapters/native_mcp.py#L20) · [executor.py](../src/api_agent/execution/executor.py#L199) |
| 异常与恢复 | 可修正参数错误和只读 HTTP 400/404/422 通过同调用 ID 的 ToolMessage 送回模型。默认最多纠错一次。超时、权限失败和未知工具可终止；写操作不会自动重放。[graph.py](../src/api_agent/agent/graph.py#L84) · [executor.py](../src/api_agent/execution/executor.py#L128) |
| 安全与观测 | 正常配置只访问明确批准的 HTTPS 域名，检查 DNS、禁用代理和重定向。轨迹用 UUID 命名，脱敏后落盘。DNS 预检到连接仍有窗口，服务仅绑定 loopback。[security.py](../src/api_agent/execution/security.py#L21) · [trace.py](../src/api_agent/observability/trace.py#L22) · [app.py](../src/api_agent/api/app.py#L31) |

## 30 道面试题与参考答案

1. **项目解决了什么问题？** 让已有 API 契约直接形成发现、调用、校验和审计闭环，接入新项目时只需要规范和允许名单配置。[openapi.py](../src/api_agent/importers/openapi.py#L88)
2. **哪些能力来自第三方？** FastMCP 解析 OpenAPI 并映射 HTTP 参数，LangChain 转换 MCP 工具和 DeepSeek 消息，LangGraph 管理执行图。项目实现来源策略、统一目录、投影校验、纠错策略和评测。[fastmcp.py](../src/api_agent/adapters/fastmcp.py#L9) · [graph.py](../src/api_agent/agent/graph.py#L194)
3. **新工具怎样开始可用？** 导入 HTTP 接口构造来源并原子注册。下一次任务从 Registry 获取最新快照，按快照绑定工具。[app.py](../src/api_agent/api/app.py#L88) · [graph.py](../src/api_agent/agent/graph.py#L58)
4. **重复导入会发生什么？** 同一 ID 和 revision 返回未变化；有变化时先在候选目录里查容量和冲突，再赋值。[registry.py](../src/api_agent/registry/registry.py#L17)
5. **如何避免工具重名？** OpenAPI 名称由源码 ID 前缀和规范化操作名组成，命名冲突会阻止新来源进入目录。[openapi.py](../src/api_agent/importers/openapi.py#L150) · [registry.py](../src/api_agent/registry/registry.py#L17)
6. **为什么正在运行的 Agent 不受导入影响？** 模型绑定与执行器查找都使用一次性深拷贝的同一快照，运行结束前目录变动不可见。[registry.py](../src/api_agent/registry/registry.py#L35) · [graph.py](../src/api_agent/agent/graph.py#L58)
7. **model Schema 与 execution Schema 有何不同？** 前者是有预算的模型输入投影，后者用于真正的 JSON Schema 校验。投影不认识的约束可能只保留在执行侧。[validation.py](../src/api_agent/execution/validation.py#L18)
8. **如何处理复杂或递归引用？** 先限制为本地引用，投影设置节点预算与递归上限，无法安全表达的工具不出现在模型快照中。[openapi.py](../src/api_agent/importers/openapi.py#L30) · [validation.py](../src/api_agent/execution/validation.py#L27)
9. **模型添加 URL 字段能否出站？** 工具参数不决定出站 origin，普通工具的未声明参数在执行前拒绝。出站目标由已注册 binding 与真实 request 双重核对。[validation.py](../src/api_agent/execution/validation.py#L66) · [executor.py](../src/api_agent/execution/executor.py#L112)
10. **如何区分各类参数？** FastMCP 用规范中的 `in`、`requestBody`、style 和 explode 序列化。项目测试直接对最终 HTTP request 断言，而不是检查模型文本。[fastmcp.py](../src/api_agent/adapters/fastmcp.py#L9) · [参数映射测试](../tests/integration/test_http_mapping.py)
11. **怎么证明请求真实？** Release Live 请求走实际 httpx2 transport，已校验 wire status 和关键响应字段。MockTransport 只用于测试夹具。[executor.py](../src/api_agent/execution/executor.py#L109) · [GitHub Live 测试](../tests/live/test_github.py)
12. **为什么调用结果要匹配 tool_call_id？** 每条 observation 必须对应模型已有的 assistant tool call，模型才能区分同轮不同结果。图拒绝缺失和重复的 ID。[graph.py](../src/api_agent/agent/graph.py#L98)
13. **如何证明第二次调用依赖第一次结果？** 评测从第一条结果里取坐标或仓库 owner/name，与第二条实际参数比较。它比较数据关系，取值不是写在提示中的固定答案。[评测用例](../tests/fixtures/evaluation/release-v1.jsonl) · [dataset.py](../src/api_agent/evaluation/dataset.py#L55)
14. **LangGraph 为什么用两个主要节点？** 模型节点只决定下一批调用，执行节点按注册工具执行并回传结果，条件边集中控制终止与循环。[graph.py](../src/api_agent/agent/graph.py#L194)
15. **步骤预算如何限制同一批多个调用？** 执行前比较当前尝试数与本批调用数之和。超过总额度时整批不执行。[graph.py](../src/api_agent/agent/graph.py#L98)
16. **什么时候纠错？** 参数 JSON 无效、执行侧字段校验失败，或只读请求遇到可纠正 4xx 时，可在预算内发回短错误。[graph.py](../src/api_agent/agent/graph.py#L84) · [executor.py](../src/api_agent/execution/executor.py#L128)
17. **重试如何避免重复副作用？** 公网 REST 采用只读方法。仅受控测试写操作可用，超时不重放，同名写工具成功一次后在本次运行内拒绝再次执行。[openapi.py](../src/api_agent/importers/openapi.py#L120) · [graph.py](../src/api_agent/agent/graph.py#L148)
18. **为什么不能把上游报错直接给模型？** 原始异常可能包含响应正文、跳转地址或认证敏感字段。执行层返回简短消息与稳定错误码，同时保留安全的 HTTP 状态。[executor.py](../src/api_agent/execution/executor.py#L128)
19. **HTTP 响应为什么要限制大小？** 限制内存和模型上下文。HTTP 流读取时累计字节，模型 observation 另有大小上限。[executor.py](../src/api_agent/execution/executor.py#L33) · [graph.py](../src/api_agent/agent/graph.py#L182)
20. **如何防止 SSRF？** 域名、HTTPS/端口、DNS 地址和路由形状都要通过检查，关闭重定向与继承代理。DNS 预检不是 IP pinning，本机受信使用是设计边界。[security.py](../src/api_agent/execution/security.py#L21) · [executor.py](../src/api_agent/execution/executor.py#L112)
21. **怎样处理路径经过多次解码的问题？** 对请求路径逐段检查有界解码结果，拒绝分隔符、控制字符和点段。[executor.py](../src/api_agent/execution/executor.py#L227)
22. **原生 MCP 与 OpenAPI 要怎样区分？** Registry binding 标识执行方式。OpenAPI 分支呼叫 FastMCP 的 REST 包装工具，原生分支重连固定 server 后用 MCP 协议调用。[executor.py](../src/api_agent/execution/executor.py#L87)
23. **为什么不从网页接受 stdio 命令？** stdio 会启动有当前用户权限的进程，只能由操作者在受信配置里指定脚本和批准的工具名。Web 导入只读取 API 文件内容。[cli.py](../src/api_agent/cli.py#L77) · [app.py](../src/api_agent/api/app.py#L88)
24. **为什么没有把工作台部署到公网？** 它是单用户本地界面，依赖 loopback、Host 和 Origin 检查，没有账号隔离或公网服务所需的防护。[app.py](../src/api_agent/api/app.py#L31) · [cli.py](../src/api_agent/cli.py#L199)
25. **工作台怎样安全地显示模型 Markdown？** 服务端先脱敏，再禁用原始 HTML 解析，并通过 nh3 白名单清理渲染结果。前端仅在回答区插入已清理的 HTML，工具详情和轨迹用 `textContent`，页面保留 CSP。[markdown.py](../src/api_agent/api/markdown.py#L7) · [app.js](../src/api_agent/api/static/app.js) · [app.py](../src/api_agent/api/app.py#L64)
26. **轨迹里保存什么？** 记录来源哈希、模型轮次、实际工具参数、时延和终止原因。写入前脱敏，日志不可写时不会因重试日志而重跑工具。[graph.py](../src/api_agent/agent/graph.py#L73) · [trace.py](../src/api_agent/observability/trace.py#L26)
27. **怎样算工具选择准确率？** 用实际调用与 gold 在相同序号处计算命中数，分母为预期调用数，缺失计错，额外调用由序列精确指标及额外次数展示。[suite.py](../src/api_agent/evaluation/suite.py#L42)
28. **任务完成率与参数正确率有什么不同？** 前者由客观结果断言和结束状态决定，后者逐字段核对预期值或前序响应。一个运行可能完成但有多余工具选择或非关键参数错位。[suite.py](../src/api_agent/evaluation/suite.py#L42)
29. **为什么保留失败并区分 Mock 和 Live？** Mock 证明控制流与请求边界，Live 还受模型与服务影响。失败留在真实报告分母，端到端延迟也包含失败，便于判断体验与可靠性。[suite.py](../src/api_agent/evaluation/suite.py#L83)
30. **如果扩大规模，你会先解决什么？** 先增加多来源延迟和失效观测，再考虑更廉价的来源快照、连接复用、明确 egress 和身份隔离。当前每次 REST 执行重新构建 FastMCP 适配器，目录与轨迹也以单进程使用为边界。[registry.py](../src/api_agent/registry/registry.py#L35) · [executor.py](../src/api_agent/execution/executor.py#L151)
