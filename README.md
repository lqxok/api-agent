# API-Agent

把 OpenAPI、Swagger 2.0 和原生 MCP 接入同一工具目录。用真实 DeepSeek Function Calling 编排跨服务任务，在本地工作台查看参数、结果和逐步轨迹。

![首次 Live 验收的 Edge 工作台截图，展示 GitHub 搜索、详情查询和调用轨迹](docs/images/workbench-run.png)

[导入与 Schema 截图](docs/images/workbench-schema.png) · [源码面试手册](docs/INTERVIEW.md) · [最终审计](docs/FINAL_AUDIT.md) · [简历描述](docs/RESUME.md)

## 架构

```mermaid
flowchart LR
    S["OpenAPI 3.x / Swagger 2.0 / 受信 MCP"] --> I["规范导入与来源策略"]
    I --> R["Registry：来源、工具标识、版本哈希"]
    R --> V["每次运行的工具快照"]
    V --> M["模型 Schema"]
    M --> G["LangGraph 状态机 + DeepSeek"]
    G --> X["执行 Schema 校验与出站策略"]
    X --> T["FastMCP / MCP transport"]
    T --> U["允许名单上的实际 API"]
    U --> O["结构化 ToolMessage"]
    O --> G
    G --> J["JSONL 轨迹"]
    J --> E["Live 评测 / 轨迹回放"]
    W["CLI / Web"] --> I
    W --> G
    J --> W
```

## 已实现功能

- 自动导入 OpenAPI 3.x，可筛选 operation ID。Swagger 2.0 支持常见 HTTP 参数和 JSON 请求体。
- 统一工具目录支持动态加入和来源级替换。原生 MCP 支持受信 stdio 和固定 Streamable HTTP 端点。
- 模型 Schema 与完整执行 Schema 分离。FastMCP 根据规范映射 Path、Query、Header 和 Body。
- DeepSeek 原生工具调用、跨工具数据传递、有界循环、一次默认纠错及异常终止。
- CLI 和工作台展示导入、Schema、任务执行与脱敏轨迹。评测支持 Live 和历史回放。
- 工作台支持 Markdown 标题、列表、表格、代码和链接。回答经服务端脱敏和 HTML 白名单清理，工具详情与轨迹保留为纯文本。

## 运行与现场演示

在项目根目录使用 Python 3.11、PowerShell 和 `uv`。

```powershell
uv sync --frozen
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
uv run --frozen api-agent --config configs/sources.example.yaml serve
```

运行任务前，在本地 `.env` 中设置 `DEEPSEEK_API_KEY` 和 `DEEPSEEK_MODEL`，然后访问 [127.0.0.1:8765](http://127.0.0.1:8765)。

上传 [GitHub 公共端点示例规范](configs/github-video-demo.yaml)，来源 ID 填 `demo_video`，展开 `demo_video_search_projects` 查看 Schema。仅勾选该来源，提交以下任务。

> 用 GitHub 搜索 `topic:video-generation license:mit`，按 stars 降序获取一项，再用首项返回的 owner 和 repo 查询详情。用 Markdown 表格展示完整仓库名、stars、SPDX 许可证和链接。

最初的 Live 截图记录了 `GET /search/repositories` 与 `GET /repos/{owner}/{repo}` 两次 HTTP 200。第二次使用首条响应里的 `HBAI-Ltd/Toonflow-app`。仓库排序随 GitHub 数据变化，发布候选版的 Markdown 展示已另行通过浏览器回归。规范依据 [GitHub 搜索接口](https://docs.github.com/en/rest/search/search#search-repositories) 和 [仓库详情接口](https://docs.github.com/en/rest/repos/repos#get-a-repository)。

```powershell
uv run --frozen api-agent --config configs/sources.example.yaml catalog
uv run --frozen api-agent --config tests/fixtures/mcp/config.example.yaml catalog
uv run --frozen ruff check .
uv run --frozen pytest -m 'not live' -q
$env:RUN_LIVE_TESTS = '1'
uv run --frozen pytest tests/live -m live -q -rs
uv run --frozen api-agent --config configs/sources.example.yaml eval --live --dataset tests/fixtures/evaluation/release-v1.jsonl --trace-dir data/traces/release-v1 --output data/evaluations/release-v1
```

Live 使用真实模型和公共服务。JSONL 轨迹、失败记录及逐条报告保留在 Git 忽略的 `data/traces/` 和 `data/evaluations/`。回放命令使用 `eval --dataset … --tier live --trace-dir … --run-id CASE=UUID`。

## 实际评测结果

使用 `deepseek-flash`，冻结后对 30 条任务各运行一次。单工具、多步依赖、跨服务、动态新增和异常纠错各 6 条。指标按全批次计算。

| Live 指标 | 结果 |
| --- | ---: |
| 工具选择准确率 | 100%（51/51） |
| 参数字段正确率 | 100%（148/148） |
| 任务完成率 | 96.67%（29/30） |
| 平均端到端延迟 | 7.88 s |
| P95 端到端延迟 | 10.98 s |

一项天气请求超时，留在 30 条任务和全样本延迟分母中。非 Live 回归与 Live 效果分开统计。[实测报告与计算口径](docs/RELEASE_EVALUATION.md)

## 开源复用与个人贡献

| 第三方组件 | 直接复用 | 项目自主实现 |
| --- | --- | --- |
| FastMCP、httpx2 | OpenAPI 转工具、HTTP 参数序列化、MCP／HTTP transport | 来源策略、命名与版本、受控执行和异常归一化 |
| LangChain、DeepSeek | MCP 适配器、Chat Completions、原生 Function Calling | 双层 Schema、动态工具绑定、校验与结果回传规则 |
| LangGraph | 状态图编译和运行 | 显式路由、调用预算、纠错上限和终止原因 |
| Starlette、Uvicorn | 本地 ASGI 服务 | 工作台、脱敏 JSONL 轨迹、数据集与评测报告 |
| markdown-it-py、nh3 | Markdown 解析、HTML 清理 | 回答脱敏顺序、标签与链接白名单、工作台展示及回归测试 |
| RestGPT | 设计调研参考 | 本项目拥有独立的实现与依赖锁 |

## 当前限制

- 面向本机单用户和受信配置。公网 REST 工具限只读。DNS 预检与实际连接之间仍有重新解析窗口。
- Swagger 2.0 兼容范围为基础 JSON 子集。复杂认证、formData、文件上传、多租户和分布式状态属于范围外。
- 回答中只允许安全的 Markdown 标签和 HTTP/HTTPS 链接，外部图片、相对链接和原始 HTML 不会作为活动内容加载。原生 stdio 由受信本地配置启动，拥有本机用户权限。
- 公开服务可能限流、响应变化或临时不可用。本批数据用于项目验收，不能代表通用 Agent 能力。

## 许可证

项目代码采用 [MIT](LICENSE)。依赖沿用各自的许可证和版权声明，见 [NOTICE.md](NOTICE.md)。
