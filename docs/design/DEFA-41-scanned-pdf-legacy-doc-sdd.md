# DEFA-41 扫描 PDF OCR 与旧版 Word 摄取 SDD

版本 v0.1 · 2026-12-28 · 状态为待独立 SDD 审核。

本轮只提交设计。本文中的新增配置、模块、测试和部署命令均为待实施契约，当前代码尚未提供这些能力。SDD PASS 后按本文实施，功能审查 PASS 后再交黑盒验收，用户确认前不宣称业务完成。

## 1. 授权、范围与证据

- 当前任务为 [DEFA-41](mention://issue/01a2735b-8d3c-77b4-815b-baf9dc175e31)，以当前 Issue 描述和创建者 2026-12-28 的阶段评论为需求依据。阶段评论 ID 为 `01a2ba58-b7ff-7e4d-aea5-1ebf385dc31a`。
- 源码基线为 `ad831d7f02955f0e9ce4acda0f9607d6a5b1b86c`，当前分支为 `test/unstructured-documents`。工作开始时已有 `AGENTS.md` 修改和未跟踪的 `.multica/`，本轮保留原状。
- 范围包括扫描及混排 PDF、Word 97–2003 二进制 `.doc` 从 UI/API 上传至摄取、索引、主题和属性抽取、Chat 回答及出处。回归文本 PDF 与 DOCX。
- 测试只使用合成材料和独立 PostgreSQL 测试库，可复用本机 5432 服务。不得清空或迁移已有业务库。
- 保留现有 Chat 的结构化语义层前置条件。验证环境须先满足该条件，移除该检查、图数据库、新本体发布、生产部署均不在范围内。
- 2026-12-28 查询 Semantica 全量目录，共 6 项，无后续分页，未发现 DEFA-41 或文档摄取相关本体。现有 Loop + Graph、订单异常本体与本任务无关，未采用其 URI、概念或约束。没有本任务的正式本体定义，需求仍以 Multica 和源码为准。

### 1.1 已核实的实现与历史证据边界

| 证据 | 当前事实 | 对设计的影响 |
| --- | --- | --- |
| `unstructured_ao/ingest.py` | `auto` 将 PDF 路由到 hosted，DOCX 到 Docling，扩展名集合无 `.doc` | 上传入口和提取器路由需同步扩展 |
| `unstructured_ao/docling_extract.py` | `_pipeline_options()` 固定关闭 OCR，按 PDF 页或 Office 章节输出，表格独立成块 | 开关、页码校验和表格标识在适配层实现 |
| `unstructured_ao/hosted_extract.py` | 读取 PDF 文本层和 hosted 图形转录，无通用 OCR | 不将偶然的图形转录视为扫描支持 |
| `auto_ontology/server/documents/router.py` | POST 接收文件后返回 202，后台处理，GET 列表返回状态和错误，支持失败重试 | 复用 API 与状态机，不新增任务系统 |
| `unstructured_ao/ingest.py` | 摄取与语义抽取分两次提交，已有 advisory lock 和启动恢复 | 沿用恢复边界，新增步骤必须在写块前完成 |
| `unstructured_ao/search.py` 和 `agents/document_answer.py` | 出处已有文档名、文档 ID、块 ID、页码，尚未携带表格标识 | 增量贯穿出处字段 |
| `Dockerfile` | 当前仅安装 `unstructured-hosted`，缺少 Docling 和 LibreOffice | 增加可选择的完整文档镜像配置 |
| 历史 `results.json` | 2026-12-14 文本 PDF/DOCX 有 ready、属性、向量及辅助回答记录，扫描 PDF 失败，`.doc` 返回 400，纯文档 Chat 返回 409 | 属于历史先行证据，不能替代本任务端到端验收 |
| 当前本机环境 | 仓库 `.venv` 无 Docling，历史 `/tmp/ao-unstructured-core` 环境已不存在，LibreOffice 为 24.2.7.2 | 实施阶段必须重建环境，不能依赖旧临时目录 |

已按 `uv.lock` 指定的 wheel 地址只读核对 Docling Slim 2.140.0 源码，未安装或运行该依赖。`docling.backend.msword_backend` 支持 DOC，调用 `docling.backend.docx.drawingml.utils.convert_to_modern_format` 转为 DOCX。后者支持 `timeout_s`，创建一次性 LibreOffice profile，禁用宏和外链更新，转换超时后杀死该转换的进程组并清理目录。此依赖内部接口必须由兼容性测试约束。

## 2. 需求与客观验收

| 编号 | 需求及通过条件 | 对应测试 |
| --- | --- | --- |
| R1 | UI 和上传 API 接收纯图片 PDF，最终 ready，Chat 回答 `COPPER-829` 和 83 个月，sources 指向该 PDF 原始第 1 页 | E1、E2 |
| R2 | 简体中文、英文及中英混排的清晰办公扫描件可索引和回答，关键代码、数字、单位逐项正确 | E1、E2、E3 |
| R3 | 原始页序保留，空白页不使后续页重编号，文本页、扫描页及同页混排内容不丢失、不重复 | U2、U3、E3 |
| R4 | UI 和 API 导入真实 OLE/CFB `.doc`，保留原文件名、标题、表格，ready 后 Chat 回答工业扫描仪保修 29 个月，sources 指向该 `.doc` 的表格 | U4、U5、E4 |
| R5 | 文本 PDF 和 DOCX 原有上传、主题/属性、向量、Chat 回答及出处通过回归，旧出处数据仍可显示 | U6、E5 |
| R6 | 缺依赖、损坏、加密、空内容、转换超时、页数超限、OCR 失败可定位，失败不会伪装为 ready，重试不重复写块 | U1、U4、U7、E6 |
| R7 | 提交实现 commit、合成样本及生成步骤、部署配置、测试记录、真实 UI/API 上传与 Chat 证据，独立库隔离可核验 | E1–E7 |

“支持”覆盖清晰、正向、可阅读的简体中文和英文办公材料。手写、繁体专项识别、严重模糊或遮挡、复杂公式的精度保证不在本任务内。非空 OCR 输出不代表正确，关键事实仍须用标准答案验证。低质量样本应明确报告质量限制，不允许猜测未识别事实。

## 3. 总体架构与决策

```mermaid
flowchart TD
  A[UI /api/documents] --> B[权限、功能开关、类型、大小和依赖检查]
  B --> C[保存原件并返回 processing]
  C --> D{类型与配置}
  D -->|PDF OCR 开启| E[隔离解析进程内 Docling + RapidOCR]
  D -->|PDF OCR 关闭| F[原有 hosted 或 Docling]
  D -->|DOC| G[Docling LibreOffice 转换辅助函数]
  G --> H[临时 DOCX 交隔离解析进程]
  E --> I[校验内容、页码与表格出处]
  H --> I
  F --> I
  I --> J[原有 embedding 与块存储]
  J --> K[extracting 与语义抽取]
  K --> L[ready 与文档检索]
  L --> M[Chat sources 与 UI 出处]
```

### 3.1 OCR 启用与路由

新增 `UNSTRUCTURED_PDF_OCR_MODE`，允许 `off`、`auto`、`force`，默认 `off` 保持旧部署行为。完整文档部署示例显式设置 `auto`。上传 UI 帮助文案说明扫描 PDF 需要开启服务端 OCR，不宣称所有旧部署自动具备能力。

| `UNSTRUCTURED_EXTRACTOR` | OCR 模式 | PDF 路径 | DOC 路径 |
| --- | --- | --- | --- |
| auto | off | 原 hosted | Docling 转换及 DOCX 解析 |
| auto | auto / force | Docling PDF | Docling 转换及 DOCX 解析 |
| docling | off / auto / force | Docling PDF，按模式设置 OCR | Docling 转换及 DOCX 解析 |
| hosted | off | 原 hosted | 扩展名拒绝，400 |
| hosted | auto / force | 配置冲突，在启动配置校验时拒绝并说明修复方式 | 不启用 |

DOCX/PPTX/HTML/TXT 保留原路由。上传和 retry 的依赖检查使用同一解析函数，不能出现上传允许但后台选择另一套能力的情况。

启用 OCR 的 PDF 一次只使用 Docling 的转换结果，不再合并 hosted 对同一文档的转录。为减少部署配置歧义，OCR 开启时所有 PDF 统一走 Docling，代价是文本 PDF 也承担布局模型成本，此选择需审核。

`auto` 使用锁定版 `OcrMode.PDF_AWARE_LAYOUT_REGIONS`，对已有原生文本覆盖的区域保留文本层，对剩余布局区域 OCR，避免只检查“整页是否有文本”而漏掉同页扫描正文。`force` 使用 `OcrMode.FULL_PAGE`，适合错误隐藏文本层，保留为运维配置。`off` 设置 `do_ocr=False`。

明确使用 `RapidOcrOptions(backend="onnxruntime", lang=["ch"])`，CPU 为默认设备，识别模型选择须覆盖简中和英文，依赖版本与模型文件写入制品清单。此版 RapidOCR 每次只使用一个识别语言，不能把多个语言值写入列表后声称已逐项识别。中英能力以 E1–E3 的实际结果证明。可选语言配置只接受经过模型清单登记的代码，未支持值报配置错误。

### 3.2 Word 97–2003 转换

1. 在 `auto`、`docling` 的扩展名集合加入 `.doc`，UI accept 和帮助文案同步加入，大小写后缀按现有规则归一化。
2. 使用 OLE/CFB 文件头和可解析的 `WordDocument` 流验证真实 Word 二进制输入。通过 `olefile` 读取目录，只验证结构，不执行内容。ZIP/DOCX、RTF、HTML、其他 OLE Office 文件改成 `.doc` 不满足该契约，进入明确的类型错误。
3. 复用锁定版 Docling 的 `convert_to_modern_format(source, "doc", "docx", timeout_s=...)`。在项目薄适配层内集中引用该函数，不复制 LibreOffice 转换器，不修改 site-packages，不手工管理共享 LibreOffice profile。
4. 转换成功后将返回的 DOCX 交给 Docling DOCX 解析。只为解析创建临时文件，使用唯一目录和固定安全文件名，在 `finally` 中清理。禁止将临时 DOCX 作为新的用户文档插入数据库。
5. 标题按原有章节输出，原生表格输出 Markdown，保留表头与行对应关系。任何应有表格导出失败使该文档失败，避免现有“记录日志后跳过”造成保修数据丢失。
6. 数据库和 Chat 的文档身份始终来自原上传 `.doc`，`file_type="doc"`，`source_id` 在适配后恢复为原件标识，不暴露临时目录。重名沿用现有 ` (n)` 规则。用户手动重命名后，出处使用该文档当前显示名，原件存储不变。

选择薄适配调用而非直接 `DocumentConverter.convert(.doc)`，是为了显式控制转换超时，并将 LibreOffice 转换与后续解析的硬超时分开。Docling 升级时必须重跑真实二进制 DOC、超时清理和安全参数测试。

### 3.3 长文档、并发与超时

以下默认值为本 SDD 提案，尚未取得实际性能测量。

| 配置 | 默认值与校验 | 行为 |
| --- | --- | --- |
| `UNSTRUCTURED_PDF_OCR_MODE` | off，枚举 | 完整示例启用 auto |
| `UNSTRUCTURED_OCR_LANG` | ch，模型清单白名单 | 固定一个 recognizer |
| `UNSTRUCTURED_PDF_MAX_PAGES` | 300，正整数 | 提取前检查总页数，超限整份失败，不截取前 300 页 |
| `UNSTRUCTURED_PARSE_TIMEOUT_SECONDS` | 900，正整数 | 单次 Docling 解析硬截止时间，不含排队、embedding、语义抽取 |
| `UNSTRUCTURED_DOC_CONVERT_TIMEOUT_SECONDS` | 120，正整数 | 单次 LibreOffice 转换截止时间 |
| `UNSTRUCTURED_PARSE_CONCURRENCY` | 1，正整数 | 每 backend 进程的本地转换/解析并发上限 |

- PDF 页数和元数据用 PDFium 在既有互斥规则下检查，关闭所有 PDF 句柄。设置 Docling 的 document timeout，并用独立解析子进程的硬截止时间兜底，不能只给线程 Future 设 timeout。
- 解析子进程只接收文件、非敏感解析配置及本地模型路径，返回可序列化块、诊断摘要和可选图形裁剪描述，不持有 DB 连接或 LLM/embedding 密钥。启动时构造最小环境变量白名单，不能继承父进程的全部环境。解析 deadline 包含模型初始化，模型须预置以避免首次下载时间不可控。
- 子进程内不调用 hosted 图形转录。裁剪图片写入该任务独占临时目录，返回受限的相对文件名、页码和类型，由父流程校验路径后沿用现有远端请求超时完成可选图形转录。目录由父流程持有，转换、解析、转录任何阶段失败均清理，不能在子进程退出时先删掉尚待转录的图片。两阶段总时长分别记录，900 秒并非整份摄取完成 SLA。
- `.doc` 的转换先在已取得本地并发许可的父任务中通过 Docling helper 执行。helper 自己负责 120 秒及其 LibreOffice 进程组清理，转换结束后才启动 DOCX 解析子进程，避免外层超时杀死解析器却漏掉另一个会话里的 soffice。
- 解析进程超时执行 terminate，等待最多 5 秒，再 kill 并 wait，随后清理临时 DOCX 和目录。Linux 进程终止与资源回收是本轮部署验证目标。进程崩溃或 OOM 记录 `PARSER_PROCESS_FAILED`，不能一直保留 processing。
- 不保存整份文档的 page images，不预生成所有页面 PNG，设置 `generate_page_images=False`。模型内部批次受锁定版配置约束，图片生成只为需要的图形开启。300 页上限、单进程并发和容器资源共同限制资源占用。建议测试配置 4 vCPU、8 GiB，总体峰值 RSS 要记录，数值不是已测结论。
- 不实施流式逐页提交、断点 OCR 或分布式作业队列。文本/块仍在解析完成后统一提交，故有限文档仍有随内容增长的内存成本。超限或超时明确失败，管理员可调整配置后重试。
- 本地 semaphore 不限制多副本总并发，部署按副本数规划内存，沿用文档 advisory lock 防同一文档重复处理。系统崩溃沿用启动恢复流程重跑未提交阶段。

## 4. 数据模型与出处契约

不新增关系表或状态枚举，不计划 Alembic migration。复用 `unstructured_document`、`unstructured_chunk` 和 JSONB `source_metadata`，其中内容类型和原始页码仍使用现有列。

### 4.1 提取块

| 字段 | 约束 |
| --- | --- |
| text | 非空正文或完整表格 Markdown，embedding 输入 |
| source_id | 原上传文件标识，库内保留原件关联，禁止变成临时 DOCX |
| element_type | text / table / chart 等现有类型 |
| page_number | PDF 必须为原文件 1-based 页码，Office 无可靠页码时为 null |
| source_metadata.provenance_version | 新块为 1，旧数据缺省可读 |
| source_metadata.extractor | docling / hosted / text，记录实际选择 |
| source_metadata.ocr_mode | PDF 记录 off / auto / force，表示配置而非每块的置信度 |
| source_metadata.original_filename | 经路径清理的原始上传文件名，Office 转换不覆盖它 |
| source_metadata.table_index | table 块使用从 1 开始、按文档遍历顺序确定的表格序号 |
| source_metadata.section_heading | 可用时保留章节标题链，无标题时为空 |
| source_metadata.page_numbers | 表格跨 PDF 页时保存其全部原始页码，排序去重 |

解析器返回的额外字段由 `_source_metadata` 归档。chunk UUID 为数据库身份，table_index 为该原件解析版本中的逻辑定位，不保证跨不同解析器版本重排后保持不变。

### 4.2 页码与去重

- 从 Docling `prov.page_no` 获取原始页码。不得根据“有文本的输出页”重新 enumerate，空白页只产生诊断，不产生空块。
- PDF 正文跨多页的元素按可验证的页级 span 分配。无法将正文切回精确原页时使解析失败并提示 `PDF_PROVENANCE_INVALID`，不得把完整跨页正文仅标到第一页。
- 表格跨页使用 page_numbers 和首个原页作为兼容字段 page_number，UI 显示完整页集合。每张表只输出一次。DOC/DOCX 统一不显示转换后分页，使用章节与表格序号定位。
- 正文遍历继续排除 table 和 figure，表格只由独立导出路径生成。PDF auto/force 不再拼接另一提取器结果。
- 同页文本按来源区域和规范化文本去除同一元素的重复输出，不跨页全局去重。重复页眉、正文重复措辞不应被误删。
- 覆盖整页的扫描图片不得再作为图形进行整页 VLM 转录。判定为图片框覆盖页面积至少 80% 且已具有 OCR 正文的情形，保留 OCR 正文并跳过该图片转录。其他图表继续使用原有可选转录，转录结果完全包含于该页正文时不另建重复块。用完整页扫描和独立图表样本同时约束此规则。
- 表格序号、原页集合和章节标题由解析结果产生，不能让回答模型自行补写。PDF 页码缺失、越界或异常时 fail closed，不把 null 出处冒充有效原页。

### 4.3 Chat 出处的向后兼容扩展

保留 `sources[].document_id`、`chunk_id`、`document`、`page`。新增可选 `content_type`、`table_index`、`section_heading`、`pages`，分别取自块列和经过白名单处理的 metadata。旧块或历史消息缺少新增字段时显示现有出处。

`search.Passage`、普通 chunk 检索、属性检索和 `ask` 的输出需要一致。Chat candidate payload、final_response、SSE、会话持久化/重放与前端 `DocumentSource` 逐层传递新增字段，不能只修改回答 prompt。

示意的 `.doc` 出处响应如下，示例 ID 仅表示字段类型。

```json
{
  "answer_source": "documents",
  "sources": [{
    "document_id": "<document UUID>",
    "chunk_id": "<table chunk UUID>",
    "document": "orion-warranty-handbook.doc",
    "page": null,
    "content_type": "table",
    "table_index": 1,
    "section_heading": "Coverage periods"
  }]
}
```

UI Sources 在文档名后显示有效 PDF 页码或页集合，以及可用的章节、表格序号，例如 `orion-warranty-handbook.doc · Coverage periods · 表 1`。服务端通过 document_id/chunk_id 可查原件与表格正文。本任务不新增原件下载、在线 Word 预览或表格坐标跳转接口，不将当前纯文本出处呈现为可点击文件链接。

## 5. API、权限、状态和错误

### 5.1 上传与读取

- 继续使用 `POST /api/documents` multipart `file`，成功返回 202 和 `DocumentResponse.data`，初始 `status="processing"`。扩展 `.doc`，保留 200 MiB 文件大小与每次一份文件的契约。界面最多一次选择 10 份仍为独立请求。
- `GET /api/documents?query=...` 返回列表中的 status/error，当前没有单文档 GET 详情接口，不为设计虚构一个。设置页应展示失败原因和 retry 入口，满足“任务详情可定位原因”的用户需求。
- `POST /api/documents/{document_id}/retry` 仍返回 202，只接受 failed，其他状态为 409。依赖缺失为 503，原件不存在为 409，未知文档为 404。
- 现有不支持扩展名为 400，上传过大为 413，文档功能关闭为 409。缺 Docling、RapidOCR、ONNX Runtime、模型文件或 `.doc` 所需 LibreOffice 时，按文件路径实际需求在接收前返回 503，并说明安装或配置项。模型预检只核对存在、清单校验和及可读性，不在上传请求中加载模型。
- 正文格式校验、损坏或加密等需打开文件才能确定的错误在 202 后写入 failed。即使 CFB 检查失败也保留原件供失败诊断和显式删除，符合当前失败任务的处理方式。
- Next.js POST 保留 `document:manage`，GET 保留 `document:read`，retry 继续现有管理权限。不得新增绕过身份的上传或出处接口。直接 FastAPI API 测试使用隔离、受控地址，用户路径通过既有 Next.js 权限层验证，不能将后端路由单测当权限测试。
- Chat 使用现有 Next.js 与后端的 `/api/chat/completions` SSE 路径，沿用现有请求结构和权限，不新增绕过语义前置条件的问答 API。

### 5.2 状态转换与错误文本

正常为 `processing → extracting → ready`。若显式关闭 EXTRACT_ON_UPLOAD 则沿用只索引行为，但不以此配置进行最终验收。转换、OCR、解析或 embedding 阶段失败为 processing → failed，语义抽取失败为 extracting → failed。

复用 `Document.error` 字符串，新增失败文本采用 `错误代码 + 简短原因 + 可执行修复提示` 的形式。HTTP `detail` 仍为字符串，不新增不兼容错误 envelope。日志记录 document_id、阶段、页数、耗时、解析配置与依赖版本，禁止把文档正文、密钥、临时绝对路径或子进程原始命令直接放进公开错误。

| 代码 | 触发及降级策略 |
| --- | --- |
| `LEGACY_DOC_INVALID` | 非 Word 二进制、损坏或加密且不能转换，提示重新保存，禁止按 DOCX 成功处理 |
| `DOC_CONVERSION_TIMEOUT` | 超过转换截止时间，清理转换进程及 profile，提示检查文件或调整限额后 retry |
| `DOC_CONVERSION_FAILED` | 非零退出、未产出 DOCX 或空产物，保留可定位的安全原因 |
| `PDF_PAGE_LIMIT` | 超过页数上限，提示拆分或提高配置，整份失败 |
| `DOCUMENT_PARSE_TIMEOUT` | 本地解析超过 900 秒，终止解析进程，整份失败 |
| `OCR_FAILED` | OCR 模型不可加载、引擎错误或必需的非空扫描正文未识别，禁止静默切回无 OCR 路径 |
| `NO_EXTRACTABLE_CONTENT` | 空文件或全空白文档，无块，整份失败 |
| `PDF_PROVENANCE_INVALID` | 无法可靠定位原始页码或越界，整份失败 |
| `TABLE_EXPORT_FAILED` | 表格存在但导出失败，整份失败，不丢表后 ready |
| `PARSER_PROCESS_FAILED` | 子进程非正常退出、OOM 等，父进程存活时记录失败，服务整体中断则启动恢复 |

保留 Docling conversion status 和页面错误摘要，`partial_success` 若涉及正文、表格、页码或 OCR 必需区域缺失则失败。只有可选独立图表增强的远端失败继续沿用已有 best-effort 行为。空白页与含扫描正文的页面通过渲染后的非背景内容检测及布局结果区分，测试必须覆盖“纯白页”和“布局检测失败的非白扫描页”，不得仅根据空 OCR 结果猜测为空白页。该检测用于阻止静默漏页，不声称判断识别精度。

### 5.3 一致性、重试与清理

所有必需转换、OCR、表格和页码检查在 `_store_chunks` 前完成。保留现有两阶段事务和 advisory lock。处理失败时，块事务回滚，源文件保留，修复依赖后可 retry。语义失败且块已提交则从 extracting 恢复，避免重复转换。

现有向量写入使用独立 store，关系事务回滚不自动保证向量回滚。新增文档路径必须记录本次 chunk UUID，失败时按这些 UUID 补偿删除，重试前清理该 document_id 的残留向量，仅作用当前文档。新增路径的部分 embedding 失败也整体失败，不能仅 warning 后声称整份可查询。不得删除其他文档或扩大为全库修复。测试覆盖写向量后抛错、补偿删除失败后再次 retry，以及每块只有一个有效向量。

临时文件使用独立目录、最小权限并在异常路径清理，转换不执行 shell 拼接。沿用 Docling 的宏与外链更新禁用设置。这些设置无法证明对所有恶意 OLE、远程图片和嵌入对象完全沙箱隔离。本轮使用授权合成样本，完整敌对文件隔离和系统级网络沙箱不在范围内，该残余风险须写入最终部署说明。

## 6. 依赖和可复现部署

### 6.1 依赖与制品

- Python 使用仓库要求的 3.12，继续由 uv 管理。现有锁中 Docling/Docling Slim 为 2.140.0、RapidOCR 为 3.10.0、PDFium 为 4.30.0。当前锁未包含 ONNX Runtime，实施时通过 `uv add` 在对应 extra 中加入 ONNX Runtime 及直接使用的 olefile，提交完整 uv.lock。不得在服务启动时 pip install。
- 增加 Docker build 参数选择 `hosted` 和 `full` 文档依赖，默认保留轻量 hosted。full 安装完整 unstructured extra、上述 OCR 运行时及 LibreOffice Writer、简中/英文字体与必要系统图形库。用原 Dockerfile 增量构建，不另造安装器。
- 基础镜像、OS 包版本和镜像 digest 写入构建记录。系统字体至少覆盖 Noto CJK 和拉丁文字，转换测试核对中文未变为空框。LibreOffice 本机 24.2.7.2 只作环境盘点，full 镜像中的确切版本必须在实施提交中固定并验证，不能声称它与当前 Ubuntu 基础镜像默认包一致。
- 布局、表格和 RapidOCR 检测/分类/识别模型在构建或发布准备阶段预取，登记版本、下载来源、许可证、SHA-256、挂载位置。布局/表格使用 `artifacts_path`，RapidOCR 各模型与字符表使用明确的本地文件路径。运行时使用非 root 用户，模型文件只读，若库需写缓存则提供单独可写缓存目录。
- full 的模型清单和安装包固定后，配置启动预检验证清单及可导入性，缺失时给出不可用原因。解析路径不依赖临时下载，测试在禁止下载的条件下跑一次，防止缺模型时偷偷联网补齐。
- 添加 Compose full 覆盖文件及 Helm full values 示例，配置 EXTRACTOR=auto、OCR_MODE=auto、模型路径、资源和 uploads 持久卷。backend 负责文档解析，不将参数误配给只负责结构化摄取的 ingestion-service。Helm 只做模板渲染验证，本轮不部署集群。
- 不更新公共 skills，部署步骤由 `DEPLOYMENT.md` 的文档扩展小节拥有，避免复制现有 Helm/Compose 安装步骤。补充容器依赖归属和许可证说明。

### 6.2 实施后的执行顺序

以下命令使用本 SDD 规划的新文件名，当前不能直接当成已存在的安装步骤。实施交付时须使其与实际制品一一对应。

```bash
uv sync --frozen --extra unstructured
uv run alembic upgrade head
uv run uvicorn auto_ontology.server.__main__:create_app --factory --host 127.0.0.1 --port 3001
```

本地执行前，在独立测试环境配置 `POSTGRES_DATABASE=auto_ontology_defa41_test`、授权测试用户、`UNSTRUCTURED_EXTRACTOR=auto`、`UNSTRUCTURED_PDF_OCR_MODE=auto`、模型目录与持久上传目录。Alembic 只能连接该独立测试库。系统依赖用最终 full 镜像复现，本机原生安装仅作开发辅助。

```bash
docker compose -f docker-compose.yml -f docker-compose.documents-full.yml build auto-ontology
docker compose -f docker-compose.yml -f docker-compose.documents-full.yml config --quiet
helm template defa41 helm/auto-ontology -f helm/auto-ontology/values-documents-full.yaml
```

`docker-compose.documents-full.yml` 必须复用原服务并加入 full build 参数及模型配置，不能在验收时误连共享库。如果复用宿主机 5432，覆盖 backend、迁移服务和 frontend 的 PG 主机/库配置，并用显式服务列表启动，不能无条件启动映射相同端口的 Compose postgres。首次准备和所有迁移前查询 current_database 并核对允许的测试库名。独立库需包含现有 Chat 所需的最小结构化合成数据与已编译语义层，记录准备步骤，禁止通过修改前置检查来绕过。

验证 backend readiness、前端登录、文档功能开关、模型与 LibreOffice 预检后，从 UI 和 API 上传样本。等待 ready/failed 后走真实 Chat SSE 请求，保留 sources 和会话刷新后结果。证据使用管理员受控访问并脱敏，不提交凭据、连接串或真实业务文件。

回滚采用原 hosted 镜像与 OCR_MODE=off，保留上传卷和数据库，旧版会忽略新增 JSON 字段。已 ready 的 DOC/OCR 块可继续读取，旧版无法重新摄取 DOC 或扫描件，必须明确说明。不得为了回滚清库，配置/模型变更后的重建使用现有文档删除并重传流程，在测试库验证清理效果。

## 7. 合成样本与测试设计

### 7.1 样本清单

仓库计划新增 `dev_tools/defa41/` 生成器、样本 manifest 和端到端验证记录模板。样本随代码交付，或作为固定哈希附件交付并给出重建命令。manifest 包括生成器版本、输入文本、文件 SHA-256、类型魔数、页数、每页标准文本、关键事实、表格序号、生成依赖和允许误差。

| 样本 | 标准答案及结构 | 本轮状态 |
| --- | --- | --- |
| image-only-retention-memo.pdf | 纯图片 1 页，COPPER-829、83 months，原页 1 | 本地存在，历史摄取失败 |
| retention-zh-scan.pdf | 简中清晰扫描，铜档案留存代码 COPPER-829，83 个月，原页 1 | 待生成 |
| retention-mixed.pdf | 第 1 页文本，第 2 页空白，第 3 页扫描，第 4 页原生标题加扫描正文，每页有唯一 token | 待生成 |
| orion-warranty-handbook.doc | 真实 Word 97–2003，标题、章节、原生表格，标准扫描仪 14 个月、工业扫描仪 29 个月 | 当前样本目录缺失，待从合成 DOCX 通过 LO 的 Word 97 过滤器生成 |
| warranty-zh.doc | 中文标题和表格，含两张表、相同设备名及不同序号定位 | 待生成 |
| orion-return-policy.pdf | 文本 PDF，第 2 页 37 个日历日、USD 19 | 本地存在，历史验证通过 |
| orion-warranty-handbook.docx | DOCX 原生保修表，工业扫描仪 29 个月，无虚构页码 | 本地存在，历史验证通过 |
| failures 与 boundaries | 损坏/加密 PDF、非白但未识别页、全空白、坏 DOC、伪装 DOCX、缺 WordDocument 的 OLE、转换挂起、301 页和 300 页 PDF | 待生成，超时测试可注入受控挂起转换器 |

现有三个文件的 SHA-256 如下，未来重建若字节不同须更新 manifest 并保留语义标准答案。

```text
2b4bc3e85f58a5474c80e4c23a188a1dc5ad6567ed407b39cd65cb6ad8e2d143  image-only-retention-memo.pdf
be9e5a8cdd4de79153351bebfc7db764c5da35f81513df29d3c1a2002694f6d7  orion-return-policy.pdf
1994f3cab0b84234c8f1dd73356a47ec15493263fd6c76f52fa5ae5f951dfd43  orion-warranty-handbook.docx
```

扫描样本生成后必须验证文本层为空，`.doc` 用 `file`、CFB magic、WordDocument 流共同证明，不能只凭后缀或 MIME。比较 OCR 正文使用 Unicode NFKC、统一空白后的字符错误率，清晰中英样本各自不超过 5%，关键代码/数字/单位必须完全正确。重复检查用每页唯一 token 的出现次数和预期表格行数，预期一次的事实不得因正文/图片双通路出现两次。

### 7.2 测试层次

TDD 在 SDD PASS 后实施。每个变更先增加失败测试，再实现到通过，再重构，记录 red/green 命令与摘要。不得在本轮提前写产品实现。

| 用例 | 验证内容与断言 |
| --- | --- |
| U1 | 路由矩阵、未知配置、case-insensitive `.DOC`、UI 扩展名一致、缺 Python 包/LO/模型返回 503，off 的文本 PDF 不误依赖 OCR |
| U2 | OCR auto/force/off 精确选项，原页 1/3/4 保留，同页文字与扫描内容兼得，跨页 prov 校验，空白页不重编号 |
| U3 | 正文与 table 不重复，整页扫描图不二次 VLM 转录，独立图表继续保留，不跨页误去重 |
| U4 | 真实 CFB 校验、DOC 转换 helper 参数、临时产物清理、转换失败/超时进程组清理、并发 profile 独立、中文标题与表格正确 |
| U5 | 表格序号/章节沿块→Passage→candidate→sources→SSE→会话持久化重放→UI 全链传递，旧消息缺字段仍显示，跨页表格 pages 完整 |
| U6 | 原文本 PDF/DOCX/HTML/TXT 路由与旧出处回归，不改变 Chat 前置条件和权限 |
| U7 | 解析超时及子进程异常、300/301 页边界、全空白/非白未识别、partial_success、表导出失败、部分 embedding、写向量后失败补偿和 retry 不重复 |
| E1 | API 上传英文扫描 PDF，202→processing→extracting→ready，主题、属性、块/向量非空且数量一致，Chat 代码/期限及原第 1 页正确 |
| E2 | UI 上传中英扫描，状态可见，询问两项事实，Sources 及刷新后的会话出处一致，保留截图和 SSE 原始响应 |
| E3 | 混排和长文档真实解析，核对每页 token/正文错误率/重复，300 页允许处理，301 页明确失败，记录耗时、RSS、配置和退出清理 |
| E4 | UI/API 各导入一次真实 DOC，保留文件名和标题，表格行列正确，Chat 29 个月并指向原 DOC 的正确表格与块，另一表的相似数据不能混引 |
| E5 | 文本 PDF 回答 37 天和 USD 19，DOCX 回答 29 个月，页码/表格/旧格式消息出处正确 |
| E6 | 实际坏文件、受控转换超时和模型缺失，错误可在设置页及 API 定位，处理终止后无遗留 soffice/profile，修复后 retry 到 ready，无重复块和向量 |
| E7 | 从干净 full 镜像与独立库复现 E1/E4/E5，禁止模型下载仍成功，轻量 hosted 回归、Compose 配置检查、Helm 模板渲染及权限负向测试通过 |

E1/E4 必须走真正上传和产品 Chat，辅助 `unstructured_ao.ask` 可诊断但不替代验收。对关键问题各开独立会话重复 3 次，答案事实与出处全部正确才通过，出现失败保留原始输出并修复，不能只展示成功重试。没有答案的负向问题不得从其他设备表格编造数字。

UI/API 两次导入属于不同文档，测试必须记录各自 ID 和预期显示名，避免重名后误认出处。所有 SQL 证据只读查询测试库，通过 document_id/chunk_id 关联原文件、块、属性证据与向量。日志、截图、SSE、依赖/模型清单和 commit 共同构成证据包。

建议实施验证命令如下，新增用例并入这些目录，不把不含 unstructured_ao 的默认测试命令误当本任务覆盖。

```bash
uv run pytest unstructured_ao/tests auto_ontology/server/documents/tests auto_ontology/retrieval/text_to_sql/tests/test_document_answer.py -q
uv run pytest auto_ontology dev_tools -q
uv run ruff check auto_ontology/ unstructured_ao/ dev_tools/
uv run ruff format --check auto_ontology/ unstructured_ao/ dev_tools/
uv run python -m dev_tools.generate_backend_openapi
cd frontend
pnpm lint
pnpm build
```

前端新增出处字段和历史兼容用例需纳入现有前端测试机制，若基线没有自动组件测试命令，应在实施中补充可运行测试入口并记录依赖，浏览器手工截图作为补充。修改前端文件后按仓库规范执行 Prettier。OpenAPI 由生成器维护，API 文档字符串变化也要更新生成物。

## 8. 实施拆分与文件影响

| 阶段 | 计划变更 | 完成条件 |
| --- | --- | --- |
| S0 设计 | 本 SDD | 独立 SDD 审核真实 PASS，当前仅提交此阶段 |
| S1 依赖与路由 | `config.py`、`ingest.py`、documents router 及测试，`pyproject.toml`/`uv.lock` | U1 red→green，配置和依赖预检明确 |
| S2 解析 | `docling_extract.py`，新增 `legacy_doc.py`、`parse_worker.py` 及测试 | U2/U3/U4/U7，真实 DOC 转换与 OCR 样本测试通过 |
| S3 出处 | `search.py`、`ask.py`、document_answer agent、Chat 传输/持久化及前端 types、Sources UI | U5/U6 和历史消息兼容通过 |
| S4 部署与端到端 | Dockerfile、Compose full 覆盖、Helm 示例、DEPLOYMENT、依赖 notices、`dev_tools/defa41/` | E1–E7 真实证据及完整本地回归 |
| S5 功能审查 | 实现 commit、测试记录和证据包 | 功能审查 PASS 后才交黑盒 |
| S6 黑盒与用户交付 | 独立验收与部署步骤 | 黑盒 PASS，用户确认，保留剩余风险 |

S1–S4 估计 5–8 人天，包含环境重建、模型预取与 UI/Chat 证据收集。此估算不包含未知的外部模型服务不可用等待。实施发现必须改变 API、原始页码语义、OCR 路由或资源边界时，先同步更新 SDD 并回到相应审核门，不能悄悄改变验收含义。

## 9. 本轮自验与待核验事项

- 本轮核对了当前分支/commit、Issue 及唯一评论线程、关键源码、锁定版依赖源码、已有样本文件头与哈希、历史记录和本机 LibreOffice 版本。
- 本轮没有安装依赖、修改产品代码、启动服务、迁移数据库或运行摄取/Chat 测试。上述 U/E 用例均为待实施/待执行，尚无本任务产品测试 PASS。
- 待补的实际制品包括真实二进制 DOC、中英/混排/长文档样本、完整镜像依赖与模型清单、新配置与源码实现、API/UI/Chat 端到端证据。
- 默认 OCR off、开启时统一 Docling、300 页/900 秒/120 秒、单进程并发 1、表格出处可选字段、错误代码及严格失败策略均为本设计提出的决策，需 SDD 审核确认。
- 尚未证明 OCR 精度、模型许可证/下载可达性、8 GiB 容量、依赖兼容、实际转换进程清理或产品 Chat 成功。历史先行结果不能替代这些验证。
- 本设计不新增产品权限或推广未登记本体，不改变独立功能审查与黑盒门禁。
