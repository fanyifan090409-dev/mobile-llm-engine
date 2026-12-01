# 006 ngram 投机切片

**Blocked by**: 005

## 目标

先接不引入第二个模型的 ngram/prompt lookup，在自由长回答上拿到可测量的接受 token 与延迟收益。

## 涉及层

- [ ] 数据层：ngram 配置（n、池大小、最小匹配长度）
- [ ] 逻辑层：`NgramDrafter`；`ContextHandle.decodeBatch` 逐位置 logits；`llama_memory_seq_rm` 回滚；`SamplerHandle.sample(at:)`
- [ ] UI层：调试开关 + 日志显示 accepted tokens/接受率；默认关闭
- [ ] 测试：贪心等价、拒绝回滚后 KV 干净、工具/grammar 不被触发

## 验收标准

- 同一 prompt 在 `off` 与 `ngram` 下贪心输出一致（或列出可解释差异）。
- 工具调用/JSON grammar/短回答自动关闭 ngram。
- 日志给出 proposed/accepted tokens、接受率、P50/P90。
- 在重复模板或长 system 场景，P50 解码提升 ≥10%；否则记录负结果。
- 内存增量 ≤16MB；无 KV 污染/复读回归。

## 验证/回滚

- 验证：40 题闲聊 + 工具/日期冒烟 + FRQ 一页；对比报告。
- 回滚：`speculation=off` 即恢复原路径；不改变模型文件。
