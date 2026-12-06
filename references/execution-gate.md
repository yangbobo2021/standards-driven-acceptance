# 整改写入和正式复验的执行批准

整改反馈给出工具、实参、原件位置、通过断言和待满足的前提。由负责执行的人从独立审批渠道取得执行批准及 SHA-256。批准和冻结未核实时，可以无副作用预检。另行获准的诊断保留诊断用途及自身运行原件。正式复验必须经过当前动作的门槛。

## 执行批准

审批文件在送审根目录外。审批人和提交人独立，实际身份及权限由项目可信渠道验证。文件包含以下字段。

| 字段 | 约定 |
|---|---|
| `schema_version` | 整数 1。 |
| `kind` | `material_copy` 用于按原指令生成新送审副本。`formal_retest` 用于正式复验。 |
| `instruction_sha256` | 要实际执行的指令原字节摘要。 |
| `scope` | `candidate` 和 `environment`。复验执行器从实际候选和实际环境取得同样标识。 |
| `approval` | `approved_by`、`submitted_by` 和 `at_ns`。 |
| `freeze` | 送审根内冻结记录的 `file`、`sha256` 和 `at_ns`。该 JSON 原件包含匹配的 `scope` 和 `frozen_at_ns`，关联已批准的计划及行动。 |
| `window` | `not_before_ns` 和 `expires_ns`。 |

时间使用同一受控时钟的 Unix 纳秒整数。记录须支持批准早于冻结，且执行只在冻结后已开放的窗口内发生。时间精度不足以确定先后时，先补可核对的记录。提交材料改版、指令或目标变化时重新核定绑定。仅补送审材料可以沿用仍适用的批准计划和原运行证据，生成副本需要独立批准对应写入动作。

## 整改格式预检

交接正式复验时，对将送批的指令和计划先运行只读预检。按报错中的文件和 JSON 位置修正后再送独立批准。

```sh
python3 scripts/validate_retest_instruction.py /path/to/submission instruction.json --plan draft-plan.json
```

`candidate` 和 `environment` 只能写在指令的 `scope` 对象内。计划使用 `conditions` 时，按条件 ID 保存各条观察。文件摘要观察为 `{"method":"artifact_sha256","source":"file_bytes"}`。带负荷原件的观察为 `{"method":"nearest_rank_p95_http","source":"http_request_timing"}`；原始 JSON 使用 `raw_json_equal` 及项目批准的原件来源名。正式复验若在 `action.assertion.conditions` 内提交结构化条件，用同一 ID 在计划 `conditions` 中保存相同对象。执行门槛用实际批准的指令和冻结原件复检这些格式及匹配。通过预检只确认格式及该映射，独立审批继续核对原始义务、内容判据和实际候选。

## 执行入口

```sh
python3 scripts/apply_json_repair.py /path/to/submission repair.json --apply \
  --execution-approval /trusted/repair.json --execution-approval-sha256 "$repair_digest"

python3 scripts/validate_execution_gate.py /path/to/submission retest.json \
  --candidate "$actual_candidate" --environment "$actual_environment" \
  --execution-approval /trusted/retest.json --execution-approval-sha256 "$retest_digest"
```

原整改指令格式沿用 [JSON 整改执行器](assessment-record.md#整改指令的定位)。执行器对批准的同一指令字节进行解析并生成新副本。正式复验指令含整数 `schema_version: 1`、`kind: formal_retest`、`scope` 及 `action`。动作含项目工具名 `tool`、JSON 对象 `parameters`、根内原件路径 `destination` 及 JSON 对象 `assertion`。每次批准锁定一份精确指令。

项目执行器仅在门槛成功且目标实际可用时消费返回的 `request`，用项目已配置的工具执行。保留同次运行和实际开始时点，并关联返回的 `execution_gate` 摘要及批准、冻结、核对和窗口截止时点。用实际启动时点复核执行窗口。门槛工具本身负责授权对账。项目执行器负责实际制品、目标环境、允许工具、有效窗口及原件生成。

候选以单个文件的 SHA-256 标识时，执行入口同时传 `--candidate-file /actual/candidate`，对实际字节复算。其它候选标识由项目执行器实测并绑定。

## 送审与历史复核

正式复验的原件索引应可打开批准、冻结、指令和运行记录。根外批准位置由独立渠道提供，校验使用该渠道提供的批准摘要。提交包中的引用或便于阅读的投影保留来源，不能代替它。冻结原件仍在送审根内原位置，保留原始字节。若原件无法访问、摘要或绑定不一致，或只有收据摘要，相关执行资格判为证据不足。

```sh
python3 scripts/verify_review_evidence.py execution /path/to/submission retest.json evidence/run.json \
  --execution-approval /trusted/retest.json --execution-approval-sha256 "$approval_digest" \
  --candidate "$actual_candidate" --environment "$actual_environment"
```

运行 JSON 保留 `candidate`、`environment`、实际 `action`、`started_at_ns` 和执行入口返回的 `execution_gate`。项目现有等价记录可逐项映射，同时索引原件和投影。只读脚本按原运行记录中已发生的核对和启动时点检查，输出原件路径及摘要。过期窗口仍可核对历史运行；发起新运行继续经过实时入口。审查同时核对审批人的实际权限、冻结范围是否覆盖当前义务与断言，以及取证是否发生于同次实际候选和目标环境。
