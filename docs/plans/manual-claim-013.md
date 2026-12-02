# 013：manual claim 复核工作台

- 日期：2026-12-02
- 状态：只读复核层完成；不改分数/证书
- 上游：`docs/plans/agent-workflow.md` math packet 013

## 1. 目标

- 把 final v12 中所有 `kind == "manual"` 的 unit 实例集中到一个离线工作台，老师逐条看：rubric 来源、009 页面证据、一句复核提示。
- 只做证据复核，不自动判分；不写回 unit status / certificate / awardedPoints。

## 2. 输入（只读）

- 报告：`train/eval/private/rubric_as_code_20261129/real_ocr_report_final_v12.json`
- 009 证据：`train/eval/private/rubric_as_code_20261129/evidence_retrieval_20261202/evidence_retrieval.json`
- rubric：`train/eval/private/rubrics_v2.json`、`train/eval/private/rubrics_v2_2025.json`

## 3. 产物

- `train/eval/private/rubric_as_code_20261129/manual_claim_20261202/manual_claim_review.json`
  - 每条：`task_id, page, rubric_id, unit, status, title, rubric_source, rubric_file, rubric_task_title, rubric_points, evidence_sources[{snippet,source,score,text}], low_evidence, suggested_prompt`
  - 顶层：`summary{units, pages, low_evidence, score_changed=false}`
- `.../manual_claim_review.html`：离线单文件中文工作台；按页分组，支持搜索/状态筛选/只看低证据；低证据明显标记；显示 rubric 来源与 evidence source；无外部依赖。
- `scripts/build_manual_claim_review_20261202.py`
- `scripts/selftest_manual_claim_013.py`

## 4. 验收

- 117/117 manual unit 覆盖，42 页；111 条低证据（009 无足够片段），6 条有引用。
- `evidence_sources` 与 009 的 `snippet/source/score` 逐条一致，不引入 009 之外的来源。
- 每条 `low_evidence` 与 evidence 空、与 009 标记一致。
- `summary.score_changed=false`；复核项不含任何分数/证书字段。
- 自检：`python3 scripts/selftest_manual_claim_013.py` → exit 0。
- 复跑：`python3 scripts/build_manual_claim_review_20261202.py` 可重复生成，不修改输入。

## 5. 局限

- 111/117 manual 评分点没有自动证据，仍要老师回整页 OCR 原文核对；工作台只降低翻找成本，不替代人工。
- 009 证据片段是 OCR 原文，含噪声；`score` 是 3-gram 重叠度，不是判分置信度。
- 只读快照：基于 v12 报告 + 009 检索结果，上游更新后需重跑脚本。
- 只含文本来源，不含页面图片；图像核对仍走原复核队列。
