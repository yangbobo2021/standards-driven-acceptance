# 通用审查记录

在用户指定位置写入 `review/assessment.json`，UTF-8 JSON。配置可指定兼容格式并给出判定映射。原始证据可保留原来的目录、格式和系统链接，由索引引用。原始材料与审查意见分别保留。

| 字段 | 内容 |
|---|---|
| `case_id`、`profile`、`reviewer` | 本次审查标识、配置 ID 或列表、实际审查者身份。 |
| `scope` | 具体对象及版本标识、标准条款或等级、环境与范围，标明会改变声明含义的限制。 |
| `checks[]` | 每项含 `requirement`（版本化条款或项目判据）、`status`（`pass`、`fail`、`insufficient_evidence` 或 `not_applicable`）、`evidence`（可定位的引用，对缺项可为空）、`reason`。材料错误通过发现项记录。不适用须有理由。 |
| `decision`、`findings[]` | 总体判定及全部阻断项。每项含 `kind`（使用对应的阻断判定值）、`location`（文件字段、轨迹步骤或缺失材料应提供的位置）、`basis`（条款、项目判据或约定）、`observed`、`impact`、`fix`（补哪份材料、改什么、怎样复核）。 |
| `release_eligibility` | 评估放行技术门槛时填写 `eligible` 或 `blocked`。依据项目已确认的必验范围联立判定。任一必验项违约或尚不可判明时阻断。建议项按适用依据处理。 |
| `release_authorization` | 涉及实际放行时记录授权人、对象、范围、时间及依据。涉及放行但缺少授权凭据时填 `null`。仅作符合性检查时可省略。 |

| 判定 | 给出的条件 |
|---|---|
| `pass` | 声明范围内适用要求及适用的材料约定均满足，证据与候选和范围相符。 |
| `fail` | 有效证据证实至少一项必验义务违约。 |
| `insufficient_evidence` | 必验义务尚无法判明，例如缺少有效证据、无法确认归属或缺少有效判据。 |
| `invalid_submission` | 有可以定位的材料格式或提交约定违例。 |

同时发现多类问题时全部列出。配置没有约定优先级时，采用 `fail`、`insufficient_evidence`、`invalid_submission` 的顺序。标准规定的证据内容义务本身被证实违约时，用标准判据判断，格式错误也可同时记录。


## 多标准联合审查

按候选版本组织交付原件、证据索引和审查记录。每项条款记录其标准版本、实际对象、判据和证据定位。引用同一证据时分别写清它证明该条款的哪一部分，同时核对候选、状态、适用范围与归属。各条款仍需各自的内容验证。

确定项目的技术放行必验项及跨标准依赖。某条证据缺失时检查哪些条款依赖它，继续判断仍有独立有效证据的条款。分开记录证据缺口、已证实的交付物缺失和实际授权。保留有依据的分项结果，整体判定和技术放行状态各自可复核。


发现多标准要求差异时，可加 `requirement_interactions[]`。每项记录 `requirements`（双方版本化条款）、`binding`（接收方、适用条件、交付对象）、`status`（`compatible`、`not_jointly_applicable`、`scope_unresolved` 或 `incompatible`）、`evidence` 和 `action`。同时按[适用性与冲突规约](requirement-conflicts.md)记录必验项的阻断或放行依据。有已证实的范围冲突时，即使单项格式分别通过，整体仍可判 `fail`。
