# API-Agent 产品需求文档

## 1. 产品概述

API-Agent 是一个面向异构 REST API 与 MCP 工具的单 Agent 开发平台。用户导入机器可读 API 文档或注册 MCP Server 后，系统自动形成可供大模型调用的工具；Agent 根据自然语言任务选择工具、生成参数、执行真实请求，并使用前序结果完成后续调用。系统同时提供安全边界、执行轨迹和可量化评测。

本项目首先是可运行、可解释、可测试的工程作品，不追求企业平台的功能广度。

## 2. 目标用户

- 主要用户：希望快速把现有 REST API 接入 LLM Agent 的开发者。
- 次要用户：面试官或代码评审者，需要查看架构边界、真实调用证据、测试和个人贡献。
- 扩展用户：需要比较不同模型工具调用表现的实验者。

## 3. 用户问题

1. 手工为每个 endpoint 编写工具描述、参数模型和 HTTP 调用代码，扩展成本高。
2. OpenAPI、Swagger 和 MCP 的工具描述形式不同，缺少统一来源与命名管理。
3. 模型参数需要可靠地映射到 Path、Query、Header 和 Body，错误不能直接变成不可诊断的失败。
4. 多步骤任务容易出现选错工具、使用错误 ID、无限循环或错误重试。
5. Demo 往往只展示最终回答，无法证明真实 API 调用、参数正确性或评测方法。

## 4. 产品目标与成功定义

### 4.1 目标

- 导入一个符合支持范围的 API 规范，无需修改 Agent 核心代码即可生成并调用工具。
- 使用真实 DeepSeek Tool Calls 完成至少一个两步以上任务。
- 对每次导入、模型决策、工具请求、响应和错误生成结构化轨迹。
- 对 Schema 转换、工具选择、参数和任务完成进行可重复评测。
- 清楚标示第三方复用与个人实现边界。

### 4.2 非目标

- 不训练或微调模型，不使用 GPU。
- 不做多 Agent 协作、RAG、语义工具检索或自动生成复杂工作流。
- 不支持 GraphQL、SOAP、gRPC 或任意网页抓取。
- 不做企业级多租户、RBAC、OAuth 管理平台或持久化数据库。
- 不承诺自动导入后无需人工筛选即可在超大型工具集上达到高准确率。

## 5. 典型场景

### S1：导入并调用 Open-Meteo

开发者导入官方 `forecast.yml`，系统展示生成的 forecast Tool 和参数 Schema。用户询问给定经纬度的天气，DeepSeek 选择工具并生成 Query 参数，系统调用真实 API 并记录 wire-level 轨迹。

### S2：GitHub 多步骤任务

开发者导入 GitHub 官方规范，并用配置选择少量 operation/tag。用户要求先获取仓库信息，再基于返回的 owner 或其他 ID 调用第二个 endpoint。Agent 使用第一步真实返回值构造第二步参数。

### S3：无核心代码改动的动态扩展

运行期间导入一个此前不存在的本地 OpenAPI 规范。工具目录新增带来源 namespace 的工具；Agent 重建当前运行的工具绑定后即可调用，Agent graph 和 HTTP executor 无代码修改。

### S4：错误与有限自修正

模型遗漏 required 参数或生成错误类型。系统在发送 HTTP 前返回结构化校验错误；Agent 最多修正指定次数。API 4xx/5xx、超时或循环超限时，轨迹给出明确终止原因。

### S5：统一接入原生 MCP（P1）

用户配置一个本地 stdio 或远程 streamable HTTP MCP Server。系统发现 Tools，添加来源前缀并与 OpenAPI Tools 一起展示和调用。

## 6. 功能需求

### 6.1 P0 — 必须实现

