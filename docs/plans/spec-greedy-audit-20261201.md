# 投机解码 + 贪心解码 跨版本源码审计（2026-12-01）

审计对象：本地 `tools/llama.cpp` 快照（0.7.0-dev，无 `.git`）+ 上游 llama.cpp 1.1.0/master + EngineKit 现有采样链 + MNN / MLC 移动端实现。
目标：只找**算法层面和实现层面**可优化项，不写通用建议。

---

## 0. 结论先行

一句话：**本地快照的贪心算法本身没问题，问题全部在「选择哪条采样链」和「每次采样搬多少数据」；投机解码算法也正确，但缺三样东西——自动降级、自适应 draft 长度、以及和 grammar 的握手。**

- P0 级问题 **4 条**（见 §6）：假贪心链、penalties 全词表哈希、全词表 materialize、投机不降级。
- 「看起来是 greedy、实际不是」的坑**真实存在，共 4 个**（G1–G4，见 §2.2），其中 G1 在 EngineKit 生产路径上每天都跑。
- 投机解码与本项目模型池（Qwen3 0.6B/1.7B/4B）匹配的**只有自投机（ngram）**，draft-model 投机在当前模型池里经济性为负（§3.7）。
- 本地上游落后约一个 minor 版本（0.7.0-dev → 1.1.0），差距集中在 DFlash 家族、MTP 显存直取的 hidden state、以及 DRY 采样器预计算（§5.2）。

**如果只做 3 件事**：见 §8。

---

## 1. 核验范围与版本

| 对象 | 版本 / commit | 获取方式 | 核验程度 |
|---|---|---|---|
| 本地 llama.cpp 快照 | `CMakeLists.txt` 0.7.0-dev，目录无 `.git`，无法定位精确 commit | 直接读工作区 | 全量源码核验 |
| 上游 llama.cpp | `ba16f3f8c9ba560657c211d507039c3856d38d05`（2026-12-01 10:01 +0100），tag 线 v0.7.0→v1.1.0 | `git clone --depth 1 --filter=blob:none` + sparse checkout（`common/ src/ include/ examples/speculative*`） | 全量 diff 核验 |
| MNN | `97527454474c3ed5f875cd9be3effd6498ccc369` | GitHub contents API 拉 `sampler.cpp`、`speculative_decoding/lookahead.cpp` | 抽样核验（采样器 + ngram 投机） |
| MLC-LLM | `ca6274826acda36fc87c9f40218a8819318ff6bb` | tree API + `python/mlc_llm/op/batch_spec_verify.py` | 抽样核验（EAGLE 树验证算子） |
| ExecuTorch | `10b01cd7265bea365abe34b94bf943d56d605308` | 官方 llama example 文档 | 仅确认「无投机解码」（README 明列在 "What is coming next"） |
| EngineKit | 本 worktree `engine/Sources/EngineKit` | 直接读 | 全量核验（只读，未改） |

路径简写：`LC` = `tools/llama.cpp`（本地快照），`UP` = 上游 master，`EK` = `engine/Sources/EngineKit`。

---

## 2. 贪心解码：链路、判定与真实语义

### 2.1 谁决定「这次是不是贪心」

llama.cpp 分两层，**只有 common 层会替你选 greedy**：

| 层 | 行为 | 证据 |
|---|---|---|
| 库层 | 只提供 `llama_sampler_init_greedy()`（argmax，写 `cur_p->selected`）与 `llama_sampler_init_temp(t)`（`t<=0` 时把非最大值 logit 置 `-inf`） | `LC/src/llama-sampler.cpp:1053-1060`、`LC/src/llama-sampler.cpp:265-286`、`LC/include/llama.h:1473,1491-1492` |
| common 层 | 仅当 **链尾** 是 `temperature && temp==0 && dynatemp==0`，或 `top_k==1`，**且** `n_probs==0` 时，把选择器换成 greedy；否则一律 `dist` | `LC/common/sampling.cpp:403-407` |

`n_probs>0` 会强制退回 `dist`（为了拿候选概率），这也是 `examples/speculative` 起手设 `params.sampling.n_probs = 128` 的原因（`LC/examples/speculative/speculative.cpp:39-40`）。

默认 CLI 链（`LC/common/common.h:264-274`）：`penalties → dry → top_n_sigma → top_k → typ_p → top_p → min_p → xtc → temp → [greedy|dist]`。因为 `top_k=40` 排在 `top_p` 之前，默认链在 temp=0 时全词表级别的步骤只剩 `penalties` 和 `top_k` 两步，**这是它比 EngineKit 链便宜的关键原因**。

### 2.2 四个「看起来是 greedy、实际不是」的坑

| 编号 | 坑 | 证据 | 后果 |
|---|---|---|---|
| **G1** | **EngineKit 生产链**是 `penalties → [grammar] → temp → top_p → dist`，temp=0 时并没有 greedy 采样器：`temp(0)` 只是把 151,936 个 logit 里非最大的置 `-inf`，`top_p(0.9)` 仍要做**全词表 softmax**（151,936 次 `expf`）和 256 桶 partial sort，最后 `dist` 再扫一遍 | `EK/CLLaMA/SamplerHandle.swift:33-35`；`LC/src/llama-sampler.cpp:265-291`（temp）、`:1562`（top_p 开头就 softmax）、`:1570-1577`、`:1594-1598`（核不闭合时升级为全排序）、`:1156-1215`（dist 自己再算一遍 softmax） | 输出确定性正确（argmax 唯一），但**每 token 白付 3 遍全词表**；temp=0 的调用方：`EK/EngineCore.swift:138`（`req.temperature`）、`EK/WorkerDispatcher.swift:131`、`apps/ios-shell/.../DemoHarness.swift:403`、`DemoChatView.swift:1241,1318` |
| **G2** | 只要链形不是「temp 殿后」，greedy 就**静默降级成 dist**。例如 `--samplers "temp;top_p"`、或客户端要 `top_logprobs`（`n_probs>0`）、或 EngineKit 换成「去掉 top_p」 | `LC/common/sampling.cpp:403-406` | temp=0 下 token 仍然对，但多付一次全词表 softmax，且 **RNG 前进一步**：同 seed 在「greedy 链」和「dist 链」下生成的后续随机序列不同，跨版本/跨配置不可复现 |
| **G3** | temp=0 **不等于**「原始 logits 的 argmax」，它是「penalties / logit_bias / grammar / top_k 之后」的 argmax | `LC/src/llama-sampler.cpp:265-291` 只做 `-inf` 标记，不跳过前序 sampler；`LC/common/sampling.cpp:329-342`（logit_bias + 模型自带 suppress token 最先插入） | 任何「自己从 `llama_get_logits_ith` 取 argmax 当 greedy 基准」的对拍代码（含投机 draft 侧、离线评测脚本）会**系统性偏一两个 token**，因为没复现 penalties。0.6B 上 repeat_penalty=1.1 改动 argmax 的概率不低 |
| **G4** | greedy / temp(0) **都不写 `cur_p->data[i].p`**；只有 `dist` / `softmax` 才写。下游任何读 `p` 的逻辑在「真贪心」路径上读到的是 0 | `LC/src/llama-sampler.cpp:1053-1060`（greedy 只设 `selected`）、`:270-286`（temp 只改 logit）、`:217-247`（`llama_sample_dist` 依赖 `p`） | `p_min` 门控、`p_split` 分支、logprob 统计在贪心路径上全部失真。EngineKit 现在因为 top_p 会写 `p` 而侥幸正确——**一旦按 P0-1 把 top_p 删掉，任何依赖 `p` 的代码会静默坏掉** |

