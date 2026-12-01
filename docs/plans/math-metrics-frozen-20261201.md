# 数学判分指标冻结（2026-12-01）

- 冻结时间：2026-12-01 18:42:42 +0800
- 数据集：87 个真实 OCR page-part，192 个 unit 实例
- 自动层：75 unit；人工层：117 unit

## 最终口径（人工复核回填后）

| 状态 | 数量 | 占比 |
| --- | ---: | ---: |
| met | 115 | 59.9% |
| wrong | 45 | 23.4% |
| needsHuman | 32 | 16.7% |
| **已判定** | **160** | **83.3%** |

## 分层

| 层 | met | wrong | needsHuman | 已判定率 |
| --- | ---: | ---: | ---: | ---: |
| 自动层 (75) | 46 | 27 | 2 | 97.3% |
| 人工层 (117) | 69 | 18 | 30 | 74.4% |

## 与旧口径 v11 的差异

| 状态 | v11 | v12 | 变化 |
| --- | ---: | ---: | ---: |
| met | 122 | 115 | -7 |
| wrong | 48 | 45 | -3 |
| needsHuman | 22 | 32 | +10 |
| notShown | 0 | 0 | +0 |

变化来自 10 个 unit：ECF 官方 7 条对应的自动 unit 改为 manual，其中旧口径 7 个 met、3 个 wrong 转 needsHuman。2024-Q5 的 `37^(1/2)`/`√37` 解析与 2024-Q1/Q2 容差修正已落地，但这批页面原人审结论保持不变。

## 冻结输入哈希（SHA256）

| 文件 | SHA256 |
| --- | --- |
| `train/eval/private/rubrics_v2.json` | `0c48dca3d9d6bf1cffa5bef1e72e1667b507601eaef8b427d08e3cf8ff4c15f4` |
| `train/eval/private/rubrics_v2_2025.json` | `f702b2cc876a7ea5397e50e1eee571689ef6495817f264870526a4e2a6fdb9db` |
| `scripts/latex_cas_grader.py` | `252fbb8af9c680f4578b2fcf96bfaa585764b4f25e8e5536818a61139f66b6de` |
| `scripts/rubric_verifiers.py` | `2f9321be3182e02f5566053c7bec3b1ac86786881338c5e1754d71934d3a21cc` |
| `scripts/grade_rubric.py` | `44ce58bef292fed6ff1e2d11feabb98f589e63c2739cf7af4e8a273adc7c08ec` |
| `scripts/patch_rubrics_20261201.py` | `869c14ed6ec7c7fb38d0968aea737f3db2256f8ac5ad1861dc69b15a7fe55e34` |
| `train/eval/private/rubric_as_code_20261129/real_ocr_report_final_v12.json` | `a9766b3a25152b0c2d375e103e58dc0e45ba983fe58bbb7737dc38a13a31e322` |
| `train/eval/private/rubric_as_code_20261129/part_report_final_v12.json` | `3e71ff0420072852d56b2f4391ba9c2130654e7473b6a063fb24f36d0b4bd90d` |

## 口径限制

- 87 个真实 OCR page-part，不是完整 214 行全量；无最终答案的页面未进入 unit 判分。
- manual/ECF 项的人审结论来自 2026-11-29 至 2026-12-01 的逐页复核；未复核项保留 needsHuman。
- 2025 官方 ECF 7 条对应 unit 已改为 manual；本冻结不把 ECF 一致值自动判成 met。
- 不是生产级准确率；真实 OCR 多小问、手写质量与单位写法仍是主要误差源。

## 变更 unit 明细

- `2025-Q2-ap25-q2-p10-D/P9`：met → needsHuman
- `2025-Q2-ap25-q2-p12-D/P9`：wrong → needsHuman
- `2025-Q3-ap25-q3-p07-C/P6`：wrong → needsHuman
- `2025-Q3-ap25-q3-p09-C/P6`：met → needsHuman
- `2025-Q4-ap25-q4-p08-D/P9`：met → needsHuman
- `2025-Q5-ap25-q5-p06-A/P3`：met → needsHuman
- `2025-Q5-ap25-q5-p06-B/P4`：met → needsHuman
- `2025-Q5-ap25-q5-p06-B/P5`：met → needsHuman
- `2025-Q5-ap25-q5-p07-D/P9`：wrong → needsHuman
- `2025-Q5-ap25-q5-p11-D/P9`：met → needsHuman