| ID | 需求 | 关键行为 |
| --- | --- | --- |
| P0-01 | OpenAPI 自动接入 | 支持 JSON/YAML、文件或受控 URL；验证 OpenAPI 3.0/3.1；返回可理解错误 |
| P0-02 | 自动转换工具 | 每个被选 endpoint 生成名称、描述、input schema 和受控 execution binding |
| P0-03 | 动态工具注册 | 运行时新增/移除来源；namespace 防冲突；不改 Agent 核心代码 |
| P0-04 | Schema 转换与校验 | required/type/enum/array/object 等在调用前校验；模型可见 Schema 与执行 Schema 分离 |
| P0-05 | HTTP 参数映射 | Path、Query、Header、Cookie、JSON Body；本地 fixture 覆盖冲突和异常 |
| P0-06 | DeepSeek Function Calling | API key/base URL/model 由环境变量提供；使用真实 Tool Calls，不解析伪格式文本 |
| P0-07 | 多步骤自主调用 | 单 Agent 根据 observation 继续选择工具；前序值可进入后续参数 |
| P0-08 | 有界执行 | 最大步骤、每工具超时、总预算和明确终止原因 |
| P0-09 | 轨迹记录 | 记录 run、step、tool、参数、请求摘要、状态、延迟、错误；敏感字段脱敏 |
| P0-10 | 测试与真实验证 | 单元、Mock、GitHub/Open-Meteo Live 与至少一次 DeepSeek Live；Live 需显式开启 |
| P0-11 | 安全网关 | 域名 allowlist、HTTPS 默认、私网拒绝、重定向检查、大小和超时限制 |

### 6.2 P1 — 优先扩展

| ID | 需求 | 范围 |
| --- | --- | --- |
| P1-01 | Swagger 2.0 基础适配 | host/basePath/schemes、definitions、body/query/path/header、常见 security 定义；输出 unsupported 列表 |
| P1-02 | 原生 MCP | in-process/stdio/streamable HTTP；至少一种本地和一种 HTTP 路径 |
| P1-03 | 多来源统一管理 | 来源状态、工具数、hash、启停、冲突与刷新 |
| P1-04 | 有限自修正 | 只对可修正的参数/4xx 工具错误重试，默认最多 1 次；非幂等操作默认不自动重放 |
| P1-05 | 评测命令 | 输出工具选择、参数、任务、延迟和 Schema 转换指标；无运行数据时显示 N/A |
| P1-06 | Web 工作台 | 导入来源、查看工具、提交任务、查看轨迹；FastAPI + 单页原生 JS，不用 React/Vue |

### 6.3 P2 — 暂不实现

- 多 Agent、委派、协商或角色系统；
- GraphQL、SOAP、gRPC 和完整 Swagger 2.0 边角语义；
- embedding/RAG/向量数据库驱动的工具检索；
- 多模态内容平台；
- 数据库、账户、多租户、权限后台、复杂凭据托管；
- 分布式队列、长期记忆和云部署编排。

## 7. 非功能需求

### 7.1 兼容性

- Windows 10/11、PowerShell、VS Code；
- CPython 3.11；
- 路径操作使用 `pathlib`，不假设 POSIX shell；
- UTF-8 文档和日志。

### 7.2 可靠性

- 相同规范与筛选配置生成稳定 tool id 和 schema hash；
- 单个来源失败不破坏既有 registry；导入采用 validate-then-swap；
- HTTP 和模型调用有超时；循环有硬上限；
- 非幂等工具失败后不盲目自动重放。

### 7.3 安全与隐私

- 默认 deny，只有 allowlist 主机可执行；
- 环境变量密钥不进入 Tool Schema、模型消息或轨迹；
- URL、重定向、DNS 结果和 external refs 都执行策略校验；
- 轨迹对敏感 Header/字段脱敏，响应体只保存大小受限摘要。

### 7.4 可观测性

- 每个 run/step/tool call 有 UUID 和时间戳；
- 记录 import/model/tool/total latency；
- 记录错误类别而非只有异常字符串；
- JSONL 可直接用于 evaluator，不依赖数据库。

### 7.5 可维护性