补充（配置级，不算坑但会踩）：greedy 判定用 `params.temp == 0.0f` **精确浮点相等**（`LC/common/sampling.cpp:404`）。客户端传 `1e-8` / `0.0000001` 就丢掉贪心快路径，只剩「数值上退化的 dist」。

### 2.3 grammar × greedy 的交互

三条路径都要分清：

| 路径 | 顺序 | 证据 | 是否等价于「约束后贪心」 |
|---|---|---|---|
| EngineKit 现状 | grammar 在链内、temp 之前 | `EK/CLLaMA/SamplerHandle.swift:20-32` | **是**，且只扫一遍 |
| common 默认（`grammar_first=false`） | 先跑整条链选出 token → 用单 token 试探 grammar → 不合法则重设 logits、grammar 前置、重采样 | `LC/common/sampling.cpp:646-688` | 是（贪心）；temp>0 时是合法拒绝采样，但 **RNG 多消耗一次**，同 seed 不等价 |
| backend sampling | 直接断言禁止 | `LC/common/sampling.cpp:422-426,629-630` | 不适用 |

**结论：grammar 与贪心的组合本身没有正确性坑，坑在成本**（见 §4.1 表格中 grammar 的 O(V) 掩码）。

---

## 3. 投机解码：算法、实现与等价性

### 3.1 类型谱系

| 类型 | 本地 0.7.0-dev | 上游 1.1.0 | 机制要点 | 对 EngineKit（Qwen3 GGUF）可用性 |
|---|---|---|---|---|
| `draft-simple` | ✅ `LC/common/speculative.cpp:220-479` | ✅（逻辑相同） | 独立 draft 模型自回归出 n_max 个 token，argmax 或采样；target 批量验证 | 需要一份同词表小模型：本项目池里最小就是 0.6B，**给 1.7B/4B 配 0.6B draft 才有意义** |
| `ngram-simple` / `ngram-map-k` / `ngram-map-k4v` | ✅ `:1933-2031` | ✅ | 从 prompt/history 里找 n-gram 后缀续写 | ✅ 零额外模型 |
| `ngram-mod` | ✅ `:2033-2206` | ✅ | 开放寻址哈希表，查 n=24 的后缀 | ✅ 零额外模型（但有 16 MB 固定表，见 P1-4） |
| `ngram-cache` | ✅ `:2208-2356` | ✅ | 3 级 n-gram cache（可落盘） | ✅ 但需要 cache 文件 |
| `draft-eagle3` | ✅（带 encoder/decoder 双塔 + 延迟边界）`:484-982` | ✅ | 用 target 的 hidden state 投影喂 draft | ❌ 需要 EAGLE3 头权重，Qwen3 官方 GGUF 没有 |
| `draft-mtp` | ✅（依赖 `src/llama-ext.h` 暂存 API）`:1489-1931`，include 在 `:13` | ✅ 仍用 `llama-ext.h`，但新增 **device 侧 h rows**（`llama_set_embeddings_nextn_dev` + `llama_set_ctx_state_src`，UP diff `speculative.cpp` @@-1524） | 用模型自带 NextN 头 | ❌ Qwen3 无 NextN 头 |
| `draft-dflash` / `dspark` | ✅（合并实现，`is_dflash2`/`is_lilicorr` 标志位）`:983-1488` | ✅ 已拆成基类 + 4 个子类 | 块扩散一次出整块 | ❌ 专用 draft 模型 |
| `draft-dflash2` / `draft-lilicorr` | ❌ **缺失** | ✅ 新增（+589 行，含 per-seq RNG 的概率化 draft） | | ❌ |

### 3.2 draft-simple 的候选生成（逐行读出来的三个事实）

1. **draft 采样器被硬编码为 `top_k=10` + `dist`**（`LC/common/speculative.cpp:275-283`）。
2. **非概率模式下取 argmax**：`id = dp.result_q ? id_sampled : cur_p->data[0].id`（`:420`），而 `data[0]` 是「top-10 内、按 p 降序」的第一个，等价于全局 argmax（top_k 保留了最大 logit）。所以**与贪心 target 严格配对**。
3. **`p_min` 门控读的是 `data[0].p`，而它已经被 top-10 重归一化**（`:411-428`）。这就是 P1-1。

### 3.3 接受规则与等价性

| 规则 | 代码 | 与 greedy 的等价性 |
|---|---|---|
| sample-and-match（默认，temp=0 或未开 probabilistic） | `LC/common/sampling.cpp:690-722`：逐位置采样 target token，与 `draft[i]` 全等才接受；遇 EOG 立即停 | **严格等价**。target 是确定性函数，draft 是它的 argmax 时，接受与否就是逐位置比较 |
| rejection（`--spec-draft-sampling probabilistic`，或 server 侧 `temp>0`） | `LC/common/sampling.cpp:736-840`；server 判定 `LC/tools/server/server-context.cpp:555-557` | 对「同一条链截断后的 target 分布」**严格保持**：`min(p,q)` + 残差 `max(0,p−q)` 归一回填，`q` 支撑外 token 因 `q=0` 直接接受，数学上总和恰为 `p`。grammar 分支（`:758-778`）先把 `p` 在掩码后重归一，仍保持；**这一点我逐项验算过，不是近似** |
| 树 / 多候选 | `LC/examples/speculative/speculative.cpp:517-618`（`p_split` 概率分裂 + `batch_tgt` 多 seq） | 每条分支独立做 match，正确 |

### 3.4 拒绝后的 KV 回滚

