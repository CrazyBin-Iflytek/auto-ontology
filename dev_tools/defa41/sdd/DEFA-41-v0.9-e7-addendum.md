<!--
SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
All rights reserved.
SPDX-License-Identifier: Apache-2.0
-->

# DEFA-41 增量 SDD v0.9 · E7 验收范围

**待独立 SDD 审核。** 以下操作在审核 PASS 后由开发实施。

## 1. 生效范围

依据为创建者决定 `01a2c067-6f91-7248-a676-603560c783e7`、已批准的 v0.3（`14f8a14a`）、[v0.8 增量](DEFA-41-v0.8-addendum.md)（`11eb8984`）及实施版本 `9c1d0a2a`。既有证据见[实施记录](../IMPLEMENTATION.md)和工单附件 `01a2c018-c80e-774a-8fae-600f302cf768`。本增量只替换[原 SDD](../../../docs/design/DEFA-41-scanned-pdf-legacy-doc-sdd.md) §7.2 的 E7 验收行及其部署验证方式。E1–E6、§7.3 表格选证、v0.8 调用预算与并发契约、产品默认配置及既定质量标准继续有效。保留原风险记录，包括文件名意图的 schema 重试，以及负向问题虽正确拒答、内部相关度判断仍误选表格。

| 条目 | 本次判定 |
| --- | --- |
| E7-A 本机隔离 Compose | 必验。用当前交付代码的离线增量镜像，从真实 UI/API 复现 E1、E4、E5，验证上传终态、答案、来源和刷新回读。 |
| E7-B 本机部署隔离 | 必验。复用既有测试库和卷，核对实际依赖、五个数据库客户端、两项迁移、网络端口、卷、权限和 Helm。 |
| E7-C 轻量 hosted | 本地兼容回归必验。真实远端布局检测及视觉推理联调列为 P1 延期，单独报告「延期／未验证」，不计为 PASS，也不阻塞本次交付。 |

完整 full-profile 的从零构建和发布验证保持延期。E7-A 制品仅用于本机离线验收。Semantica 本轮目录完整返回 6 项，未找到适用的本体或概念 URI，以创建者决定、已批准 SDD 和实际证据为依据。

## 2. E7-A · 离线制品与容器端到端验证

### 2.1 构建、核验与本机推理

1. 选定拟交付提交，记录 Git 完整 SHA、已跟踪输入清单和内容哈希。从该提交导出小型构建上下文。排除 `.env*`、凭据、历史上传与运行日志，不带入其他工作树改动。
2. 用本地镜像查询核实 `auto-ontology:defa41-full-local-cache` 的 ID 为 `sha256:28475a10d7b41bb4053aa9412113f34b1a8ef9ddd1874e41633c30465c396b86`。复用依赖层，离线组装当前 `auto_ontology/`、`unstructured_ao/`、`alembic/`、`alembic.ini`、项目元数据与入口。替换完整的应用源码目录，避免残留已删除模块。对照锁文件及 full 运行要求核对已安装包、Python、LibreOffice 与字体。后端、ingestion 和 Alembic 可共用一份镜像内容，每个角色分别登记验收 tag、镜像 ID、提交和入口。
3. 用已有 Node、包缓存或已核对锁文件的本机依赖离线生成 Next.js standalone、静态资源和 Prisma 产物，组装前端及 frontend-migrate 镜像。记录 Node、pnpm、Prisma 版本与锁文件及产物哈希。构建 Next.js 时设置 `PYTHON_API_URL=http://auto-ontology:3001`，核对产出的 rewrite manifest。验证迁移镜像含当前 `frontend/prisma/`、`frontend/prisma.config.ts`、`prisma/migrate.sh` 和本地 Prisma CLI，记录命令与工作目录。
4. 构建只用现有本地基础镜像和缓存，构建步骤断网。不能拉取新镜像，不能下载大依赖或新模型，不能重开全量构建。运行用 `--no-build --pull never`，迁移容器使用对应的禁构建、禁拉取选项。保留按角色区分的命令、日志、镜像 ID、大小和 `org.opencontainers.image.revision`。在实际容器上复核 image ID、包内源码与迁移哈希、前端产物哈希及入口。源码挂载、tag 或 label 都不能单独作为运行版本证明。
5. 将 `DOCUMENT_MODELS_DIR` 设置为工作树 `.defa41/models` 的绝对路径，只读挂载到 `/opt/document-models` 并加载其中的 manifest。以实际容器用户在限制出网环境校验 17 个模型文件的哈希和可读性，检查 Docling/RapidOCR、LibreOffice、应用工厂及 v0.8 模块。旧镜像挂载最新代码的检查可作对照，须对增量制品再核验。
6. 在任务网络内仅允许内部服务通信及后端访问经 `host-gateway` 映射的本机 `host.docker.internal:11434`。验证 Ollama 可达和对外连接受阻。按 `dev_tools/defa41/serve.py` 设置两个角色为 `ollama`、`OLLAMA_THINK=false`、`defa33-qwen3:8b-ctx16k`，角色地址用本机宿主网关，默认模型与 embedding 的兼容接口用该地址的 `/v1`，embedding 用 `bge-m3:latest`。保留 Ollama 版本、模型标识、实际 v0.8 预算和应用 schema 探针结果。清点同机活动作业与实际在途请求，串行执行上传及问答，基线在途数为 1。保护既有待处理任务，无法安全排除争用时停止有关用例并记录。不改外部配置、不调用外部推理。

