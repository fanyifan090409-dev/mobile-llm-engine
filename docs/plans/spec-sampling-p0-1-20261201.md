# P0-1：temp=0 换真贪心采样（2026-12-01）

> 来源：源码审计 `docs/plans/spec-greedy-audit-20261201.md` §6 P0-1。
> 范围：只改 EngineKit 侧采样链拼法；**不改 llama.cpp C 代码，不改 EngineCore 接口**。

## 1. 改了什么

`engine/Sources/EngineKit/CLLaMA/SamplerHandle.swift`：

| 条件 | 旧链 | 新链 |
|---|---|---|
| `temperature <= 0` | penalties → [grammar] → temp(0) → top_p(0.9) → dist(seed) | penalties → [grammar] → **greedy** |
| `temperature > 0` | penalties → [grammar] → temp → top_p → dist | 不变 |

- 用 `llama_sampler_init_greedy()`（链内 argmax）替换链尾三件套；grammar 仍居中、penalties 仍在最前。
- 调用方 `/Users/fanyifan/Documents/Qoder/2026-10-23/90ee-spec-impl/engine/Sources/EngineKit/EngineCore.swift:138`（`req.temperature`）、`WorkerDispatcher.swift:131`、`apps/ios-shell/Sources/DemoHarness.swift:403` 均传 0，自动走新链；`temperature` 0.2/0.7 的调用方保持原采样行为。

## 2. 为什么

旧链在 `temp=0` 时的输出等价于 argmax，但每 token 要付：temp 全词表置 `-inf`、top_p 全词表 `expf` + 256 桶排序、dist 再算一遍 softmax。审计估算 0.6B 上 3–7 ms/token（25–50% 解码吞吐），属「只砍成本不改语义」的实现级优化。greedy 单趟比较取最大值，**无 RNG、不写 `cur_p->data[i].p`、不做 softmax/排序**。

## 3. 语义不变的三条依据

1. `temp(0)` 只把非最大 logit 置 `-inf`（llama.h 对该 sampler 的明文契约），top_p 的 `min_keep=1` 只留概率第一，dist 在单峰分布上必选它 → 结果就是 `penalties/grammar` 之后的 argmax，与 greedy 同 token。
2. grammar 在链内位于 greedy 之前，非法 token 先被掩到 `-inf`，即「约束后贪心」；penalties 仍在最前，`llama_sampler_sample` 内部会 `accept`，状态推进与旧链一致。
3. 全仓检索 `probs / logprob / candidates / softmax / cur_p` 在 EngineKit 与 apps 内**零命中**——审计 G4 所说的「贪心不写 `p`」前提成立，没有下游读 `p`。

## 4. 测试

新增 `engine/Tests/EngineKitTests/GreedySamplerTests.swift`（`ENGINEKIT_TEST_MODEL` 门控，无模型自动跳过）：

1. 链结构：`["penalties","greedy"]`、带 grammar → `["penalties","grammar","greedy"]`、`temp=0.7` → `["penalties","temp","top-p","dist"]`、`temp=-0.5` → greedy。
2. 行为：同 prompt（「你是手机助手。用一句话介绍北京。」）同 seed 两轮逐 token id 一致；换 seed 仍一致（证明不碰 RNG）；再与**测试内联复刻的旧链**（penalties → temp(0) → top_p → dist）对拍，输出逐 token 相同。

实测（qwen3-0.6b-sft-Q5_K_M，16 token 预算、遇 EOG 停）：生成 13 个 token，`[94305, 245, 46553, 20412, 105492, 104773, 9370, 106114, 3837, 103987, 112015, 100361, 1773]`，四条断言全过。

回归与全量：

- 两处旧链长断言 5 → 3：`GrammarConstraintTests.swift`、`FRQPartSchemaTests.swift`。
- `cd engine && swift build` + `swift test`：
  - 注入模型 + 临时软链私有 fixtures：**72 tests / 19 suites 全绿**。
  - 本 worktree 默认状态（无模型、无 `train/eval/private`）：同一套件 1 个失败，是 `FRQGradingV2Tests` 读不到 `train/eval/private/frq_rubrics_v1.json`——改动前基线同样失败，与本次改动无关；私有数据不入 git。
- **未跑**：`scripts/gate.sh` 原样（其硬编码 `train/gguf/...` 在本 worktree 不存在；等效的 build + test 已用独立 scratch 路径跑完）；真机 tok/s 未测，收益仍是审计的估算值。

## 5. 未解决 / 不在本 packet

- **P0-2（penalties 全词表哈希）**：`penalties_apply` 对每个候选做一次 `unordered_map::find`。修法要改 `llama-sampler.cpp` 的 C 内核（稠密计数数组 / ring 撤销），按项目规则（llama.cpp 只作黑盒、钉版本）不在本 packet 做。
- **P0-3（全词表 materialize）**：每次 `llama_sampler_sample` 无条件填 15 万条 `llama_token_data`；要改 `llama-sampler.cpp` 或用 `sampled_logits/probs` 窄接口、backend sampling，同样需要 C 层改动。
- **P0-4（投机解码无降级开关）**：当前引擎还没有投机实现；等接入时在 EngineCore 做 gating（`grammar != nil` / 工具模式 / `maxTokens <= 8` 一律关），属未来项。
- 顺带记录：`temp` 判定现在是 `<= 0`（负数也归贪心），但 `1e-8` 这类极小正温度仍走 temp/top_p/dist（审计记录的配置坑，上游是 `== 0.0f` 精确比较）；若将来要兜住，可改成 epsilon 判定并单独测。
- 若后续出现读 `cur_p->data[i].p` 的代码（`p_min` 门控、logprob 输出、投机 `p_split`），贪心路径上读到的是 0，必须在接入前重新评估。
