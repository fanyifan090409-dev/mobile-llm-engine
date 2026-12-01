# 002 移动 Pareto 评测底座

**Blocked by**: 001

## 目标

一条命令产出“质量 + 速度 + 内存 + 热”的移动 Pareto 报告，后续每个优化都用同一把尺子比较。

## 涉及层

- [ ] 数据层：40 条闲聊、40 条工具、60 条日期、FRQ 子集；结果 JSON/CSV
- [ ] 逻辑层：`scripts/chat_probe.py` 扩展；真机 harness 采集 P50/P90、峰值内存、thermal
- [ ] UI层：HTML 报告（可筛选/对比 baseline vs candidate）
- [ ] 测试：合成一组固定输出，校验统计口径

## 验收标准

- 一条命令能跑 Mac 或 iPhone，输出 JSON + HTML。
- 报告至少包含：平均字数/句数、一句话率、工具发射/正确率、日期正确率、P50/P90 首 token/解码、峰值内存、thermal 状态。
- 同一模型重复跑两次，统计口径一致（允许噪声，不允许字段缺失）。
- 报告能并列 baseline 与 candidate，并标出差异。
- 任何优化 ticket 必须附本报告的一次运行结果。

## 验证/回滚

- 验证：旧 SFT17/0.6B 基线跑一次，字段齐全；HTML 目检。
- 回滚：评测脚本与报告独立，不影响 App 运行。
