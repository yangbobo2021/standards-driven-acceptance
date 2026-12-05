# EPUB Accessibility 1.1 · 可发现性元数据

配置 ID 为 `epub-a11y-1.1-discoverability`。适用于 EPUB 成品的可发现性审查，覆盖 [EPUB Accessibility 1.1 §2.2–2.3](https://www.w3.org/TR/2024/REC-epub-a11y-11-20241017/#sec-discovery)。§3 可访问出版物及等级声明需要另外核查。

## 专用交付物

| 来源 | 交付物、格式与位置 | 质量判据 |
|---|---|---|
| §2.2，必需 | 最终交付的 `.epub`。读取 ZIP 内 `META-INF/container.xml` 指向的 EPUB Package Document，核对其 `metadata` 的 Schema.org `accessMode`、`accessibilityFeature` 和 `accessibilityHazard`。 | 三项均在该成品包内存在，按适用的 EPUB 版本正确表达。字段内容与正文、导航、媒体及已知风险相符。 |
| §2.2，建议 | 包内 `accessibilitySummary`、`accessModeSufficient`。 | 记录建议项及采用情况。项目若将其中一项定为必验，另列项目依据。 |
| §2.3，链接记录 | 可在 OPF 中链接其他书目记录，记录可位于 ZIP 内或外部。 | 可供渠道使用。必需字段若只出现在链接记录中，实际 OPF 的义务仍未满足。 |

从消费者取得的 EPUB 或经候选指纹绑定的成品副本打开 ZIP。定位实际 OPF 后解析 XML，核对正文、目录和适用的媒体内容。独立的校验报告、截图或书目数据可佐证；报告格式属于项目或工具约定。

成品可核验且欠缺必需字段、字段放错位置或内容被证实不符时判 `fail`。只有外部摘要而未取得成品、来源无法确认时判 `insufficient_evidence`。反馈给出 EPUB 路径、内部 OPF、缺少或不符的属性、期望内容及复验步骤。

## 生成与留存

1. 出版人员依据正文、目录、媒体和已知风险确定元数据值。使用项目的 EPUB 制作工具或包文档源文件写入 Package Document。在 EPUB 3 交付中，使用 OPF `metadata` 下的 `meta` 元素和 Schema.org 属性，例如 `property="schema:accessMode"`。其他 EPUB 版本按其表达方式处理。
2. 使用项目工具重新导出 `.epub`，将发布渠道的实际成品或可验证等价的副本作为交付物。建议字段和外部目录记录按适用约定维护。
3. 从最终包的 `META-INF/container.xml` 定位 Package Document，解析其 XML，核对必需属性和内容。保留成品路径或摘要、包内文档路径及解析或人工核对记录。

## 证据充分性判定

先从实际 EPUB 的容器索引定位生效的包文档，再按项目范围核对必须的元数据位置、字段和真实出版内容。字段存在后仍需检查其值是否与正文、导航和媒体风险相符。外部目录、摘要或链接元数据不能补足包文档的强制字段。仅有汇总报告且无法定位成品或字段时保留缺证。