| 场景 | 机制 | 证据 | 移动端风险 |
|---|---|---|---|
| 支持部分 `seq_rm`（普通 KV cache，Qwen3 就是） | 直接 `seq_rm(seq_id, n_past, -1)` 砍掉被拒的尾部 | `LC/examples/speculative-simple/speculative-simple.cpp:328-336`；`LC/common/common.cpp:1626-1651` | `seq_rm` 是**全表线性扫描**：`LC/src/llama-kv-cache.cpp:427-437` 遍历 `cells.size()`（=n_ctx）逐格判断。且**全接受时也照调**（`speculative-simple.cpp:331`），纯浪费 |
| 只支持整段回滚（recurrent / 部分 hybrid） | 存 checkpoint（`llama_state_seq_save/load`）+ partial 标志 | `speculative-simple.cpp:69-74,200-218,266-289` | 状态尺寸 ×2 的瞬时内存峰值，iPhone 上要计入 thermal 预算 |
| draft 侧 | 每轮把 draft ctx 回滚到 `ckpt.pos_max+1` | `speculative-simple.cpp:206-213` | 同上 |
| server | 每个 slot 独立 `spec_ckpt` + `data_spec` 序列化专门给 Eagle3 延迟边界用 | `server-context.cpp:2727-2729,3836-3845` | 多 slot 时 checkpoint 内存线性增长 |

### 3.5 draft 长度自适应：**没有**

- `n_max` 是常量，来自 `--spec-draft-n-max`，默认 **3**（`LC/common/common.h:329`）。
- 唯一会「收手」的是 `p_min`（默认 0.0，即关闭，`LC/common/common.h:333`）和 `n_min`（默认 0，同上）。
- 唯一的自适应在 `ngram-mod`：连续 5 轮接受率 <25% 就整表 reset（`LC/common/speculative.cpp:2180-2205`）；这既不是「降 n_max」，也不是「关掉投机」，而是把积累的 n-gram 全丢了，属于**悬崖式**策略。
- server 只按剩余 token 数裁剪（`server-context.cpp:568-582`），不按接受率裁剪。

### 3.6 与 grammar / tool / 短输出的冲突

`can_speculate()` 的实现就一句 `return !!spec;`（`server-context.cpp:550-552`）—— **不看 grammar、不看 tools、不看 n_predict、不看 stop 串**。

后果链：
1. draft 模型不知道 grammar → 在 JSON/工具调用段，draft 会大量吐出被 grammar 掩掉的 token；
2. target 侧照常验证 → 首个位置就 mismatch → 每轮只接受 0–1 个 token，但已付出 draft 前向 + 一次 K+1 的 target batch；
3. `process()` 还会把整批 verify token 在 draft ctx 上**重放一遍**（P1-2），进一步放大成本。

短输出：`maxTokens<=4` 时 `get_n_draft_max` 会把 n_draft 压到 ≤2，但 draft 模型的**加载与首 token 成本**无法摊销，纯亏。

### 3.7 与本项目模型池的经济性（算法级结论）

| target | 可用 draft | 内存增量 | 结构性问题 |
|---|---|---|---|
| Qwen3-0.6B Q8 (610 MB) | 无更小的 Qwen3 | — | **只能自投机**（ngram），draft-model 路线在此档不存在 |
| Qwen3-1.7B Q4/Q8 | 0.6B（Q8 610 MB / Q4 ~400 MB） | +36%~+65% | 词表相同（151,936）、tokenizer 相同 → 可配对；但小模型对 1.7B 的 top-1 命中率通常 50–65%，n_max=3 期望接受 ~2.2，收益 1.3–1.8×，是否划算取决于 draft 前向成本 |
| Qwen3-4B | 0.6B 或 1.7B | +10%~+45% | 收益最大的一档，但 4B 在本项目已经慢到「判分不可用」，投机只提升交互类任务 |

同时注意：Qwen3 系 **lm_head 与 embedding 共享、词表 151,936**。单 token decode 的权重读取里，lm_head（约 0.155B 参数）占比很高；batch 验证 K+1 个位置时权重只读一次、compute 增加 K 次小 GEMV —— 这使**小模型的投机收益天生比大模型高**（内存受限比例更大）。这也是唯一一个对 0.6B 有利的算法论据。

---

## 4. 实现层：移动端每次采样的固定开销

### 4.1 逐项成本（Qwen3 词表 151,936；量级估算，需按 §6 的验证方法实测）

| 步骤 | 触发条件 | 复杂度 | 证据 | 备注 |
|---|---|---|---|---|
| 全词表 materialize | 每次 `llama_sampler_sample` / `common_sampler_sample`（只要没走 backend sampling） | O(V) 写 1.82 MB（`llama_token_data` 12 B × 151,936） | `LC/src/llama-sampler.cpp:938-945`；`LC/common/sampling.cpp:156-163` | 投机验证 K+1 个位置 = K+1 次，一轮 4 位置≈7.3 MB 写 |
| penalties | `penalty_last_n>0` 且 `repeat≠1` | O(V) 次 `unordered_map::find` | `LC/src/llama-sampler.cpp:2964-2983`；disabled 判定 `:2891-2902` | EngineKit 固定 `(64, 1.1, 0, 0)` → **永不 disabled**（`EK/CLLaMA/SamplerHandle.swift:19`） |
| top_k | `top_k>0` | O(V log k)（k≤128 走 `std::partial_sort`；>128 走直方图分桶） | `LC/src/llama-sampler.cpp:193-215,321-338` | 关键：它**截断候选集**，让后面所有步骤从 O(V) 降到 O(k) |
| top_p | `p<1.0` | O(V) `expf` + 分桶/排序 | `LC/src/llama-sampler.cpp:1555-1607` | 无 top_k 前置时是全词表级 |
| dist | 链尾 | O(候选数)，另算一次 softmax | `LC/src/llama-sampler.cpp:1156-1215` | 候选少时可忽略 |
| grammar | 有 GBNF | **O(V) 且每 token 做 UTF-8 解码 + 语法栈匹配** | `LC/src/llama-grammar.cpp:1359-1400`（逐 token `token_to_piece` + `decode_utf8` + `llama_grammar_reject_candidates`） | 这是全链**最贵的一步**，也是 backend sampling 直接禁用的原因（`sampling.cpp:422-426`） |
| dynatemp | `dynatemp_range>0` | O(V log V) **全排序** | `LC/src/llama-sampler.cpp:2158`（`softmax_impl(cur_p, true)`） | 移动端应禁用；`temp=0 + range>0` 时 dyn_temp 可能为 0，仍能走 `-inf` 分支不出 NaN |
| `llama_synchronize` | 每次 `common_sampler_sample` | 一次同步点 | `LC/common/sampling.cpp:607` | 批量验证后被调 K+1 次 |
| `seq_rm` | 每轮结束 | O(n_ctx) 扫描 | `LC/src/llama-kv-cache.cpp:427-437` | 全接受时也在扫 |

