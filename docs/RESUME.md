# API-Agent｜异构 API 自主编排平台

**项目背景**　面向工具型 Agent 的 API 接入与故障诊断，构建可动态导入、执行和回放的本地工作台。

**主要工作**

1. 基于 FastMCP 接入 OpenAPI、Swagger 2.0 及原生 MCP，实现双层 Schema、动态 Registry 和运行级快照，使新增 API 无需修改 Agent 核心。
2. 使用 LangGraph 和 DeepSeek Function Calling 实现跨服务多步调用、参数校验、限次纠错与受控出站，记录可回放的脱敏调用轨迹。
3. 实现本地 Web 工作台和冻结评测集，加入回答脱敏与 Markdown HTML 白名单，实测 GitHub AI 视频项目搜索和详情查询链路，分别记录 Mock 与 Live 结果。

**量化成果**　在 30 条冻结 Live 任务中完成 29 条（96.67%），工具选择 51/51、参数断言 148/148，平均端到端延迟 7.88 秒、P95 10.98 秒，保留 1 项上游超时。
