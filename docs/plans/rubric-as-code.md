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

- 官方 points 编译：48 题 / 108 unit；自动 38（22 numeric + 8 equation_value + 3 symbolic + 3 value_set + 2 interval，35.2%），manual 70；2025/2026 各 24 题。
- 真实 OCR：214 page-part 中 87 页命中 rubric；共 192 unit（auto 87 / manual 105）。
- 自动 unit 状态：met 16、wrong 32、notShown 22、needsHuman 17；manual 全部 needsHuman。
- 任务证书：verified 1、partial 2、insufficientEvidence 9、needsReview 75。
- 纯自动层证书（忽略 manual）：verified 10、wrong 23、missingEvidence 14、needsReview 16、24 页无自动 unit。
- 人工介入率：整体 63.5%；自动层 19.5%。
- 缺证据/复核队列：`missing_evidence_queue.json` 39 条；`review_queue.json` 176 条（122 待复核 / 32 判错 / 22 缺证据）；`review_queue.html` 离线工作台。
- 题级闭环：`part_report.json` 逐页给 `[已验证, 非判错上限] / 总分`；87 页中完全验证 1、含判错 28、待复核 75、缺证据 20；2025 题组已验证 Q1 8/27、Q2 3/27、Q3 1/27、Q4 1/27、Q5/Q6 0/27。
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

- 官方 points 仍有 76% 是 manual（论证/区间/分类/多值），自动可验证率 24.1%；下一步优先补 equation/multi-value/interval claim 类型。
- 真实 OCR 仍用 SFT32 预抽取 steps，无 LLM claim 对齐；final 噪声导致 wrong 与 unknown 混合。
- Swift 仅移植 numeric/interval；shape/symbolic 仍走 Python 参考实现。
- ECF、人工复核结果落盘、39/130 题全量编译未做。
