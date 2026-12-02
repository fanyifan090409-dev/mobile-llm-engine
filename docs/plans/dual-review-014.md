# 014：双评一致性 / 复核工作台

- 日期：2026-12-02
- 状态：切片完成（只读审计，未改任何分数/证书）
- 上游：`.scratch/垂直领域联合优化/tickets/014-双评一致性切片.md`

## 1. 目标

- 把自动基线（`real_ocr_report.json`）与最终人审（`real_ocr_report_final_v12.json`）逐 unit 对齐，量化机器与人审的一致性和偏差。
- 给老师产出一份 77 条的空白双评表，以及一份可离线打开的中文复核报告。

## 2. 口径

- **这是“机器自动判分 vs 人审最终结论”的校准，不是双盲双人双评**；Cohen's kappa 只描述机器与人的系统性偏差，不代表评分者间信度。
- 状态分 3 类：`met` / `wrong` / `needsHuman`。自动层的 `notShown` 在矩阵中计入 `needsHuman`，但在 `by_status.auto_raw` 与 `by_status.notShown` 单列。
- 只 join 自动基线中存在的 task；final 中不在基线的 task 忽略（本次 0）。unit 以 `(task_id, unit)` 对齐，基线缺 unit 直接报错。
- 只读输入：不重算 verifier、不改 unit status/certificate/points；`score_changed=false`。
- 空白表 evidence 先 join 009 检索结果；009 无引用或低质时，回退到复核队列自带 evidence（`queue:review_queue_final_v12`）；两者皆无才留空，不硬编。

## 3. 产物

- `train/eval/private/rubric_as_code_20261129/dual_review_20261202/dual_review.json`
  - 顶层：`summary`（units/agreement/kappa/by_status/score_changed）、`confusion_matrix`、`rows`。
- `dual_review_disagreements.csv`：132 条自动/最终状态不一致的 unit。
- `dual_review_blank.csv`：77 条复核队列的空白双评表，列 `task_id,page,unit,title,evidence_source,evidence_text,reviewer_a,reviewer_b,adjudication`。
- `dual_review.html`：离线单文件中文报告（summary + 状态分布 + 混淆矩阵 + 前 50 条不一致）。
- 脚本：`scripts/build_dual_review_20261202.py`、`scripts/selftest_dual_review_014.py`。

## 4. 验收

运行：

```bash
python3 scripts/build_dual_review_20261202.py
python3 scripts/selftest_dual_review_014.py
```

自检断言：units 与 final v12 一致；agreement 在 0..1；kappa 有限；不一致 CSV 行数等于统计；空白表行数等于复核队列；`score_changed=false`；另校验矩阵求和、源报告状态未被改动、空白表证据全部来自 009 或复核队列、无编造、HTML 无外部依赖。

本次结果：

- 87 task / 192 unit；一致 60，不一致 132；agreement 0.3125；kappa 0.136255。
- 混淆矩阵（行 auto，列 final）：

| auto \ final | met | wrong | needsHuman |
| --- | ---: | ---: | ---: |
| met | 13 | 0 | 0 |
| wrong | 8 | 15 | 0 |
| needsHuman | 94 | 30 | 32 |

- `notShown=19` 已并入 needsHuman；自动层原始分布 met 13 / wrong 23 / needsHuman 137 / notShown 19。
- 空白表 77 条，其中 61 条有证据引用（009 优先，缺则用复核队列自带 evidence），16 条两者皆无、标注留空。
- `score_changed=false`，自检 `failures=[]`，退出码 0。

## 5. 局限

- 人审只有单一终审结论，没有独立第二评分人；本报告不能当双评信度证据，也不能替代真正的双盲双评。
- 自动层 137 个 `needsHuman` 是“机器无法判定”，不等于判错；低一致率主要反映自动覆盖不足，而不是人审错误。
- 009 证据覆盖率低（77 条中仅 5 条），补上复核队列 evidence 后仍有 16 条无引用，老师需回看原页。
- 样本仅当前 87 页 / 192 unit，结论不外推到其他年份或题型。