### 4.2 EngineKit 现状与「最便宜的正确贪心」差多少

- 现状（temp=0）：penalties(O(V) 哈希) → temp(O(V)) → top_p(O(V) expf + 分桶) → dist(O(2))。
- 最便宜的正确贪心：**penalties 稠密化**(O(V) 顺序读) → **argmax**(O(V) 顺序读) → 结束。**无需 top_p、无需 softmax、无需 RNG**。

按 151,936 词表、逐元素 1–3 ns（A18 单核顺序访存下界）估算：现状约 4–8 ms，最便宜路径约 0.3–0.6 ms。0.6B 在本项目真机上实测 88–107 tok/s（单 token 9–11 ms），**即采样固定开销可能占到 30–50%**。这是本次审计里**投入产出比最高**的一条：不动算法，只换采样链。

> 必须实测：上表是量级推算，不是测量值。§6 P0-1/P0-2 给了验证脚本口径。

---

## 5. 对比表

### 5.1 能力对比

| 维度 | 本地 0.7.0-dev | 上游 1.1.0 (ba16f3f) | MNN (9752745) | MLC (ca62748) | ExecuTorch (10b01cd) |
|---|---|---|---|---|---|
| 独立 greedy 采样器 | 已有（`llama_sampler_init_greedy`） | 已有 | 已有，且是 `type=="greedy"` 的一等配置 | 有（`argmax` 路径） | 未核验 |
| temp=0 是否真贪心 | **看链形**，common 层有条件（G2） | 同上 | 独立 `greedy` 类型，不走 temperature | 未核验 | 未核验 |
| top-k 预过滤（先截断再算） | 缺失：必须先 materialize 全词表 | 缺失 | **已有**：`mTopKPrefilter`，仅当 `topK≤64` 且是链首有效步骤（`mnn_sampler.cpp:436-447,520-528`） | 未核验 | 未核验 |
| 设备端采样 | 新增 backend sampler（Metal 支持 op 即可），但与 grammar/rbudget 互斥 | 同左 | **已有**：device ArgMax / TopKV2 模块（`mnn_sampler.cpp:282-352`） | 未核验 | 无（CPU XNNPACK） |
| 贪心 host 实现效率 | `argmax` 单趟比较，OK | OK | 手写双趟 + NEON，注释记录 graph 版要 330 µs/token、手写 12 µs（`mnn_sampler.cpp:468-478`） | 未核验 | 未核验 |
| grammar | GBNF，O(V) 逐 token | 同左（**删除了 lazy 的 trigger_words API**） | 未核验 | 未核验 | 无 |
| 投机类型 | simple / eagle3 / mtp / dflash / dspark / ngram×4 | + dflash2 / lilicorr | lookahead(ngram) / eagle / mtp / dflash | EAGLE（draft+verify 两个 action）+ `batch_spec_verify` 算子 | **无**（官方 README 列在 "What is coming next"） |
| 树形多候选验证 | 有（仅 example，`speculative.cpp:517-618`） | 同左 | token tree（`tokentree.hpp`） | **图内融合**（`batch_spec_verify`：`token_tree_first_child/next_sibling/parent_ptr`） | 无 |
| 拒绝后 KV 回滚 | `seq_rm` 部分回滚 + checkpoint 兜底 | 同左 | 计数器式裁剪（`mMeta->remove = drafts.size() - i_dft`，`mnn_lookahead.cpp:161-169`） | 未核验 | 无 |
| draft 长度自适应 | 无（仅 ngram 低接受率整表 reset） | 无（同上） | 未核验 | 未核验 | 无 |
| MTP hidden state 传递 | host 侧 `llama_get_embeddings_nextn` 拷贝 | **device 侧行引用**，免拷贝 | 未核验 | 未核验 | 无 |

### 5.2 本地 vs 上游：缺什么、落后什么

| 项 | 本地 | 上游 | 对 EngineKit 的影响 |
|---|---|---|---|
| `draft-dflash2` / `draft-lilicorr` | 缺失 | 新增 589 行，含 per-seq RNG 的概率化 draft | 无影响（本项目不用 DFlash 家族） |
| MTP device rows | host 拷贝 | `llama_set_embeddings_nextn_dev` + `llama_set_ctx_state_src` + `set_embd_state_row` | 无影响（但**说明「hidden state 别上 host」是上游共识**，可借鉴到我们自己的 worker 通信） |
| MTP API 稳定性 | 依赖 `src/llama-ext.h` 暂存头（`speculative.cpp:13`） | 仍用 `llama-ext.h` 但补齐了新 API | 若将来上 MTP，本地这份头文件属于「无版本承诺」区 |
| DRY 采样器 | 每个 sequence breaker 全词表重扫 + 重 tokenize | 词表只 detokenize 一次 + tail 缓存 + 去重（UP `llama-sampler.cpp` @@-3333） | 我们不用 DRY；但**同一模式正是 penalties 的问题**（每 token 全表查） |
| lazy grammar API | `llama_sampler_init_grammar_lazy(trigger_words)` 存在 | **已删除**，只剩 `..._lazy_patterns` | 若我们将来用 lazy grammar，直接写 patterns 版，别用 words 版 |
| `common_sampler_init` 校验 | 无 | 新增「有 grammar 时禁止把 EOG 加入 logit_bias」检查（UP `sampling.cpp` @@-203） | 可抄：我们 FRQ JSON 抽取同时用了 grammar + 可能的 logit_bias |
| speculative-simple 示例 | 直接 `common_speculative_init` | 包了 try/catch（UP diff @@-116） | 说明上游也踩过「初始化抛异常直接 abort」 |

### 5.3 四象限：已有 / 缺失 / 可优化 / 风险

