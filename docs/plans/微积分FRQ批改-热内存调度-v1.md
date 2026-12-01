# 微积分 FRQ 批改：热-内存-能耗感知调度（一页计划）

- 日期：2026-11-16
- 状态：草案，待确认；确认前不写码
- 主线：不是“手机不烫”，而是在给定速度/能耗预算下保持稳定可用（可持续 QoS）
- 关联：AIY 2027 demo / 丘赛 2027 国内赛（微积分 FRQ 批改深竖井）

## 1. 目标与 RQ

目标：连续批改 20 份 AP Calc FRQ，P90 ≤ 8s/份，评分一致率 ≥ 固定 4B - 2pct，不进入 critical，电量下降 ≤ 5pct。

- RQ1：主动降速/降模型/关 spec 的调度，是否比被动热节流更能维持稳定 QoS？
- RQ2：spec decode 在热约束下是否反而有害？何时该关？
- RQ3：模型级联（4B/1.7B/0.6B）+ KV 预算 + decode cap 的组合，能否在热/内存压力下保住准确率？

非目标：MoE 主线、全平台、市场、任意工具、重训模型（除非必要）。

## 2. 负载

- 数据：31/33 FRQ + AP69 + 60–100 份学生风格解答（正确/错误步骤），step-level 标注；官方 rubric。
- 单份：5–10 步、1–3k tokens；连续 20 份/轮。
- 流程：拍照/LaTeX → Texo OCR → 步骤切分 → CAS 校验 → rubric 映射 → 分数/错因/证书。
- 设备：iPhone 18 Pro Max；18/16 后续复测；同室温、同壳。

## 3. 旋钮

| 旋钮 | 取值 | 说明 |
|---|---|---|
| 模型 | 0.6B / 1.7B / 4B | 级联阈值；热/内存压力下降档 |
| Spec decode | on / off | draft 模型 + 接受率；热时关 |
| KV/context | 2k / 4k / 8k | prefix cache；内存压力下降 |
| Decode length | 128 / 256 / 512 | 每步/反馈上限 |
| Batch | 1 / 2 / 4 | 仅内存允许时 |
| Delay | 0 / 0.8 / 2 / 5s | 主动让热，不被动等降频 |

## 4. 信号

- thermalState：nominal / fair / serious / critical
- charging / battery / lowPowerMode
- memory pressure / available memory / peak RSS
- tok/s 短窗 + 长窗；P50/P90 latency；queue length
- 任务关键度：最终答案 vs 解释；模型置信度
- 设备温度（可选）；室温/壳（记录）

## 5. 指标与 SLO

- Accuracy：rubric 一致率（exact/adjacent）、步骤级 P/R、错因定位
- QoS：P50/P90/P99 延迟、sustained throughput（份/min）、SLO violation rate
- Energy：电量 pct/份、mAh/任务（如可得）、token/J
- Thermal：进入 fair/serious/critical 的时间、各状态时长
- Memory：峰值 RSS、最大 context、模型切换延迟
- SLO 示例：P90 ≤ 8s、accuracy ≥ 4B-2pct、20 份内不 critical、电量 ≤ 5pct

## 6. Baselines

- B0：固定 4B，无 governor（OS 被动节流）
- B1：固定 4B + ThermalGovernor v1（delay/cap）
- B2：固定 1.7B，无 governor
- B3：4B + spec 常开
- B4：自适应调度（本计划）
- B5：云端 70B 端到端（精度/延迟/成本参考）
- Human rubric（accuracy 上限）

## 7. 实验矩阵

| Exp | 策略 | 起始条件 | 负载 | Spec | 模型 | 主要指标 |
|---|---|---|---|---|---|---|
| E1 | B0 | 电池 cool | 20 份 | off | 4B | QoS/thermal/energy |
| E2 | B1 | 电池 cool | 20 份 | off | 4B | 同上 |
| E3 | B4 | 电池 cool | 20 份 | adaptive | 0.6–4B | 同上 |
| E4 | B0/B1/B4 | 电池 warm | 20 份 | off/adaptive | 4B | 同上 |
| E5 | B0/B1/B4 | 充电 | 20 份 | off/adaptive | 4B | 同上 |
| E6 | B4 | 电池 warm | 20 份 | on/off | 4B | spec 热代价 |
| E7 | B4 | 电池 warm | 20 份 | adaptive | 1.7B/4B | 级联代价 |
| E8 | B5 | 云 | 20 份 | — | 70B | 参考 |

- 每格 20 份 × 2 次重复；记录 CSV；同室温/同壳。
- 预计 2–3 小时/轮；先 18 Pro Max。

## 8. 成功标准

- B4 在 warm/charging 下：SLO violation rate 比 B1 低 ≥ 20%，或 sustained throughput 高 ≥ 20%。
- accuracy 不低于 B0 - 2pct；电量/份 ≤ B1。
- spec 常开在 warm/charging 下比 adaptive 差（假设；若相反，记录）。
- MoE 负结果写进 related work/ablation，不做主线。

## 9. 接口/数据模型（计划级）

- `SchedulingSignal`：thermal, charging, battery, memoryPressure, tokPerSec, latencyP90, queue, taskCriticality
- `SchedulingDecision`：model, specOn, kvBudget, maxTokens, delay, reason
- `QoSContract`：p90Latency, minAccuracy, maxBatteryDrop, forbidCritical
- `RunRecord`：timestamp, expId, decision, metrics, thermalTimeline, csvPath
- 入口：`ThermalScheduler.decide(signal, contract) -> Decision`；默认 off，feature flag `governor.slo`

## 10. 风险/回滚

- 热信号滞后：用 tok/s 滑窗，不单看 thermalState。
- 充电更差：已有数据；充电至少 warm。
- 内存压力杀 app：KV 预算/降档/拒绝大 context。
- 回滚：保留 ThermalGovernor v1；`governor.slo=off` 默认；单测 + 真机 A/B 通过再开。
- 关键路径人工评审：模型加载/释放、KV 预算、降级策略。

## 11. 2–3 周切片

- W1：20 份 FRQ step 标注；采集脚本（thermal/tok/s/latency/battery）。
- W2：Scheduler v0（模型切换 + spec off + decode cap）；跑 E1–E5。
- W3：分析 + 3 分钟 demo；决定 AIY/丘赛剪法。
- Gate：B4 不胜 B1 → 停，回到纯 FRQ 批改，不硬做调度。

## 12. 团队分工（若有 4 人）

- A：scheduler/engine（主线）
- B：FRQ 数据/rubric/评测
- C：CAS/步骤校验/证书
- D：AIY demo/视频/云编译器
- 丘赛 1–3 人同校；AIY 四人队不能直接搬；不要把四条热词分给四个人各做一条——那是四张半成品。
