# JR/T 0364 执行型验收提交包 v1

此目录和字段由 Skill 为 [JR/T 0364 配置](../profiles/jrt-0364-2026.md) 的项目审查定义。标准义务按配置所列条款和项目基线核对。

```text
acceptance/
  baseline.json       已确认的项目依据及判据
  plan.json           执行前冻结的验证计划
  submission.json     候选标识及材料索引
  results.json        逐项结果及报告计数
  defects.json        缺陷与复验关系，无缺陷时为 []
  evidence/           原始输出、运行收据、审查记录或外部评估
  review/
    decision.json     审查人生成的独立意见
```

结构化文件使用 UTF-8 JSON。提交包引用使用包内相对路径，解析后的文件仍在包内。结构化记录、候选和原始证据可以是外部原件的受控副本，保留可核实的来源。已有材料可映射进此结构，保留原件。时间采用带时区的 ISO 8601。目录和字段是 Skill 的交付约定。

| 文件 | 必需字段与内容 |
|---|---|
| `baseline.json` | `schema_version` 为整数 1，`profile`、`scope`（明确边界的文本）、`sources[]`、`requirements[]`、`release_rule`。每个来源含 `id`、`kind`（`standard`、`informative`、`project`）、`reference`。每条要求含唯一 `id`、可追溯的 `source_ids[]`、`disposition`（`required`、`not_applicable`、`unassessed`）及 `criterion`。对非必验项或标准覆盖范围之外的声明，附理由。 |
| `plan.json` | `id`、`baseline_sha256`、`freeze`（含 `at` 和 `basis`）、`environment` 对象及 `checks[]`。每项含唯一 `id`、`requirement_ids[]`、`method`、`preconditions`、`operation`、`expected`、`evidence_required` 和 `role`。该范围的每条必验要求至少对应一个已定义的检查。 |
| `submission.json` | `id`、`candidate`（含 `id` 和至少一项 `artifacts[]`，各含 `path`、`sha256`）、`baseline_sha256`、`plan_sha256`、指向 `results.json` 的 `results` 和指向 `defects.json` 的 `defects`。SHA-256 为对文件原始字节计算的 64 位小写十六进制字符串。 |
| `results.json` | `candidate_id`、`baseline_sha256`、`plan_sha256`、`summary`（`planned`、`executed`、`passed` 为整数）和 `checks[]`。每项含 `id`、`status`（`passed`、`failed`、`not_run`）、`observation` 和 `evidence[]`。每个证据引用含 `path`、`sha256`、`locator`（运行编号、检查编号或可定位的段落）。已执行项须有与实际检查相符的证据。 |
| `defects.json` | 数组。每项包括 `id`、`check_ids[]`、`status`、`observed`、`impact` 和 `retest`。首轮失败须可追溯，关闭缺陷需引用同一判据的有效复验证据。 |

## 冻结、送审和复验