| 引擎 · 主题 | 已有 | 缺失 | 可优化 | 风险 |
|---|---|---|---|---|
| **本地 0.7.0-dev** · 贪心 | `llama_sampler_init_greedy`；common 层按链尾条件启用；backend sampler（设备端 argmax） | 无「先收窄候选集再算」的路径；greedy 不写 `p` | penalties 稠密化；EngineKit 直接挂 greedy；top_k 前置 | `temp==0.0f` 精确相等，浮点抖动即掉出快路径；backend sampler 与 grammar 互斥 |
| **本地 0.7.0-dev** · 投机 | draft-simple / eagle3 / mtp / dflash / dspark / ngram×4；`seq_rm` 部分回滚 + checkpoint 兜底 | 自适应 n_max；grammar/tool 感知；DFlash2/Lilicorr；MTP device rows | `process()` 只回放 accepted 前缀；ngram 表规模与 `n_min` | ngram 固定 16 MB；draft 模型常驻内存；`seq_rm` O(n_ctx) |
| **上游 1.1.0** · 贪心 | 同上 | 同上（候选集路径仍缺） | 同上 | 同上 |
| **上游 1.1.0** · 投机 | 上述 + dflash2/lilicorr + MTP device rows + 示例 try/catch | 自适应 n_max、grammar 感知（仍未解决） | `process()` 回放粒度；draft 家族抽象（已拆类） | 类型激增带来的互斥约束（dflash 家族只能选一） |
| **MNN** · 贪心 | 一等 `greedy` 类型；设备端 ArgMax/TopKV2；`mTopKPrefilter`（≤64 候选）；NEON argmax | 无 GBNF | — | CPU executor 下 graph 版 argmax 反而 330 µs（作者自注） |
| **MNN** · 投机 | lookahead(ngram) / eagle / mtp / dflash；计数器式 KV 裁剪 | 未核验 | 未核验 | 未核验 |
| **MLC** · 贪心 | argmax 路径（未核验细节） | 未核验 | 未核验 | 未核验 |
| **MLC** · 投机 | EAGLE draft/verify 两 action + `batch_spec_verify` 图内树验证 | — | — | 依赖自定义算子，移动端编译链复杂 |
| **ExecuTorch** · 贪心/投机 | 简单 C++ sampler | **无投机解码**（README「What is coming next」） | — | — |

---

## 6. 优化机会清单（12 条，P0→P2）

> 每条固定六栏：问题 / 源码证据 / 改法 / 预期收益 / 验证方法 / 适合 0.6B·1.7B·4B。
> 「预期收益」标注 `[实测]` 或 `[估算]`，未标注实测的一律按量级给，需按验证方法复核。

### P0-1　temp=0 走的是假贪心链（EngineKit，生产路径）

- **问题**：`temp(0) → top_p(0.9) → dist`，每 token 三次全词表级别扫描 + 一次 `expf` 全表 + 一次 256 桶排序，而结果其实等价于 argmax。
- **证据**：`EK/CLLaMA/SamplerHandle.swift:33-35`；`LC/src/llama-sampler.cpp:265-291`、`:1562`、`:1570-1598`、`:1156-1215`；调用方 `EK/WorkerDispatcher.swift:131`（temperature: 0）、`apps/ios-shell/Sources/DemoHarness.swift:403`。
- **改法**：`temperature <= 0` 时直接 `llama_sampler_chain_add(chain, llama_sampler_init_greedy())`，并且**不插入 top_p / temp**；保留 penalties + grammar 在前。注意 G4：greedy 不写 `p`，改前先确认调用方没有读 `cur_p->data[i].p` 的代码（当前 EngineKit 没有）。
- **预期收益** `[估算]`：0.6B 上每 token 省 3–7 ms，即 25–50% 解码吞吐；1.7B 约 10–20%；4B <10%。
- **验证方法**：① `common_perf_print` 等价物——在 `EngineCore` 里用 `llama_perf_sampler()` 打 `t_sample_ms`，改前/改后对比；② 同一 prompt、同一 seed、temp=0 连续 3 次生成，**逐 token id 完全一致**（证明语义不变）；③ 真机 30 s 稳态 tok/s（沿用 thermal harness）。
- **适合**：0.6B ✅✅（最划算）｜1.7B ✅｜4B ⚠️（收益被模型本身耗时稀释）

### P0-2　penalties 在 151,936 个候选上做哈希查找

- **问题**：`penalties_apply` 对**每个候选**做一次 `unordered_map::find`，而实际只有最近 64 个 token 会被命中。
- **证据**：`LC/src/llama-sampler.cpp:2964-2983`；EngineKit 固定开 `(64, 1.1, 0, 0)`：`EK/CLLaMA/SamplerHandle.swift:19`；`is_disabled` 只在 `penalty_last_n==0` 或 `repeat==1 且 freq/present==0` 时短路：`:2891-2902`。
- **改法**（三选一，按侵入度排序）：① **稠密计数数组**：`std::vector<uint8_t> cnt(n_vocab)` + 一个 64 长的 ring 记录待撤销项，apply 时顺序扫 `cnt`（1.8 MB→152 KB 读写，且完全顺序）；② 把 `penalties` 挪到 `top_k` 之后（**语义会变**：等价于「先取 top-k 再罚」，MNN 的注释明确说这种预过滤只在「链首有效且前序 penalty 是 no-op」时精确，见 `mnn_sampler.cpp:436-447`，所以①更安全）；③ 上游式：把 `token_count` 换成 `std::array<int16_t, n_vocab>` 直接按 id 索引。
- **预期收益** `[估算]`：1.5–4 ms/token → 0.2 ms，0.6B 上 15–35%。
- **验证方法**：单元级——构造 151,936 维随机 logits + 64 个历史 token，循环 1000 次计时 `llama_sampler_apply`；端到端同 P0-1 的 ③。
- **适合**：0.6B ✅✅｜1.7B ✅｜4B ✅（绝对值一样，占比更小）

### P0-3　每次采样都 materialize 全词表，投机验证把成本乘 K+1

- **问题**：`llama_sampler_sample` 无条件把 151,936 个 `llama_token_data`（1.82 MB）填一遍；投机验证对 K+1 个位置各做一次。
- **证据**：`LC/src/llama-sampler.cpp:938-945`；`LC/common/sampling.cpp:156-163`；`LC/examples/speculative-simple/speculative-simple.cpp:257`（一次调用内部循环 K+1 次）；`LC/common/sampling.cpp:699-711`。
- **改法**：三条路，按投入排序：
  1. **penalties 之后立刻 top_k 收窄**：`penalties → top_k(64) → grammar → top_p → temp → dist`，后续步骤全在 ≤64 候选上跑。注意**必须放在 penalties 之后**：top_k 前置会漏掉「被罚下去的高 logit token」，MNN 的注释明确说这种预过滤只在「topK 是链首有效步骤且前序 penalty 是 no-op」时精确（`mnn_sampler.cpp:436-447`）。`set_logits` 仍会 materialize 全表——所以还要
  2. **用 `llama_get_sampled_logits_ith` 窄接口**：本地已有 `sampled_logits/sampled_probs/sampled_candidates` 三套输出（`LC/src/llama-sampler.cpp:926-937`），配合 context 的 `n_probs` 让设备侧只回传 top-N；
  3. **backend sampling**（最彻底）：把整条链编进计算图（`LC/src/llama-context.cpp:350-366`、`LC/src/llama-sampler.cpp:638-661`），但**有 grammar 就自动禁用**（`LC/common/sampling.cpp:422-426`）。
