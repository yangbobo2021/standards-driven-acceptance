# 每次技术放行的独立义务和关键状态门槛

## 冻结和批准

由独立于提交方的复核者先从标准原文、有效引用、项目承诺和实际部署确定应审义务，再与送审基线比对。按来源段落或稳定条款 ID 记录双向映射。资料性单元注明理由，有条件的条款从部署实况确认可达性和排除依据。有据的异议仍待裁定、原始依据无法确认或影响验收的部署情况未知时，保留证据不足。

从批准义务推导会改变结论的**完整状态组合**和断言。有限且声明全覆盖的义务使用实际可达状态集。其他义务逐项批准关键边界、等价类、证明目标或非运行审查条件，记录覆盖理由。无运行状态的义务也要有条件 ID，可用空状态对象表示该约定。证据方法和判据先于执行批准；冻结计划及采集证据的身份随后分别记录，不能用采集结果倒改判据。变更后按当前范围重核批准和证据复用。

审批身份和批准材料及其摘要从受控审批或制品渠道取得。调用者验证渠道和人员权限。校验器检查批准文件位于提交根目录之外、与独立取得的文件字节 SHA-256 匹配、批准人及独立复核人与提交人不同。摘要提供内容绑定，审批权限和来源真实性由受控项目渠道验证。

## 机器对账约定

独立批准文件为 UTF-8 JSON，正式放行用整数 `schema_version: 2`。文件路径相对于提交根目录，执行批准文件路径按下节约定。SHA-256 为文件字节的 64 位小写十六进制摘要。旧版 `schema_version: 1` 可查阅、核对结构或批准范围，正式放行前须从独立渠道补齐本版的逐条件绑定。

| 批准字段 | 内容 |
|---|---|
| `approval_ref`、`approved_by`、`independent_reviewer`、`submitted_by` | 可追溯审批记录及实际人员标识。批准记录保留范围裁定、方法和冻结时序。 |
| `profile`、`scope` | 与正式审查一致的配置 ID 及 `candidate`、`environment`、`standard`、`claim`。 |
| `sources`、`source_units` | `sources` 从本地原文或受控原文快照路径映射到文件摘要。`source_units` 以精确原文引用为键，`status: mapped` 时提供 `requirements[]`，`status: context` 时提供 `reason`。各引用同时进入 `scope_review.sources`。 |
| `obligations` | 以稳定义务 ID 为键。每项有 `applicability`、`sources[]`、`coverage` 及 `conditions`。不适用项另有 `reason` 和 `exclusion_evidence`，该依据也须在受控来源和正式审查的来源列表内。 |
| `deployment`、`frozen_plan` | 对象各含 `file` 与 `sha256`。部署 JSON 含 `candidate`、`environment`，声明全覆盖时另有 `reachable_states[]`。正式审查的 `scope_review.frozen_plan` 指向同一文件。 |
| `captures`、`runs[]` | 从可信采集或证据审查通道取得的文件路径及原始字节摘要映射，以及获准运行 ID。纳入本轮审查的形式化或人工判断用当前证据审查记录绑定，保留其所引用的原证明或旧运行身份。 |
| `open_objections[]` | 未解决且会影响适用性、覆盖或放行的异议。有记录即阻断。 |

必验义务的 `coverage` 为 `explicit` 或 `all_reachable`。后者按该义务的完整状态对象比较部署的可达集合。建议和不适用项使用 `none` 和空 `conditions`。条件 ID 在审批内唯一。`conditions` 以条件 ID 为键，每项含完整 `state` 对象、`method`，以及 `exact_json` 的 `expected` 或 `reviewed_evidence` 的 `criterion`。存在多个条件共同决定结果时，把它们写在同一个状态对象。

冻结计划保留每个条件的 JSON 对象，含 `id`、`requirement`、`state`、`method` 和批准判据。正式审查在 `release_scope.conditions[]` 每行记录 `id`、`plan` 和 `observation`，后两项为文件和精确 JSON 指针。每个 `observation` 也列入对应义务的 `checks[].evidence`。