- 按[验证方法约定](verification-methods.md)落实计划中的 `method`、`evidence_required` 和取证结束条件。共享的证据缺口、选择理由和取证阶段决定可记录在计划或等价的可追溯材料中。
- 按[设计复核规约](evidence-sufficiency.md#冻结计划前)将目标错误与可区分的检查写入计划或随计划冻结的设计记录。独立记录时在 `plan.json` 中引用位置和身份。
- `submission.json` 和 `results.json` 可共同作为[实际证据索引](deliverable-plan.md#送审时建立实际证据索引)。以计划检查 ID 对齐，在结果中说明缺项、拆分、替代及其他差异。无法由现有字段表达时，可在 `submission.json` 中引用补充索引。
- 仅补交付清单、索引或报告时，新版 `submission.json` 引用原 `plan.json`、原基线、原结果和收据。清单及复用记录可列为补充索引。核对清单与原计划、原件和项目规则并记录补录时间，保留原运行关系。
- 按[复验记录约定](assessment-record.md#复验与关闭)从新的 `review/decision.json` 回链复验索引。已有 `defects.json` 可承载等价的复验关联。证据不足也可能产生需复验的审查项，据实归档为缺证或设计问题。

## 审查质量判据

1. **材料完整。** 检查必需文件、字段类型、唯一标识、引用解析、已知来源和摘要。必需字段格式有误，定位到该字段。能审查的其余材料可继续核对。
2. **实际证据有效。** 核对候选文件、计划及基线的实际摘要。以基线和计划实际摘要核对冻结依据。自动执行的收据至少能查到运行 ID、开始时间、执行者或流水线身份、执行工具及版本、实际候选及指纹、计划和基线摘要、环境、实际输入和原始输出。收据开始时间须在其实际执行所用计划冻结后。送审包含多版计划或复用原件时按[复用约定](evidence-reuse.md)逐组标明原始归属与当前检查项。人工或第三方证据保留等价的身份、发生时间和范围依据。对已有证据的复用，根据变更影响说明实际结论可沿用的范围。只有报告声明的版本、或文件摘要相同，无法单独证明运行确实发生。
3. **判据和统计正确。** 用冻结计划的检查集合与原始证据重算计划数、有效执行数及实际通过数，指出缺失或重复的检查。以证据覆盖的业务状态及实际观察作判定。原件证明产品违约时，即使摘要写成全部通过，也同时记录业务失败与报告失实。一次测试的证据可引用多条要求，每条均按自身判据判断。
4. **逐项推导充分。** 独立从基线判据推导业务状态、边界及关键判定分支，对照计划、断言和有效执行原件。逐项记录怎么证明要求及仍未验证的实质范围。检查可让所提交用例全通过的合理遗漏或错误判断。
5. **缺口与权限可见。** 清楚记录仍未验证的要求、未解决缺陷、偏离的依据和是否需要外部签署。部分范围完成时，结论只覆盖已定义范围。验收通过和实际发布授权分开记录。

## 判定和驳回反馈

写入 `review/decision.json`，留存 `submission_id`、`candidate_id`、`scope`、`reviewer`、`decision`、`findings[]`、`release_authorization`，以及审查者填写的 `requirement_checks[]`，每个必验基线项一条。各项数据使用[通用检查项字段](assessment-record.md)，含证据指向、理由和 `evidence_sufficiency`。`reviewer` 记录实际审核者。没有实际授权证据时，`release_authorization` 填 `null`。有授权时记录决定人、候选、范围、时间及依据。对新决定增设 `assessment` 引用，指向同目录的已校验通用记录。分别保留专用判定及通用判定，并核对两者候选、发现和放行状态。历史 `product_fail` 对应通用 `fail`。

| 决定 | 含义 |
|---|---|
| `product_fail` | 历史决定值，表示至少一条必验义务有有效违约证据。按当前通用审查记录的 `category` 确定问题归属。 |
| `insufficient_evidence` | 有必验项缺少判据、材料或有效证据，或者候选、环境、范围无法核对。 |
| `invalid_submission` | 结构、字段或汇总不符合交付约定。 |
| `pass` | 无阻断项，声明范围内全部必验判据均由有效证据支持，且逐项证据推理充分。 |

多个问题并存时全部保留。主结论依次优先采用已证实的产品失败、证据不足、材料格式或汇总错误。每条 `finding` 至少包含 `kind`（三种驳回类别之一）、`location`（相对文件及字段或检查 ID）、`basis`（条款和项目判据）、`observed`、`impact`、`fix`。指出缺什么材料、用哪个版本或环境补证、怎样复验。作者提交的原始材料与审查意见分别保留。

使用既有证据时，在审查决定中引用复用判定记录。原始结果的执行分母保留其原运行含义，当前新增执行单列。报告中的统计与证据复算数不同时，在反馈中分别列出提交值和有效值，说明剔除的检查或证据及依据。
