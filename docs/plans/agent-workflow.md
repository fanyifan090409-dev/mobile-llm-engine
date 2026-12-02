# Agent 工作流：Leader / Executor / Verifier

- 日期：2026-12-01
- 适用范围：大项目、跨 worktree、并行研究/代码任务
- 目标：让 executor 一次完成整个任务包，只在硬阻塞时停；leader 只做拆包、验收、合并、续派

## 1. 角色

| 角色 | 谁 | 职责 | 不做什么 |
|---|---|---|---|
| Leader | 主 Agent | 拆包、定文件所有权、验收、合并、自动续派 | 不替 executor 写所有代码；不在每个 ticket 后等用户确认 |
| Executor | 子 Agent | 按 packet 连续完成所有 ticket，提交到自己的分支 | 不改别人文件；不中途停下等确认 |
| Verifier | 另一个子 Agent/模型 | 对高风险结果做交叉复核、跑门禁、找反例 | 不与 executor 共用同一上下文；不直接改代码 |

## 2. 连续执行命令

每个 executor 的 prompt 必须包含以下前缀：

```text
CONTINUOUS EXECUTION:
你被分配的是一个完整任务包，不是单个 ticket。
在任务包内连续工作：完成一个 ticket 后直接进入下一个，不要停下来等确认，不要只做一部分就汇报。
只有遇到硬阻塞才停：需求歧义无法自行判断、缺关键数据/权限、连续两次门禁失败、会破坏用户未提交工作。
遇到非阻塞问题时，记录到最终报告并继续下一个 ticket。
最后一次性返回：完成清单、commit hash、改动文件、测试结果、未解决风险。
```

英文版：

```text
CONTINUOUS EXECUTION: Work through the entire assigned packet without pausing for confirmation. Move to the next ticket immediately after finishing one. Stop only on a hard blocker: unresolvable ambiguity, missing data/permission, two consecutive gate failures, or risk to uncommitted user work. Record non-blocking issues in the final report and continue. Return one final report: completed items, commit hash, changed files, test results, unresolved risks.
```

## 3. 任务包格式

每个 executor 只接收一个 packet：

```text
Branch: research/math-grading
Worktree: ../90ee-math
Inputs: 具体文件/数据/官方来源
Task list: 3–6 个 ticket，按顺序
File ownership: 只能改哪些路径
Acceptance: 每个 ticket 的可验证条件
Hard blockers: 只有这些情况允许停
Final report: commit + tests + files + risks
```

## 4. 调度规则

1. **批量派发**：一个 executor 一次拿 3–6 个 ticket，不一个一个派。
2. **不逐 ticket 确认**：leader 只在 packet 完成后验收；中途不要求用户确认。
3. **自动续派**：packet 通过验收后，leader 立即启动下一个 packet；除非遇到硬阻塞或合并冲突。
4. **文件所有权**：两个 executor 不能同时改同一文件；冲突风险高的文件由 leader 统一改。
5. **可回滚**：每个 packet 一个分支/commit；失败可丢弃，不污染 main。
6. **负结果也落盘**：优化失败要写报告和 kill criteria，不静默删除。

## 5. 模型分配（如果工作流支持按节点配模型）

| 节点 | 建议模型 | 原因 |
|---|---|---|
| Leader / 规划 | 最强推理模型 | 拆包、验收、处理冲突 |
| Executor / 检索/审计 | 快模型或强模型 | 大量读文件、对比、产出结构化报告 |
| Executor / 代码 | 强代码模型 | 需要改代码、跑测试 |
| Verifier | 与 executor 不同的模型 | 交叉复核，避免同源错误 |
| 写作/视频/网页 | 快模型 + 人工审美 | 产出可改，不需要最强推理 |

如果 Qoder 工作流不能按节点配模型，就按“leader 强、executor 中、verifier 独立”原则人工分配。

## 6. 当前工作流

| Worktree | Branch | Packet | 状态 |
|---|---|---|---|
| `90ee-math` | `research/math-grading` | 011 rubric 审计 → 012 OCR/证据 → 013 manual claim → 014 双评 | 011–014 已完成；013/014 只读，未改分数；014 是机器-人工校准，不是双盲双评 |
| `90ee-runtime` | `feat/chat-runtime` | 003 chat system → 004 默认/快速档 → 005 KV/prefix → 006 ngram → 007 策略 | 003/004 执行中 |
| `90ee-spec-audit` | `research/spec-audit` | 投机解码 + 贪心解码跨版本审计 → 优化 tickets | docs-only 执行中 |
| 主工作区 | `main` | baseline + 合并 + 最终门禁 | baseline 已提交，AIY 未提交保留 |

## 7. Leader 验收清单

- [ ] 任务包内所有 ticket 都有产物
- [ ] commit 在正确分支，未混入 AIY/无关文件
- [ ] 测试/门禁通过，或负结果有记录
- [ ] 没有两个 executor 改同一文件
- [ ] 关键数字有来源/条件
- [ ] 合并后 main 可构建
- [ ] 下一个 packet 已自动启动，或硬阻塞已记录

## 8. 硬阻塞定义

只有以下情况允许 executor 停下：

1. 需求歧义，继续做会改变产品方向；
2. 缺关键数据/权限，无法通过其他来源补齐；
3. 连续两次门禁失败，且无法定位；
4. 会覆盖用户未提交工作或破坏共享服务；
5. 需要用户做合规/安全/发布决策。

其他问题一律记录并继续。