- 第三方 API 通过 adapter 隔离；
- 单元测试不联网；Live 测试有 marker；
- 依赖使用 lockfile；
- 核心模块圈复杂度保持可读，避免大而全 manager。

### 7.6 性能预算（MVP）

- 小型规范（≤100 operations、≤2 MB）本地导入目标 < 3 秒，不含网络下载；
- 默认最多 128 个注册工具、每次暴露给模型最多 32 个；超限要求显式筛选；
- 单个 HTTP 响应默认最大 2 MB，规范默认最大 10 MB；
- 默认工具超时 15 秒、Agent 最大 8 步、参数纠错最多 1 次；均可在安全上限内配置。

上述是设计预算，不是已测结果；实测后在 `docs/PROGRESS.md` 更新。

## 8. 项目边界与降级

- GitHub 完整规范很大：系统应能导入并生成目录，但 MVP 可通过配置筛选具体 operation/tag 后才暴露给模型。
- OpenAPI 外部 `$ref`：MVP 默认拒绝网络 ref；仅支持同文档本地 ref。后续可允许同源、allowlist 下的 ref。
- Swagger 2.0：P1 只承诺文档列明的常见映射；不能无损转换的结构必须报 unsupported，不静默猜测。
- 原生 MCP：P1 首先支持 trusted 配置；任意本地命令启动属于高风险，不通过 UI 接受模型生成的 command。
- Web UI 不承担认证或公网暴露；默认只监听 loopback。

## 9. 验收标准

### 9.1 P0 产品验收

1. 导入本地 OpenAPI 3.0 fixture 和 Open-Meteo 3.1 规范，能列出稳定的工具名称与 input schema。
2. Mock 测试证明 Path、Query、Header 和 JSON Body 到最终 HTTP request 的值与位置正确。
3. 在不改 Agent/Executor 源码的情况下新增第二个规范并成功调用其工具。
4. 真实 DeepSeek run 产生至少一次原生 tool call；轨迹中存在 model decision、tool start/end 和 final result。
5. 至少一个两步任务把第一步响应中的值用于第二步请求；不得用固定答案或预写任务路径。
6. GitHub 与 Open-Meteo 至少各有一个显式启用的 Live 测试通过，真实响应只断言稳定字段。
7. 缺 required、错误类型、API 4xx、超时和 step limit 均有确定性测试与明确终止原因。
8. allowlist 外域名、localhost/private IP（非测试模式）和恶意重定向被拒绝。
9. `uv run pytest -m "not live"` 和 lint 全部通过；Live 结果按实际运行记录，未运行显示 skipped/N/A。
10. README 未把 Planned 功能描述为完成，第三方复用与个人贡献在文档中清楚可见。

### 9.2 P1 产品验收

1. Swagger 2.0 fixture 转为可执行 OpenAPI 3，覆盖 body/header/query/path；unsupported 项可见。
2. 一个 trusted MCP Server 的 tool 被发现、namespaced、调用并写入统一轨迹。
3. 参数错误只在允许条件下修正一次；POST 超时不自动重放。
4. `api-agent eval`（名称可在开发时确认）生成指标 JSON/Markdown，零样本时不伪造数值。
5. Web 工作台完成“导入→查看→运行→轨迹”闭环，且只监听 `127.0.0.1`。

## 10. 一天 MVP 定义

一个工作日内优先交付 P0 的窄而真实版本：

- CLI 接受本地/受控 URL OpenAPI 3.x；
- FastMCP 转换和执行；
- 内存 registry，配置式 endpoint 筛选；
- DeepSeek + LangGraph 最多 8 步；
- JSONL trace；
- 本地服务的 Path/Query/Header/JSON Body Mock 测试；
- Open-Meteo Live、GitHub 只读 Live、一个 DeepSeek 多步 Live；
- allowlist、超时、响应大小和密钥脱敏。

Swagger、原生 MCP、完整 evaluator 和 Web UI 只有在 P0 全部通过后进入；时间不足时优先降级 UI，不降级真实调用、校验、安全或测试。
