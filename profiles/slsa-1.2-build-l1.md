# SLSA v1.2 Build L1 配置

配置 ID 为 `slsa-1.2-build-l1`。对象是特定交付产物和它的来源声明。依据 [SLSA v1.2 Build: Requirements for producing artifacts](https://slsa.dev/spec/v1.2/build-requirements) 的 Producer 与 Provenance Exists 要求。核对实际生产者、构建平台及使用生态，并在记录中写明覆盖的义务。完整等级声明还须核对标准列出的所有适用要求，包括通用安全实践；本配置的产物及来源检查本身只支持已审查义务。

## 专用交付物

| 来源 | 交付物、格式与位置 | 质量判据 |
|---|---|---|
| Producer · Distribute provenance | 与实际发布产物配套、消费者可取得的来源声明。位置由发布渠道或包生态确定。 | 使用消费者视图或等效分发证据确认可取得，核对发布者标明的包与声明关系。 |
| Provenance Exists | 构建生成的来源声明与实际交付件。可用 in-toto Statement、SLSA Build Provenance 或生态认可且符合标准的等效格式。 | 获取实际发布件并重算摘要，核对声明 subject，另核对构建描述。 |

构建日志及消费者视图是审查证据。审查记录可引用这些原件。

| 检查项及依据 | 审查方法 |
|---|---|
| Producer，平台与流程 | 从构建配置、流水线记录或观察到的构建确认所用平台和实际流程。确认构建以一致方式产生包和来源记录。生态要求维护额外配置时核对该配置。 |
| Provenance Exists，产生及描述 | 核查构建过程生成了描述该产物来源的记录。确认其中有用于说明如何构建的信息，如构建平台、过程和适用的顶层输入。L1 按原文的尽力提供原则处理可省略字段。来源声明文件的存在本身无法证明构建过程生成了它。 |
| Provenance Exists，产物识别 | 使用实际产物字节重新计算候选摘要，在声明输出中定位同一产物并逐字比对摘要。名称相同不能证明是同一产物。 |
| Producer，分发 | 核对消费者是否能按已有交付途径获得与产物配套的声明。可用下载记录、版本发布目录或生态的来源接口等实际证据。仅评审方没有收到声明时，先标为缺证。若证实实际交付未分发声明，则记录标准义务违约。 |

可使用生态或消费者接受的格式。选择 [SLSA Build Provenance](https://slsa.dev/spec/v1.2/build-provenance) 与 [in-toto Statement v1](https://github.com/in-toto/attestation/blob/main/spec/v1/statement.md) 时，核对 Statement 的 `_type`、`predicateType`、`subject` 名称和摘要以及 `predicate` 内容。定位 `buildDefinition.buildType`、`externalParameters`、`runDetails.builder.id` 或按规范说明 L1 可省略的字段和等效说明。其他格式按原文核对信息等价和生态或消费者接受情况。L1 的检查不要求数字签名、托管构建平台或构建隔离。客户追加要求与 SLSA 的 L1 义务分别列明。

明确配套的交付产物和声明绑定失败时，按 Provenance Exists 阻断。若无法确定该声明是否属于本次审查对象，保留缺证。反馈定位到实际路径与声明条目，记录计算值和声明值，要求从正确候选的构建输出重新取得匹配的原件。

审查已经发生的外部构建时，将该次流水线执行记录或其他可核实的等效记录绑定到产物及声明。确定性重建可佐证配方和字节的对应关系，不能单独证明历史构建。受控验收可直接观察本次构建及输出，保留执行身份、运行条件和输出引用。实际分发需要单独的消费者视图或可核实等效证据。
