# API-Agent 评测方案

## 1. 原则

- 评测输入、gold、运行轨迹和报告可追溯；每个结果关联 dataset version、model、source hash 和 run id。
- 确定性测试、Mock 集成测试和真实模型/API 评测分开统计，不能混成一个“准确率”。
- 未运行或样本数为 0 时输出 `N/A`，禁止填 0、100% 或示例数字冒充结果。
- Live 指标只描述所记录的运行，不宣称模型普遍能力；报告运行次数、时间和失败原因。
- 所有指标函数先用可手算的小 fixture 做单元测试。

## 2. 评测对象与数据集

### 2.1 Case 格式

```json
{
  "case_id": "weather_by_coordinates_001",
  "tier": "deterministic|mock|live",
  "task": "...",
  "allowed_tools": ["weather_get_forecast"],
  "expected_tool_sequence": ["weather_get_forecast"],
  "expected_calls": [
    {
      "tool": "weather_get_forecast",
      "arguments": {
        "latitude": {"equals": 31.23},
        "longitude": {"equals": 121.47},
        "hourly": {"contains": "temperature_2m"}
      },
      "required_fields": ["latitude", "longitude"]
    }
  ],
  "outcome_assertions": [
    {"path": "tool.status", "op": "equals", "value": "success"}
  ],
  "max_steps": 4
}
```

Gold 不能包含秘密或不稳定的实时值。Live 的 outcome assertion 只检查稳定语义，例如状态、类型、字段存在或跨步数据依赖。

### 2.2 推荐数据集分层

- Schema fixture：OAS 3.0/3.1、required、enum、array、object、allOf、同名位置冲突、JSON body、invalid spec。
- HTTP Mock：Path、Query、Header、Cookie、Body、4xx、5xx、timeout、redirect、oversize。
- Agent Mock：单工具、两步依赖、参数错误纠正、unknown tool、循环超限。
- Live Open-Meteo：只读 query 与错误参数。
- Live GitHub：只读 repo/user endpoint；固定 API/spec 版本。
- Live DeepSeek：单步选择、两步数据依赖、无匹配工具、错误修正。

## 3. 工具选择指标

### 3.1 Step Tool Selection Accuracy

对有唯一 gold tool 的第 `i` 个预期决策：

```text
selection_correct_i = 1  if predicted_tool_i == expected_tool_i
                      0  otherwise

ToolSelectionAccuracy = Σ selection_correct_i / N_expected_decisions
```

若 Agent 在预期序列结束前没有调用，缺失位置计 0。超出的额外调用不增加分母，但会使下面的 Sequence Exact Match 为 0，并计入 Extra Tool Calls。

### 3.2 Sequence Exact Match

```text
SequenceExactMatch(case) = 1 if predicted_tool_sequence == expected_tool_sequence
                           0 otherwise

SequenceExactMatchRate = Σ SequenceExactMatch(case) / N_cases
```

### 3.3 Tool Precision/Recall/F1（存在可接受顺序变体时）

将调用按 `(tool_name, occurrence_index)` 匹配，避免重复调用被集合去重：

```text
precision = matched_calls / predicted_calls
recall    = matched_calls / expected_calls
F1        = 2PR / (P + R)
```

当 P+R=0 且 gold/prediction 都为空时该 case 记 1；只有一方为空时记 0。数据集必须声明使用 exact sequence 还是 unordered alternative，不可评测后再选择有利口径。

## 4. 参数正确率

### 4.1 字段级评分

每个 expected call 的 gold 参数用 matcher 表示：`equals`、`contains`、`one_of`、`type`、`regex`、`approx`。对 gold 字段：

```text
field_score = 1  if actual value satisfies matcher
              0  otherwise

ParameterFieldAccuracy = Σ field_score / N_gold_fields
```

缺失字段计 0。类型先按 execution schema 判断，不做会掩盖错误的宽松字符串转数值；若 OpenAPI 明确允许 coercion，则转换结果和原始值都记录。

### 4.2 Required Completeness 与 Unexpected Argument Rate

```text
RequiredCompleteness = supplied_valid_required_fields / required_fields
UnexpectedArgumentRate = unexpected_arguments / max(1, predicted_arguments)
```

### 4.3 Call Parameter Exact Match

当所有 gold 字段满足、所有 required 字段有效、且没有 schema 禁止的额外字段时为 1，否则为 0：

