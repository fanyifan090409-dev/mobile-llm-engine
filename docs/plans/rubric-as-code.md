# Rubric-as-Code（M1/M2）计划

日期：2026-11-29
状态：执行中（用户已批准直接开工 M1/M2）

## 1. 目标

把 AP FRQ 评分标准从「自由文本 + 文本对拍」升级为「typed claim + 确定性验证器 + 证书」：

- 每条评分点（unit）声明一种 claim 类型和预期证据；
- 判分 = 从学生解答中找证据 → 验证器给出 verified/refuted/unknown → 证书逐条落盘；
- LLM 只在后续阶段做证据对齐（claim extraction），不做判断；
- 判分器语义沿用 `FRQGrading.swift` 五态：met / partial / notShown / wrong / needsHuman。

## 2. 本轮范围

- M1：v2 schema、编译校验器、现有 10 题 v1 rubric 迁移；
- M2：numeric / symbolic / shape / interval 四类验证器，justification 与 manual 两类人工语义；用既有 10×4（40 case）回归集跑 pilot，unit 级一致率 ≥80%。

非目标（M3+）：LLM claim extraction、ECF（error carried forward）、Swift 移植、39/130 题全量编译、真实 OCR 端到端。

## 3. 数据模型 v2

文件：`train/eval/private/rubrics_v2.json`（私有目录，不入库）。

```json
{
  "schemaVersion": 2,
  "tasks": [
    {
      "taskId": "2022-Q1-A",
      "title": "平均变化率近似 r′(3.1)",
      "units": [
        {
          "id": "setup",
          "kind": "numeric",
          "title": "差值",
          "points": 1,
          "evidenceTarget": "steps",
          "expected": { "ref": "literal", "value": "0.2" },
          "tolerance": { "abs": 1e-6 },
          "dependsOn": []
        }
      ]
    }
  ]
}
```

unit 字段：

| 字段 | 说明 |
| --- | --- |
| id | 题内唯一，如 setup / answer / P1 |
| kind | numeric / symbolic / shape / interval / justification / manual |
| points | 该得分点分值 |
| evidenceTarget | steps / finalAnswer / any |
| expected.ref | literal（后续扩展 key / unit:<id>） |
| expected.value | 数值或表达式字符串 |
| tolerance | numeric 必填；abs / rel |
| pattern | shape 专用，Python 风格安全 DSL |
| interval | interval 专用：lo / hi / loClosed / hiClosed |
| keywords | justification 专用 |
| requiresManualReview | 与 kind=manual 等价 |
| dependsOn | 依赖 unit id，仅用于缺证据提示与后续 ECF |

`expected.ref` 首期只用 `literal`；`key`/`unit:<id>` 留给 M3 的 ECF。

## 4. 目录与产物

- 计划：`docs/plans/rubric-as-code.md`
- 代码（公开）：`scripts/rubric_verifiers.py`、`scripts/rubric_v2.py`、`scripts/compile_rubrics.py`、`scripts/rubric_selftest.py`、`scripts/grade_rubric.py`
- 数据（私有）：`train/eval/private/rubrics_v2.json`
- 产物（私有）：`train/eval/private/rubric_as_code_20261129/{report.json,summary.json}`

## 5. 编译门（M1）

`compile_rubrics.py` 对每条 rubric 做静态校验，任一失败即拒收：

1. schema：版本、unit id 唯一、kind/evidenceTarget 枚举合法、points > 0；
2. 表达式可编译：numeric/symbolic 的 expected.value 必须被 SymPy 解析；shape 的 pattern 必须通过白名单 DSL 编译；interval 端点可解析；
3. numeric 必须显式给 tolerance；
4. dependsOn 必须存在且无环（DFS）；
5. 输出每任务 unit 表与总计，退出码非 0 表示失败。

## 6. 验证器语义（M2）

| kind | 通过条件 | 失败/未知 |
| --- | --- | --- |
| numeric | 数值差 < max(abs, rel*|expected|)（严格小于） | 差超限 → refuted + 差值证书；解析失败/含自由符号 → unknown |
| symbolic | simplify(student-expected)==0；否则定义域内确定性抽样全部一致 | 任一样点超差 → refuted + 反例点；无法解析/求值 → unknown |
| shape | 结构签名逐节点一致（积分/绝对值/导数/exp 归一化，和与积按多重集匹配，数字按 1e-9 容差） | 结构不一致 → refuted + 两侧签名摘要 |
| interval | 端点数值一致 + 开闭一致 | 端点值或开闭不一致 → refuted + 具体差异 |
| justification | 不做语义判断：关键词齐全 → needsHuman；部分命中 → partial；全缺 → notShown | 永不进 verified |
| manual | 直接 needsHuman | — |

