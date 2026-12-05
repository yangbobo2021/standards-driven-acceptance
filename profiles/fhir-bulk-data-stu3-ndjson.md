# HL7 FHIR Bulk Data Access STU3 · NDJSON 交付

配置 ID 为 `fhir-bulk-data-stu3-ndjson`。范围为 [Bulk Data Output File Request](https://hl7.org/fhir/uv/bulkdata/STU3/en/export.html#bulk-data-output-file-request) 的输出交付及 [NDJSON 序列化 §3.1](https://github.com/ndjson/ndjson-spec#31-serialization)。完整的 Bulk Data 实现符合性另核查其他义务。

## 专用交付物

| 来源 | 专用交付物与判据 |
|---|---|
| HL7 Bulk Data Output File Request | 在约定的输出 URL 获取 NDJSON。用实际 HTTP 200 和 `application/fhir+ndjson` 响应验证交付及媒体类型。 |
| NDJSON §3.1 | 解析 UTF-8 原始响应字节。每条完整 JSON 文本处于一行，以 LF 结尾，允许 CRLF。JSON 文本内不得有未经转义的控制字节，例如前导 RS 0x1E。 |
| 选定的输出组织要求 | 按适用导出参数核对资源组织方式。项目数据核对、资源字段与业务语义按相应声明单列。 |

FHIR 服务可支持其他请求输出格式。先确认本次是 NDJSON 导出还是独立格式的交付，以及哪一个消费者实际接收该响应。记录原始响应、类型、候选标识、错误的行或字节位置。检查严格序列化，工具的解析容错不改变 NDJSON 约定。

## 生成与留存

1. 通过项目正常的 FHIR 批量导出流程请求 NDJSON，按本次范围和导出参数获取输出文件 URL。对于只审查已生成文件的任务，使用可核实归属的状态响应和输出 URL。
2. 从指定 URL 保存实际响应体、状态和 `Content-Type`。保留原始字节或其可核实的受控引用、候选标识及适用导出参数。
3. 以 UTF-8 按 LF 拆分并逐行解析 JSON，按适用参数核对资源组织和项目数据要求。问题定位到真实交付 URL、行号或字节偏移。

## 证据充分性判定

以本次声明的导出参数及输出组织要求确定覆盖范围，将实际输出 URL、响应和原始字节关联到候选。逐行核对所需媒体类型、格式和适用资源组织。涉及记录完整性或业务结果时，再与可信预期基线逐项对照。下载成功或样例记录可读仅覆盖对应的观察，范围内的遗漏仍须补证。
