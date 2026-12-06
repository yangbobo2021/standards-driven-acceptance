# 独立质量合同与部署快照

正式放行依次核对现行审查记录及独立批准范围、独立质量合同及原始观测、实际要启动的制品和配置。FAA 范围同时核对[软件等级与适用目标原件](assurance-level.md)。审批方另行取得质量合同、审批快照以及各自的文件 SHA-256。两份文件须独立提供，均在送审根目录外。不要从送审包重新生成合同或用本轮测试汇总填入期望。合同依据原始项目承诺冻结，批准放宽或删去机器断言不能改写该合同。身份和审批权限由项目可信渠道核实。

## 质量合同与原始证据

合同是 UTF-8 JSON，含整数 `schema_version: 1`、`contract_ref`、`profile`、`scope`、`conditions` 和 `deployment`。`profile`、`scope` 必须与审批及正式审查一致。`conditions` 以条件 ID 为键，完整对应独立批准的条件，逐项含 `requirement`、完整状态对象 `state`、`method` 及下列判据。

| 方法 | 独立判据与复算 |
|---|---|
| `nearest_rank_p95_http` | 合同含整数 `sample_count`、`max_p95_ms` 和 `http_status`。原始抓取含 `samples[]`，每项有整数 `elapsed_ns`、`status`。校验器核对采样数、逐次 HTTP 状态并从时长计算最近秩 p95。冻结的直接断言须包含 `within_budget: true`、`all_http_succeeded: true` 和不宽于合同的 `max_p95_ms`。更严格的批准阈值也须满足。 |
| `json_fields_equal` | 合同的 `fields` 指定应检查的完整 JSON 值。冻结的直接断言 `expected` 须保留每项要求，原始抓取的 `values` 从实际结果读取。脚本逐项比较，包括批准时另外增加的断言。业务持久化、金额和重复记录等可直接核验的观察应使用实际读取结果。 |
| `model_traces` | 从[独立批准的测试模型](model-coverage.md)重新派生覆盖项，按原始输入、会话、顺序及输出核对。计划和合同都须绑定同一模型。 |
| `reviewed_evidence` | 适用于需要解释的证据。合同含 `criterion`，与原批准标准一致。继续按正式审查约定核对独立复核结论及其原件。可以机械复算的条件采用对应复算方法。 |

对可复算条件，独立审批另加 `quality_evidence`，按条件 ID 指向 `captures` 内的原始抓取文件和精确 JSON 指针。原始对象还含 `id`、`requirement`、`state`、`run_id`、`candidate`、`environment`。必须与正式观察的同一次已批准运行对应。复算从独立批准所绑定的原始数据开始，测试通过标志和投影后的观测仅供审核定位。要求或状态不一致、原始证据缺失或错绑、合同判据没有进入计划、原始数据不达标均阻断。可信原件证明实际质量违约时按正式审查记录保留失败依据。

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