### 2.2 样本和断言

完成 §3 的迁移门禁再启动应用，核对健康、登录、已编译合成语义前置条件和文档开关。确认 `UNSTRUCTURED_EXTRACT_ON_UPLOAD=true`，用现有合成语义准备步骤复核数据路径与编译结果，不改 Chat 门禁。使用原样本清单和哈希，逐份记录上传渠道、实际文件名、文档 ID、状态时间线、终态、失败与重试。须使用新上传，保留原鉴权，并通过浏览器和既有 API 验证。可复用 `dev_tools/defa41/serial_upload.py`、`verify_chat.py`。先核实其连接目标与写入边界，保存实际命令和浏览器操作。

| 复现项 | 通过条件 |
| --- | --- |
| E1 扫描 PDF | API 新上传纯图英文 PDF，并在 UI 新上传并验证。记录 202 与 processing → extracting → ready 的状态变化，列表、存储和 UI 均到 ready。主题和属性分别非空。块与块向量、属性与属性向量分别按 ID 一一对应。答案含 COPPER-829、83 个月，唯一出处指向各自新上传文档的目标块及原页 1。 |
| E4 真实旧版 DOC | 校验 CFB magic 和 WordDocument 流。按原 SDD 从 UI 和 API 各导入一次，记录实际完整文件名和不同 ID。中文双表按文件名、章节、表序提问，答案为 29/47 个月，唯一来源的 `document_id`、`chunk_id`、`table_index`、`section_heading` 精确匹配。重复导入、另一张表和同答案 DOCX 均不能混引。记录无匹配事实时的拒答及实际选证。 |
| E5 文本与跨页 | 新上传文本 PDF、原生 DOCX 与跨页表格 PDF。文本 PDF 答案为 37 天和 USD 19、出处原第 2 页。DOCX 答案 29 个月且无虚构页码。跨页用第 3 页续行提问，唯一目标表的 `page=2`、`pages=[2,3]` 在 SSE、持久化、刷新重放与 UI 一致。验证旧格式出处仍可显示。 |

关键问题按原 SDD 各开独立会话重复 3 次，保留每次答案、sources、会话 ID、只读存储断言和浏览器刷新证据。浏览器捕获如留存 SSE，须去除认证和会话密钥。跨页等要求核对 SSE 的用例留存同一会话的流、持久化和刷新结果。HTTP 202、辅助问答、模拟和已有宿主机结果均不能单独证明容器复验通过。

## 3. E7-B · 隔离、迁移、权限和 Helm

1. 复用现有 Compose 项目 `defa41-documents` 和数据库 `auto_ontology_defa41_test`，宿主连接固定 `127.0.0.1:55441`。先核对现有 PostgreSQL、上传卷和挂载身份，后续确认未替换。禁止连接或迁移宿主共享 5432，禁止清库、删除历史数据、执行 `down -v`、清除缓存或修改正式部署。端口冲突时保留证据，不停止无关进程。
2. 用 Compose ≥ 2.24.4，依次合并主配置、full、隔离测试及实施轮生成的离线覆盖文件。离线覆盖只用于该项目，明确本地镜像、网络和删除继承的 build（`build: !reset null`）。保留服务依赖和启动条件。执行下列展开命令，完整输出只能交给本机脱敏检查，输出白名单字段，禁止留存或上传含密码的原配置。

   ```bash
   compose=(docker compose --env-file .env.defa41 -p defa41-documents
     -f docker-compose.yml -f docker-compose.documents-full.yml
     -f docker-compose.defa41-test.yml -f .defa41/compose-e7-offline.yml)
   "${compose[@]}" config --format json | python .defa41/audit_compose.py
   ```

   检查脚本由实施轮提供。保存前端的递归依赖图和启动条件。五个客户端 `auto-ontology`、`ingestion-service`、`auto-ontology-migrate`、`frontend-migrate`、`auto-ontology-frontend` 均须使用项目内 `postgres:5432/auto_ontology_defa41_test`。核对 env_file 被覆盖，镜像、网络、卷、项目标签和服务身份正确。宿主发布端口仅为 loopback 的 55441、33141、33241 和 33041。pgadmin 不进入启动闭包，不使用 host network 或共享库挂载。host-gateway 仅供本机 Ollama。启动后按实际容器网络、端口和挂载再核对一次。
