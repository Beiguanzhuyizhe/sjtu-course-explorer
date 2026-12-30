# 本机接口的合成样例

下表展示最小请求和响应片段，便于核对网页客户端与 Python 服务间的数据形状。各行独立。用 `T` 代指 `2026-2027-2`，用 `G` 代指 `(2026-2027-2)-GE01-01`。省略响应中与示例无关的字段与时间戳。所有操作都应在新建的临时工作区使用。`clear` 与 `reset` 会删除数据。

| 接口 | 查询参数与请求体样例 | 响应样例 |
| --- | --- | --- |
| GET /api/status | 无 | `{"version":0,"job":{"running":false}}` |
| POST /api/connect | `{}` | `{"opening":true}` |
| POST /api/disconnect | `forget=false`，`{}` | `{"opened":false}` |
| POST /api/sync | `{"term":"T","kinds":["general"],"mode":"numbers"}` | `{"running":true,"term":"T"}` |
| POST /api/cancel | `{}` | `{"running":false}` |
| GET /api/state | `term=T` | `{"term":"T","plans":[],"pending":[],"version":1}` |
| GET /api/courses | `term=T&kind=general&version=1` | `[{"row":{"section":"G"},"planned":false}]` |
| POST /api/detail | `term=T`，`{"kind":"general","section":"G"}` | `{"listings":[],"digest":{"known":0},"reference":[]}` |
| POST /api/reviews | `term=T&force=false`，`{"kind":"general","section":"G"}` | `{"digest":{"known":3},"listings":[{"id":1}]}` |
| POST /api/summary | `term=T`，`{"kind":"general","section":"G"}` | `{"digest":{"summary":["合成样例"]}}` |
| POST /api/key | `{"key":""}` | `{"enabled":false}` |
| POST /api/interests | `term=T`，`{"kind":"general","text":"设计","assist":false}` | `{"interests":{"text":"设计"},"notice":""}` |
| POST /api/plan | `term=T`，`{"kind":"general","section":"G","enabled":true,"version":1}` | `{"plans":[{"section":"G"}],"pending":[]}` |
| POST /api/schedule/pdf | 上传 PDF 原始字节 | `{"term":"T","entries":[],"warnings":[]}` |
| POST /api/schedule | `term=T`，`{"term":"T","entries":[]}` | `{"profile":{"schedule":{"entries":[]}}}` |
| POST /api/import | `term=T&kind=general&ext=csv&preview=true`，上传 CSV 原始字节 | `{"before":2,"after":1,"confirm":true,"removed":["G"]}` |
| POST /api/export | `term=T&kind=general`，`{"sections":["G"],"version":1}` | 带 UTF-8 BOM 的 32 列 CSV |
| POST /api/clear | `term=T`，`{}` | `{"term":"T","tables":{}}` |
| POST /api/reset | `{}` | `{"cleared":true}` |

连接、同步、点评和模型相关行只说明返回结构。自动化测试使用合成响应。导入确认、版本冲突和取消见[开发与测试](development.md)。完整 CSV 表头见[契约样本](../tests/fixtures/contracts.json)。
