<!--
SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
All rights reserved.
SPDX-License-Identifier: Apache-2.0
-->

# DEFA-41 · E7 离线 Compose 复现

本目录是 [v0.9 验收增量](../sdd/DEFA-41-v0.9-e7-addendum.md) 的本机验收工具。运行制品固定到产品树 `30f8831eac1f5e59cc51cf87228792122e5841f1`。本目录的脚本和证据不进入产品运行路径，不能用于生产部署。验收使用 `defa41-documents` 已有隔离服务、`auto_ontology_defa41_test` 数据库和卷，保留已有数据。

## 准备和构建

- 从业务仓库根目录执行。需要 Compose ≥ 2.24.4、已缓存基础镜像、现有 Python 环境、Node 22、与仓库 lockfile 相同的前端依赖和 Prisma 引擎、`nft`、`unshare`、本地 Chromium 与 agent-browser。只读模型、九份原合成样本和编译后的合成模型沿用 E1–E6 本机布局，详见 [实施记录](../IMPLEMENTATION.md)。不要执行此前的下载或全量构建命令。
- 沿用仅面向测试库的 `.env.defa41`。不要输出该文件、`.multica/e7/runtime.*` 或完整 Compose 渲染结果。该脚本有意固定已核验的项目内 PostgreSQL 地址及 Ollama host-gateway 地址。网络身份不符时立即停止，单独确认隔离方案后再调整验收工具。
- 为离线 Next 构建在 `.multica/e7/fonts/` 准备以原文件名保存的 11 个 Geist 和 Geist Mono WOFF2，从本机已有 Next 缓存取静态文件，按证据中的 SHA-256 核对。`.multica/e7/font-responses.cjs` 使用证据附件里的 CSS 映射。该映射仅把字体 CSS 请求转到镜像内的 `/cached-fonts/`。它不替代应用推理或数据接口。使用现有匹配锁文件的 `node_modules`，未运行包安装。若本机缺文件，停止离线打包并报告确切缺项。

```bash
bash dev_tools/defa41/e7/frontend.sh
bash dev_tools/defa41/e7/package.sh > .multica/e7/receipts/images.log
.venv/bin/python -m dev_tools.defa41.e7.run prepare
```

仅对干净的本轮打包目录执行构建。目录中已有制品时，优先使用已核验的本地镜像和回执。后端镜像完整替换 `/app` 源码。三项后端角色共享镜像内容，两项前端角色共享镜像内容，分别打 tag。前端使用权限包装的应用路由代理到后端。standalone rewrite manifest 为空符合当前路由实现。构建不联网，Compose 禁止构建和拉取。容器防火墙仅允许当前任务服务互访。只给后端通往现有 Ollama 的规则。

## 按顺序验证

1. 确认没有并行的 Ollama 业务、旧程序或在途请求。检查现有隔离库和卷，确认测试角色有效并且挂载的合成数据已编译。以 `run prepare` 输出白名单拓扑。应用服务仅用于本次验收，不在测试后常驻。包装器会锁定已有未完成的文档，防止启动恢复与本轮争用。它会先检查五个客户端实际连接，再让两项一次性迁移执行真实命令。仅允许已知 Alembic revision 和 Prisma 无结构差异的复现。Compose 按原依赖条件启动时，两项迁移可再次运行，每次执行前后都核验实际库身份和表行数。
2. 运行主验收，按行查看脱敏的样本名与状态。脚本串行执行真实上传与问答，并写入本机详细回执。

   ```bash
   .venv/bin/python -m dev_tools.defa41.e7.run exercise \
     .venv/bin/python -m dev_tools.defa41.e7.accept \
     > .multica/e7/receipts/live.log 2>&1
   ```

   同一主验收期间，可串行执行不调用模型的容器核验 `.venv/bin/python -m dev_tools.defa41.e7.attest`，并用 `.venv/bin/python -m dev_tools.defa41.e7.permissions` 检查真实鉴权。权限探针新增隔离合成账户和损坏文件对照。安排在有效文档上传阶段之后，避免合成对照被选为浏览器新上传行。不要启动另一份模型验收。
3. 主验收退出后再复验真实浏览器发问、负向问题、旧出处和真实适配器。次验收会复用主验收的合成文档与会话，不重传，也不重复主验收推理。

   ```bash
   .venv/bin/python -m dev_tools.defa41.e7.run exercise bash -c '
     result=0
     .venv/bin/python -m dev_tools.defa41.e7.supplement || result=1
     bash dev_tools/defa41/e7/probe.sh || result=1
     exit "$result"
   ' > .multica/e7/receipts/supplement.log 2>&1
   ```

   记录每次启动和退出的绝对时间。对各时间窗分别运行 `python -m dev_tools.defa41.e7.ollama_timing --since ... --until ... --output ...`。它只保留本机 Ollama Chat 和 embedding 完成记录的耗时、HTTP 状态和区间峰值。该方法依赖 GIN 计时与 journal 到达时间。日志不观测未结束请求，也不把空闲连接计为在途。
