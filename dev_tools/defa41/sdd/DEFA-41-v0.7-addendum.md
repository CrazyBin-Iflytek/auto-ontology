<!--
SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
All rights reserved.
SPDX-License-Identifier: Apache-2.0
-->

# DEFA-41 增量 SDD v0.7　文档推理的请求和总时间上限

待 SDD 独立审核。依据为 DEFA-41 创建者授权评论 `01a2bf50-1002-7f0b-8859-16369fcd4059`、v0.3（`14f8a14a`）、v0.6（`b60a2e14`）及本机串行复测。仅替换 v0.6 对下表中显式选用 Ollama 的调用统一采用全局请求超时和三次尝试的规定。PASS 前不实施本增量。保留上传状态机、OCR/转换预算、默认 provider、selector、模型与凭据契约。完整镜像仍延期。

## 1　证据与决策

- 本机 Ollama 0.40.21、`defa33-qwen3:8b-ctx16k`、think=false。12 月 28 日的服务端窗口有 7 次 chat 120 秒后 500。峰值同时在途为 3（含 embedding），单看 chat 为 2。该窗口包含主机其他调用，不能仅据此把全部超时归因于并发。
- 同一带文件名问题的长提示 36.470 秒，三次后 ValidationError。短提示三轮 7.714–8.241 秒，各一次。串行九份文件的 term 最大 15.36 秒，attribute 最大 23.17 秒。见 `dev_tools/defa41/evidence/local-tuning-20261229.json`。这些小样本用于设置候选上限，不能据此承诺尾延迟。
- 固定 300 页在 4 vCPU / 8 GiB 下解析 694.382 秒。第一次主题调用 24.53 秒，首个属性窗口连续三次 120 秒超时。仅调整长窗口提示后，同 ID 重试时主题和两个属性窗口分别 6.699、11.768、8.752 秒，35.21 秒到 ready，300 组块与向量快照一致。保留长输入余量，但避免为同一失败窗口再占用模型六分钟。
- v0.6 的三个 120 秒加退避无法在 120 秒探针门槛内给出确定失败。requests 的 read timeout 还可能被分段慢响应反复延长。以下上限覆盖排队和重试。一次预算单位为一次逻辑模型调用，属性按窗口计，文档总调用数仍受实际切窗数约束。另设整份文档的语义推理累计上限，避免多窗口消耗无界。无部署配置、数据库、SSE 或来源字段变更。

- 另有 23 个会话逐次计时，意图、问题抽取、选证、回答最大请求时间分别为 16.164、13.010、13.593、4.572 秒。英文 DOC/DOCX 的六次意图首试出现 ValidationError，均由第二次校验通过。保留一次同模型纠正机会，具体见 `evidence/local-acceptance-20261229.json`。

## 2　显式适用范围和候选值（秒）

|调用点|单次 HTTP 上限|最多尝试次数（含首次）|一次逻辑调用总上限|
|---|---:|---:|---:|
|文档限定 QuestionIntentModel|30|2|65|
|对应 QuestionExtractionModel|35|2|75|
|TermExtraction|45|2|95|
|AttributeExtractionResult 每窗口|75|2|115|
|DocumentRelevanceDecision|40|2|85|
|AnswerFromDocumentsAgent 的 safe_invoke_text|45|2|95|

- 在调用点用内部枚举显式传递用途。两项提问预处理只对原始独立问题满足 `has_explicit_scope` 的普通文档问题生效，沿用原始问题判定以免重写丢失文件名。强制计算、强制预测、lite 实体流程、其他 schema 或未标记的文本调用保持原状。直接探针也须通过同一用途入口。不得按模型名称、URL、提示关键字或类名猜测 provider。
- 仅当来源 client 通过 v0.6 有界 identity 检查确认为 Ollama 时启用。在 `safe_invoke_structured_nr`、`invoke_with_structured_output`、`safe_invoke_with_structured_output`、`safe_invoke_text` 及已有私有调用链增加可选 keyword，默认 None。default non-reasoning 的既有 reasoning 回退不继承用途及预算，目标即使为 Ollama 也按 v0.6 行为执行，不允许继续回退。Ollama 起始失败永不切换 provider。全局 `LLM_INVOKE_TIMEOUT_S` 仍是每次请求的更低上限，非正值在启用用途时安全失败。尝试次数再取与 RETRY_MAX_ATTEMPTS 的较小值。
- 一份文档在一次 extracting 事务内共享 300 秒**模型累计时间**。用局部对象记录 term 和各窗口实际消耗（含各自队列、退避和校验），从余额中扣除，在下一次调用入口按剩余额度截断。非模型的事务、向量、embedding 和解析另计，不能宣称 ready 的整任务 SLA。重试摄取沿用原文档和两阶段恢复规则，开始新的语义预算。问答各节点独立，表内四步合计不超过 320 秒模型时间，不含检索等非模型工作。禁止用默认值填充超时的结果。

