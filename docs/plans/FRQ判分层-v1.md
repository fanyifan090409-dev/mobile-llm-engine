# FRQ 判分层 v1（LLM 抽取/对齐 + 引擎算分）

- 日期：2026-11-16
- 状态：判分核心 + 10 题 rubric JSON + 10×4 核心回归 40/40 已完成；抽取首测 0/40；LaTeX+CAS 受控 40/40；GBNF schema 最高 39/40、final 36/40；抽取 LoRA 四组 + 解耦架构已完成：SFT28-A 原始 schema/final 40/40、text copy 30/30；叠加“jump 规则 + 确定性 expressions 解析”后 held-out 40/40（schema/final/steps/判分全 40），架构确定采用（详见 `docs/评测/FRQ抽取-LoRA-20261116.md`），端侧 iPhone 18 Pro Max + Q5 GGUF 已验收：schema/final/steps/判分全部 40/40、text copy 30/30（text/expressions 均从学生输入对齐）；iOS 展示层已接 `FRQTextAligner` + `FRQExtractionPreviewView`（菜单/-uiRoute frq-preview），后续判分页直接复用；真实 OCR 首批 18 份 2025 官方 sample：schema 18/18，但 final 仅 6/18、steps 中位 1，需改 part-level schema + OCR 公式层; 2024 第二批 18 份已对照：full 10/18、part-level 35/62，共同错误为页眉/题面污染 + 多小问单 final 不匹配
- 目标：解决“跳步”和“主观标准”两个问题，把 LLM 从“判总分”降级为“抽取/对齐证据”
- 分值说明：v1 每题 2 分（过程 1 + 答案 1）是教学权重，**不是官方 AP 分值**；下一步用 official scoring guide 对拍 `maxPoints`。

## 1. 设计原则

1. **LLM 不判总分**：模型只输出学生步骤、表达式、最终答案、rubric 命中证据；分数由引擎算。
2. **五态，不是对/错**：`met / partial / notShown / wrong / needsHuman`。
3. **跳步不判错**：没写过程 = `notShown`（过程分 0），不是 `wrong`；最终答案对仍拿答案分。
4. **主观项不硬判**：证据不足或 rubric 本身主观 → `needsHuman`，暂不计分，证书标“需复核”。
5. **证书分级**：已验证 / 部分验证 / 需复核 / 证据不足；只对已验证的得分点签发确定分。

## 2. 数据模型

```text
FRQRubric
  id, title, criteria[]
RubricCriterion
  id, kind, title, maxPoints
  expectedExpression?  // numeric/symbolic 用
  keywords?            // conceptual/justification/presentation 用
  evidenceTarget       // steps / finalAnswer / any
  requiresManualReview
  dependsOn[]          // 前置 criterion id
StudentSolution
  steps[]              // id, text, expressions[]
  finalAnswer?
CriterionResult
  criterionID, status, awardedPoints, maxPoints, evidence, reason
GradingReport
  results[], awardedPoints, maxPoints, certificate, missingPrerequisites[], humanSummary[]
```

`kind`：`numeric / symbolic / conceptual / justification / presentation`。

## 3. 判分规则

- `numeric/symbolic`：把学生表达式/最终答案交给 `StepVerifier`（v1 文本对拍，后续换 CAS）：
  - 任一验证通过 → `met`，全分；
  - 有候选但全部不一致 → `wrong`，0 分；
  - 没有候选 → `notShown`，0 分；
  - 验证器返回 unknown → `needsHuman`。
- `conceptual/justification/presentation`：关键词证据：
  - 全部命中 → `met`；
  - 部分命中 → `partial`，半分；
  - 没命中 → `notShown`；
  - `requiresManualReview` → `needsHuman`。
- 分值：`met=maxPoints`、`partial=maxPoints/2`、其余 0；`needsHuman` 暂不计分。
- 证书：
  - 有 `needsHuman` → `needsReview`；
  - 最终答案 `notShown/wrong` → `insufficientEvidence`；
  - 全部 `met` → `verified`；
  - 其余 → `partial`。

## 4. 跳步处理

- **答案分与过程分分开**：最终答案对但没写过程 → `answer: met`、`setup/work: notShown`。
- **不把跳步判错**：`notShown` 只表示“没证据”，不表示“错”。
- **缺前置提示**：`dependsOn` 里前置项未满足时，报告 `missingPrerequisites`，人性化提示“缺少 X 的中间步骤，相关过程分未给”。
- **压缩解法**：一条步骤里同时含关键 setup 和结果，验证通过可同时满足多个 criterion；不强制一行一个得分点。

## 5. 主观项处理

- 先拆成可观察证据：单位、方向、关键词、定理名、上下文对象。
- 真主观项（解释质量、建模合理性）：
  - `requiresManualReview` → `needsHuman`；
  - v2 用 rubric anchors（0/partial/full 范例）+ 双评 + 老师校准，报告 Cohen's kappa；
  - 证书标“需老师复核”，不硬给分。

## 6. 人性化输出示例

```text
A-差值：通过（+1 分）
A-商与单位：未展示，不判错（0 分）；如果是跳步，可补步骤或交老师复核。
最终答案：通过（+2 分）
跳步提示：缺少 A-差值、A-商与单位 的中间步骤，相关过程分未给。
合计：已验证 3/4 分；证书状态：部分验证。
```

## 7. 测试（v1）

1. 完整解答 → 全 `met`，`verified`；
2. 跳步（只给最终答案）→ 答案 `met`、过程 `notShown`，`partial`；
3. 错步/错答案 → `wrong`，`insufficientEvidence`；
4. 主观项 → `needsHuman`，`needsReview`；
5. 关键词部分命中 → `partial`，半分；
6. 前置缺失 → `missingPrerequisites` 包含依赖项。

## 8. 非目标（v1 不做）

- 不接 LLM prompt / 手机端 UI；
- EngineKit 侧仍走 `StepVerifier`，Python 判分原型已接 SymPy CAS；端侧 CAS 下沉后置；
- 官方 AP 分值对拍未做（当前 v1 是每题 2 分教学权重）。；part-level 2024 v2（OCR 行编号）39/62 schema、11/62 final，未突破；下一步 OCR 数学层/Texo + OCR 噪声训练；part-level schema 已实现（FRQPartExtraction + frq_extract_parts.gbnf，gate 65 tests）；HF 冒烟 4/18，需训练 part-level 适配器；2023 官方 21 份补入后 part adapter v2（39 train/18 val）HF 留出 schema 4/18、final 0，仍不采用；人工金标 10 份/39 part 已完成，part 切分修到 39/39；SFT28-A 对金标 final 0/39，OCR 数值锚点全中仅 20/34，下一步 Texo/公式 OCR