- **预期收益** `[估算]`：单次采样 0.4–1.2 ms → 0.05–0.15 ms；投机一轮（K=3）省 1.5–4 ms。
- **验证方法**：`llama_perf_sampler` 的 `t_sample_us`；再对比 `n_probs=0` 与 `n_probs=64` 两条路径的 `t_sample_us` 差值即可分离「materialize 成本」与「sampler 计算成本」。
- **适合**：0.6B ✅✅｜1.7B ✅｜4B ✅

### P0-4　投机解码没有降级开关（grammar / 工具 / 短输出）

- **问题**：只要 spec 初始化成功就永远开；grammar 段、工具调用段、`maxTokens<=8` 的输出都在白烧 draft 前向 + 验证 batch。
- **证据**：`LC/tools/server/server-context.cpp:550-552`（`can_speculate(){return !!spec;}`）、`:568-582`（只按剩余 token 裁剪）；draft 侧完全不知道 grammar（`LC/common/speculative.cpp:352-474` 无 grammar 参数）；draft 用独立采样器 `top_k=10`（`:275-283`）。
- **改法**（EngineKit 侧实现，不改 llama.cpp）：
  | 条件 | 动作 |
  |---|---|
  | `grammar != nil` | **默认关**；若必须开，只在 grammar 进入「自由字符串」节点时开（需要 grammar 状态内省，成本高 → 不做） |
  | `tools != nil`（工具模式） | **默认关**；工具轮次 KV 会重置 + 回填（`EK/EngineCore.swift:137` 每轮 `clearMemory`），draft ctx 也要跟着重建，收益为负 |
  | `maxTokens <= 8` | **关**（`n_max=3` 时最多省 2 个 target step，抵不过 draft 首 token） |
  | 纯文本、`maxTokens >= 48` | 开，且从 `n_max=3` 起 |
  | 连续 3 轮接受率 < 33% | 关本轮（自适应，见 P1-3） |
- **预期收益** `[估算]`：避免 −20%~−60% 的负收益（当前 JSON/工具场景就是负收益）。
- **验证方法**：AB test —— 同一批 FRQ 抽取 prompt（带 grammar）与日历工具 prompt，分别在 spec on/off 下测 tok/s + 接受率；接受率 <40% 即证明该关。
- **适合**：三档全部 ✅（这是策略项，与模型无关）

### P1-1　`p_min` 门控的语义被 top-k 重归一化污染

- **问题**：`draft` 采样链是 `top_k(10)+dist`，`data[0].p` 是「top-10 内归一化」的概率；用户理解的 `--spec-draft-p-min 0.6` 是「模型原始概率 0.6」。重归一化会把 p 抬高，门控**系统性偏松**。
- **证据**：`LC/common/speculative.cpp:275-283`（top_k=10）、`:411-428`（`cur_p->data[0].p < params.p_min` 才停）、`LC/common/common.h:333`（默认 0.0 = 关闭）。
- **改法**：① 默认保持 0（现状即关闭）并在文档写清「若要开，语义是 top-10 归一化后概率」；② 或在 draft 侧额外跑一次全词表 softmax 只取 max（贵，不推荐）；③ 或改成「用 logit 差阈值」（`logit[0]-logit[1] > τ`），与温度无关、可比。
- **预期收益** `[估算]`：只在开启 `p_min` 时有意义：更早停止可省 1–2 个 draft 前向（每轮 0.5–2 ms）。
- **验证方法**：统计 `p_min` 触发位置分布 + 该位置的 target 接受率；若「被 p_min 挡掉的 draft 其实会被接受」，说明门控过紧，反之过松。
- **适合**：0.6B/1.7B/4B 同（策略项）

### P1-2　draft 侧把整批 verify token 重放一遍，部分拒绝时全是白算

- **问题**：`process(batch_tgt)` 在 draft ctx 上重新 decode `[id_last, draft...]` 全部 K+1 个 token（`LC/common/speculative.cpp:306-350`），而 `accept(n_accepted)` 是 no-op（`:476-478`）——即使只接受 1 个，也把 K 个被拒 token 全算了一遍。上游对 EAGLE3 明确记了这个 TODO（`:508-516`）。
- **证据**：`LC/common/speculative.cpp:306-350,476-478`；调用点 `LC/examples/speculative-simple/speculative-simple.cpp:236`；`common_speculative_accept` 只做统计（`:3065-3099`）。
- **改法**：把 draft ctx 的 KV 视为「可回滚缓存」：验证后按 `n_accepted` 只回放 `n_accepted+1` 个 token（`pos0+n_accepted` 之后），其余直接 `seq_rm`。draft 侧本来就持有 `pos0`（`speculative.h:66`）。
- **预期收益** `[估算]`：n_max=3 且平均接受 1.5 时，draft 前向从 4 次降到 2.5 次 → draft 侧成本 −35%。
- **验证方法**：`common_speculative_print_stats` 的 `t_draft_us`；同时校验「回放 token 数 == n_accepted+1」与最终输出逐 token 一致。
- **适合**：0.6B（作 1.7B 的 draft）✅✅｜1.7B（作 4B 的 draft）✅｜4B 不适用

### P1-3　draft 长度不自适应

- **问题**：`n_max` 固定（默认 3），接受率崩了也不降；ngram-mod 只会「整表 reset」。
- **证据**：`LC/common/common.h:329-333`；`LC/common/speculative.cpp:441-446`（只按 n_max/n_min 停）、`:2180-2205`（ngram 的 5 连击 reset）。
- **改法**：AIMD —— 每轮记录 `n_acc/n_draft`，滑动窗口 8 轮：
  - 接受率 ≥0.7 → `n_max = min(n_max+1, 8)`
  - 接受率 ≤0.35 → `n_max = max(n_max-1, 1)`，连续 3 次 ≤0.35 → 本轮关闭（接 P0-4）
- **预期收益** `[估算]`：低接受率场景从 0.6× 拉回 ~1.0×；高接受率场景 +5%~15%（更长 draft）。
- **验证方法**：扫 `n_max ∈ {1,2,3,4,6,8}` 画「接受率–tok/s」曲线，确认自适应控制器收敛到曲线峰值附近。
- **适合**：三档均 ✅（尤其 ngram 场景，模板化输出接受率波动大）

