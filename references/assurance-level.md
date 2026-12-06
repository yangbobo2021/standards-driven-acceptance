# DO-178C 软件等级与适用目标放行门槛

从认可的系统安全评估及项目计划取得实际分配等级。依据有权使用的 DO-178C 原文和适用增补建立目标登记，由独立批准方先确认目标范围、需要独立验证的项和可接受的证据方法，再交给测试实施。确认缺少完成该声明所需的级别、依据、计划或目标时，阻断该声明的放行。以开放审查补查原文、适用性和任务范围，脚本核对已批准的映射、原件和归属。适航批准与技术门槛分别记录。[FAA AC 20-115D §6](https://www.faa.gov/documentLibrary/media/Advisory_Circular/AC_20-115D.pdf#page=3)

## 绑定三份记录

`--for-release` 对 FAA 配置、DO-178C 或 ED-12C 声明及显式等级记录启用门槛。使用 `faa-ac-20-115d`。审查记录、独立批准和独立质量合同均提供 `software_assurance`，下列共同字段必须一致。

- `level` 为已分配的 `A` 至 `E`。
- `claim` 为 `selected_objectives` 或 `all_applicable_objectives`。前者把结论限定在已批准的选定目标。后者还需独立的完整性审查及原文依据。

| 所属输入 | 其余内容 |
|---|---|
| 独立批准的 `software_assurance` | `allocation`、`accepted_plan`、`objective_register`，均指向 `sources` 内受摘要固定的 JSON 原件，允许精确 JSON 指针。另提供 `verification`，从各目标所用的条件 ID 映射到已捕获的精确证据记录。 |
| 独立质量合同的 `software_assurance` | `objective_register_sha256`。从独立批准渠道取得目标登记所在文件的实际字节摘要，核对两个独立输入使用了同一份登记。 |
| 等级分配和计划原件 | 两者均含 `candidate`、`environment`、`level`，分别含 `allocated_by` 或 `accepted_by` 及可定位的 `basis`。计划另含 `allocation` 引用和 `frozen_plan_sha256`。 |
| 目标登记 | JSON 对象含 `candidate`、`environment`、`level`、`claim` 和 `objectives`。以适用目标 ID 为键，逐项目含依据 `basis`、类型 `kind`、已批准的条件 ID 列表 `conditions` 和布尔值 `independent`。 |
| 声明全部适用目标时 | 独立批准增加 `applicability_review`，指向受控原件，含同候选、环境和级别、`complete: true`、`register_sha256`、独立 `reviewer` 及据以确认完整性的 `basis`。源文件和检索定位由有权的审查方核验。 |

等级记录的 `basis`、目标依据及计划引用须能定位到受批准摘要固定的材料。无需将获许可原文披露到公共仓库，可使用项目受控的版本化原文定位索引。修改级别、适用目标或接受计划时，从权威渠道重新批准；配置名或通过报告不能代替批准记录。

## 核对逐条件原件

目标 `kind` 为 `requirements_based`、`mcdc` 或 `other`。Level A 需有要求驱动验证和 MC/DC 目标及证据，MC/DC 须有独立性。其他适用目标及其独立性由项目登记明确。Level E 经独立完整性复核确认无适用目标时，目标登记和验证索引可为空。普通测试包缺 Level A 所需项时无法通过相应放行。[FAA/NASA 等级目标研究](https://www.faa.gov/sites/faa.gov/files/aircraft/air_cert/design_approvals/air_software/TC-17-67.pdf#page=188)

`verification` 所引用的捕获对象含 `condition`、`requirement`、`state`、`objectives[]`、`candidate`、`environment`、`run_id`、`author`、`verifier` 和 `original`。同一条件可支持多个目标，原件指针须列出全部相应的目标 ID。校验器核对与本次正式观察的候选、完整状态和获准运行一致。要求独立时，验证人须与作者和提交人区分。原件路径及 SHA-256 必须列在批准的 `captures`。

- 用 LLVM MC/DC 取证时，设置目标 `method: llvm`。`original` 指向原生摘要，另从该捕获对象的 `vectors` 引用同次原生向量报告。脚本复算已覆盖条件数，核对各判定独立对及向量报告的总条件数。项目负责确认组件、对象代码、工具、运行范围和硬件等其他适用要求。
- 项目已认可其他结构覆盖方法或等价目标信用时，设置 `method: approved_review`，提供受控 `accepted_credit` 并按 `reviewed_evidence` 保留独立审核及实际原件。
- 对风险驱动的交互和连续执行，明确冻结完整状态或有序输入、进程或会话连续性及预期输出，映射到独立质量合同和原始观测。可复算时用既有 `json_fields_equal`。覆盖率达标后仍须核对这些必验条件。

在[正式放行命令](release-quality.md#执行命令)中一并传入批准和质量合同。等级或适用证据缺失即阻断；可信原件证明行为违约时记录实际失败和触发条件。选定目标的通过不扩展到全量适航结论。