观察对象含 `id`、`requirement`、`state`、`method`、`candidate`、`environment`、`run_id`。直接取证用 `exact_json`，另记实际 `observed`，脚本与批准的 `expected` 比较。形式化证明、人工验收、代码审查或有依据的复用用 `reviewed_evidence`，另记 `criterion`、`decision`、`reviewer`、`reason`、`evidence[]`，其中 `evidence[]` 引用受控的实际证明或原件。该方法核对范围、结论和原件绑定，证明本身的充分性仍由独立审查者按批准判据确认。

## 每个放行条件的运行绑定

独立发布审批在每个必验条件的 `conditions[条件 ID].run_binding` 明确批准该条件所用的运行和原件。一个义务有多个条件时逐个填写。同一运行可支持多个条件，但每个条件单独核对其实际获准范围。

| 字段 | 约定 |
| --- | --- |
| `run_id`、`observation` | 该条件获准的运行 ID 及正式审查所引用的观察指针。整包 `runs[]` 仅作运行清单。无产品执行的 `reviewed_evidence` 使用当前获准的独立审查记录身份，仍按其要求引用受控的证明或原件。 |
| `original` | `exact_json` 的同次原始运行 JSON 及其中的观察指针，例如 `evidence/browser.json#/W-KEY`，须与该条件获准的 `quality_evidence` 相同。该文件在 `captures` 中固定摘要；运行收据和被采用的观察须位于同一原件。 |
| `instruction`、`execution_approval` | `exact_json` 的原次指令相对于送审根的位置，及独立执行批准的 `file`、`sha256`。批准文件从发布审批文件所在目录定位，且在送审根外。原冻结文件按原执行批准引用的路径，保存在原指令同目录下的相应位置。 |
| `legacy_assertion_fields` | 复用没有结构化 `action.assertion.conditions` 的历史指令时，由发布审批逐一给出 `expected` 各字段在原 `action.assertion` 对象内的精确指针。脚本核对完整字段键集及值。已有结构化断言按原条件 ID 核对完整条件。 |

校验器按原次门槛核对先批准、再冻结、随后在窗口内实际启动。原冻结计划须包含该条件的完整判据及与原指令相同的动作。运行收据和观察须与该条件的运行、候选、目标环境及状态匹配。当前发布计划可索引多个合格运行。复用步骤沿用其原次批准、冻结及适用范围。跨候选仅按[逐条件授权和影响校验](evidence-reuse.md#正式放行的跨候选复用)接纳保留原候选身份的原件。受影响项使用满足该项判据的新运行。

一项错绑或缺证时，先从可信归档找回该条件获准的原指令、冻结、执行批准、同次原件及准确索引，复用其它仍有效的证据。找不到适用原件时，只补该条件及触发它所需的动作，按当前条件批准、冻结、执行并重新放行。仅恢复原件或索引时，保留原时点和原审批关联。

## 执行放行校验

批准文件与摘要由审查者从独立渠道取得。放行流水线使用 [完整放行命令](release-quality.md#执行命令)，复验可同时带 `--retest-for`。阻断判定和不成立的通过记录都返回非零。校验器通过后仍由项目记录实际授权。

```sh
python3 scripts/validate_assessment.py /path/to/submission-root \
  --release-approval /path/to/independent/approval.json \
  --release-approval-sha256 "$approved_digest"
```

上例核对当前审查记录及批准范围，输出标明尚未完成最终放行检查。记录即使未填写放行字段，只要声称 `pass`，也要求独立批准和条件证据。可用 `--record-only` 只查历史或中间记录，这个模式和 `--for-release` 互斥。若发现缺批准、漏义务、条件不足或错绑，将当前决定记录为证据不足；可信原件证明违约时，按正式记录的行为违约规约留证。已发现的来源问题在裁定前阻断。批准映射若误读原文，机械一致性检查无法自行恢复漏掉的义务。