### P1-4　`ngram-mod` 固定 16 MB 表 + 默认 `n_min=48`

- **问题**：表大小硬编码 `4*1024*1024` 项 × 4 B = **16 MB**，不可配；`n_min=48` 意味着「连续命中不足 48 个 token 就整份草案丢弃」，在短输出/工具调用上几乎永不触发。
- **证据**：`LC/common/speculative.cpp:2060`（`mod(params.ngram_mod.n_match, 4*1024*1024)`）、`:2141-2144`（`i < n_min` 直接 `result.clear()`）；默认值 `LC/common/common.h:360-364`（`n_match=24, n_max=64, n_min=48`）。
- **改法**：① 表大小按 `n_ctx` 缩放（`min(1<<20, next_pow2(4*n_ctx))` → 4 MB 以内）；② 移动端档位：`n_match=16, n_max=16, n_min=8`；③ 短输出场景把 `n_min` 直接设 0 —— 当前 `n_min>0` 的语义是「命中不足 n_min 就**整份草案丢弃**」（`:2141-2144`），对 30–60 token 的工具输出等于永不触发。
- **预期收益** `[估算]`：内存 −12 MB；工具/JSON 场景从「永不触发」变成「能触发」，是**唯一能在 0.6B 上拿到 >1.2× 的自投机路径**。
- **验证方法**：在 FRQ JSON 与日历工具的真实输出上统计 ngram 命中长度分布（先离线跑一遍 tokenizer 序列），据此选 n_min/n_max；再用 `common_speculative_print_stats` 验证。
- **适合**：0.6B ✅✅（唯一可用手段）｜1.7B ✅｜4B ✅

### P1-5　每请求重建 sampler 与 grammar 编译 + 每位置同步

- **问题**：每次 `generate` 都新建整条链（`EK/EngineCore.swift:137-141`），其中 `llama_sampler_init_grammar` 会**重新解析 GBNF 并编译语法**；grammar 的 `apply` 又是 O(V)（`LC/src/llama-grammar.cpp:1359-1400`）。此外 `common_sampler_sample` 每个位置都 `llama_synchronize`（`LC/common/sampling.cpp:607`）。
- **证据**：`EK/CLLaMA/SamplerHandle.swift:12-36`（每次 `chain()` 都 `llama_sampler_init_grammar`）；`EK/EngineCore.swift:138`；`LC/src/llama-sampler.cpp:2686-2691`。
- **改法**：① 按 grammar 字符串做 LRU 缓存已编译的 grammar sampler，取用时 `llama_sampler_clone` + `reset`（`llama_sampler_clone` 会复制 grammar 状态但保留 `grammar_str`，见 `LC/src/llama-sampler.cpp:2726-2744`）；② 投机批量验证时改为「一次同步 + 逐位置取 logits」。
- **预期收益** `[估算]`：grammar 编译 10–100 ms/请求（一次性，短输出占比高）；同步点 <0.2 ms/位置。
- **验证方法**：对同一 grammar 连续 20 次请求计时 `llama_sampler_init_grammar` 与总时延；用 instruments 的 Time Profiler 确认 grammar 编译是否还在热路径。
- **适合**：三档均 ✅（属 host 侧开销，与模型无关）

### P2-1　树形多候选验证不要直接搬到移动端

- **问题**：`examples/speculative` 的树验证用 `n_seq_dft = n_parallel` 条 seq、每轮 `seq_rm` + `seq_cp` + 把整棵树塞进一个 batch；且 `cur_p->data[f].p`（f 到 7）**不检查 `cur_p->size`**。
- **证据**：`LC/examples/speculative/speculative.cpp:542-543`（`cur_p->data[f].p` 无边界检查，`top_k<8` 时越界读）、`:546-547`（`seq_rm` + `seq_cp` 建分支）、`:592`（`batch_tgt.add(..., s, true)` 每 token 一条 seq）、`:622-625`（每轮把 seq0 的分支复制到所有 seq）。
- **改法**：移动端只做单链（`n_seq_dft=1`）；若要多候选，用 MLC 式「图内融合树验证」（`mlc-llm/python/mlc_llm/op/batch_spec_verify.py`），而不是「多 seq + seq_cp」。
- **预期收益**：避免负收益。注意成本**不在** `seq_cp` 的数据搬运——同 stream 的 `seq_cp` 只改 cell 的 seq 位图、不拷 K/V（`LC/src/llama-kv-cache.cpp:486-513`）；真成本是每轮 `seq_rm` 的 O(n_ctx) 扫描、多 seq 让 attention mask 变成树形（图更大、compute 更高），以及 `n_outputs_max_per_seq` 抬高 logits 显存。
- **验证方法**：`n_parallel=1` vs `2` 的 tok/s + `llama_memory_seq_cp` 耗时打点。
- **适合**：0.6B/1.7B/4B 均**不推荐**

### P2-2　`seq_rm` 全表扫描且无条件调用

- **问题**：`seq_rm` 遍历 `cells.size()`（=n_ctx）逐格判断；投机每轮结束都调用一次，全接受时也无事可做。
- **证据**：`LC/src/llama-kv-cache.cpp:404-442`（`for (uint32_t i = 0; i < cells.size(); ++i)`）；`LC/examples/speculative-simple/speculative-simple.cpp:328-336`。
- **改法**：调用前判断 `llama_memory_seq_pos_max(mem, seq_id) >= n_past` 才删；或改用「按 pos 索引的空闲链表」式裁剪（MNN 用计数器 `mMeta->remove`，`mnn_lookahead.cpp:161-169`）。
- **预期收益** `[估算]`：n_ctx=4096 时每次 10–30 µs；32k 上下文时 8 倍，占单 token 0.3–1%。属长尾。
- **验证方法**：`llama_memory_seq_rm` 前后时间戳；n_ctx 4096 vs 32768 对比。
- **适合**：三档均 ⚠️（低优先级，除非上长上下文）

### P2-3　版本落后：0.7.0-dev → 1.1.0 该跟什么、不该跟什么

