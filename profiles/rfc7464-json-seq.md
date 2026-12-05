# RFC 7464 · JSON Text Sequences

配置 ID 为 `rfc7464-json-seq`。用于明确要求提供 JSON Text Sequences 的交付件。依据 [RFC 7464 §2.2](https://www.rfc-editor.org/rfc/rfc7464.html#section-2.2) 和 [§4](https://www.rfc-editor.org/rfc/rfc7464.html#section-4)。

## 专用交付物

| 来源 | 专用交付物与判据 |
|---|---|
| §2.2 | 获取实际交付的原始 UTF-8 序列。每项必须以 ASCII RS 0x1E 开头，接着完整 JSON 文本，以 ASCII LF 0x0A 结束。 |
| §4 | 对 HTTP 类型有要求时，实际响应使用 `application/json-seq`。核对响应关联到本次的消费者和候选。 |
| §2.1、§2.3 | 解析器可以跳过部分错误以继续读取。必须审查证据中的警告、解码数量及预期对象。进程正常退出只代表工具状态。 |

用原始文件或 HTTP 内容执行字节级检查。对无 RS、错误结尾或损坏 JSON 的条目给出可定位的字节、记录和修复方法。若项目还承诺两种表示具有同样的数据，用项目判据独立检查数据完整性。

## 生成与留存

1. 从项目确认输入的 JSON 记录和消费者渠道。使用支持 RFC 7464 的项目序列化器输出 UTF-8 字节，为每条 JSON 文本写入 RS 前缀和 LF 结尾。
2. 获取实际交付的文件或消费者 HTTP 响应体，保留原始字节。适用时记录实际 `Content-Type`、交付路径和候选身份。
3. 独立检查记录边界并逐条解析，按项目的预期清单复核记录数和内容。保存解析诊断和相关字节位置。
