<!--
SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
All rights reserved.
SPDX-License-Identifier: Apache-2.0
-->

# DEFA-41 扫描 PDF OCR 与旧版 Word 摄取 SDD

版本 v0.3 · 2026-12-28 · 状态为返工后待独立 SDD 复审。

本轮只提交设计。本文中的新增配置、模块、测试和部署命令均为待实施契约，当前代码尚未提供这些能力。SDD PASS 后按本文实施，功能审查 PASS 后再交黑盒验收，用户确认前不宣称业务完成。

## 1. 授权、范围与证据

- 当前任务为 [DEFA-41](mention://issue/01a2735b-8d3c-77b4-815b-baf9dc175e31)，以当前 Issue 描述和创建者 2026-12-28 的阶段评论为需求依据。阶段评论 ID 为 `01a2ba58-b7ff-7e4d-aea5-1ebf385dc31a`。
- v0.1 的提交为 `6b4b55df`，v0.2 为 `4dc99636`。本版回应最新 FAIL 评论 `01a2ba74-62c7-7992-8522-010a0a7977fe` 中剩余的 P1-1 及跨页表格 P2 建议，对应关系见第 10 节。该评论已认可 P1-2 至 P1-6 和上轮 P2 在设计层面的修订，本版保留这些契约。尚无 SDD PASS，继续仅修改本文。
- 源码基线为 `ad831d7f02955f0e9ce4acda0f9607d6a5b1b86c`，当前分支为 `test/unstructured-documents`。工作开始时已有 `AGENTS.md` 修改和未跟踪的 `.multica/`，本轮保留原状。
- 范围包括扫描及混排 PDF、Word 97–2003 二进制 `.doc` 从 UI/API 上传至摄取、索引、主题和属性抽取、Chat 回答及出处。回归文本 PDF 与 DOCX。
- 测试只使用合成材料和独立 PostgreSQL 测试库。选定项目隔离的 Compose PostgreSQL，宿主映射为 `127.0.0.1:55441`，容器内端口为 5432，不复用宿主机已有 5432 服务。不得清空或迁移已有业务库。
- 保留现有 Chat 的结构化语义层前置条件。验证环境须先满足该条件，移除该检查、图数据库、新本体发布、生产部署均不在范围内。
- 本轮于 2026-12-28 02:23 UTC 再查 Semantica 全量目录，共 6 项，无后续分页，未发现 DEFA-41 或文档摄取相关本体。现有 Loop + Graph、订单异常本体与本任务无关，未采用其 URI、概念或约束。没有本任务的正式本体定义，需求仍以 Multica 和源码为准。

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

v0.2 已核实，`MsWordBackendOptions.render_chart_images=False` 只控制原生图表渲染，不能禁止其他 DrawingML 调用 `get_docx_to_pdf_converter()`。转换器会另起会话，故 v0.1 所述“先结束 DOC 转换即可保证解析阶段无 soffice”的假设不成立。另核实 RapidOCR 对空识别结果仅告警继续，不能用 conversion success 或整页非空替代正文覆盖检查。

本轮按锁中 wheel 的 SHA-256 校验下载内容，并只读复核 `docling/models/base_ocr_model.py` 的 `post_process_cells`。FULL_PAGE 分支只保留 OCR 单元，不自动保留输入原生文本。因此 v0.2 将两种模式都按输入原生区域扣除的规则有误。本版按实际保留并进入输出块的证据分别判定，见 §3.1.1，不修改依赖或产品代码。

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
| hosted | auto / force | 文档能力预检标记配置冲突，PDF 上传返回 503 并说明修复方式，API 继续服务 | 扩展名仍拒绝，400 |

DOCX/PPTX/HTML/TXT 保留原路由。上传和 retry 的依赖检查使用同一解析函数，不能出现上传允许但后台选择另一套能力的情况。

启用 OCR 的 PDF 一次只使用 Docling 的转换结果，不再合并 hosted 对同一文档的转录。为减少部署配置歧义，OCR 开启时所有 PDF 统一走 Docling，代价是文本 PDF 也承担布局模型成本，此选择需审核。

`auto` 使用锁定版 `OcrMode.PDF_AWARE_LAYOUT_REGIONS`，复用合并后实际保留的可见原生文本，对未覆盖区域 OCR。`force` 使用 `OcrMode.FULL_PAGE`，仅以 OCR 结果生成文字，输入原生文本不能自动作为保留内容，适合错误隐藏文本层，保留为运维配置。两种模式均通过 §3.1.1 检查实际输出。`off` 设置 `do_ocr=False`。

明确使用 `RapidOcrOptions(backend="onnxruntime", lang=["ch"])`，CPU 为默认设备，识别模型选择须覆盖简中和英文，依赖版本与模型文件写入制品清单。此版 RapidOCR 每次只使用一个识别语言，不能把多个语言值写入列表后声称已逐项识别。中英能力以 E1–E3 的实际结果证明。可选语言配置只接受经过模型清单登记的代码，未支持值报配置错误。

#### 3.1.1 按模式核对必需内容区域及实际输出

该门禁适用于 OCR auto/force 的每一页。先从输入建立必需内容区域，再在正文/表格块组装、过滤、排序和去重全部结束后检查，必须早于 embedding 和持久化。输入区域、Docling 合并后单元、最终待写块三者都参与核对。Docling success、整页有标题或 OCR 无异常均不足以通过。

1. 在统一的页面坐标系中，逐页读取 PDF 图片对象边界和 144 DPI 的校验渲染。将渲染灰度值低于 245 的像素视为前景，忽略面积小于 4 像素的孤立噪点，以连通区域和水平投影形成待核对的非空内容带。单独标出长度至少为对应页面维度 5%、厚度不超过 2 像素的纯水平/垂直直线，作为表框或分隔线从文字覆盖分母排除，不能把整张表区域一并排除。此时不因输入存在原生文字就删去前景区域。阈值及坐标变换集中定义并写入测试，校验渲染逐页释放。
2. 记录输入可见原生文字的原页、位置、文本，再记录 Docling 合并/过滤后实际保留的非空文字单元及来源 native/ocr。每个可用单元必须关联到最终待写正文块的文字区间或表格单元格，校验归一化后的该段文字确实出现在对应块内。正文块的 page_number 必须等于单元原页，跨页表格的 page_numbers 必须包含该单元原页并有对应表格单元格关联。不能只用同名字符串在其他页出现来充当证据。
3. 按下表决定覆盖证据。auto 只有已合并保留、可见且实际进入最终块的原生文字可解释对应原生区域，可用其真实边界外扩 2 个渲染像素。其他区域由实际保留并进入最终块的 OCR 文字证明。force 不扣除输入原生文本区域，标题、正文和表格文字所处的所有必需内容带均须由实际保留并进入最终块的 OCR 文字证明。
4. 每个必需内容带必须与该模式允许的非空输出证据相交，且前景像素中至少 95% 落在有效证据框的并集内。auto 检查有效保留原生文字与有效 OCR 的并集，force 仅检查有效 OCR。使用字/词或文本行的实际框，不能用整页裁剪框代替。输入原生文字、未保留的 OCR 原始结果、已过滤单元、未导出的布局项和只在其他页出现的块都不能抵扣覆盖，空字符串不计覆盖。
5. 图形例外仅允许正向检测并记录为独立 chart/picture 的区域，且框小于页面面积 80%，没有与必需正文/表格内容带重叠。该区域可走原有可选图形增强，单独记录例外理由。table 永远不豁免，整页扫描图、未分类非白区域、缺少布局框的区域也不豁免。不能把“没有 OCR 框”反推为图形例外。
6. 任一原页的任一必需区域未满足覆盖，或单元到最终块的文字/原页关联无法验证，记录 `OCR_FAILED` 以及安全的原页码、区域编号和覆盖比例，整份失败。即使其他页已形成正常的待写块，也不进行 embedding，不写任何关系块或块向量。所有页都通过且全部为空白时仍为 `NO_EXTRACTABLE_CONTENT`。纯白第 2 页等无前景页面可跳过并保留原页序。

| 模式 | 可用于解释原生区域的证据 | 可用于解释其他必需区域的证据 |
| --- | --- | --- |
| auto | 合并后实际保留、可见并进入对应原页最终正文/表格块的 native 单元，或同区域实际进入块的 OCR 单元 | 实际保留并进入对应原页最终正文/表格块的 OCR 单元 |
| force | 仅实际保留并进入对应原页最终正文/表格块的 OCR 单元，不扣除输入原生区域 | 仅实际保留并进入对应原页最终正文/表格块的 OCR 单元 |

单元到块的关联为本次解析的临时校验记录，包含原页、来源、单元标识/坐标、文字以及最终块的临时标识和文字区间/表格单元格引用。跨进程时与块一起返回并在最终去重后复核，不新增数据库表，不把原文写进日志。最终块删掉或改动了关联文字而未建立新的有效关联时，原识别框自动失效，不能继续用它证明覆盖。必要的 parser 单元或表格关联不可得时明确失败，禁止以“曾识别到文字”推断已交付内容。

这是保守的完整性检查，无法证明每个字符识别正确。照片、底纹、矢量图等可能被判为无法解释内容而拒绝，边界须通过独立图表和清晰办公样本回归核验，不能为通过样本而静默扩大豁免。关键事实与字符错误率仍按第 7 节验收。对真实版式的阈值若需调整，应同步修改 SDD 和固定样本标准。

### 3.2 Word 97–2003 转换

1. 在 `auto`、`docling` 的扩展名集合加入 `.doc`，UI accept 和帮助文案同步加入，大小写后缀按现有规则归一化。
2. 使用 OLE/CFB 文件头和可解析的 `WordDocument` 流验证真实 Word 二进制输入。通过 `olefile` 读取目录，只验证结构，不执行内容。ZIP/DOCX、RTF、HTML、其他 OLE Office 文件改成 `.doc` 不满足该契约，进入明确的类型错误。
3. 复用锁定版 Docling 的 `convert_to_modern_format(source, "doc", "docx", timeout_s=...)`。在项目薄适配层内集中引用该函数，不复制 LibreOffice 转换器，不修改 site-packages，不手工管理共享 LibreOffice profile。
4. 转换成功后将返回的 DOCX 交给禁止启动外部进程的 Docling DOCX 解析，具体约束见 §3.3。只为解析创建临时文件，使用唯一目录和固定安全文件名，在 `finally` 中清理。禁止将临时 DOCX 作为新的用户文档插入数据库。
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
- `.doc` 的转换先在已取得本地并发许可的父任务中通过 Docling helper 执行。helper 负责 120 秒及该转换的 LibreOffice 进程组清理。解析阶段另行禁止再次启动 LibreOffice，不能仅依赖两个阶段先后执行来推断进程已受控。
- DOC 和原生 DOCX 共用项目内的受限 `MsWordDocumentBackend` 适配类。显式令 `render_chart_images=False`，并在实例初始化后设置 `docx_to_pdf_converter=None`、`docx_to_pdf_converter_init=True`，阻止 DrawingML 的惰性转换器发现。适配类作为 Docling Word format option 的 backend 注入，不能修改第三方安装文件。原生标题、段落、表格及普通嵌入图片仍按原路径解析，仅需外部渲染的矢量图形增强不启用，记录诊断，不能伪称已解析这些图形内容。
- 在受控解析子进程完成依赖导入、开始读取输入前安装进程启动拒绝钩子，拒绝 `subprocess.Popen`、`os.system` 和 `os.posix_spawn` 等 Python 审计事件。这样其他 Word 图形分支若意外尝试外部渲染，也不会创建 soffice。若该调用未被适配类避免，则作为 `PARSER_EXTERNAL_PROCESS_DENIED` 失败，不容许继续默认转换。兼容性测试覆盖锁定版所有调用位置，升级依赖后必须重验。该钩子约束可信解析依赖的调用行为，不宣称是恶意原生代码的操作系统沙箱。
- 解析进程超时执行 terminate，等待最多 5 秒，再 kill 并 wait，随后清理临时 DOCX 和目录。Linux 进程终止与资源回收是本轮部署验证目标。进程崩溃或 OOM 记录 `PARSER_PROCESS_FAILED`，不能一直保留 processing。
- 不保存整份文档的 page images，不预生成所有页面 PNG，设置 `generate_page_images=False`。模型内部批次受锁定版配置约束，图片生成只为需要的图形开启。300 页上限、单进程并发和容器资源共同限制资源占用。建议测试配置 4 vCPU、8 GiB，总体峰值 RSS 要记录，数值不是已测结论。
- 不实施流式逐页提交、断点 OCR 或分布式作业队列。文本/块仍在解析完成后统一提交，故有限文档仍有随内容增长的内存成本。超限或超时明确失败，管理员可调整配置后重试。
- 本地 semaphore 不限制多副本总并发，部署按副本数规划内存，沿用文档 advisory lock 防同一文档重复处理。系统崩溃后的启动恢复必须先执行 §5.3 的持锁状态/向量核对，再决定重跑阶段。
- 每个任务的临时 DOCX、裁剪和转换 profile 都以任务目录或 helper 的一次性目录隔离。解析阶段不会创建 LibreOffice profile。超时测试同时运行另一任务，按任务 PID、profile 和路径核对回收，不得按进程名批量终止或删除通配临时目录。服务整体被杀时依赖容器生命周期回收其进程，重启清理本服务过期任务目录前核验持锁状态，不能删除另一存活任务的数据。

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

#### 4.3.1 表格选证与回答使用相同的定位上下文

为每个候选块构造一个共享的证据对象，包含 `document_id`、当前显示文件名 `document`、`chunk_id`、`content_type`、`section_heading`、`table_index`、`page/pages` 和正文。标识字段均从数据库读取，章节和表序与正文分字段序列化，不能混作模型生成的事实。

- 选证步骤 `_relevance_prompt` 的每条 excerpt 在原有 index/text/label 之外显式包含上述定位字段。回答步骤使用同一个证据序列化器，将被选块的定位字段与正文一并交给回答模型，不能仍只传 label 和 text。选证可截取正文用于相关性判断，回答使用完整目标表，定位字段不得在两步间被截掉或改变。
- 对明确指名文件的提问，先以当前文档列表解析完全匹配的文件名或明确的 document_id，生成服务端 `question_scope`。文件名带 ` (n)` 时视为不同显示名，不能模糊归并。对明确的“第 N 表/表 N/table N”和引号中的章节标题，在该文档内解析到存储的 table_index 和章节链。无法唯一匹配时返回明确的文档证据不足错误，不推测限定条件。
- 已解析出精确文档/表格定位时，直接按 document_id 与 metadata 表序读取目标表块，或将这些约束作为检索硬过滤，不依赖未过滤 top-k 中恰好含有它。资格判断前排除其他文档和不匹配表格，不能把同答案的 DOCX 当成 DOC 的证据。只有文档限定而没有表序的提问，仍在该文档内按问题选证。
- 选证输出仍为现有候选 index。服务端校验 index、去重，并检查每一块满足已解析的文档/章节/表序约束。单表事实题必须恰好选择一个目标 table 块，章节信息已在该块上下文内，不额外选标题块充当事实证据。错误选择、不足证据或限定不唯一时终止本次文档回答并发出安全的 SSE error，不向结构化 SQL 回退以猜出数字。未显式限定文档的原有一般问答路由保持不变。
- 回答上下文只包含校验后的选中证据，并要求只使用其正文作答。`sources` 精确由这组证据构建，不能将所有检索候选自动列为来源。单表题的 sources 长度为 1，文档 ID、块 ID、table_index 必须同时匹配标准答案。

这使表格定位参与资格筛选、选证、回答和出处四个环节。不得仅凭 UI 出现“表 2”或答案恰为 29 个月就判定消歧成功。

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
- 文档能力启动预检采用非致命的能力状态记录。缺包、缺模型、不可读路径和文档路由配置冲突不使 FastAPI lifespan 抛异常，不让可选能力使整个 API readiness 失效。原有数据库/迁移门禁保持不变。这样前端仍能登录和列出已有文档，POST/retry 可返回明确 503，其他格式及核心服务可继续使用。每次 POST/retry 重新核对文件依赖和模型清单，恢复模型文件或权限后可再次请求，不要求重启服务才能清除旧预检失败状态。缺包或系统依赖通过重建正确镜像修复，不在存活服务中临时安装。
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
| `OCR_FAILED` | OCR 模型不可加载、引擎错误或按模式核对必需内容区域/最终块失败，包括 force 丢失原生标题或正文，禁止静默切回无 OCR 路径 |
| `NO_EXTRACTABLE_CONTENT` | 空文件或全空白文档，无块，整份失败 |
| `PDF_PROVENANCE_INVALID` | 无法可靠定位原始页码或越界，整份失败 |
| `TABLE_EXPORT_FAILED` | 表格存在但导出失败，整份失败，不丢表后 ready |
| `PARSER_PROCESS_FAILED` | 子进程非正常退出、OOM 等，父进程存活时记录失败，服务整体中断则启动恢复 |
| `PARSER_EXTERNAL_PROCESS_DENIED` | Word 解析器尝试启动禁止的外部转换，未启动子进程即失败，提示依赖兼容性问题 |
| `VECTOR_CLEANUP_FAILED` | 持锁后的孤立向量清理未成功提交，停止后续写入，可修复存储故障后 retry |
| `INGEST_STATE_INCONSISTENT` | 状态与已提交块/向量不一致，保留数据并失败，禁止盲目删除已提交块向量 |

保留 Docling conversion status 和页面错误摘要，`partial_success` 若涉及正文、表格、页码或 OCR 必需区域缺失则失败。只有 §3.1.1 正向豁免的独立图表增强失败可沿用已有 best-effort 行为。每个原页必须通过该节的按模式覆盖及最终块门禁。“原生标题仍存在但扫描正文没有布局框”“正文布局框存在但 OCR 为空”“force 下原生正文全空”和“force 下扫描正文保留但原生标题丢失”均为 `OCR_FAILED`。任何已被过滤或未进入最终块的识别框均不计覆盖。禁止用整页或整份文档非空替代逐区域核对。

### 5.3 一致性、重试与清理

所有必需转换、OCR、表格和页码检查在 `_store_chunks` 前完成。保留现有两阶段事务和 session advisory lock。关系块与 processing→extracting 的状态提交必须原子完成，向量 store 的独立提交不能作为关系块已提交的证明。异常补偿之外，上传后台、retry 和启动恢复统一进入以下持锁恢复流程，不能在恢复入口直接调用摄取。

| 持锁后重新读取的状态 | 已提交数据 | 必须执行的动作 |
| --- | --- | --- |
| processing，含 failed 被 retry 转回 processing | 当前文档无已提交块 | 在独立清理事务中删除该 document_id 的孤立块向量及属性向量并提交，成功后才转换/解析/写新块 |
| extracting，含 failed 且有完整块被 retry 转回 extracting | 已提交块及一一对应的有效块向量 | 保留全部块和块向量，只清理该文档残留属性向量并提交，然后重跑语义事务 |
| processing 却有已提交块，或 extracting 却无块/块向量不全 | 不符合两阶段提交不变量 | 写 `INGEST_STATE_INCONSISTENT`，保留已提交数据，不盲目清库或重新摄取 |
| ready、failed 未收到显式 retry 或原件已删除 | 不属于可恢复执行 | 不写新块，沿用现有终态或原件缺失错误 |

具体顺序为获取 advisory lock、重新读取当前状态及已提交块、执行并提交对应的向量清理、转换/解析与块事务、语义事务、释放锁。清理不与后续可能回滚的摄取/语义事务合并。清理失败写 `VECTOR_CLEANUP_FAILED`，不开始转换、不写新块/向量，释放锁后等待显式 retry。重复清理幂等，只按 document_id 限定范围，始终保留其他文档。

新摄取记录本次 chunk UUID，部分 embedding 失败即整体失败。向量已写入而块事务失败时尽力按本次 UUID 补偿删除，但这不是恢复正确性的唯一机制。若进程在向量提交后、关系事务提交前被杀，异常处理可能完全未运行。重启后 processing 且无块必须先清理该文档孤立向量，清理提交后再创建新 UUID。旧向量不能与本轮向量并存。

块向量的有效性按当前文档的 chunk UUID 集合与向量 ID 集合相等检查，并要求每个 ID 计数为 1，不能只比较总数。extracting 的有效块集合不因语义失败而改变。语义开始前只删除该文档属性向量，语义事务回滚的孤立属性向量在下次 retry 或 extracting 启动恢复时再次清理，禁止调用会删除有效块向量的全量 helper。

失败文件分为三类，恢复路径见 E6a–E6c。接收前 503 没有文档 ID，修复后重新上传。坏原件进入 failed，保持字节不变的 retry 仍失败，修复内容后另传新 ID。只有解除受控超时或恢复临时依赖/存储故障，才期望同 ID retry 到 ready。不得把重试视为修复坏文件的操作。

临时文件使用独立目录、最小权限并在异常路径清理，转换不执行 shell 拼接。沿用 Docling 的宏与外链更新禁用设置。这些设置无法证明对所有恶意 OLE、远程图片和嵌入对象完全沙箱隔离。本轮使用授权合成样本，完整敌对文件隔离和系统级网络沙箱不在范围内，该残余风险须写入最终部署说明。

## 6. 依赖和可复现部署

### 6.1 依赖与制品

- Python 使用仓库要求的 3.12，继续由 uv 管理。现有锁中 Docling/Docling Slim 为 2.140.0、RapidOCR 为 3.10.0、PDFium 为 4.30.0。当前锁未包含 ONNX Runtime，实施时通过 `uv add` 在对应 extra 中加入 ONNX Runtime 及直接使用的 olefile，提交完整 uv.lock。不得在服务启动时 pip install。
- 增加 Docker build 参数选择 `hosted` 和 `full` 文档依赖，默认保留轻量 hosted。full 安装完整 unstructured extra、上述 OCR 运行时及 LibreOffice Writer、简中/英文字体与必要系统图形库。用原 Dockerfile 增量构建，不另造安装器。
- 基础镜像、OS 包版本和镜像 digest 写入构建记录。系统字体至少覆盖 Noto CJK 和拉丁文字，转换测试核对中文未变为空框。LibreOffice 本机 24.2.7.2 只作环境盘点，full 镜像中的确切版本必须在实施提交中固定并验证，不能声称它与当前 Ubuntu 基础镜像默认包一致。
- 布局、表格和 RapidOCR 检测/分类/识别模型在构建或发布准备阶段预取，登记版本、下载来源、许可证、SHA-256、挂载位置。布局/表格使用 `artifacts_path`，RapidOCR 各模型与字符表使用明确的本地文件路径。运行时使用非 root 用户，模型文件只读，若库需写缓存则提供单独可写缓存目录。
- full 的模型清单和安装包固定后，非致命的文档能力启动预检验证清单及可导入性，缺失时按 §5.1 保留 API 的 503 响应路径。解析路径不依赖临时下载，测试在禁止下载的条件下跑一次，防止缺模型时偷偷联网补齐。
- 添加 Compose full 覆盖文件、DEFA-41 独立验收覆盖文件及 Helm full values 示例，配置 EXTRACTOR=auto、OCR_MODE=auto、模型路径、资源和 uploads 持久卷。backend 负责文档解析，OCR 参数不配给结构化 ingestion-service，但数据库隔离配置必须覆盖所有使用数据库的服务。Helm 只做模板渲染验证，本轮不部署集群。
- 不更新公共 skills，部署步骤由 `DEPLOYMENT.md` 的文档扩展小节拥有，避免复制现有 Helm/Compose 安装步骤。补充容器依赖归属和许可证说明。

### 6.2 实施后的执行顺序

以下命令使用本 SDD 规划的新文件名，当前不能直接当成已存在的安装步骤。实施交付时须使其与实际制品一一对应。

主验收只采用独立 Compose PostgreSQL，不采用宿主机 5432 的替代方案。项目名固定为 `defa41-documents`，库名固定为 `auto_ontology_defa41_test`，测试凭据单独生成并保存在不入 Git 的 `.env.defa41`。系统依赖用 full 镜像复现，原生 uv 仅辅助开发，连接目标也必须为该容器映射的 55441。

`docker-compose.documents-full.yml` 负责镜像依赖与模型，另以 `docker-compose.defa41-test.yml` 最后覆盖所有部署隔离项。要求 Docker Compose 至少 2.24.4，以 `!override` 完全替换 ports/env_file 列表，不能让默认端口或宿主 `.env` 随列表合并继续存在。本轮只读盘点的 CLI 为 2.32.4，满足版本前提，但新覆盖文件尚未实施，不能声称已完成展开或部署验证。

| 对象 | 最终展开后的强制值 |
| --- | --- |
| postgres | 本项目 pgvector 容器，`POSTGRES_DB=auto_ontology_defa41_test`，唯一宿主映射 `127.0.0.1:55441:5432` |
| backend、ingestion-service、auto-ontology-migrate、frontend-migrate、frontend | 全部为 `POSTGRES_HOST=postgres`、`POSTGRES_PORT=5432`、`POSTGRES_DATABASE=auto_ontology_defa41_test`，同一套独立测试用户及密码 |
| frontend 与其 build 参数 | `PYTHON_API_URL=http://auto-ontology:3001`，不得从宿主配置带入另一个 backend |
| 对外服务端口 | frontend 为 `127.0.0.1:33041:3000`，backend 为 `127.0.0.1:33141:3001`，ingestion 为 `127.0.0.1:33241:3002`，不保留原 3000/3001/3002 映射 |
| 服务 env_file | 完全替换为 `.env.defa41`，显式 environment 再固定上述数据库值，不能只替换 env_file 却保留原 environment 覆盖 |
| 容器名称 | 覆盖原 Compose 的固定 container_name，为每个服务设置唯一 `defa41-...` 名称，包括两项迁移和可选 pgadmin，避免原项目名绕过隔离 |
| 卷与网络 | 使用项目名前缀的全新 PostgreSQL、uploads 和缓存卷及默认网络，无 external 卷、共享库挂载、host network 或 host-gateway 数据库地址 |
| pgadmin | 不在验收启动服务集合或依赖闭包内，如手动开启只连接该测试库，单独端口 33541 |

保留原依赖的迁移/健康条件是允许的，因为依赖闭包中的 postgres 已经是独立容器。不能依靠显式服务列表来排除 depends_on，也不能用 `--no-deps` 绕过迁移准备。预期依赖图如下。

```mermaid
flowchart LR
  F[frontend] --> B[backend]
  F --> FM[frontend-migrate]
  B --> P[本项目 postgres]
  B --> BM[auto-ontology-migrate]
  B --> I[ingestion-service]
  I --> P
  I --> BM
  BM --> P
  FM --> P
```

实施后首先运行以下展开检查，保存脱敏的服务、依赖、端口、连接目标和卷清单。完整 config JSON 可能包含测试密码，不上传或提交未经脱敏的文件。

```bash
docker compose --env-file .env.defa41 -p defa41-documents -f docker-compose.yml -f docker-compose.documents-full.yml -f docker-compose.defa41-test.yml config --format json
docker compose --env-file .env.defa41 -p defa41-documents -f docker-compose.yml -f docker-compose.documents-full.yml -f docker-compose.defa41-test.yml build auto-ontology
helm template defa41 helm/auto-ontology -f helm/auto-ontology/values-documents-full.yaml
```

启动顺序为独立 postgres、预迁移目标核验、两项迁移、ingestion/backend、frontend。展开检查必须计算 frontend 的完整 depends_on 闭包，逐一断言上述五个客户端配置，不能只运行 `config --quiet`。在执行 Alembic 和 Prisma 之前，各迁移容器用自身实际连接参数进行只读预检，断言 `current_database()` 为允许的固定测试库、`inet_server_addr()/inet_server_port()` 指向本项目 postgres 容器地址及 5432，并与 `pg_control_system().system_identifier` 的项目基准一致。测试用户若无读取集群标识权限，可由仅限此测试容器的初始化管理员采集，再用客户端连通目标/库名匹配核对。预检不通过则拒绝启动迁移。

只读盘点宿主机 5432 端口占用作为避让记录，不要求读取共享库业务数据或取得其管理员权限。验收展开结果不得将任何客户端指向该服务，运行中不对它做迁移。迁移与上传后再次从 backend、ingestion、前端连接分别查询当前库及服务地址，与预迁移目标比较。独立库准备现有 Chat 所需的最小结构化合成数据与已编译语义层，并记录步骤，禁止修改前置检查。

原生辅助测试使用 `.env.defa41` 对应的测试用户、`POSTGRES_HOST=127.0.0.1`、`POSTGRES_PORT=55441` 和同一测试库名，先核对连接身份再运行 `uv sync --frozen --extra unstructured` 和测试命令。不得直接在继承了默认 `.env` 的环境中执行 `uv run alembic upgrade head`。端口占用时先报告冲突，不停止已有服务或自动回退到 5432。

验证 backend readiness、前端登录、文档功能开关、模型与 LibreOffice 预检后，从 UI 和 API 上传样本。等待 ready/failed 后走真实 Chat SSE 请求，保留 sources 和会话刷新后结果。证据使用管理员受控访问并脱敏，不提交凭据、连接串或真实业务文件。

回滚采用原 hosted 镜像与 OCR_MODE=off，保留上传卷和数据库，旧版会忽略新增 JSON 字段。已 ready 的 DOC/OCR 块可继续读取，旧版无法重新摄取 DOC 或扫描件，必须明确说明。不得为了回滚清库，配置/模型变更后的重建使用现有文档删除并重传流程，在测试库验证清理效果。

## 7. 合成样本与测试设计

### 7.1 样本清单

仓库计划新增 `dev_tools/defa41/` 生成器、样本 manifest 和端到端验证记录模板。样本随代码交付，或作为固定哈希附件交付并给出重建命令。manifest 包括生成器版本、输入文本、文件 SHA-256、类型魔数、页数、每页标准文本、关键事实、表格序号、生成依赖和允许误差。

| 样本 | 标准答案及结构 | 本轮状态 |
| --- | --- | --- |
| image-only-retention-memo.pdf | 纯图片 1 页，COPPER-829、83 months，原页 1 | 本地存在，历史摄取失败 |
| retention-zh-scan.pdf | 简中清晰扫描，铜档案留存代码 COPPER-829，83 个月，原页 1 | 待生成 |
| retention-mixed.pdf | 第 1 页原生正文，第 2 页纯白，第 3 页扫描，第 4 页原生标题加扫描正文，每个必需内容区域有唯一 token；故障分别覆盖第 4 页正文无布局框/OCR 空、force 第 1 页 OCR 全空、force 第 4 页仅扫描正文有 OCR 及最终块丢失文字 | 待生成，故障在解析/组块边界注入，不改变原 PDF 标准答案，其他页保持正常 |
| retention-cross-page-table.pdf | 第 2–3 页为同一张跨页原生表格，第 2 页表头及行、第 3 页续行各有唯一 token，manifest 标注同一表及每行原页 | 待生成，预期 table source 的兼容 page=2、完整 pages=[2,3] |
| orion-warranty-handbook.doc | 真实 Word 97–2003，标题、章节、原生表格，标准扫描仪 14 个月、工业扫描仪 29 个月 | 当前样本目录缺失，待从合成 DOCX 通过 LO 的 Word 97 过滤器生成 |
| warranty-zh.doc | “基础保修”章节第 1 表为工业扫描仪 29 个月，“延长服务”章节第 2 表为同一设备 47 个月，使用原生表格 | 待生成，两个问题必须分别限定章节及表序 |
| warranty-drawing.doc | 含原生标题、29 个月保修表及需要 LibreOffice 渲染的 DrawingML/EMF 图形 | 待生成，用于解析外部进程拒绝和解析超时回收，不能只使用普通 PNG |
| retention-300-scan.pdf | 固定 300 页清晰 A4 扫描，每页两行中英正文和唯一页 token，原生文本层为空 | 待生成，默认候选预算下应 ready，301 页派生样本应失败 |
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
| U1 | 路由矩阵、未知配置、case-insensitive `.DOC`、UI 扩展名一致、缺 Python 包/LO/模型时应用仍可服务且上传返回 503，off 的文本 PDF 不误依赖 OCR |
| U2 | OCR auto/force/off 精确选项；auto/force 正常混排均保留原页 1/3/4 全部区域 token，第 2 页纯白可跳过且不重编号；auto 仅以合并保留且进入最终块的可见 native 抵扣，输入 native 未保留且无替代 OCR 时失败；标题保留但扫描正文无布局框、OCR 空、覆盖不足均失败；force 第 1 页 OCR 全空、第 4 页仅扫描正文有 OCR 而漏原生标题，其他页正常时仍分别整份 OCR_FAILED，原页/区域可定位且零持久块/向量；两模式均拒绝用过滤前框、未进入最终块或只进入错误原页块的文字证明覆盖 |
| U3 | 正文与 table 不重复，整页扫描图不二次 VLM 转录，独立图表继续保留，不跨页误去重 |
| U4 | 真实 CFB 校验、DOC 转换 helper 参数、临时产物清理、转换失败/超时进程组清理、含 DrawingML 的 DOC 解析不启动 LO、解析超时无遗留且并发任务不受影响、中文标题与表格正确 |
| U5 | 文档身份/表序/章节在选证与回答两步上下文相同，限定单表选择恰好一块，校验错误表被拒绝；跨页表格的 page_number=2、page_numbers=[2,3] 映射为 source.page=2、source.pages=[2,3]，完整页集合排序去重；sources→SSE→会话持久化→刷新重放→UI 全程保持该集合，不丢续页、不重复或改序，UI 显示两页，旧消息仍显示 |
| U6 | 原文本 PDF/DOCX/HTML/TXT 路由与旧出处回归，不改变 Chat 前置条件和权限 |
| U7 | 解析超时及子进程异常、300/301 页边界、全空白/非白未识别、partial_success、表导出失败、部分 embedding；启动恢复先清孤立块向量、清理失败不写入；语义重试保留有效块向量 |
| E1 | API 上传英文扫描 PDF，202→processing→extracting→ready；主题非空、属性非空分别断言，块 ID 集合与块向量 ID 集合相等且每 ID 计数 1，属性与其对应向量另行核对，四类数量不要求相等；Chat 代码/期限及原第 1 页正确 |
| E2 | UI 上传中英扫描，状态可见，询问两项事实，Sources 及刷新后的会话出处一致，保留截图和 SSE 原始响应 |
| E3 | auto/force 分别真实解析正常混排，原第 1/3/4 页各必需区域 token 恰出现一次，第 2 页纯白无块且不改变后续原页码；固定 300 页扫描核对每页 token/正文错误率/重复；4 vCPU/8 GiB、候选默认值下 300 页最终 ready、本地解析不超过 900 秒，301 页为 PDF_PAGE_LIMIT；分别记录排队、转换、解析、embedding、语义耗时和峰值 RSS |
| E4 | UI/API 各导入一次真实 DOC，按 §7.3 指名各自文件名及表格提问，答案分别为 29 或 47 个月，唯一 source 的 document_id、chunk_id、table_index 精确匹配目标；其他表、重复导入和同答案 DOCX 均不能混引 |
| E5 | 文本 PDF 回答 37 天和 USD 19，DOCX 回答 29 个月；跨页表格问题使用第 3 页续行事实，唯一目标表 source 的 page=2、pages=[2,3]，SSE、会话持久化及刷新重放和 UI 完整保留两页；页码/表格/旧格式消息出处正确 |
| E6 | 分别执行 §7.4 的接收前拒绝、坏原件、受控超时和恢复用例，分开记录 API/UI/存储断言，不将所有失败都解释为同 ID 可恢复 |
| E7 | 独立 Compose 库复现 E1/E4/E5，展开依赖闭包、全部数据库客户端及端口/卷并核对迁移目标，禁止模型下载仍成功，轻量 hosted、Helm 模板和权限负向测试通过 |

E1/E4 必须走真正上传和产品 Chat，辅助 `unstructured_ao.ask` 可诊断但不替代验收。对关键问题各开独立会话重复 3 次，答案事实与出处全部正确才通过，出现失败保留原始输出并修复，不能只展示成功重试。没有答案的负向问题不得从其他设备表格编造数字。

UI/API 两次导入属于不同文档，测试必须记录各自 ID 和预期显示名，避免重名后误认出处。所有 SQL 证据只读查询测试库，通过 document_id/chunk_id 关联原文件、块、属性证据与向量。日志、截图、SSE、依赖/模型清单和 commit 共同构成证据包。

E3 的 300 页预期是对固定、清晰、每页两行的上限样本在候选默认预算下到 ready 的承诺，不是任意 300 页版式均可在 900 秒完成的性能保证。若固定样本超时/OOM，E3 不通过，必须提交实际证据并修订默认值、样本约束或实现后再审，不能把 failed/timeout 也算上限验收成功。另以缩短测试 timeout 注入的超时用例验证 failed/清理，该用例与正常 300 页性能用例分开。语义/embedding 延迟单独披露，ready 总耗时不等同于 900 秒解析预算。

### 7.3 表格消歧的固定问题与身份断言

中文双表的必测问题分别为“根据 `warranty-zh.doc` 的‘基础保修’章节第 1 表，工业扫描仪保修期是多少个月？”和“根据 `warranty-zh.doc` 的‘延长服务’章节第 2 表，工业扫描仪保修期是多少个月？”。标准答案分别为 29、47 个月。manifest 保存同一 document_id 对应的两个不同 table chunk UUID 和章节/表序。断言每次 sources 长度恰为 1，四元组 `(document_id, chunk_id, table_index, section_heading)` 与所问表一致，正文包含正确行，不包含另一表期限。

单测捕获选证和回答的真实 prompt，分别断言目标文件名、文档 ID、块 ID、章节、表序存在且值相同。注入选证模型返回另一个表的 index，必须在调用回答模型前拒绝，不能仍输出正确数字后挂错来源。目标表未检索到、章节与表序冲突或重复限定不唯一时应报证据不足，不猜答案。

E4 的 UI 首次上传、API 重复上传、同答案 DOCX 并存时，记录每份实际 Document.name 与 ID。比如第二份为 `warranty-zh (1).doc`，问题必须明确使用该完整名字，不得仍问原文件后把任意副本来源算通过。DOCX 回归使用其独立文件名限定，必要时将 E5 放入单独的合成语料集合。资格筛选错误的负向测试则刻意让这些副本并存，证明硬过滤确实生效。

### 7.4 失败、进程清理与启动恢复的分项验收

| 用例 | API 断言 | UI 断言 | 文件、进程与存储断言 |
| --- | --- | --- | --- |
| E6a 接收前缺模型/依赖 | 已满足数据库/迁移条件时，缺 OCR 模型启动的 health/live 与 health 均 200，列表可用，PDF POST 为 503；恢复模型后重新 POST 为 202 并到 ready | 前端仍可访问，显示上传请求的依赖错误，不出现虚构 failed 行；重新上传后显示新任务 | 首次请求无 document、上传目录、块或向量增量；后一次新建 ID 正常。缺包/LO 用各自格式重复测，不把已有 failed ID 的 retry 混入本例 |
| E6b 不可解析原件 | 坏 DOC/PDF POST 为 202 后 failed；原字节不变的同 ID retry 仍 failed；修复后的文件另传并获新 ID 到 ready | 原失败项及错误保留，可看到新上传项，不能把新 ID 状态展示为旧任务修复 | 两次旧 ID 尝试的原件 SHA-256 不变、零块/零向量；修复原件产生独立目录和 ID；旧错误不得被改文件内容隐瞒 |
| E6c 临时转换/解析超时 | 正常原件加受控挂起后 202→failed，解除挂起再对同 ID retry 为 202→ready | 原项显示 DOC_CONVERSION_TIMEOUT 或 DOCUMENT_PARSE_TIMEOUT，重试后同一行到 ready，无重复新行 | 转换超时无该任务 soffice/profile；含图形 DOC 的解析阶段超时无新 soffice/profile，解析 PID 被回收，临时 DOCX/裁剪清理；与另一并发转换任务的 PID/文件/最终结果隔离；重试块向量一一对应 |
| E6d 写向量后、块提交前中断 | 故障注入使进程中断而非抛出可捕获异常，重启自动恢复 processing，最终 ready；孤立向量清理失败时 failed 且不继续解析 | 重启后原行恢复到 ready 或展示 VECTOR_CLEANUP_FAILED，无重复文档 | 中断点先证明向量已提交、关系块未提交；恢复持锁后删除该 ID 旧向量并独立提交，随后产生新块；ID 集合相等、每块一向量，其他文档前后快照相同 |
| E6e 语义失败/语义阶段中断 | 已提交块后语义失败，原 ID retry 或 extracting 启动恢复到 ready | 同一文档从失败/抽取中到 ready，不重新上传 | 保存块 UUID、正文、块向量 ID/内容快照；重试前仅清残留属性向量；块及块向量逐项不变，属性向量与新属性对应，无孤立项，其他文档不变 |
| E6f auto 混排扫描正文缺失 | 第 4 页可见原生标题合并后仍在最终块中，分别注入“扫描正文无布局框”“布局框有但 OCR 空”“覆盖低于 95%”，均 202→failed 且 OCR_FAILED | 显示原第 4 页及扫描正文区域覆盖错误，不能显示 ready | 其他页正常也整份零持久块/零向量；纯白第 2 页不被当作错误。另在 auto/force 各注入 OCR 原始结果非空、合并后被过滤或最终组块删掉该段文字，必须同样失败且无 embedding 调用 |
| E6g force 原生正文页丢失 | 同一 retention-mixed.pdf，仅令原第 1 页 OCR 全空，第 3/4 页正常，202→failed 且 OCR_FAILED，不能因其他页有块而 ready | 明确显示原第 1 页及原生正文对应区域错误 | 输入第 1 页仍有原生正文，但 FULL_PAGE 未保留它，不能抵扣；embedding 调用为零，持久块/块向量/属性向量均为零，其他文档不变；第 2 页纯白可跳过 |
| E6h force 混排标题丢失 | 同一 PDF，仅令原第 4 页 OCR 正常识别扫描正文、漏掉原生标题，第 1/3 页正常，202→failed 且 OCR_FAILED | 明确显示原第 4 页及标题区域错误，即使该页已有扫描正文仍显示失败 | 必需标题区域不能由输入 native 或扫描正文框抵扣；embedding 调用为零，持久块/块向量/属性向量均为零，其他文档不变。解除各项注入后 auto/force 均 ready，第 1/3/4 页全部区域 token 正确，第 2 页跳过且原页序不变 |

E6c 的并发测试临时将本地并发设为 2，故障任务与健康任务使用不同 ID 和专属目录，分别记录 PID/子进程。验证结束恢复候选默认并发 1。不得通过仅检查“父 Python 已退出”来证明 soffice 已清理，也不得杀死另一个任务来凑出无残留结果。

### 7.5 实施验证命令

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
| S2 解析与恢复 | `docling_extract.py`、`ingest.py`、`vectorstore.py`，新增 `legacy_doc.py`、`parse_worker.py` 及测试 | 独立 OCR 区域覆盖、禁止解析再启动 LO、持锁向量恢复对应 U2/U3/U4/U7 与 E6d/E6e |
| S3 出处与选证 | `search.py`、`ask.py`、document_answer agent、Chat 传输/持久化及前端 types、Sources UI | U5/U6，身份硬过滤、两步上下文相同和历史消息兼容通过 |
| S4 部署与端到端 | Dockerfile、Compose full 与独立测试覆盖、Helm 示例、DEPLOYMENT、依赖 notices、`dev_tools/defa41/` | E1–E7 真实证据、依赖闭包与数据库目标检查及完整本地回归 |
| S5 功能审查 | 实现 commit、测试记录和证据包 | 功能审查 PASS 后才交黑盒 |
| S6 黑盒与用户交付 | 独立验收与部署步骤 | 黑盒 PASS，用户确认，保留剩余风险 |

S1–S4 估计 5–8 人天，包含环境重建、模型预取与 UI/Chat 证据收集。此估算不包含未知的外部模型服务不可用等待。实施发现必须改变 API、原始页码语义、OCR 路由或资源边界时，先同步更新 SDD 并回到相应审核门，不能悄悄改变验收含义。

## 9. 本轮自验与待核验事项

- v0.1 已核对基线、已有样本文件头与哈希、历史记录和本机 LibreOffice 版本，v0.2 已核对 RapidOCR/Word backend。本轮依据服务器提供的最新 Issue 未变报告、完整 FAIL 评论及无其他评论增量继续返工，并按锁中 SHA-256 只读复核 `base_ocr_model.py` 的 FULL_PAGE 单元过滤行为。
- 文档静态自验通过 `git diff --check`、标题/章节引用与代码围栏配对检查、JSON 示例解析及 Bash 示例的 `bash -n`。上轮已认可的架构章节和 E6a–e 逐段比对未变，三个已有样本 SHA-256 与本文一致。这些检查不执行示例命令或验证产品能力。
- 本轮没有安装依赖、修改产品代码、启动服务、迁移数据库或运行摄取/Chat 测试。上述 U/E 用例均为待实施/待执行，尚无本任务产品测试 PASS。
- 待补的实际制品包括真实二进制 DOC、中英/混排/长文档样本、完整镜像依赖与模型清单、新配置与源码实现、API/UI/Chat 端到端证据。
- 默认 OCR off、开启时统一 Docling、300 页/900 秒/120 秒、并发 1 继续作为候选值。95% 区域覆盖门禁现按模式和实际输出证明，新增单元到最终块的临时关联校验及 force 两个反例。禁止 Word 解析二次外部渲染、文档/表格硬限定、非致命能力预检、分阶段向量恢复及独立 Compose 55441 保留上轮设计契约，均尚未实施或产品验证。
- 尚未证明 OCR 精度、模型许可证/下载可达性、8 GiB 容量、依赖兼容、实际转换进程清理或产品 Chat 成功。历史先行结果不能替代这些验证。
- 本设计不新增产品权限或推广未登记本体，不改变独立功能审查与黑盒门禁。

## 10. 审核意见逐轮处理

### 10.1 v0.1 → v0.2

来源为审核 FAIL 评论 `01a2ba66-c82b-760b-8d0b-77987e570134`，审核对象为 `6b4b55df` 的 v0.1。以下“修订”仅表示设计文字及验收契约已补充，不代替复审 PASS。

| 意见 | v0.2 修订位置与处理 | 待实施验证 |
| --- | --- | --- |
| P1-1 混排漏识别 | §3.1.1 独立于原生标题和布局输出逐区域建立扫描需求及覆盖检查，明确空结果失败、纯白跳过和图表豁免限制 | U2/U7、E6f，正文无布局框、OCR 空与覆盖不足均不写块 |
| P1-2 表格消歧 | §4.3.1 共享定位上下文，明确文档/章节/表序硬限定及单表来源校验；§7.3 固定 29/47 个月双表问题及副本隔离 | U5、E4，捕获两步 prompt，答案及唯一来源四元组精确匹配 |
| P1-3 超时清理 | §3.3 承认原生命周期假设有误，受限 backend 禁止再次发现 LO 转换器，解析子进程拒绝启动外部进程 | U4/U7、E6c，含 DrawingML 的 DOC 解析超时，无残留并保持并发任务正常 |
| P1-4 向量恢复 | §5.3 统一持锁恢复入口，processing 无块先清孤立向量并独立提交，extracting 保留有效块向量只清属性向量 | U7、E6d/E6e，实际中断重启与语义失败 retry，清理失败不继续写入 |
| P1-5 失败验收 | §5.1 保留缺能力时的 API 503 服务路径；§7.4 分列接收前拒绝、坏原件、临时超时的 API/UI/存储断言 | E6a/E6b/E6c，分别重新上传、坏原件仍失败/修复后新 ID、解除超时后同 ID retry |
| P1-6 部署隔离 | §6.2 选定独立 Compose 库，替换端口/env_file/容器名，覆盖全部客户端及两项迁移，展开依赖闭包核对实际目标 | E7，独立库 55441、默认依赖不误连宿主 5432，迁移前后连接身份一致 |
| P2 候选默认值与计数 | §3.3 保留候选值，§7.2 明确固定 300 页应 ready 及分阶段耗时；E1 分别断言主题/属性与各自向量对应关系 | E1/E3，默认预算超时不能算成功，数量不跨类别等同 |

### 10.2 v0.2 → v0.3

来源为最新 FAIL 评论 `01a2ba74-62c7-7992-8522-010a0a7977fe`，审核对象为 `4dc99636` 的 v0.2。该轮在设计层面认可上表 P1-2 至 P1-6 和 P2，P1-1 仍未通过。以下处理等待独立复审，不表示已获 PASS。

| 意见 | v0.3 修订位置与处理 | 待实施验证 |
| --- | --- | --- |
| P1-1 FULL_PAGE 丢弃原生文字后可能静默漏页 | §1.1 承认原扣除规则与锁定版行为冲突；§3.1.1 按模式定义证据，force 全部必需内容由保留 OCR 证明，auto 仅使用合并保留且实际输出的可见 native；两者都在最终组块/去重后核对原页及文字关联，过滤框不能抵扣；§5.2 同步错误判据 | U2、E3、E6f–h；分别注入 force 第 1 页全空、第 4 页漏标题，其余页正常仍 OCR_FAILED、指出原页/区域、零块/向量；两模式最终块丢字均失败；纯白第 2 页和正常混排继续正向通过 |
| P2 跨页表格 pages 完整性 | §7.1 增加固定跨页表格样本，U5/E5 恢复兼容首个 page 与完整 pages 的显式断言，并覆盖 SSE、持久化、会话刷新重放及 UI | 同一表 page=2、pages=[2,3]，续页事实可回答，集合不丢失、不重复、不改序，旧消息兼容 |
