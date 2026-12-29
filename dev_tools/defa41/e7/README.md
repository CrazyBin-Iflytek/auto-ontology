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
