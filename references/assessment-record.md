# 通用审查记录

在用户指定位置写入 `review/assessment.json`，UTF-8 JSON。配置可指定兼容格式并给出判定映射。原始证据可保留原来的目录、格式和系统链接，由索引引用。原始材料与审查意见分别保留。

| 字段 | 内容 |
|---|---|
| `case_id`、`profile`、`reviewer` | 本次审查标识、本项目选定的一个配置 ID、实际审查者身份。 |
| `scope` | 具体对象及版本标识、标准条款或等级、环境与范围，标明会改变声明含义的限制。 |
| `checks[]` | 每项含 `requirement`（版本化条款或项目判据）、`status`（`pass`、`fail`、`insufficient_evidence` 或 `not_applicable`）、`evidence`（可定位的引用，对缺项可为空）、`reason`。材料错误通过发现项记录。不适用须有理由。 |
| `checks[].evidence_sufficiency` | 每个必验项记录 `status`（`sufficient` 或 `insufficient`）、`covered`（已证范围）、`reasoning`（依据、关键覆盖及观察如何支撑结论）、`gaps[]`（未解决且会影响判定的缺口）。必验项给出通过时，状态必须为 `sufficient` 且 `gaps[]` 为空。 |
| `decision`、`findings[]` | 总体判定及全部阻断项。每项含 `kind`（使用对应的阻断判定值）、`location`（文件字段、轨迹步骤或缺失材料应提供的位置）、`basis`（条款、项目判据或约定）、`observed`、`impact`、`fix`（补哪份材料、改什么、怎样复核）。 |
| `release_eligibility` | 评估放行技术门槛时填写 `eligible` 或 `blocked`。依据项目已确认的必验范围联立判定。任一必验项违约或尚不可判明时阻断。建议项按适用依据处理。 |
| `release_authorization` | 涉及实际放行时记录授权人、对象、范围、时间及依据。涉及放行但缺少授权凭据时填 `null`。仅作符合性检查时可省略。 |

| 判定 | 给出的条件 |
|---|---|
| `pass` | 声明范围内适用要求及适用的材料约定均满足，证据与候选和范围相符，且每个必验项的证据充分性审查通过。 |
| `fail` | 有效证据证实至少一项必验义务违约。 |
| `insufficient_evidence` | 必验义务尚无法判明，例如覆盖、断言或推导存在实质缺口，或缺少有效证据、候选归属或判据。 |
| `invalid_submission` | 有可以定位的材料格式或提交约定违例。 |

同时发现多类问题时全部列出。配置没有约定优先级时，采用 `fail`、`insufficient_evidence`、`invalid_submission` 的顺序。标准规定的证据内容义务本身被证实违约时，用标准判据判断，格式错误也可同时记录。

同一原件可以支持所选标准的多条要求。在每个检查项中引用实际位置并写明证明范围。通用审查 JSON 的格式属于 Skill 约定。专用交付物的格式见所选配置及其引用。