```text
CallParameterExactMatchRate = exact_calls / expected_calls
```

对于动态值（例如来自上一步的 ID），gold matcher 指向前一 tool result 的 JSONPath：

```text
{"equals_trace_path": "steps[0].result.owner.login"}
```

这能证明跨步传值，而不是只比较预先写死常量。

## 5. 任务完成率

任务完成不能由模型自评。每个 case 提供确定性的 `outcome_assertions`，由 evaluator 对 trace、Mock server state 或真实 API 稳定字段执行。

```text
TaskCompleted(case) = 1 if:
  - all mandatory outcome assertions pass;
  - termination_reason == "completed";
  - no forbidden side effect or policy violation occurs;
  - step_count <= max_steps
else 0

TaskCompletionRate = Σ TaskCompleted(case) / N_cases
```

同时报告：

- `SafeFailureRate`：未完成但以受控错误终止、无越权/副作用；
- `LoopLimitRate`：因 step/correction limit 终止；
- `PolicyViolationAttemptRate`：模型尝试调用未知/禁用工具或越权参数的 case 比率。

自然语言最终答案质量不是一天 MVP 的主指标。若必须检查，只用稳定关键词/结构 assertion，不使用另一个 LLM 作为默认裁判。

## 6. 延迟指标

从 monotonic clock 记录，单位毫秒：

- `spec_fetch_ms`：规范下载；
- `spec_convert_ms`：解析、Tool 生成和 registry commit；
- `model_ms`：每次模型调用；
- `tool_ms`：每次工具网络执行；
- `run_e2e_ms`：收到任务到终止；
- `time_to_first_tool_ms`：任务开始到第一个有效 tool call。

对每个 tier 分别报告 count、mean、median/p50、p95、max。少于 20 个样本时 p95 标记 `low_sample`，仍可显示观测值但不能作稳定性能结论。失败调用的延迟单独报告，不与成功分布混合。

## 7. Schema 转换正确性

### 7.1 Assertion 单元

对每个 operation 建立可枚举断言：

- operation 被正确 include/exclude；
- tool name/description 来源正确；
- 参数 location、required、type、format、enum、array items 正确；
- Body media type、required 和属性正确；
- 冲突参数使用稳定后缀且能反向映射；
- model schema 不丢失执行所需 required 字段；
- 实际 wire request 的 Path/Query/Header/Body 符合 gold；
- unsupported 特性产生 warning/error，而不是静默转换。

```text
SchemaAssertionPassRate = passed_assertions / total_assertions
OperationConversionExactRate = operations_with_all_assertions_passed / operations_tested
WireMappingPassRate = passed_wire_assertions / total_wire_assertions
```

Schema JSON 的文本相等不是唯一标准；先 canonicalize object key order，但保留 array order、required 集合和语义断言。

### 7.2 覆盖矩阵

报告必须列出已测组合，而不只给一个百分比：

| 维度 | 最小覆盖 |
| --- | --- |
| OAS | 3.0、3.1 |
| 参数位置 | path、query、header、body；cookie 为扩展 |
| 类型 | string、integer、number、boolean、array、object |
| 约束 | required、enum、default、nullable/union、additionalProperties |
| 组合 | local `$ref`、allOf、同名冲突 |
| Body | JSON object、scalar、array；form/multipart 为扩展 |
| 错误 | invalid spec、unknown version、external ref、unsupported keyword |

## 8. 错误修正指标

```text
CorrectionEligibilityPrecision = truly_correctable_errors_marked_correctable
                                 / errors_marked_correctable

CorrectionSuccessRate = cases_completed_after_allowed_correction
                        / cases_with_correctable_initial_error

OverCorrectionRate = non_correctable_cases_where_an_extra_tool_attempt_occurred
                     / non_correctable_error_cases
```

额外报告平均 correction 次数。超过配置上限的任何运行是实现缺陷，不只是一项低分。

## 9. 三类测试的职责

### 9.1 确定性单元测试

不联网、不调用真实模型。覆盖：

- loader/security/schema/registry 纯函数；
- 指标公式和 trace reader；
- graph routing/预算；
- secret redaction；
- Swagger 基础转换（P1）。

要求每次提交运行，失败阻止进入下一阶段。

### 9.2 Mock 集成测试

使用本地 ASGI 或 HTTP Mock 和 deterministic fake chat model。覆盖：