关键规则：**只有解析成功且比对失败才判 wrong**；解析失败一律 unknown → needsHuman，防止把 OCR 噪声判成学生错误。

## 7. 判分运行时

1. 按 evidenceTarget 收集候选证据（步骤表达式 / 最终答案 / 两者）；
2. 逐候选调用验证器：任一 verified → met；否则有 unknown → needsHuman；否则全 refuted → wrong；无候选 → notShown；
3. 聚合证书沿用 v1：任一 needsHuman → needsReview；answer 为 notShown/wrong → insufficientEvidence；全 met → verified；其余 partial；
4. dependsOn 只产生 missingPrerequisites 提示，不把后续项判错。

pilot 约定：`subjective` 变体在评测时临时追加一条 `explanation` manual unit（与既有脚本/Swift 测试一致），rubric 数据本身不包含它。

## 8. 评测口径

- 数据：`train/eval/private/frq_grade_10x4_20261116/cases.json`，10 题 × full/jump/wrong/subjective；
- 主指标：unit 级状态一致率（每题 2 unit，subjective 3 unit，共 90 个判定）；
- 辅指标：case 级证书一致、分值一致、missingPrerequisites 一致；
- 门：unit 一致率 ≥ 80%；分歧必须带证书原因，写入 report；
- 说明：该回归集是机器可判定样本，只验证判分器语义，不代表真实 OCR 鲁棒性；真实 OCR pilot 归 M3。

## 9. 回滚点

- 纯新增文件，不改 `FRQGrading.swift`、`latex_cas_grader.py`、`real_ocr_grade.py` 与既有数据；
- 删除新增 scripts 与 `rubrics_v2.json` 即完全回滚；v1 链路不受影响。

## 10. 验收

- M1：10 题编译全绿；selftest 通过（含「字符串不同但 CAS 判同」与「字符串相同但结构不同判异」样例）。
- M2：40 case 跑通，unit 一致率 ≥80%，summary 落盘。

## 11. 执行结果（2026-11-29）

### M3：全量编译 + 真实 OCR

- 官方 points 编译：48 题 / 108 unit；自动 49（22 numeric + 9 equation_value + 13 symbolic + 3 value_set + 2 interval，45.4%），manual 59；2025/2026 各 24 题。
- 真实 OCR：214 page-part 中 87 页命中 rubric；共 192 unit（auto 105 / manual 87）。
- 自动 unit 状态：met 16、wrong 35、notShown 27、needsHuman 27；manual 全部 needsHuman。
- 任务证书：verified 1、partial 4、insufficientEvidence 9、needsReview 73。
- 纯自动层证书（忽略 manual）：verified 10、wrong 26、missingEvidence 16、needsReview 23、12 页无自动 unit。
- 人工介入率：整体 73.4%；自动层 51.4%；已解决率 26.6%。
- 缺证据/复核队列：`missing_evidence_queue.json` 54 条；`review_queue.json` 176 条（114 待复核 / 35 判错 / 27 缺证据）；`review_queue.html` 离线工作台。
- 题级闭环：`part_report.json` 逐页给 `[已验证, 非判错上限] / 总分`；87 页中完全验证 1、含判错 31、待复核 73、缺证据 25；2025 题组已验证 Q1 8/27、Q2 3/27、Q3 1/27、Q4 1/27、Q5/Q6 0/27。
- 低置信候选：OmniEdu 47 个补充 final，仅 verified 计入（+2 met），refuted/unknown 不自动判错。
- 产物：`compile_2025_report.json`、`real_ocr_report.json`、`real_ocr_summary.json`、`missing_evidence_queue.json`、`review_queue.json/html`。

### M4：Swift 移植 + golden + 复核队列

- `RubricV2Claim.swift`：v2 数据模型 + numeric/interval/manual/equation_value/value_set 验证器；symbolic/shape/justification 明确返回 unknown，不冒充已验证。
- `FRQReviewQueue.swift`：needsHuman 优先、wrong 其次的复核队列模型。
- golden：`export_claim_golden.py` 从 Python 参考实现导出 29 条，Swift 测试 29/29 一致；边界单测覆盖拒绝多值/英文尾巴、symbolic 方程与未移植类型。
- iOS：`FRQReviewQueueView.swift` 演示页（待复核/判错/缺证据三档），`-frqReviewDemo` 启动参数进入；pbxproj 已登记并通过 plutil 校验。
- EngineKit `swift test --filter ClaimVerifier|FRQReviewQueue`：5 个测试全过。
- App 构建：真机目标 `BUILD SUCCEEDED`（`CODE_SIGNING_ALLOWED=NO`）；模拟器因 CLLaMA 预编译静态库只有真机版（`built for 'iOS'`）无法链接，界面未在模拟器实跑。
- 一键门禁：`scripts/gate_rubric_as_code.sh`（编译 / selftest / 10×4 / 等价改写 / 48 题编译 / 真实 OCR / golden / Swift）。

