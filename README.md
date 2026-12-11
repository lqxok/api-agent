# API-Agent

> 面向异构 API 的自主工具调用与任务编排平台

API-Agent 是一个面向 AI Agent 开发实习求职展示的个人项目。它计划把 OpenAPI 或 MCP 来源转换为统一的可调用工具，让单个 Agent 使用真实 DeepSeek Function Calling 完成跨 API 多步骤任务，并留下可复现的执行轨迹和评测结果。

## 当前状态

**Stage 0 — 工程基线与依赖验证。**

仓库包含 Python 3.11 锁定环境、FastMCP / LangChain MCP / DeepSeek 适配代码及冒烟测试。下列产品能力均为 **Planned**，验收状态见 [docs/PROGRESS.md](docs/PROGRESS.md)。

## 运行 Stage 0 检查

在项目根目录使用 PowerShell 和 `uv`：

```powershell
uv sync --frozen
uv run --frozen ruff check .
uv run --frozen pytest -m 'not live' -q
```

实测 DeepSeek 时，将 `.env.example` 复制为本地 `.env`，填入 `DEEPSEEK_API_KEY` 和所用的 `DEEPSEEK_MODEL`。`.env` 已被 Git 忽略。再运行：

```powershell
$env:RUN_LIVE_TESTS = '1'
uv run --frozen pytest tests/live/test_deepseek_smoke.py -m live -q -rs
Remove-Item Env:RUN_LIVE_TESTS
```

## Planned 功能

- OpenAPI 3.0/3.1 文档导入与工具自动生成；
- 动态工具注册和多来源统一目录；
- Path、Query、Header、Cookie、Body 参数映射与本地校验；
- DeepSeek Function Calling + LangGraph 多步骤执行；
- 参数错误反馈、有限纠错和循环上限；
- JSONL 执行轨迹与确定性/Mock/Live 分层评测；
- Swagger 2.0 基础适配和原生 MCP 接入；
- 简洁 Web 工作台。

## 规划架构

```text
OpenAPI 3.x / Swagger 2.0 / MCP Server
                 │
          Secure Import Layer
                 │
      FastMCP Providers / MCP Client
                 │
       Unified Tool Registry + Policy
                 │
       LangChain Tool Adapter Layer
                 │
        LangGraph Single-Agent Loop
                 │
          DeepSeek Tool Calling
                 │
        Trace Recorder / Evaluation
```

详细设计见 [docs/DESIGN.md](docs/DESIGN.md)。

## 计划采用的开源依赖

| 组件 | 规划用途 | 策略 |
| --- | --- | --- |
| FastMCP 4.x | OpenAPI 3.x → MCP Tool、参数序列化与执行 | 直接依赖，版本锁定，不 Fork |
| LangChain 1.x `langchain.mcp` | MCP Tool → LangChain Tool | 使用内置适配层；独立 adapters 仓库已归档 |
| LangGraph 1.x | 单 Agent 有界状态机 | 直接依赖 |
| `langchain-openai` | 通过 OpenAI 兼容接口调用 DeepSeek | `base_url`、模型和密钥均由环境变量配置 |
| Pydantic v2 / JSON Schema | 统一描述与本地参数校验 | 直接依赖/复用上游 |
| RestGPT | 多步 REST 规划思想与评测参考 | 不作为运行时依赖，不复制源码 |

版本快照与许可证见 [docs/RESEARCH.md](docs/RESEARCH.md)。

## 计划验证场景

- Open-Meteo 官方 OpenAPI 3.1 规范：Query 数组、真实天气请求与错误响应；
- GitHub 官方 REST OpenAPI 规范：大型规范导入、Header、Path、认证与多步任务；
- 本地测试服务：JSON Body、自定义 Header、Swagger 2.0、参数冲突、4xx/5xx、超时与循环上限；
- DeepSeek Live：真实工具选择、参数生成和多轮 Function Calling。

## 文档导航

- [开源调研](docs/RESEARCH.md)
- [产品需求](docs/PRD.md)
- [技术设计](docs/DESIGN.md)
- [开发计划](docs/PLANS.md)
- [评测方案](docs/EVALUATION.md)
- [开发进度](docs/PROGRESS.md)

## 安全原则

默认只允许访问显式配置的 HTTPS API 主机；拒绝模型生成任意 URL、私网/保留地址和未授权重定向。密钥只从环境变量读取并在日志中脱敏。详见 [AGENTS.md](AGENTS.md) 和 [docs/DESIGN.md](docs/DESIGN.md)。

## 许可证

项目自身许可证尚待正式开发前确定。第三方组件分别受其 Apache-2.0、MIT 等许可证约束；在许可证确定前，不对外发布打包产物。