4. 用现有 Helm v3.17.3 运行 `python -m dev_tools.defa41.e7.helm_check /path/to/helm`。它仅执行本地 lint/template 并输出脱敏资源断言。使用独立轻量虚拟环境和已有缓存测试 hosted 默认依赖。

   ```bash
   UV_PROJECT_ENVIRONMENT=.multica/e7/light uv sync --offline --frozen --extra unstructured-hosted
   unshare -Urn .multica/e7/light/bin/python -c 'from importlib.util import find_spec; assert all(find_spec(n) is None for n in ("docling", "rapidocr", "torch", "onnxruntime")); import unstructured_ao.hosted_extract, unstructured_ao.page_elements, unstructured_ao.embed_client'
   unshare -Urn .multica/e7/light/bin/python -m pytest -q unstructured_ao/tests/test_document_options.py \
     unstructured_ao/tests/test_ingest_routing.py unstructured_ao/tests/test_hosted_extract.py \
     unstructured_ao/tests/test_page_elements.py unstructured_ao/tests/test_embed_client.py
   ```

远端 hosted 布局和视觉联调为 P1 延期／未验证。完整 full-profile 从零构建与发布验证保持延期。仅交付合成问答、脱敏的运行断言和截图，不提交或上传原始日志、认证信息、完整渲染配置或已有业务数据。

## 独立黑盒的本机交接

黑盒复验需要可运行的服务和本地测试账户。仅有 Git worktree 不包含被忽略的运行文件。2026-12-29 的环境返工复用了上述离线镜像，产品输入相对 `7e4c651d` 无差异。`run --help` 和 `run inspect --help` 均可在无配置目录执行。

开发已在本机独立 worktree 配好最小文件链接，包括 `.env.defa41`、`.multica/e7/runtime.env`、`.multica/e7/runtime.json` 和 `.defa41/` 下的模型、样本、合成语义库、历史上传路径及现有 `.defa41/bin/helm`。链接目标仍为原有受限测试文件，没有复制主目录 `.env` 或全部 `.multica/`。不得输出、附送或提交这些文件，也不能将其当作通用部署配置。认证客户端从 `runtime.json` 读取合成账户后直接提交到 `/api/auth/sign-in/email`，不得在终端或报告中输出账户、密码、Cookie 或令牌。

本轮专门为复验保留服务，托管单元为用户级 `defa41-e7-blackbox.service`。它在业务目录运行 `python -m dev_tools.defa41.e7.run exercise /usr/bin/sleep infinity`，沿用原数据库身份、迁移保数检查和历史摄取 advisory lock。服务就绪后黑盒直接访问 UI `http://127.0.0.1:33041`。前端鉴权 API 也在该地址，后端和 ingestion 的 loopback 端口分别为 33141 和 33241。黑盒应串行执行真实请求，不能再启动第二份 `run exercise`，以免替换正在使用的容器或争用推理。可独立运行 `run inspect`，只读核实五客户端。

若该单元已停止，开发在业务目录核对无在途任务、已有镜像和文件齐备后，可复用以下托管命令。该命令不应与运行中的同名单元并行执行，日志文件需预先以权限 0600 创建。

```bash
systemd-run --user --unit=defa41-e7-blackbox \
  --description='DEFA-41 isolated black-box handoff' \
  --property="WorkingDirectory=$PWD" \
  --property=KillSignal=SIGINT --property=KillMode=mixed \
  --property=TimeoutStopSec=90 \
  --property="StandardOutput=append:$PWD/.multica/e7/receipts/blackbox-service.log" \
  --property="StandardError=append:$PWD/.multica/e7/receipts/blackbox-service.log" \
  "$PWD/.venv/bin/python" -m dev_tools.defa41.e7.run exercise /usr/bin/sleep infinity
```

```bash
systemctl --user is-active defa41-e7-blackbox.service
uv run --offline --frozen python -m dev_tools.defa41.e7.run inspect
```

持久日志为业务目录 `.multica/e7/receipts/blackbox-service.log`，运行单元的主 PID 可用 `systemctl --user show defa41-e7-blackbox.service -p MainPID` 核对。用户管理器已启用 linger，单元独立于开发 run，但仍受本机 Docker、Ollama、用户管理器及重启影响。该 transient unit 不保证重启后自动恢复，复验前必须再次检查 HTTP 和登录。

完成复验且无在途上传或 Chat 后，停止该单元。它以 SIGINT 通知 Python 包装器，包装器的 `finally` 停止三项应用服务并释放历史锁，保留 PostgreSQL 和全部卷。不要停止 Docker 或 Ollama，不要运行 `down -v`。

```bash
systemctl --user stop defa41-e7-blackbox.service
docker ps --filter name=defa41 --format '{{.Names}} {{.Status}} {{.Ports}}'
```

黑盒应独立记录上传、问答、出处和刷新结果。本轮就绪探针或历史开发证据均不能替代黑盒 PASS。若服务已停止，由开发在核对单一有效运行后按原离线命令恢复，不重新下载或构建。
