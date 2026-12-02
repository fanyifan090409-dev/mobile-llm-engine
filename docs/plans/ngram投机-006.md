# 006：ngram 自投机切片

- 日期：2026-12-02 10:26
- 状态：代码/单测完成；0.6B 正收益、1.7B 负结果，默认关闭
- 上游：`.scratch/垂直领域联合优化/tickets/006-ngram投机切片.md`

## 1. 做法

- `NgramDrafter`：移植 llama.cpp `common_ngram_simple_draft`，n=3，最多 draft 8 token；只查已有 token 历史，不加载第二个模型。
- `ContextHandle.decodeBatch`：一次 decode `[t0]+draft`，为每个位置保留 logits；`SamplerHandle.sample(at:)` 逐位置验证。
- 验证循环：每个 round 重建 sampler，用最近 64 个已接受 token 还原 penalties；draft 被拒时 `dropSuffix` 回滚 KV，只保留 `t0 + 已接受`。
- 守卫：只在 `temperature<=0`、无 grammar、无工具时启用；默认 `SpeculationMode.off`；App 用 `Documents/speculation.on` 打开调试。
- 回滚：请求传 `.off` 即走原路径，不改模型/上下文。

## 2. 结果（v2 Q5，temp 0，重复模板）

| 模型 | draft 提议/接受 | off tps | ngram tps | 结论 |
|---|---:|---:|---:|---|
| 0.6B | 8 / 6 | 6.4 | 17.9 | 正收益（单次） |
| 1.7B | 16 / 10 | 17.0 | 12.2 | 负收益（复测 18.7→10.1 也负） |

- 两种模式下贪心输出逐字一致；draft 命中来自重复模板/历史，普通问答可能 0 draft。
- 1.7B 负收益原因待查：批量 decode + 每轮 sampler 重建/逐位置采样在 1.7B 上开销超过省下的 decode；先不默认开启。
- 0.6B 数字受暖机/固定开销影响，后续用 40 题长回答复测，不拿单次当最终。

## 3. 验证

- `NgramSpeculationTests` 4/4：draft 命中、off/ngram 一致、非贪心关闭、重复模板 draft。
- EngineKit 全量 **90/90**；iOS 设备编译 BUILD SUCCEEDED。
- 危险组合：工具、grammar、temp>0 都走原路径；`speculation` stats 为 `off`。
- 待做：40 题长回答 P50/P90；1.7B 是否只对长重复模板开；热状态 serious 自动关（007）。

## 4. 风险

- `sample(at:)` 会推进 sampler penalties 状态；当前每轮重建 sampler 规避，但增加开销。
- `decodeBatch` 后回滚依赖 `llama_memory_seq_rm` 的连续位置；工具/grammar 已禁用，风险较低。
- 0.6B 正收益需在真机复测；1.7B 负结果保留，不静默删除。