### 已知边界

- 官方 points 仍有 55% 是 manual（论证/分类/过程描述），自动可验证率 45.4%；下一步优先补过程/论证类 claim 的结构化验证。
- 真实 OCR 仍用 SFT32 预抽取 steps；final 噪声导致 wrong 与 unknown 混合。
- Swift 仅移植 numeric/interval/equation_value/value_set；shape/symbolic 仍走 Python 参考实现。
- ECF、人工复核结果落盘、39/130 题全量编译未做。

## 12. 模型侧实验（2026-11-29 晚）

### 4B 定点重读（已落地）

- 66 请求（44 全页 + 4 半页裁图 + 18 symbolic）；4B 只返回候选形式，不进判分，只有 CAS verified 才改状态。
- 19 个 unit 由 wrong/notShown 转 met，+19 分；0 新增 wrong，0 false met。
- 题组：Q1 8→11、Q2 3→5、Q3 1→3、Q4 1→10、Q5 0→1、Q6 0→2；完全验证页 1→6、判错页 31→25、缺证据页 25→20。
- 产物：`real_ocr_report_reread_final.json`、`part_report_reread_final.json`、`reread_report.html`。

### 4B 第二轮：按 Part 裁图（2026-11-29）

- 第一轮后仍有 48 个非 met auto unit；按 A/C 上半页、B/D 下半页裁图，发 43 个请求（26 页），提示词只描述要找的形式。
- 结果：+4 met，0 false met（4 页逐页目检）；其余 18 wrong / 13 notShown / 8 needsHuman。
- 新增 met：Q1-B P4（学生圈出 `t=2.154`，`C'(t)=...=1.282 at t=2.154`）；Q5-A P3（`f″(1)=2(2)^2(-1)^3-(-1)^2` 求值为 −9）；Q5-B P4/P5（学生写完整 T₂ 多项式，含正确前两项和余项）。
- 题级：Q1 11→12、Q5 1→4；完全验证页 6→8、含判错页 25→23、缺证据页保持 20。
- 解析补充：`verify_numeric` 增加 `at t = 数值` / `when x = 数值` 的安全提取；未放开算式求值。
- 子项验证：`symbolic` 新增 `mode=subset` + `basis=x-1/x`，按指定基比较多项式系数，允许候选包含多余项；编译器对「两项/前两项/其余两项/剩余项/前三项」自动启用。
- 复核队列：按最新报告重建 153 条，其中 25 条挂上 4B 候选 + CAS 判定 + 裁图，产物 `review_queue_round2.html`。
- 人工复核 25 条：2 条升 met（Q5-B P4 前两项、Q6-C P8 的 `a/(1-r)` 闭式）、20 条确认判错、1 条保留人工（Q2-D P9 `1.031·15` 数值对但未写三位小数）、2 条无证据。
- 复核后全局：met 41、wrong 35、notShown 11、needsHuman 105；完全验证页 9；题组 Q1 12/27、Q2 5/27、Q3 3/27、Q4 10/27、Q5 5/27、Q6 3/27。
- wrong 从 25 升到 35 是把 10 个“没找到证据”的 unit 根据 4B 候选明确为错，不是新增误判；产物 `review_decisions_20261129.json`、`review_20261129.html`、`review_queue_reviewed.html`。

### 1.7B claim 对齐（负结果，不采用）

- 输入：23 个 auto wrong unit；评分点只给形式（不给答案），学生步骤最多 24 条；模型选 index 或 NONE，选中项再交 CAS。
- 零样本 base（Qwen3-1.7B）：23/23 found=true；18 条选中项 verify unknown、5 条无效 index；0 met；重复跑 23/23 index 完全一致。
- prompt 消融（脱敏评分点标题，数字替换为 □）：选择开始随语义变化（如选 1.282、6=-6），但 12 unknown / 6 refuted / 5 none，仍 0 met；语义 NONE 仅 1/23。
- SFT26 FRQ Q5_K_M（Mac llama-server）：23/23 不输出 JSON，全部自然语言，0 条可用于对齐。
- 结构原因：wrong unit 的候选池本就包含全部 steps/expressions，CAS 已逐一试过；对齐即使选中正确 index 也不能把 wrong 变 met，只能把缺证据的 wrong 降为 notShown。结论：1.7B 文本对齐不用于判分，只保留为复核队列的证据高亮候选。

## 13. Manual 证据层（2026-11-30）

