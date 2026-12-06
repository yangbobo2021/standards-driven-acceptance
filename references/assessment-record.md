# 通用审查记录

在用户指定位置写入 UTF-8 JSON 文件 `review/assessment.json`。已有配置专用决定时，保留其格式并从专用决定引用此通用记录。历史收据和审查版本可直接引用，按当前要求复审时另建记录。原始证据可由索引引用。

| 字段 | 内容 |
|---|---|
| `schema_version` | 整数 `2`。 |
| `case_id`、`profile`、`reviewer` | 本次审查标识、本项目选定的一个配置 ID、实际审查者身份。 |
| `scope` | 对象，含 `candidate`（具体对象和版本标识）、`standard`（标准及版本）、`environment`（目标环境）、`claim`（条款及声明边界），均为文本。 |
| `scope_review` | 反查记录，含 `status`（`complete` 或 `incomplete`）、`reason`、原始依据 `sources[]`、`frozen_plan`（引用，缺失时为 `null`）及 `obligations[]`。见下文。 |
| `checks[]` | 每项含 `requirement`（义务 ID）、`status`（`pass`、`fail`、`insufficient_evidence` 或 `not_applicable`）、`evidence[]`（通过或失败时必有原件引用）、`reason`。每个必验或待确认义务都须有检查结论。 |
| `checks[].evidence_sufficiency` | 每个必验项记录 `status`（`sufficient` 或 `insufficient`）、`covered`（已证范围）、`reasoning`（依据、关键覆盖及观察如何支撑结论）、`gaps[]`（未解决且会影响判定的缺口）。必验项给出通过时，状态必须为 `sufficient` 且 `gaps[]` 为空。 |
| `evidence_conflicts[]` | 影响必验结论的证据矛盾，无矛盾时为空数组。每项含发现 `id`、`requirement`、`status`（`open` 或 `closed`）、`supporting[]` 和 `contrary[]` 原件引用、`reason` 及 `closure_evidence[]`。 |
| `retest` | 关闭有原始运行的[行为违约或代码缺陷](#运行类发现的关闭校验)，或有对应配置的[覆盖缺证和迟批](#覆盖缺证和迟批的关闭校验)时填写。 |
| `decision`、`findings[]` | 总体判定及全部阻断项。每项含唯一 `id`、`kind`（阻断判定值）、`category`（归因类别）、`location`（文件字段、轨迹步骤或缺失材料应提供的位置）、`basis`（条款、项目判据或约定）、`observed`、`impact`、`fix`。涉及具体义务时填写 `requirement`。按下文填写 `evidence[]` 或 `attribution`。 |
| `release_scope` | 提交 `pass` 时必填。按[独立批准的义务和关键状态](release-scope.md)逐项引用冻结计划和原观察。 |
| `release_eligibility` | 评估技术放行时填写。总体判定为 `pass` 才能填 `eligible`，其余判定填 `blocked`，包括必需的送审格式不合格。 |
| `release_authorization` | 涉及实际放行时记录授权人、对象、范围、时间及依据。涉及放行但缺少授权凭据时填 `null`。仅作符合性检查时可省略。 |

义务项含唯一 `id`、版本化的 `basis` 引用、`applicability`（`required`、`advisory`、`not_applicable` 或 `unresolved`）、`reason`、`route` 和 `reference`。必验项按本轮计划填 `planned`，按[原件复用记录](evidence-reuse.md#记录复用决定)填 `reused`，均在 `reference` 定位对应记录。无有效计划或复用记录时填 `missing`，检查结论保留证据不足或已证实的失败。建议或不适用且未安排验证时填 `none`，待确认项填 `missing`。两者的 `reference` 均填 `null`。反查范围不完整时记录缺证发现。义务项归属当前声明范围，可据实包含未覆盖的条款。

矛盾关闭时须在 `closure_evidence` 引用解决矛盾的原件，在 `reason` 说明先前观察如何解释、条件有何差异或复验如何覆盖原触发条件。矛盾未关闭时，使用同一发现 ID 在 `findings` 记录，并对相应义务保留失败或证据不足。闭合后的矛盾记录和原件随本轮结论保留。

| 判定 | 给出的条件 |
|---|---|
| `pass` | 声明范围内适用要求及适用的材料约定均满足，证据与候选和范围相符，每个必验项的证据充分性审查通过，并通过独立批准的义务和关键状态校验。 |
| `fail` | 有效证据证实至少一项必验义务违约。 |
| `insufficient_evidence` | 必验义务尚无法判明，例如覆盖、断言或推导存在实质缺口，或缺少有效证据、候选归属或判据。 |
| `invalid_submission` | 有可以定位的材料格式或提交约定违例。 |

同时发现多类问题时全部列出。通用记录按 `fail`、`insufficient_evidence`、`invalid_submission` 的优先顺序汇总，无阻断时为 `pass`。标准规定的证据内容义务本身被证实违约时，用标准判据判断，格式错误也可同时记录。专用决定保留其命名与口径，需可追溯到通用记录。

同一原件可以支持所选标准的多条要求。在每个检查项中引用实际位置并写明证明范围。通用审查 JSON 的格式属于 Skill 约定。专用交付物的格式见所选配置及其引用。

## 失败归因

把已批准预期分别与测试断言和原始观察核对。测试断言错误与代码缺陷可以同时发生，也可能让错误行为显示为通过。两类事实都成立时分开建发现，定位各自的修复和复验动作。测试输出中的失败标志可用于寻找证据。确认代码缺陷须证明受控候选的实际结果违反批准判据，并以诊断、隔离复现或证明将错误归到具体实现。

| `kind` | `category` | 判定和证据 |
|---|---|---|
| `fail` | `test_expectation` | 冻结断言与批准预期不符。用 `attribution.approved`、`attribution.assertion` 重算差异。 |
| `fail` | `test_process` | 已证实违反测试过程义务，例如迟批。用 `evidence[]` 引用实际记录。 |
| `fail` | `behavior_violation` | 原始输出已证实该候选的行为违约，代码、配置或依赖的归因仍待查。填写 `attribution.approved` 和 `attribution.execution`。 |
| `fail` | `code_defect` | 行为违约已证实，且查明是代码问题。还须填写 `attribution.cause`，有效排除会改变归因的测试、环境或配置解释。 |
| `fail` | `other_violation` | 已证实其他义务违约，例如交付渠道缺交。用 `evidence[]` 引用依据。 |
| `insufficient_evidence` | `evidence_gap` | 候选、运行、判据或原始输出等仍无法核实，列明影响和最小补证。用 `evidence[]` 指向已有但不足的原件，或指向要求取得缺失材料的计划或索引。 |
| `invalid_submission` | `submission` | 可定位的送审材料约定违例。用 `evidence[]` 引用原件。 |

`attribution` 中的核心证据使用本地 `文件#/字段` 引用。可以保留原生收据结构，由字段指针选取其中的项目。受控外部原件可通过经核实的本地受控副本取证，保留来源与审批关系。

| 字段 | 校验要求 |
|---|---|
| `approved` | 引用 `scope_review.sources` 中已批准的本地结构化预期。该对象含 `requirement`、`basis`（同该必验义务的依据引用）、`inputs`、`output`（原始输出字段指针）、`expected`。原始输出是 JSON 文本时可加 `output_json_pointer`。以客户或项目批准依据复核抽取值。 |
| `assertion` | 引用测试义务的冻结计划记录 `scope_review.obligations[].reference`。对象含同一 `requirement`、`inputs`、`output`、可选 `output_json_pointer` 及测试 `expected`。校验器检查它与批准预期确有差异。 |
| `execution` | `receipt` 引用原始运行对象。`run_id`、`candidate`、`observation` 为该对象内的指针。运行有可核实身份，候选字段和 `scope.candidate` 一致。若候选使用 SHA-256 且有本地制品，填 `candidate_artifact` 指向收据中的制品相对路径，校验器重算其摘要。`inputs`、`output` 指向同一个已选观察对象的两个直接字段，前者匹配批准触发，后者匹配已批准的输出字段。可用与批准预期一致的 `output_json_pointer` 在原始 JSON 文本内定位值。脚本从原件重算实际输出与预期是否不同。 |
| `cause` | `code` 定位可核实本地源文件及字段或行号，`reason` 说明实现如何产生错误。`witness` 引用不同于原运行收据的本地诊断对象，含同一 `candidate`、`run_id`、`requirement`、`inputs`、`code` 和非空 `evidence[]`。`evidence[]` 引用可复核的诊断、隔离对照或证明。 |

代码归因的校验逐项核对引用、同次运行身份、触发条件、字段和值。审查者核实批准与来源真实性、诊断能否排除竞争解释，以及代码与候选的版本关系。证据不足时补相应原件，能确认行为违约时保留行为违约。复验记录引用初审发现。测试预期修正后可复算仍适用的原件，改动候选后对新候选复验原触发及受影响范围。

## 整改指令的定位

每项整改写清送审根目录内的具体文件、唯一字段或原件位置，以及要执行的动作和完成后的核对条件。补证请求指明应取得的实物、运行、责任人或状态，及补到哪份索引的哪个位置。仅有材料编号、近似文件名、自然语言指代或多处可能匹配时，指令仍待定位，停止自动整改并指出缺哪个定位条件。保留原验收结论和有效原件。

将验证过的原件写入既有 JSON 字段时，可用 [JSON 整改执行器](../scripts/apply_json_repair.py)。仅在审批和证据适用性已经核实后写成结构化指令。原始送审件、补件及历史收据保留原貌，执行器只生成新的送审副本。校验通过后仍按项目判据复审。

| 指令字段 | 内容 |
|---|---|
| `schema_version`、`action` | 整数 `1` 和 `replace`。当前执行契约适用于一个已存在的 JSON 字段。 |
| `target` | 含 `file`（送审根目录内相对路径）、`pointer`（从 JSON 根开始、以 `/` 开头的唯一字段指针）、`sha256`（原文件字节摘要）和 `old_value`（该字段的预期旧值）。 |
| `source` | 含经复核的补件 `file`、`pointer` 和 `sha256`。替换值从这个字段取得。 |
| `output` | 送审根目录内的新 JSON 文件相对路径。已有文件或别名均不可覆盖。 |

以 `/materials/E2/data/target` 为例，执行器逐段解析精确字段。路径、文件摘要或旧值不符即退出并给出具体位置。如果现有 JSON 数值在写副本时会损失精度，也停止自动替换。默认只预检。在项目允许应用这条指令时，按[执行门槛](execution-gate.md)提供独立审批和摘要，增加 `--apply` 生成副本。实际验收仍以复审结果为准。

```sh
python3 scripts/apply_json_repair.py /path/to/submission-root review/repair.json
python3 scripts/apply_json_repair.py /path/to/submission-root review/repair.json --apply \
  --execution-approval /trusted/repair.json --execution-approval-sha256 "$repair_digest"
```

## 校验正式审查包

从 Skill 仓库运行校验器，指定送审根目录和根目录内的审查文件。路径、源码位置及字段错误会逐条输出，退出码非零时修正记录后重跑。对于提交方实际违反的材料约定，在正式审查记录中以 `invalid_submission` 发现定位原因及修正方式。校验通过的记录也可以记载阻断决定。部署流水线使用[完整放行命令](release-quality.md#执行命令)。

```sh
python3 scripts/validate_assessment.py /path/to/submission-root \
  --release-approval /path/to/independent/approval.json --release-approval-sha256 "$approved_digest"
# 查验历史或中间记录结构，输出明确标记未评估技术放行
python3 scripts/validate_assessment.py /path/to/submission-root --record-only
# 仅检查 v1 历史记录的结构及引用
python3 scripts/validate_assessment.py /path/to/archive-root --record review/assessment.json --historical-v1
```

用 `--record` 指定时，记录路径相对于提交根目录。v1 归档检查会明确标注归因未校验。用旧证据作当前决定时，按本规约独立核对原件后另写 v2 记录，将有根据的旧记录作为引用。正式通过需要从独立批准渠道取得文件和摘要，见[放行门槛](release-scope.md)。

原件引用可用送审根目录内的相对文件路径，可附 `#L12`、`#L12-L15` 或 JSON 字段指针 `#/records/0`。外部原件使用 HTTP(S) 链接，或用本地索引定位受控系统记录。脚本检查本地文件及指定位置、外部链接结构、义务与检查的关联、发现及总体判定的一致性。审查者核实外部记录可访问且归属正确，并判断原件是否能证明有关义务。实际授权如有，按授权凭据填写对象字段 `authorizer`、`candidate`、`scope`、`at`、`basis`（原件引用）。技术门槛单独判断。

## 复验与关闭

首次审查给阻断项稳定 ID 或可核实的固定定位。复审时保留初审和历轮决定的独立版本，按当前候选写新决定。按[复用约定](evidence-reuse.md)选择核对材料、复算原始观察、补证或新执行。使用 `review/retest.md` 或等价的缺陷记录、审查记录及其引用作为逐项复验索引，记录以下内容。

| 关联 | 应填写的信息 |
|---|---|
| 初审缺口 | 初审决定的文件及版本或摘要、发现项 ID 或固定定位、判定依据、原候选及范围。 |
| 修复、补证或替代 | 变更内容及原件定位，当前候选和环境。记录变化的对象、受影响项及回归范围。补原运行的记录时，按[补件绑定规则](evidence-reuse.md#补件绑定原运行)核对实际候选、运行和相关身份。复用先前证据时说明它对当前义务为何仍有效。 |
| 有效复核或复验 | 引用相应的冻结计划和实际证据索引，区分原运行和新增执行，注明原件位置、适用判据及核对结果。判据有授权变更时保留新旧依据及影响，并按新判据验证。 |
| 审查结论 | 逐项记录 `closed` 或 `open`、审查人及理由。初审发现不成立时引用足以推翻原判定的核实证据。当前决定回链复验索引，并按所有当前必验项重新判断技术门槛。 |

关闭须由实际观察或其他适用的有效证据解决相应缺口。修复记录和结果汇总可用于导航，仍需定位证据。复验未完成或影响范围仍待查明时，将相关项保留为 `open`。初审结论继续作为历史记录。

### 运行类发现的关闭校验

用当前正式记录的 `retest` 关联有原始运行的行为违约或代码缺陷。审查者选定原始 `assessment.json` 和经批准的复验计划。用初审文件调用校验器，即使当前记录遗漏 `retest` 也会报错。初审中的这两类发现须全部在记录中保留各自状态。

```sh
python3 scripts/validate_assessment.py /path/to/submission-root \
  --record review/assessment.json --retest-for review/initial-assessment.json \
  --release-approval /path/to/independent/approval.json --release-approval-sha256 "$approved_digest"
```

| 位置 | 结构与核对条件 |
|---|---|
| `retest` | `prior` 为同一初审文件的相对路径。`findings[]` 每项含初审 `id`、`status`、`plan`、`diagnosis` 及 `runs`。开放项的检查仍为失败或缺证，`diagnosis` 可以留待补录。关闭项须有通过检查及完整的诊断和复验。 |
| `plan` | 引用已批准并列入 `scope_review.sources` 的本地 JSON 对象。含 `finding_id`、`target`、`original_target`（初审运行对象内的目标指针）、`fixed_candidate`、`diagnostic_supplements[]`、`retest_supplements[]`、`versions`、`scenarios`。`versions` 按材料名称映射到批准制品或配置的 SHA-256，包括需固定的依赖。`scenarios` 每项含 `inputs`、`expected`，其中 `original` 必须与初审批准的原触发和输出一致。 |
| `diagnosis`、`runs.<场景>` | 各含 `execution` 和 `supplements`。`execution` 沿用[原始运行定位格式](#失败归因)，另加运行对象内的 `target`、`verifier` 指针。诊断使用原候选并能复现原错误，可以取自初审运行或新的有追踪复现。复验使用新执行、修复候选和批准的场景。 |
| `supplements` | 材料名称映射到本地 JSON 对象引用。每个对象含 `kind`、`payload`、`binding`。`binding` 含 `run_id`、`candidate`、`target`、`verifier`、`receipt`（原运行对象引用）、`observation`（运行对象内的原观察指针）和 `receipt_sha256`（收据文件字节摘要）。按版本控制的材料在 `payload` 中提供 `artifact`（本地相对路径）和 `sha256`。 |

校验器逐件比较绑定字段，核实原触发及其他批准场景的新运行，从原件重算输出并核对版本摘要。同一个制品修部署配置时，至少一项有前后证据的配置或组件摘要必须不同。归因可以随着补证完善，验收仍按新运行的实际结果决定是否关闭。审查者继续核实冻结计划的批准依据、原件真实性、诊断充分性及受影响场景是否选全。

### 覆盖缺证和迟批的关闭校验

同样用 `--retest-for` 指定初审，使校验器强制要求关闭记录。`retest.findings[]` 的 `id` 指向初审发现，`status` 为 `open` 或 `closed`，`plan` 引用已经批准、列入 `scope_review.sources` 的本地 JSON 对象。两种路径的计划均含 `finding_id`、`candidate`、`target`。开放项仍须阻断。关闭时提供与适用路径匹配的原件。审批、条件映射和适用范围由审查者核实来源及批准后冻结。

| 路径 | 结构与核对条件 |
|---|---|
| **NASA 原始向量和映射补证** | `method` 为 `nasa_mcdc`。`plan` 增列 `initial_summary`（初审证据中标记向量表或映射缺失的摘要）、`component`、批准的完整 `receipt` 及 `receipt_sha256`、`condition_source`（源条件引用）、`conditions`（条件编号到零起算的 `input` 和布尔 `inverted`）。`coverage` 含 `receipt`、原始 LLVM 文本 `table` 路径和 `mapping` 本地 JSON 引用。映射对象含同一 `receipt`、`receipt_sha256`、`report_sha256` 和 `vectors`（工具编号到实际二进制输入串数组）。完整收据保留实际开始时间、候选、目标、组件、`report_sha256`、`complete_for_submitted_campaign` 和 `runs[]` 的原始输入、决策及输出。校验器对现行单决策 LLVM 格式复算编号和独立影响对。早期少采运行保留其原始覆盖结果。 |
| **FAA 迟批后重新验证** | `method` 为 `faa_reapproval`。`plan` 增列 `initial_plan`、`initial_run`、`roles`（均引用初审原件）、`author`、已批准的可执行制品 `artifact` 和 `affected`（原受影响用例 ID 到 `inputs` 与 `expected`）。`campaign` 含 `approval`、`freeze`、`execution` 三份本地证据引用。批准记录含 `at`、候选、目标、作者、验证者、`tests`（用例 ID 到预期）；冻结记录含 `at` 和 `approval_sha256`；新执行含 `started_at`、候选、目标、作者、验证者、`command`（制品相对路径）、`freeze_sha256` 和 `observations`。各观察记录实际输入、`stdout`、`returncode`、`started_at`、`finished_at`。两种关联摘要均按 JSON 对象键排序、去空白、UTF-8 字节计算 SHA-256。所有时刻带时区。原迟批仍保留，批准须早于冻结，新执行须晚于冻结并覆盖全部受影响用例。 |

FAA 的批准范围还应包含原执行中漏掉的适用用例。校验器以原受影响执行的输入作最低核对范围，并核对批准计划中的所有用例均实际执行。

NASA 覆盖关闭继续引用初审摘要及其原候选，作为缺证来源。修复改变候选摘要时，在本轮批准计划中选定修复候选的完整运行。校验器核对运行候选等于本轮 `scope.candidate`，并核对原始向量表和编号映射同属该完整运行。历史候选的覆盖证据仍可供追溯。若初审还记有代码缺陷，按其独立关闭记录核对新候选的原触发复验。
