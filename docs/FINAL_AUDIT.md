# 最终验收与源码审计

验收日期为 2026-12-11（Asia/Shanghai）。范围包括本地工作台、公开 API Agent、源码边界、真实评测及 Git 展示准备。

## 浏览器验收

使用 Playwright 1.56.0 驱动本机 Microsoft Edge，浏览器通过 HTTP 直接连接 Uvicorn 后端。驱动安装在忽略目录。内置桌面控制进程启动失败，Edge 浏览器替代路径完成了同一验收。

| 检查 | 经验证据 |
| --- | --- |
| 真实导入和注册 | 上传 `configs/github-video-demo.yaml` 前目录没有 `demo_video`，上传后页面显示新增两个工具。 |
| Schema 查看 | 展开搜索工具验证 `q` 和 `required` 可见。 |
| 自然语言任务 | 选择该来源并提交“搜索视频生成开源仓库，再查首项详情”的实际任务。 |
| 真实调用链 | `GET /search/repositories` 和 `GET /repos/{owner}/{repo}` 均为 200。第二项参数逐字段等于首项的 owner 与 name。 |
| 结果与轨迹 | 页面显示完成状态、返回仓库名和逐步轨迹。未捕获页面 JavaScript 运行时异常。 |

浏览器演示运行 ID 为 `83d9e846-ae07-4c59-8f96-845f25625ea8`，实际返回 `HBAI-Ltd/Toonflow-app`。截图取自页面真实响应。[导入与 Schema](images/workbench-schema.png) · [执行结果与轨迹](images/workbench-run.png)

可复现脚本位于 [scripts/check_workbench.py](../scripts/check_workbench.py)。它会在工作台实例中新建来源 `demo_video` 并发起实际请求。第一次运行前需启动工作台，准备 Edge 和隔离 Playwright 环境。

## 源码审计

| 检查 | 结论和证据 |
| --- | --- |
| 动态注册和硬编码 | Registry 先验证容量和冲突，再替换目录。运行快照独立。浏览器新增 GitHub 工具和动态评测用例均经相同路径，Agent 核心只按快照工具名查找，无 GitHub、天气和固定任务链逻辑。[registry.py](../src/api_agent/registry/registry.py#L17) · [graph.py](../src/api_agent/agent/graph.py#L58) |
| 参数校验 | 冻结评测前增加未声明顶层字段拒绝和 JSON Schema 标准格式检查。执行仍用完整 Schema。显式允许的附加属性和组合 Schema 按声明解释。[validation.py](../src/api_agent/execution/validation.py#L66) |
| 请求与错误 | 执行器核对 method、origin、path shape，拒绝重定向和受保护请求头。审计中增加对多次解码后分隔符、点段和控制字符的拒绝。HTTP 状态保留在受控异常中，响应限长。只读可纠正错误允许一次反馈，写超时无自动重发。[executor.py](../src/api_agent/execution/executor.py#L87) · [graph.py](../src/api_agent/agent/graph.py#L84) |
| 浏览器边界 | 默认 loopback、TrustedHost、跨站 Origin 拒绝、正文限制和同源 CSP。审计中将含非法 Unicode 代理码位的上传内容归一为表单错误。工具详情和轨迹以纯文本显示。发布候选版先对回答脱敏，经 markdown-it-py 解析和 nh3 清理，再交由前端展示。[app.py](../src/api_agent/api/app.py) · [markdown.py](../src/api_agent/api/markdown.py) · [app.js](../src/api_agent/api/static/app.js) |
| 日志与凭据 | JSONL 写入前对常见敏感字段、已知凭据和字符串形式的 token 脱敏。工作区交付文件、可达 Git 历史和本地诊断日志通过实际密钥与常见格式扫描。截图已人工检查。[trace.py](../src/api_agent/observability/trace.py#L26) · [redaction.py](../src/api_agent/observability/redaction.py) |

剩余边界包括 DNS 预检与连接之间的重新解析窗口、受信 stdio 脚本的本机用户权限、对陌生明文秘密的脱敏覆盖有限，以及工具结果可能影响模型判断。生产级多租户、网络隔离和公网安全部署不在验收范围。

## 发布准备

- `uv.lock` 冻结检查和安装环境一致性检查通过。Wheel 已验证含 MIT 元数据、[LICENSE](../LICENSE) 和 [NOTICE.md](../NOTICE.md)，第三方依赖保留各自的随包许可。
- 精确删除了曾含 DeepSeek 密钥的未引用 `.env` blob，以及引用它的不可达树。正常提交、引用、reflog 和其余对象保留，`git fsck --full` 通过。提交、对象库、评测报告、日志、截图数据和截图离线 OCR 文本已用已知凭据及常见格式核对。忽略的本机 `.env` 由持有人轮换。
- Edge 以脚本模型验证表格、代码、链接和轨迹正常显示，原始 HTML 与嵌入图片不生成活动元素。57 项非 Live 回归通过，覆盖率为 75%。本轮安全回归未调用 DeepSeek，原有两张 Live 截图和正式评测数据保留。
- 工作区没有配置 Git 远端。当前版本为本地提交，GitHub 发布待确认。
- 评测原始轨迹和报告保留在本地忽略目录。提交内容包括冻结用例、汇总指标、公开界面截图和可复现代码。