## 3　实现与错误边界

1. 仅在现有外层重试入口开始时取一次 monotonic deadline。用途上下文以调用参数和局部不可变截止时间传递，禁止修改共享 client、环境变量或模块超时。绑定包装器沿用有界查找。为单次调用使用 ContextVar token 在 finally 恢复，传到同步模型的 _post，验证 LangChain 的 runnable/线程切换仍保留该值。整份文档累计对象只在 extract 的当前顺序遍历持有。
2. 每次尝试读取当前 semaphore，按剩余总时间 acquire，成功才在 finally 释放同一个对象。无额度或排队超时不发 HTTP。进入传输前重新取单次上限、全局上限和剩余总时间的最小值。排队后和每次退避后再次检查。总时间到期优先于任何迟到的成功。用剩余时间封顶等待，若剩余预算不足退避则直接结束。
3. 仅该用途的 Ollama POST 使用已有 httpx 的 AsyncClient（trust_env=False、follow_redirects=False、零 transport 重试）与 asyncio.timeout 包围单次请求及完整响应读取，截止时取消并关闭该请求。同步 wrapper 在无运行中事件循环的工作线程里用 asyncio.run，已有运行中事件循环的同步调用须在网络前显式报错，不嵌套 loop、不遗留后台请求。把绝对截止传入协程，进入协程重新算余额。保持 v0.6 同一请求体、无认证和原响应检查。HTTPX 的网络/超时异常映射到现有脱敏错误类别，不能记录 body、prompt 或密钥。取消表示客户端终止等待，不承诺远端立刻卸载模型。JSON/Pydantic 同步校验前后检查 deadline，迟到结果丢弃，记录清理超时偏差。
4. 复用原单层重试循环和现有 retryable 分类，超时或暂态错误在预算内按原退避重试，ValidationError 只允许一次原脱敏纠正提示，非重试错误立即结束。总预算耗尽用脱敏 ReadTimeout 走最终失败分支。不得让上层重启内层尝试。记录用途、尝试号、排队/请求/总秒数、失败类别与剩余额度，不记录输入输出。保留 safe 传播、invoke 终止为 None 的公共语义。
5. term 缺失、属性窗口调用失败或预算耗尽使语义事务失败，保留已提交块及其向量，按 v0.3 进入 failed。合法 schema 的空属性数组与无响应分开。文档限定 Ollama 的意图、问题抽取、选证或回答调用失败必须沿 AgentExecutionError 到终止错误事件，不得用 calculation 默认、原问题或 SQL 回退。特别是在 QuestionExtractionAgent 捕获大范围异常前区分本用途，模型为 None、空的 sanitized_question、空实体或异常均失败。其余 provider 和普通问题保持原行为。

## 4　先写失败测试再实施

- 用假时钟、受控 semaphore、计数 transport 分别覆盖六行策略、全局更小上限、原始问题与重写不一致、有界 bind、混合 provider 及未标记调用。断言默认 provider 既有请求、三次尝试和单次回退不变，所有 Ollama 来源回退构造和请求次数为零。同一 client 交错两用途后无预算串用。
- 验证排队耗尽零 HTTP、首试超时再成功、校验失败纠正一次、退避无法容纳、第二次截短、非重试错误一次、迟到的有效 JSON 被拒绝、取消后信号量可复用。用本地慢分段 HTTP 服务验证绝对截止、无授权头、重定向禁用、连接关闭和无遗留客户端任务，另测同步入口已有事件循环时零请求。
- 两个及多个窗口模拟累计余额不足，大额单窗口成功和累计 300 秒边界，验证未发下一请求、失败状态和同 ID 重试，错误/空响应均不能写成功答案。验证默认问题抽取的原有降级不变。用日志捕获断言无敏感内容。
- 本机单在途，先跑两个模型和属性、真实文件名表序探针各三轮，逐次核对 schema、耗时、重试及总预算，两个基础探针各自仍须小于 120 秒。再复跑九份终态、文档 UI/API、三轮关键问题、唯一出处和刷新，核对完整 300 页多窗口成本。保留首次失败。任何缺项继续实施，不转功能审查。新授权未改变 v0.3 其他验收和黑盒顺序。