3. 迁移前，从既有 PostgreSQL 记录 `current_database()`、`inet_server_addr()`、`inet_server_port()` 和 `pg_control_system().system_identifier`。测试角色无权取集群标识时，由获准的测试库管理员只在该库取值，再以该服务地址与容器身份关联。五个客户端从各自最终配置及网络做实际只读连接。Alembic 以运行时解析的库地址为准，Prisma 以镜像内 `prisma.config.ts` 解析的 datasource 为准并核对 `schema=frontend`。各迁移执行前后均沿实际连接路径核对库身份，并记录迁移命令、退出码、Alembic revision 和 Prisma schema 状态。库名、集群、地址或 schema 偏离预期则停止有关迁移。
4. 先仅确认现有 PostgreSQL 可用。不得用启动前端或后端触发 Compose 自动执行未经核对的迁移。两项迁移分别用对应服务的一次性容器先校验、再运行实际命令，保存执行记录。停止本项目中正在写入旧 schema 的验收服务后，只读核对待应用变更是否保留历史数据。`frontend/prisma/migrate.sh` 会在 `frontend.conversation_analytics` 存在且缺少 `user_id` 时执行 `TRUNCATE`。出现该结构时先查行数，有历史行或无法确认时停止迁移并报告证据和保留数据的处置需求。其他破坏性变更同样先停止。禁止使用 `--accept-data-loss` 或手工清理。各迁移通过门禁方可执行，执行后核对卷和已有数据。保持 Compose 迁移成功和健康依赖条件，不绕过依赖来启动应用。
5. 从真实 Next.js 鉴权路径验证匿名访问、无 `document:read` 的读取拒绝、仅可读角色的上传与重试拒绝，并对现有受管理权限保护的删除路径做同样验证。以可管理账号的同路径操作作对照，只使用本轮合成数据。核对现有路由的状态码及响应。拒绝后无未授权内容泄露，无文档、原件、块或向量被增删改。
6. 用现有 Helm 执行 lint/template。保留版本、非密钥参数、退出码、资源摘要和对模型挂载、环境配置、服务与迁移 Hook 的断言。历史 v3.17.3 结果仅在 chart、values、模板、工具和参数均核对适用，且有相同断言时可复用。Compose 历史展开只作比较。禁止安装或改动集群。

   ```bash
   helm version --short
   helm lint helm/auto-ontology -f helm/auto-ontology/examples/documents-full.yaml
   helm template defa41 helm/auto-ontology -f helm/auto-ontology/examples/documents-full.yaml
   ```

   必填 admin 值用仅供渲染的非生产测试值，保留实际参数的脱敏记录。

## 4. E7-C · 本地兼容验证与远端延期

验证 Dockerfile 默认 `DOCUMENT_PROFILE=hosted`、`unstructured-hosted` 依赖声明和默认路由保持原行为。用已有轻量依赖或制品断网验证 hosted 路径可导入且不依赖 full 专属包。用受控响应验证布局与视觉客户端及结果映射，覆盖能力探测、缺配置、不支持的格式及原拒绝行为。可运行下列回归，标明实际依赖环境和测试替身。

```bash
uv run --offline --frozen pytest unstructured_ao/tests/test_document_options.py \
  unstructured_ao/tests/test_ingest_routing.py unstructured_ao/tests/test_hosted_extract.py \
  unstructured_ao/tests/test_page_elements.py unstructured_ao/tests/test_embed_client.py -q
```

若缺轻量制品或离线依赖，先做声明、路由及受控响应检查，再记录轻量导入缺口。full 环境的本地 fixture 通过不能证明轻量制品可运行。真实远端状态保留为 **P1 延期／未验证**。未来需获准的 `UNSTRUCTURED_PAGE_ELEMENTS_*` 布局检测端点及 `UNSTRUCTURED_VISION_*` 视觉端点、可用模型、保密配置与网络。在独立环境用 hosted 模式复跑真实扫描和含图合成样本，保留两类真实远端调用的脱敏回执并验证答案、出处和回读。本轮无需接通。

## 5. 证据、失败处理与交接

- 交付可重跑的命令、脚本与覆盖文件版本、提交和产物哈希、脱敏依赖图与实际拓扑、迁移前后身份与数据保留记录、Helm 与权限结果。每个样本附预期及实测、状态时间线、来源、脱敏 SSE、存储断言和 UI 截图。逐项标明通过、失败、阻塞、未运行或延期，附历史证据的版本适用性核对。
- 如遇缓存、依赖、权限或端口缺口，优先完成独立项。记录具体制品或版本、命令、失败阶段、退出码、受影响验收项和最小处置方案。保留失败和重试，以及 E1–E6 证据和历史风险。交付仅含合成数据与脱敏内容，不包含凭据、连接串、认证头或原始配置。
- 本稿只交 SDD 审核员。独立审核 PASS 后由开发执行新范围。E7-A、E7-B、E7-C 本地检查及既定验收的实施证据齐备后再交功能审查。功能审查 PASS 后才交黑盒。交付中始终单列远端 hosted 实测延期与完整 full-profile 构建延期。
