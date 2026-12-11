# API-Agent

> 面向异构 API 的自主工具调用与任务编排平台

API-Agent 是一个面向 AI Agent 开发实习求职展示的个人项目。它计划把 OpenAPI 或 MCP 来源转换为统一的可调用工具，让单个 Agent 使用真实 DeepSeek Function Calling 完成跨 API 多步骤任务，并留下可复现的执行轨迹和评测结果。

## 当前状态

Python 3.11 命令行版本已支持 OpenAPI 3.x 导入、双层 Schema、动态工具注册、受控 HTTP 请求、DeepSeek 多步调用、有限纠错及 JSONL 轨迹。阶段验收和实测结果见 [docs/PROGRESS.md](docs/PROGRESS.md)。

## 本地运行

在项目根目录使用 PowerShell 和 `uv`：

```powershell
uv sync --frozen
uv run --frozen ruff check .
uv run --frozen pytest -m 'not live' -q
uv run --frozen api-agent --config configs/sources.example.yaml catalog
```

调用 DeepSeek 前，将 `.env.example` 复制为本地 `.env`，填入 `DEEPSEEK_API_KEY` 和 `DEEPSEEK_MODEL`。`.env` 已被 Git 忽略。

```powershell
uv run --frozen api-agent --config configs/sources.example.yaml run --source geo --source weather "先从地理编码服务查询德国柏林的坐标，再用返回坐标查询当天逐小时气温。"
```

公开 API 和模型验收由以下命令显式启动。实际模型调用使用现有 DeepSeek API 额度。

```powershell
$env:RUN_LIVE_TESTS = '1'
uv run --frozen pytest tests/live -m live -q -rs
Remove-Item Env:RUN_LIVE_TESTS
```

默认将可复查的脱敏 run 轨迹写入 `data/traces/`，Live 测试轨迹保存在 `data/traces/live/`，pilot 评测 JSON 写入 `data/evaluations/`。这些文件均由 Git 忽略。

## Web 工作台

```powershell
uv run --frozen api-agent --config configs/sources.example.yaml serve
```

打开 [本地工作台](http://127.0.0.1:8765)。可上传 OpenAPI 3.x 或 Swagger 2.0 文件、查看工具参数、选择来源运行任务，以及逐条展开脱敏轨迹。应用仅绑定到 `127.0.0.1`，沿用 CLI 配置中的 HTTPS 域名允许名单。

Swagger 2.0 基础转换支持 Path、Query、Header、JSON Body 及同文档定义引用。文件上传、formData、非 JSON 请求体和复杂认证会得到明确错误。

原生 MCP 通过受信配置中的 `mcp_sources` 注册。`stdio` 仅启动配置目录内显式指定的 Python 脚本，`streamable_http` 仅连接允许名单中的固定端点。每个来源必须填 `include` 工具清单。可用以下命令验证仓库自带的 stdio 示例：

```powershell
uv run --frozen api-agent --config tests/fixtures/mcp/config.example.yaml catalog
```

## 数据集评测

`eval` 支持从本地脱敏轨迹复算，或在显式启用 Live 后运行选定用例。下面的 `RUN_UUID` 替换成 `data/traces/live` 下对应运行文件的文件名主体。

```powershell
uv run --frozen api-agent eval --dataset tests/fixtures/evaluation/public.jsonl --tier live --trace-dir data/traces/live --run-id public-geocode-forecast-v1=RUN_UUID
```

新跑一个公开用例时设置 `RUN_LIVE_TESTS=1`，再执行：

```powershell
uv run --frozen api-agent --config configs/sources.example.yaml eval --live --dataset tests/fixtures/evaluation/public.jsonl --case public-geocode-forecast-v1 --trace-dir data/traces/live
```

评测输出 JSON 和 Markdown，包含工具选择、参数字段、序列、任务、Schema 断言及延迟。回放历史轨迹时，缺少原始 Schema 证据的指标显示 N/A。

多 Agent、数据库、复杂认证及 GraphQL/SOAP/gRPC 等 P2 能力仍未实现。Swagger 兼容性限于上述基础子集，工作台按本地单用户使用设计。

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
- GitHub 官方 REST OpenAPI 规范：固定版本导入、按 operationId 筛选、Path 和公开只读接口；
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

默认只允许访问显式配置的 HTTPS API 主机。每次调用验证已注册的方法、origin 和路由形状，拒绝自动重定向；公开工具限只读。DNS 预检与实际连接仍有重新解析窗口，当前运行范围是本机和受信配置。密钥从环境变量或本地 `.env` 加载，轨迹记录前执行脱敏。详见 [AGENTS.md](AGENTS.md) 和 [docs/DESIGN.md](docs/DESIGN.md)。

## 许可证

项目自身许可证尚待正式开发前确定。第三方组件分别受其 Apache-2.0、MIT 等许可证约束；在许可证确定前，不对外发布打包产物。