- 覆盖 87 个 manual unit（36 页）；4B reader LoRA 只做证据定位，不判分。
- 第一轮 87 请求：63 个有候选；按类型修正提示词后，对 24 个未找到的 unit 重跑，最终 **71/87（81.6%）有候选，16 个未找到**。
- 类型覆盖：积分设置 12/12、方程/求导 9/12、误差界 4/4、极限 3/3、梯形和 3/3、欧拉 3/3、区间端点 3/3、单位 3/3、generic 14/14；论证 12/18、级数 5/12。
- 产物：`manual_evidence_20261129.html`（可筛选/搜索的证据台）、`review_queue_manual.html`（151 条队列，71 条挂 manual 证据 + 裁图）、`manual_evidence_summary.json`。
- 71 张证据卡逐条人审：**49 met、14 待人工、8 判错**（`manual_review_decisions_20261130.json`、`manual_review_20261130.html`）。
- 剩余 30 个 manual 再复核（含 16 个未找到的整页重读）：再 **+3 met**（Q3-B P4 p06 端点值+IVT、Q3-C P5 p09 梯形和 /2 因子、Q6-A P1 p08 比值），1 条改判错（Q2-B P3 p09 积分限不一致）。
- 最终全局：met **122**、wrong **48**、notShown **0**、needsHuman **22**；manual **59/87** met，auto **63/105**；part 证书 verified 44、partial 24，完全验证页 9；介入率 **11.5%**，met 率 **63.5%**。
- 注意：59 条 manual met 是人审结论（cert source=human_review），不是确定性验证器；剩余 17 个 manual needsHuman 主要缺端点值/单位/级数端点分析；复核队列缩到 **70 条**（22 待复核 / 48 判错 / 0 缺证据）。2023/2024 低置信页继续补回 14 个 met（2024-Q1 ×3 答案、Q2 答案、2023-Q5 setup/answer、2024 setup ×5、2023 右黎曼和 ×2、2023-Q5 setup）；最后 2 条 notShown 均确认判错。
- 后续可把单位、区间、级数等可结构化子集升级成确定性 claim；当前不改自动判分口径。

## 14. ECF 候选层（2026-11-30）

- 依赖图：2025 题组 **39 条边 / 32 个下游 unit**，来源分 `explicit`（必须先拿/可用 A 部分错误值/可与错误区间一致）和 `structural`（公式、区间、端点、FTC 等结构推导）。
- 跨题组映射：按题组内页号排序，把 A/B 页与 C/D 页一一对应到同一学生样本；10 条跨题组边已全部套用，0 条未映射。
- ECF 候选 **26 条**：wrong 18、needsHuman 8、notShown 0；显式 4 条、结构 22 条。
- ECF 只挂候选，不改 met/wrong 状态；主复核队列 70 条中 26 条带 ECF 块，人审确认是否沿用上游错误值。
- 26 条逐条审查：**confirmed 3、rejected 12、needsHuman 11**。成立例：Q2-B P4 p09 的 5π/12 与其错误 P3 积分一致；Q6-A P3/P5 p10 的区间/端点沿用漏掉 /3 的比值极限。
- 口径校正：这 3 条评分点原文都没有明示 ECF，标为 `reviewer_inferred`；官方明示 ECF 为 **0 条**。因此 preview 是推断上限，不是正式口径。
- 不成立例：Q3-C P6 官方写明任一因子错不给 P6；Q5-B P5 用 f″=-5 应得 -5/2，学生写 +5/2，符号不一致；Q6-B P7 写的是 f′ 级数，不是通项。
- 产物：`ecf_dependencies_2025.json`、`ecf_candidates_2025.json`、`ecf_candidates_20261130.html`、`ecf_review_decisions_20261130.json`、`ecf_review_20261130.html`、`review_queue_ecf.html`；最终报告新增“样卷分数”表。
- ECF 计分预览（2026-12-01）：3 条 reviewer-inferred 回填成变体，基线报告不动。met **122→125**、wrong **48→45**、needsHuman 22 不变；已验证分 **122→125 / 192**；Q2 题组 14→15，Q6 题组 14→16；受影响页面 Q2-B p09 1→2/3、Q6-A p10 2→4/5；两页仍各有一个上游判错点，证书仍是 partial。
- 产物：`real_ocr_report_ecf.json`、`real_ocr_summary_ecf.json`、`part_report_ecf.json`、`frq_grading_report_ecf.html`。
- 下一步：11 条证据不足的 ECF 候选回页面补证据；3 条 reviewer-inferred 是否并入正式评分口径待定；官方明示 ECF 0 条。

### 验证器环境修复

- 训练机 vlm 环境缺 antlr4，`parse_latex` 对 `1.282` 也抛错，导致首轮对齐评测全部 unknown；`parse_expr` 增加 sympy 纯文本兜底（数字/四则/函数），并拒绝 `2 2` 这类数字空格拼接。
- 新增 selftest：`parse/plain-fallback`、`parse/plain-reject-space-digits`；门禁 71/71，10×4、真实 OCR、golden、Swift 5 测试全绿。
