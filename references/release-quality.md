# 独立质量合同与部署快照

正式放行依次核对现行审查记录、独立批准范围和[逐条件的获准运行](release-scope.md#每个放行条件的运行绑定)，再复算独立质量合同及原始观测，最后核对实际要启动的制品和配置。FAA 范围同时核对[软件等级与适用目标原件](assurance-level.md)。审批方另行取得质量合同、审批快照以及各自的文件 SHA-256。两份文件须独立提供，均在送审根目录外。不要从送审包重新生成合同或用本轮测试汇总填入期望。合同依据原始项目承诺冻结，批准放宽或删去机器断言不能改写该合同。身份和审批权限由项目可信渠道核实。

## 质量合同与原始证据

合同是 UTF-8 JSON，含整数 `schema_version: 1`、`contract_ref`、`profile`、`scope`、`conditions` 和 `deployment`。`profile`、`scope` 必须与审批及正式审查一致。`conditions` 以条件 ID 为键，完整对应独立批准的条件，逐项含 `requirement`、完整状态对象 `state`、`method` 及下列判据。

| 方法 | 独立判据与复算 |
|---|---|
| `nearest_rank_p95_http` | 合同含整数 `sample_count`、`max_p95_ms` 和 `http_status`。原始抓取含 `samples[]`，每项有整数 `elapsed_ns`、`status`。校验器核对采样数、逐次 HTTP 状态并从时长计算最近秩 p95。冻结的直接断言须包含 `within_budget: true`、`all_http_succeeded: true` 和不宽于合同的 `max_p95_ms`。更严格的批准阈值也须满足。 |
| `json_fields_equal` | 合同的 `fields` 指定应检查的完整 JSON 值。冻结的直接断言 `expected` 须保留每项要求，原始抓取的 `values` 从实际结果读取。脚本逐项比较，包括批准时另外增加的断言。业务持久化、金额和重复记录等可直接核验的观察应使用实际读取结果。 |
| `artifact_sha256` | 合同含批准的 `filename`、`sha256`。冻结断言含相同字段。采集对象的 `artifact` 指向该次运行实际产出的文件。校验器核对原始文件名及字节，例如浏览器实际下载的回执。 |
| `raw_json_equal` | 合同含命名的观察 `source` 和 `pointers`。每个键是相对于原件对象 `data` 的精确 JSON 指针，对应批准的值。冻结的 `expected` 与 `pointers` 一致。核对的内容可包括实际账本行、同一业务会话及关键输入。 |
| `model_traces` | 从[独立批准的测试模型](model-coverage.md)重新派生覆盖项，按原始输入、会话、顺序及输出核对。计划和合同都须绑定同一模型。 |
| `reviewed_evidence` | 适用于需要解释的证据。合同含 `criterion`，与原批准标准一致。继续按正式审查约定核对独立复核结论及其原件。可以机械复算的条件采用对应复算方法。 |

对可复算条件，独立审批另加 `quality_evidence`，按条件 ID 指向 `captures` 内的原始抓取文件和精确 JSON 指针。原始对象还含 `id`、`requirement`、`state`、`run_id`、`candidate`、`environment`。必须与正式观察的同一次已批准运行对应。可核验的跨候选复用由[逐条件独立授权](evidence-reuse.md#正式放行的跨候选复用)确认原运行所属候选，照常复算其原始数据并核对当前部署。复算从独立批准所绑定的原始数据开始，测试通过标志和投影后的观测仅供审核定位。要求或状态不一致、原始证据缺失或错绑、合同判据没有进入计划、原始数据不达标均阻断。可信原件证明实际质量违约时按正式审查记录保留失败依据。

### 实际观察的冻结与索引

冻结前从项目承诺确认成功必须具备的实物或可独立核实的业务结果。为实际下载采用文件字节，为实际持久化采用对账本的直接读取。事件触发标志和 HTTP 成功响应分别保留其观察范围。计划检查结果须能区分这些信号全绿但业务结果缺失的情况。项目采集工具必须能取得承诺所需的原件，并记录该原件与本轮候选、环境和运行的对应关系。

对 `artifact_sha256`、`raw_json_equal` 和带 `load` 的 `nearest_rank_p95_http`，独立批准的条件和冻结计划都须有 `observation` 对象，含 `method` 和 `source`。文件字节用 `file_bytes`，负荷原件用 `http_request_timing`，结构化原件采用合同中的命名来源，例如 `database_readback`。实际采集对象中的 `source` 须相符。文件字节从本轮独立采集目录取得，再绑定到产出运行。

这三类条件须在审查项的 `evidence` 列出 `quality_evidence` 指向的精确原件指针。该原件和直接观察收据各有文件及摘要。文件字节条件同时列出实际产出的文件路径，且文件本身进入 `captures`。数据及产物来源由可信采集方判断，脚本按已核验的原件重算。

并行性能门槛在合同及冻结断言的 `load` 记录 `workers`、`min_concurrency` 和生效 `configuration`。采集对象的 `workload` 记录实际 `workers` 和 `configuration`。`samples[]` 每项增加同一时钟域的 `start_ns` 与 `end_ns`。校验器从时间区间复算峰值并发，并核对生效配置、状态、耗时和 p95。

## 部署快照

合同的 `deployment` 含 `artifacts`、`configurations` 两张表，键为拟启动目录中的相对文件路径，值为审查过的文件字节 SHA-256。可选 `executables[]` 指定需执行权限的制品。目录中的实际文件集合须与两表合并后完全一致。制品或配置换版后须重新审核对应范围。

校验器对复制流重算摘要，所有文件相符才发布新的 `<verified-deployment>/payload`。已有输出目录会被拒绝。启动器必须使用该路径中的同一份字节，运行数据写入其他位置。审批与命令输出路径由可信的发布流水线控制。环境变量、挂载配置、远端依赖或容器镜像等也能改变生效行为；调用方需在实际部署配置或受控启动制品内固定这些输入。运行时的远端资源由相应部署适配器核验。

## 执行命令

```sh
python3 scripts/validate_assessment.py /path/to/submission --for-release \
  --release-approval /trusted/approval.json --release-approval-sha256 "$approved_digest" \
  --quality-contract /trusted/quality.json --quality-contract-sha256 "$quality_digest" \
  --deployment-input /path/to/actual-launch-inputs \
  --verified-deployment /trusted/activation/new-release
```

仅在命令成功、将要启动已验证快照且取得实际授权时激活发布。复验需要时并用 `--retest-for`。不带 `--for-release` 的技术记录检查会标明未完成最终放行检查；`--record-only` 仅检查记录结构和引用。合同本身的适用性、真实采集和部署授权仍由独立项目流程保证。