- **问题**：本地快照落后一个 minor 版本，缺 dflash2/lilicorr、MTP device rows、DRY 预计算、lazy grammar API 变更、`common_sampler_init` 的 EOG 校验。
- **证据**：§5.2 全表；MTP staging 头 `LC/common/speculative.cpp:13`；上游删除 `llama_sampler_init_grammar_lazy(trigger_words)`（UP `llama-sampler.cpp` @@-2810）。
- **改法**：**选择性跟进**——先 cherry-pick 与我们相关的四项：① penalties 之外的全表扫描优化（DRY 的 `vocab_words` 预算模式可直接套到 penalties）；② `common_sampler_init` 里「有 grammar 时禁止 ban EOG」的校验（防 FRQ 抽取把 EOG 掩掉导致跑满 maxTokens）；③ MTP device rows 的「别把 hidden state 搬上 host」原则；④ 示例里的 try/catch。DFlash 家族**不跟**（用不上，且引入 per-seq RNG 的复杂度）。
- **预期收益**：②是**正确性**收益（防无限生成），其余是维护性。
- **验证方法**：升级后跑 `docs/plans/端侧级联探针.md` 的回归集 + FRQ 抽取 40/40。
- **适合**：三档均 ✅（工程项）

---

## 7. 三个必须回答的问题

### 7.1 贪心解码有没有「看起来是 greedy、实际不是」的坑？

**有，4 个，按严重度排序：**

1. **G1（EngineKit 生产路径）**：temp=0 没走 greedy 采样器，而是 `temp(0)+top_p+dist`。**token 是对的，成本是错的**（每 token 三遍全词表）。
2. **G2（llama.cpp common）**：greedy 只在「链尾是 temp/top_k=1 且 `n_probs==0`」时启用（`sampling.cpp:403-406`）。换了链形或要 logprob 就静默变 `dist`——**同 seed 的随机流不同**，跨配置不可复现。
3. **G3（语义）**：temp=0 是「penalties/grammar/top_k 之后的 argmax」，不是「原始 logits 的 argmax」。自己算 argmax 当基准（对拍脚本、draft 侧）会偏。
4. **G4（数据）**：greedy 与 temp(0) **都不写 `p`**；任何读 `p` 的门控（`p_min`、`p_split`、logprob）在真贪心路径上读到 0。

另有一个不算坑的配置雷：greedy 判定用 `temp == 0.0f` 精确相等，`0.0000001` 就掉出快路径。

### 7.2 投机解码在 grammar / tool / 短输出下应该怎么关

| 场景 | 判定依据（可直接落到 EngineKit 代码） | 处理 |
|---|---|---|
| 有 grammar | `req.grammar != nil` | **关**。理由：draft 模型不感知 grammar，接受率会塌到 0–1 个 token/轮，而代价是 draft 前向 + K+1 target batch |
| 工具模式 | `tools != nil && !activeTools.isEmpty` | **关**。工具轮次会 `clearMemory` + 回填（`EK/EngineCore.swift:137,180-195`），draft ctx 每轮重建，收益必负 |
| 短输出 | `maxTokens <= 8` | **关**。3 个 draft 换不到 2 个 step 的节省，还要付 draft 首 token |
| 纯文本长输出 | `grammar == nil && tools == nil && maxTokens >= 48` | **开**，`n_max=3` 起步，按 P1-3 自适应 |
| 运行中降级 | 连续 3 轮 `n_acc/n_draft < 0.33` | 关本轮，下轮再试（不要像 ngram-mod 那样整表 reset） |
| 有 grammar 但已进入「自由文本段」 | 需要 grammar 状态内省（`llama_grammar` 未导出） | **不做**，成本高于收益 |

一句话：**grammar 与 tool 一律关，短输出关，只有纯文本长输出开且自适应**。

### 7.3 哪些是算法级、哪些只是实现级

| 级别 | 条目 | 判据 |
|---|---|---|
| **算法级**（改的是「算什么」） | P0-4 投机降级策略、P1-2 只回放 accepted 前缀、P1-3 自适应 n_max、P1-4 ngram 参数与表规模、P2-1 放弃树形/seq_cp | 改变搜索空间或 stop 条件，收益来自「少做无用功」 |
| **实现级**（改的是「怎么算」） | P0-1 换成 greedy 采样器、P0-2 penalties 稠密化、P0-3 候选集/materialize、P1-1 p_min 口径、P1-5 缓存与同步、P2-2 seq_rm 判空 | 语义完全不变，只砍常数 |

注：P0-1 严格说是「配置级」——它不改 llama.cpp 一行代码，只改 EngineKit 怎么拼链；但它的收益最大，所以放 P0。

---

## 8. 如果只做 3 件事

1. **把 EngineKit 的 temp=0 链换成真贪心**：`penalties(稠密化) → [grammar] → greedy`，删掉 top_p/temp/dist。
   代价：`SamplerHandle.swift` 一个函数；收益：0.6B 上 25–50% 解码吞吐（`[估算]`，必须先按 P0-1 的验证方法实测确认）。
2. **给投机解码加「默认关」的条件**：grammar / 工具模式 / `maxTokens<=8` 一律关，只有纯文本长输出开，并接上「连续 3 轮低接受率即关本轮」。
   代价：`EngineCore` 一个判定函数；收益：把当前 JSON/工具场景的**负收益**拉回 1.0×。
3. **自投机走 ngram-mod 且调参**：表 4 MB、`n_match=16`、`n_max=16`、`n_min=8`，只对模板化输出（工具调用、JSON、固定话术）启用。
   代价：一个配置项 + 一次离线命中率统计；收益：这是本项目模型池里**唯一**能在 0.6B 上拿到 >1.2× 的投机路径。

---

## 9. 未核验与遗留

| 项 | 状态 | 影响 |
|---|---|---|
| Qwen3 词表精确值 | 按 151,936 估算（Qwen3 0.6B/1.7B/4B 共用），**未从本机 GGUF 头解析成功**（脚本读 tokenizer 数组时超时） | 所有 O(V) 成本估算按此值，误差 <1% |
| 各步耗时绝对值 | **全部为量级估算**，未在本机/iPhone 上 instrument | 结论方向不受影响，具体百分比需按 §6 验证方法实测 |
| MNN 的 grammar / 投机验证细节 | 未核验（只读了 sampler + lookahead） | 对比表中相应格子标「未核验」 |
| MLC 的拒绝采样精确实现 | 只读了 `batch_spec_verify.py` 的树结构与接受分支，未逐行验算 | 对比表只写「图内融合树验证」这一事实 |
| ExecuTorch 采样器 | 只确认「无投机解码」 | 对比表相应格子标「未核验」 |
| 上游 0.7.0→1.1.0 的完整 changelog | 只 diff 了 `common/speculative.*`、`common/sampling.cpp`、`src/llama-sampler.cpp`、`examples/speculative-simple` | 可能漏掉与我们无关的改动 |