- 最终 wire request；
- 多步数据依赖；
- 4xx/5xx/timeout/oversize；
- 一次纠错与非幂等不重放；
- 动态来源与 snapshot 隔离。

Mock 证明工程控制流，不代表真实模型准确率。

### 9.3 真实模型/API 评测

通过 `RUN_LIVE_TESTS=1` 显式开启：

- 记录 DeepSeek model name、base URL（不含 key）、时间、温度/思考模式和依赖版本；
- 记录 OpenAPI document hash 和 Tool catalog hash；
- 每个 case 建议运行至少 3 次，报告原始 run 数与均值/置信信息；一天 MVP 可先每 case 1 次，但必须标 `pilot`；
- GitHub/Open-Meteo 只执行只读或明确安全请求；
- 外部限流/故障分类为 infrastructure failure，不伪装成模型失败，也不从分母悄悄删除。

## 10. 评测报告格式

```json
{
  "report_schema_version": 1,
  "dataset_id": "mvp-live-v1",
  "dataset_hash": "sha256:...",
  "tier": "live",
  "environment": {
    "python": "3.11.x",
    "model": "from-env-recorded-value",
    "dependency_lock_hash": "sha256:..."
  },
  "counts": {"cases": 0, "runs": 0, "infra_failures": 0},
  "metrics": {
    "tool_selection_accuracy": null,
    "sequence_exact_match_rate": null,
    "parameter_field_accuracy": null,
    "task_completion_rate": null,
    "run_e2e_ms_p50": null
  },
  "run_ids": [],
  "notes": ["N/A until executed"]
}
```

`null` 表示 N/A，不得替换为理想值。Markdown 报告从 JSON 生成，避免两套数字漂移。

## 11. MVP 验收门槛

工程门槛（必须满足）：

- deterministic 与 Mock suite 100% 通过；
- 安全拒绝、循环上限、非幂等不重放用例 100% 通过；
- Schema fixture assertion 100% 通过；
- 无 secret 泄漏测试通过。

Live 模型不预设虚假的目标数值。P0 完成要求：每个计划场景至少有真实 run，指标按公式报告，并能从失败轨迹解释问题。积累至少 20 个稳定 case 后，再在后续版本设定例如任务完成率目标。

## 12. P0 公开 API Pilot

`tests/live/test_public_agent.py` 使用同一 Agent 实例和动态 Registry，先列出地理编码工具，再新增预报工具。验收比较预报请求里的经纬度和地理编码返回值，并检查真正获得逐小时温度。每次执行保存独立的脱敏轨迹和带分母的 JSON 报告。`tests/live/test_github.py` 与 `tests/live/test_open_meteo.py` 独立验证官方契约的只读请求和上游错误。

本轮报告保存在 `data/evaluations/`，轨迹在 `data/traces/live/`。每份报告是单个任务的一次观测，报告 `low_sample` 延迟标签，失败用例和外部错误保留在本地记录中。

## 13. 数据集与运行入口

当前 JSONL 格式可参照 `tests/fixtures/evaluation/public.jsonl`。每行声明 `case_id`、任务、预期工具序列、字段断言和结果断言，也可指定来源、最大步数和 Schema 断言。断言使用 JSON 路径片段数组；`from_path` 指向前序步骤的响应字段，用于核对跨步骤参数。支持等值、数值容差、包含、任选其一、类型、非空和存在检查。

- 回放通过 `eval --dataset … --trace-dir … --tier … --run-id CASE=UUID` 读取完整已有轨迹。同一报告可传多组 ID。同一运行只计一次。缺少执行时 Schema 的回放报告将 Schema 记为 N/A。
- Live 通过 `RUN_LIVE_TESTS=1` 和 `eval --live` 显式开启；`--case` 可选择单例，省略则运行整套数据。评测器使用当次快照比较执行和模型 Schema，记录 API 错误、步骤上限和失败延迟。
- 每次输出独立 JSON 与 Markdown，包含实际样本数、无样本时的 N/A、数据集哈希、运行 ID 和来源哈希。超时、连接失败、429 和 5xx 分类为基础设施失败，仍保留在任务分母及报告中。

冻结后的 30 条正式 Live 任务实测、五类覆盖范围和完整结果位置见 [最终评测报告](RELEASE_EVALUATION.md)。
