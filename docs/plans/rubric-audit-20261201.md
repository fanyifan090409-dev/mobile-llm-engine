# FRQ Rubric 全量审计（第一批：2024/2025）

- 日期：2026-12-01
- 分支：`research/math-grading`（worktree `90ee-math`）
- 审计对象：`train/eval/private/rubrics_v2.json`（2024 的 3 个编译任务）与 `train/eval/private/rubrics_v2_2025.json`（2025 的 24 个编译任务）
- 权威源：College Board 官方 2024/2025 AP Calculus BC Scoring Guidelines PDF
- 结论：60 个唯一 unit 中 **32 match / 18 mismatch / 10 needs check**；另有 2 个重复 taskId、2 处源数据错误、4 项系统性问题。`points` 数值未发现与官方分值冲突，问题集中在答案等价形式、证据类型、依赖与 ECF。

## 1. 审计范围与方法

### 1.1 范围

| 年份 | 编译任务 | 编译 unit | 说明 |
| --- | ---: | ---: | --- |
| 2024 | 3 | 6 | 只编译了 Q1-A、Q2-A、Q5-A；2024 共 6 题 22 个 part，其余 19 个 part 未进入 rubric，不在 unit 级审计内 |
| 2025 | 24 | 54 | 6 题 × 4 part 全覆盖 |
| 合计 | 27 个唯一 taskId | 60 | 另在 `rubrics_v2.json` 中有 2025-Q1-A、2025-Q3-C 两个重复定义（4 个 unit），单独对照 |

2026、2023、2022 不在本批范围；`train/eval/private` 为未跟踪私有数据，审计只读，未改动。

### 1.2 权威源

- 2024 Scoring Guidelines：<https://apcentral.collegeboard.org/media/pdf/ap24-sg-calculus-bc.pdf>
- 2025 Scoring Guidelines：<https://apcentral.collegeboard.org/media/pdf/ap25-sg-calculus-bc.pdf>
- 官方索引页：<https://apcentral.collegeboard.org/courses/ap-calculus-bc/exam/past-exam-questions>
- 下载日期：2026-12-01。报告中的页码为 PDF 页码。

`ap_calc_bc_frq_2022_2024.json` / `ap_calc_bc_frq_2025_2026.json` 只作为题面索引；**答案与评分点以官方 SG 为准**。本次确认 2024-Q5 的源 JSON 答案“37”本身是错的（官方为 √37），详见 2.1 与 5.2。

### 1.3 方法

1. 每个 unit 先映射到官方评分点编号（P1…P9），对照 kind、expected/pattern、evidenceTarget、dependsOn、points。
2. 对 numeric 重新计算；对官方写明“rounded or truncated”的小数，逐项检查 tolerance 是否覆盖官方给出的截断/四舍五入替代值。
3. 对 symbolic/value_set/equation_value/interval，按 `scripts/rubric_verifiers.py` 的实际语义静态核对：`numeric` 用严格小于、`allowBareValue` 对复合 lhs 不生效、`value_set` 的 exact/allowedExtra、`symbolic.mode=subset` 允许多余项等。
4. 官方 Scoring Notes 中关于 ECF、证据类型、前置得分点的条款逐条摘录；没有官方明文的，一律标为“评审推断”，不写成官方规则。
5. 不改 `train/eval/private` 数据，不改评分流程代码；只给 patch 建议。

### 1.4 结论口径

- **match**：当前 unit 的答案/描述与官方评分点一致，未发现会改变判分的缺口。
- **mismatch**：官方明确接受的答案或写法会被当前 rubric 判错；或当前 rubric 会给官方不给的分。
- **needs check**：数值/描述本身正确，但官方还有证据类型、依赖、标注或 ECF 条件，当前 rubric 未编码，是否误判取决于验证器/人工。

## 2. 逐题对照

### 2.1 2024（3 个任务 / 6 个 unit）

| task/unit | 当前 expected/描述 | 源答案/官方依据 | 结论 |
| --- | --- | --- | --- |
| 2024-Q1-A / setup | numeric `(69−85)/4`（steps） | 2024 SG p.2：P1 “Estimate with supporting work”，须同时有差与商；官方模型解 `(69−85)/(7−3)=−4` | **mismatch**：numeric 归一为 −4，单独写 −4 也会 met；未强制“差 + 商” |
| 2024-Q1-A / answer | numeric `-4`（finalAnswer，标题“含单位”） | 2024 SG p.2：P2 是 “Units”；−4 属于 P1 的 estimate，不是独立得分点；只写单位不给 P2 | **mismatch**：把 units 点实现成数值点；无单位也 met，且与 P1 数值重复 |
| 2024-Q2-A / setup | shape `sqrt(prime(x, 2)**2 + prime(y, 2)**2)`（steps） | 2024 SG p.5：P1 “Setup for speed”，接受 `√(x′(2)²+y′(2)²)`、`√(x′(t)²+y′(t)²)` 或等价；仅写精确答案 `√(144+(−2+√(2^1.2+20))²)` 也拿两点 | **mismatch**：只匹配 t=2 形式；general-t 写法与“仅精确答案”写法会漏 |
| 2024-Q2-A / answer | numeric `12.305`，tol 5e-4（finalAnswer） | 2024 SG p.5：P2 answer `12.305`（or `12.304`）；units 缺失/错误不影响 | **mismatch**：`12.304` 与 12.305 差 0.001，超出 5e-4；官方明示可接受 |
| 2024-Q5-A / setup | numeric `1+6²`（=37，steps） | 2024 SG p.15：P1 FTC `h′(x)=√(1+(f′(x))²)`；`√(1+6²)` alone earns both points；`h′(x)=√(1+(f′(x))²)=√37` at most 1 of 2 | **mismatch**：官方第一点是含根号的 FTC 表达式；当前 37 不是 `√(1+6²)`，正确学生写 √37 只拿 answer 1 分 |
| 2024-Q5-A / answer | numeric `37^(1/2)`（=√37，finalAnswer） | 2024 SG p.15：answer `√37` | **match**；注：源 JSON 写 37 是错的，rubric answer 已修正 |

### 2.2 2025 Q1-Q3（27 个 unit）

| task/unit | 当前 expected/描述 | 源答案/官方依据 | 结论 |
| --- | --- | --- | --- |
| 2025-Q1-A / P1 | manual；平均值公式，需除以 4 | 2025 SG p.2，P1；文字一致 | match |
| 2025-Q1-A / P2 | numeric `2.778`，tol 5e-4，finalAnswer | 2025 SG p.2-3，P2 `2.778`，rounded/truncated | match |
| 2025-Q1-B / P3 | numeric `1.282`，finalAnswer | 2025 SG p.4：P3 可用 `(C(4)−C(0))/4` 或其值 1.282；是过程点 | **mismatch**：evidenceTarget=finalAnswer，学生只在步骤写 1.282 会漏；表达式写法也未覆盖 |
| 2025-Q1-B / P4 | numeric `2.154`，finalAnswer | 2025 SG p.4：P4 “correct answer supported by the appropriate equation”；bare answer 不给 P4 | **mismatch**：未检查支撑过程，单独写 2.154 也 met |
| 2025-Q1-C / P5 | manual；`lim C′(t)` 或 `lim C(t)` | 2025 SG p.4，P5；文字一致 | match |
| 2025-Q1-C / P6 | numeric `0`，finalAnswer | 2025 SG p.4：P6 值 0；response that includes `lim C(t)` is not eligible to earn P6 | **needs check**：数值正确，但“出现 lim C(t) 即不给 P6”无法用 numeric 编码 |
| 2025-Q1-D / P7 | manual；考虑 A′(t)=0 | 2025 SG p.5，P7；文字一致 | match |
| 2025-Q1-D / P8 | manual；三个候选值或符号变化 | 2025 SG p.5，P8；文字一致 | match |
| 2025-Q1-D / P9 | equation_value `t=11.442`，tol 5e-4，allowBare=true | 2025 SG p.5：answer `t=11.442`（or `11.441`），Answer with supporting work | **mismatch**：`11.441` 差 0.001，超出 5e-4，官方明示可接受；bare 值也与“带过程”不符 |
| 2025-Q2-A / P1 | numeric `1.031`，finalAnswer | 2025 SG p.6-7：P1 必须先“indicate differentiation of r”再给正确 1.031；仅精确式 `4sin(1.3)cos(1.3)` 也 met | **needs check**：裸 1.031 会被 met，官方要求体现求导；精确式能否解析需看候选 |
| 2025-Q2-B / P2 | manual；定积分含 (r(θ))² | 2025 SG p.7，P2；文字一致 | match |
| 2025-Q2-B / P3 | manual；正确被积函数定积分 | 2025 SG p.7，P3；文字一致 | match |
| 2025-Q2-B / P4 | numeric `2.067`，tol 5e-4，finalAnswer | 2025 SG p.7：answer `2.067`（or `2.066`） | **mismatch**：`2.066` 差 0.001，超出 5e-4，官方明示可接受 |
| 2025-Q2-C / P5 | manual；考虑 dx/dθ=0 | 2025 SG p.8，P5；文字一致 | match |
| 2025-Q2-C / P6 | manual；全局候选值/符号变化 | 2025 SG p.8-9，P6；文字一致 | match |
| 2025-Q2-C / P7 | equation_value `θ=0.955`，allowBare=true | 2025 SG p.9：Answer with supporting work；局部论证也可拿 P7 | **needs check**：裸 0.955 会被 met，官方要求支撑过程/论证 |
| 2025-Q2-D / P8 | manual；链式法则，可用 `[A 部分答案]·15` | 2025 SG p.10，P8；标题已含官方 ECF 写法 | match |
| 2025-Q2-D / P9 | numeric `15.465`，finalAnswer | 2025 SG p.10：`1.031⋅15` 或 `[answer from part A]⋅15` earns both P8 and P9 | **mismatch**：若 A 部分答案错误，官方按字面仍可给 P9 的一致值；当前 literal 只认 15.465 |
| 2025-Q3-A / P1 | manual；差与商 + 答案 5 | 2025 SG p.11，P1；文字一致 | match |
| 2025-Q3-A / P2 | manual；units | 2025 SG p.11，P2；文字一致 | match |
| 2025-Q3-B / P3 | manual；可微故连续 | 2025 SG p.12，P3；文字一致 | match |
| 2025-Q3-B / P4 | manual；端点值 + 连续 + “是” | 2025 SG p.12，P4；文字一致 | match |
| 2025-Q3-C / P5 | manual；梯形和三个乘积项、每项含 1/2 | 2025 SG p.13，P5；文字一致 | match |
| 2025-Q3-C / P6 | numeric `1252`，finalAnswer，dependsOn=[] | 2025 SG p.13：must have earned P5；任一因子错不给 P6；特殊值 `95·2+125·6+156·2` 可不拿 P5 而拿 P6 | **mismatch**：未编码 P6→P5 的前置，也未检查因子；裸 1252 会被 met |
| 2025-Q3-D / P7 | manual；被积函数 W(t) 的积分 | 2025 SG p.14，P7；文字一致 | match |
| 2025-Q3-D / P8 | symbolic `−(1/10)t³ + 4t² + 100t` | 2025 SG p.14，P8 原函数一致 | match |
| 2025-Q3-D / P9 | numeric `1300`，dependsOn=[] | 2025 SG p.14：To be eligible for P9, must have earned P8 | **mismatch**：`dependsOn` 为空；未拿到 P8 时 1300 仍会被 met |

### 2.3 2025 Q4-Q6（27 个 unit）

| task/unit | 当前 expected/描述 | 源答案/官方依据 | 结论 |
| --- | --- | --- | --- |
| 2025-Q4-A / P1 | manual；g′=f | 2025 SG p.16，P1；文字一致 | match |
| 2025-Q4-A / P2 | equation_value `g′(8)=1` | 2025 SG p.16：P2 可用 `g′(8)=1` 或 `f(8)=1`（隐含 FTC） | **needs check**：只配了 g′(8) 左侧；写 `f(8)=1` 会 unknown |
| 2025-Q4-B / P3 | value_set `[-3,3,6]`，mode=exact | 2025 SG p.17：P3 只接受 x=−3,3,6；consideration of x=−6 或 x=12 does not impact scoring；多写其他值则 P3/P4 都不给 | **needs check**：exact 可能把“考虑端点 −6/12”也计入而误判；P3/P4 耦合未编码 |
| 2025-Q4-B / P4 | manual；理由挂钩 f 图像 | 2025 SG p.17：P4 文字一致；特殊情形“三项中写对两项且有理由”给 P4 不给 P3 | **needs check**：P4 与 P3 的耦合/特殊情形未编码 |
| 2025-Q4-C / P5 | equation_value `g(12)=9`，allowBare=true | 2025 SG p.18：P5 必须标注；unlabeled values do not earn either P5 or P6 | **needs check**：运行时复合 lhs 已强制标注，暂未误判；但数据字段 allowBare=true 与官方相反，建议改 false |
| 2025-Q4-C / P6 | equation_value `g(0)=−9π/2`，allowBare=true | 2025 SG p.18：同上 | **needs check**：同上 |
| 2025-Q4-D / P7 | manual；考虑 g′=0 或 f=0 | 2025 SG p.19，P7；文字一致 | match |
| 2025-Q4-D / P8 | manual；四个候选值或 g′ 符号 | 2025 SG p.19：四个候选值且 no other x-values | **needs check**：标题未写“不得多写其他 x 值” |
| 2025-Q4-D / P9 | equation_value `x=0` | 2025 SG p.19：g(0)、g(12) 可从 C 部分导入；P9 可给与导入值一致的答案 | **mismatch**：官方明示 ECF，当前 literal 只认 x=0 |
| 2025-Q5-A / P1 | manual；乘积法则 | 2025 SG p.20-21，P1；文字一致 | match |
| 2025-Q5-A / P2 | manual；链式法则 | 2025 SG p.20-21，P2；文字一致 | match |
| 2025-Q5-A / P3 | equation_value `f″(1)=−9` | 2025 SG p.21：只拿到 P2 的解答可用一致答案 `f″(1)=4` 或 `−8` 拿 P3 | **mismatch**：官方明示 consistent-answer ECF；当前只认 −9 |
| 2025-Q5-B / P4 | symbolic `−1 + 2(x−1)`，subset | 2025 SG p.22：P4/P5 can be earned with an answer consistent with incorrect values imported from part A | **mismatch**：官方明示 ECF，当前只认正确值 |
| 2025-Q5-B / P5 | symbolic `−(9/2)(x−1)²`，subset | 2025 SG p.22：同上；expanded/simplified form earns P4 but not P5；degree > 2 或 `+⋯` 不给 P5 | **mismatch**：ECF 未编码；subset 允许展开形式和多余高次项，均会被误判 met |
| 2025-Q5-C / P6 | manual；误差界形式 | 2025 SG p.22，P6；文字一致 | match |
| 2025-Q5-C / P7 | manual；必须先拿 P6，且连接 0.01 | 2025 SG p.22：To earn P7, must have earned P6 and explicitly connect to 0.01 | **mismatch**：`dependsOn=[]`，未编码 P6 前置 |
| 2025-Q5-D / P7 | manual；极限记号作用于 e^(4−2x) | 2025 SG p.23，P7；文字一致 | match |
| 2025-Q5-D / P8 | manual；欧拉法第一步 | 2025 SG p.23，P8；文字一致 | match |
| 2025-Q5-D / P9 | numeric `-0.47`，finalAnswer | 2025 SG p.23：导入 A/B 部分错误 f′(1) 时，consistent answer 可拿 P9 | **mismatch**：官方明示 ECF；当前 literal 只认 −0.47 |
| 2025-Q6-A / P1 | manual；建立比值（可倒数） | 2025 SG p.24-25，P1；文字一致 | match |
| 2025-Q6-A / P2 | symbolic `|x−4|/3` | 2025 SG p.25，P2；文字一致 | match |
| 2025-Q6-A / P3 | interval `(1,7)` 开区间 | 2025 SG p.25，P3；文字一致 | match |
| 2025-Q6-A / P4 | manual；端点（含已获 P3 的错误区间） | 2025 SG p.25：both endpoints of an incorrect interval that has earned P3 | match |
| 2025-Q6-A / P5 | manual；正确分析两端点并给正确区间 | 2025 SG p.25：reciprocal ratio earns P1 and eligible for P2/P3/P4, but not P5；P5 需正确端点分析 | **needs check**：标题未写“倒数比值不得 P5”，也未编码 P5 对 P2/P3 的依赖 |
| 2025-Q6-B / P6 | manual；前三个非零项 | 2025 SG p.26，P6；文字一致 | match |
| 2025-Q6-B / P7 | symbolic `(x−4)ⁿ/3ⁿ` | 2025 SG p.26，P7；文字一致 | match |
| 2025-Q6-C / P8 | symbolic `((x−4)/3)/(1−(x−4)/3)` | 2025 SG p.26，P8；文字一致 | match |
| 2025-Q6-D / P9 | manual；答案+理由，可与 A 部分错误区间一致 | 2025 SG p.27：P9 can be earned with a response consistent with an incorrect interval from A | match |

### 2.4 重复定义（同 taskId 两套 rubric）

| task/unit | pilot 定义（`rubrics_v2.json`） | 全量定义（`rubrics_v2_2025.json`） | 结论 |
| --- | --- | --- | --- |
| 2025-Q1-A / setup, answer | shape `integral(C(t),t,0,4)/4` + numeric 2.778；answer 依赖 setup | manual P1 + numeric P2，dependsOn=[] | **pilot 依赖错误**：官方 P2 可无支撑直接拿，P2 不应依赖 P1；两套定义需合并 |
| 2025-Q3-C / setup, answer | numeric `190+750+312` + numeric 1252；answer 依赖 setup | manual P5 + numeric P6，dependsOn=[] | **pilot 依赖/语义错误**：P5 是形式点不是数值点；官方特殊值 `95·2+125·6+156·2` 可不拿 P5 而拿 P6 |

## 3. 需要修 rubric 的条目与 patch 建议

### 3.1 P0：会直接改变分数的错误

| 条目 | 问题 | 建议修法 |
| --- | --- | --- |
| 2024-Q5-A / setup | `1+6²`（37）与官方 P1 `√(1+(f′(x))²)` 不符；`√(1+6²)` 单独写官方给两点，当前只给 answer 1 分 | 改 `kind:"manual"`，标题写“FTC：`√(1+(f′(x))²)` 或 `√(1+6²)`；仅 `√(1+6²)` 也拿 P1+P2”；或改 `shape: sqrt(1 + prime(f, x)**2)` 并加人工兜底。answer 保持 `37^(1/2)` |
| 2024-Q1-A / setup + answer | P1 需差+商，P2 是 units；当前 P1 numeric 会把裸 −4 判 met，P2 numeric 完全不查单位 | P1 改 `manual`/`shape`“差与商”；P2 改 `manual`“单位（必须附在数值答案上，degrees Celsius per minute）”；不要再用 numeric −4 充当 units |
| 2024-Q2-A / setup | 只匹配 t=2 的 shape；官方接受 general-t，且仅精确答案拿两点 | 改 `manual`，或至少补 general-t 形式；对“仅精确答案”加人工特例 |
| 2024-Q2-A / answer | `12.304` 被 5e-4 容差排除 | 改 `value_set`：`values:["12.305","12.304"]，mode:"anyOf"`，或 tolerance ≥ 0.0015 并注明 |
| 2025-Q1-D / P9 | `11.441` 被 5e-4 容差排除；allowBare=true 与“带过程”冲突 | 改 `value_set`：`values:["11.442","11.441"]，mode:"anyOf"`；`allowBareValue:false` |
| 2025-Q2-B / P4 | `2.066` 被 5e-4 容差排除 | 改 `value_set`：`values:["2.067","2.066"]，mode:"anyOf"`，或 tolerance ≥ 0.0015 |
| 2025-Q3-C / P6 | 未编码“必须先拿 P5”，未检查因子；裸 1252 也 met | `dependsOn:["P5"]`；加 `requiresManualReview:true` 或改 manual；标题保留特殊值例外 |
| 2025-Q3-D / P9 | 未编码“必须先拿 P8” | `dependsOn:["P8"]`；在聚合层按官方 gate 处理 |
| 2025-Q5-A / P3 | 官方允许 chain-rule-only 路径的一致答案 4 或 −8；当前只认 −9 | 改 `manual`，或 `value_set` 允许 [−9,4,−8] 并加人工条件（只在 P2-only 路径成立） |
| 2025-Q5-B / P4、P5 | 官方明示可沿用 A 部分错误 f′/f″；P5 还禁止展开形式和 >2 次项，当前 subset 都放行 | P4/P5 改 `manual` 或增加 ECF 变体；P5 标题加“展开形式/次数>2 不给 P5”，并在验证器支持前人工兜底 |
| 2025-Q5-C / P7 | 未编码 P6 前置 | `dependsOn:["P6"]` |
| 2025-Q5-D / P9 | 官方允许导入 A/B 错误 f′ 的一致答案；当前 literal 只认 −0.47 | 改 `manual`，或增加 ECF 一致值；至少标题注明官方 ECF |
| 2025-Q4-D / P9 | 官方允许沿用 C 部分导入的 g(0)/g(12)；当前 literal 只认 x=0 | 改 `manual`，或增加 ECF 一致答案字段 |
| 2025-Q2-D / P9 | 官方明示 `[answer from part A]·15` 可拿 P8+P9；当前只认 15.465 | 改 `manual`，或按 A 部分答案乘 15 做一致值判定 |

建议的关键 JSON 形态（仅示例，未改私有数据）：

```json
{
  "id": "answer",
  "kind": "value_set",
  "values": ["12.305", "12.304"],
  "mode": "anyOf",
  "tolerance": {"abs": 0.0005}
}
```

```json
{
  "id": "P9",
  "kind": "value_set",
  "values": ["11.442", "11.441"],
  "mode": "anyOf",
  "allowBareValue": false
}
```

### 3.2 P1：语义/证据类型缺口

| 条目 | 问题 | 建议修法 |
| --- | --- | --- |
| 2025-Q1-B / P3、P4 | P3 是过程点（表达式或 1.282），P4 要支撑过程；当前都在 finalAnswer 上做 numeric | P3 `evidenceTarget:"any"` + `requiresManualReview:true`；P4 改 manual 或加 `requiresManualReview:true` |
| 2025-Q2-A / P1 | 官方要求体现对 r 求导；裸 1.031 会被 met | 加 `requiresManualReview:true`，或改 manual |
| 2025-Q2-C / P7 | 官方要 support/local argument；裸 0.955 会被 met | `allowBareValue:false`，加 `requiresManualReview:true` |
| 2025-Q1-C / P6 | 出现 `lim C(t)` 即不得 P6，numeric 无法表达 | 加 `requiresManualReview:true`（保留 numeric 0 作为初筛） |
| 2025-Q4-A / P2 | 官方也接受 `f(8)=1`；当前 lhs 只配 `g′(8)` | 改 manual，或加第二个 unit/人工兜底 |
| 2025-Q4-B / P3 | exact 可能把“考虑端点 −6/12”计入而误判；P3/P4 耦合未编码 | 改 `mode:"allowedExtra"`：`values:["−3","3","6"]`，`allowed:["−6","−3","3","6","12"]`；P4 加人工条件 |
| 2025-Q4-B / P4 | 特殊情形（三项对两项 + 理由）给 P4 不给 P3；多写其他值则 P3/P4 都不给 | 标题补特殊情形；`requiresManualReview:true` |
| 2025-Q4-C / P5、P6 | 官方 unlabeled 不给；运行时复合 lhs 已强制标注，但 `allowBareValue:true` 字段与官方相反 | 改 `allowBareValue:false`（数据卫生） |
| 2025-Q4-D / P8 | 官方要求“且不多写其他 x 值”；标题缺失 | 标题补“no other x-values”；保持 manual |
| 2025-Q6-A / P5 | 倒数比值只得 P1，不得 P5；P5 实际依赖 P2/P3 的正确比值/区间 | 标题补“倒数比值不得 P5”；`dependsOn:["P2","P3"]` 作为提示 |

### 3.3 重复定义清理

- `rubrics_v2.json` 与 `rubrics_v2_2025.json` 共用 `2025-Q1-A`、`2025-Q3-C`、`2026-Q5-D` 三个 taskId（2026 不在本批），kind 和 dependsOn 冲突。
- 建议以 `rubrics_v2_2025.json` 为准，删除/归档 pilot 中的同名 task；若要保留 pilot 作为回归集，需在 taskId 上加后缀（如 `2025-Q1-A@pilot`），避免加载器按 taskId 覆盖。
- pilot 中 `2025-Q1-A/P2` 依赖 P1、`2025-Q3-C/P6` 依赖 P5 均与官方不符（P2 可无支撑、P6 有特殊例外），不能直接合入正式口径。

## 4. ECF：哪些是官方明示，哪些只是评审推断

### 4.1 官方明示（2025 SG 原文）

| 官方条款（页码） | 下游 unit | 上游/含义 | 现有 ECF 图 |
| --- | --- | --- | --- |
| p.10：`1.031⋅15` 或 `[answer from part A]⋅15` earns both P8 and P9 | 2025-Q2-D P9 | 2025-Q2-A P1 | 目前只有 P9←P8，A→P8 标 structural；未标 explicit |
| p.19：`g(0)`、`g(12)` can be imported from part C；P9 可给与 imported values 一致的答案 | 2025-Q4-D P9 | 2025-Q4-C P5/P6 | 图中只有 P9←P7、P8，缺 C 部分边 |
| p.21：只拿到 P2 的解答 eligible for P3 for a consistent answer `f″(1)=4` 或 `−8` | 2025-Q5-A P3 | 2025-Q5-A P2（chain-rule-only 路径） | 图中 P3←P1/P2 标 structural；未标 explicit |
| p.22：P4 and P5 can be earned with an answer consistent with incorrect values of `f′(1)` and `f″(1)` imported from part A | 2025-Q5-B P4、P5 | 2025-Q5-A P3 | 已标 explicit，正确 |
| p.23：导入 A 或 B 部分错误 `f′(1)` 时，consistent answer 可拿 P9 | 2025-Q5-D P9 | 2025-Q5-A P3（或 Q5-B） | 图中只有 P9←P8，缺 A 部分边 |
| p.25：P4 可用 `both endpoints of an incorrect interval that has earned P3` | 2025-Q6-A P4 | 2025-Q6-A P3 | 图中 P4←P3 标 structural；应标 explicit |
| p.27：P9 可给与 A 部分错误收敛区间一致的答案 | 2025-Q6-D P9 | 2025-Q6-A P3/P5 | 已标 explicit（P3），正确 |

另有 2025-Q3-D P9←P8、2025-Q5-C P7←P6 是官方明示的“must have earned”前置，不是沿用错误值的 ECF；现有图把它们标成 explicit，容易与 ECF 混淆，建议改名为 `prerequisite`。

### 4.2 评审推断（无官方明文）

以下属于结构推导/评审推断，不能当官方 ECF：

- 2025-Q2-B P4←P3（面积数值来自定积分）
- 2025-Q3-C P6←P5（梯形和形式→数值；官方只说 must have earned P5，且存在特殊值例外）
- 2025-Q4-B P4←P3（拐点理由对应答案集合；官方另有“多写即双不给”的反向规则）
- 2025-Q5-A P3←P1/P2（普通路径；只有 chain-rule-only 一致答案才是官方 ECF）
- 2025-Q6-B P7←P6（通项与前三个非零项）
- 2025-Q6-C P8←Q6-A P2/P3（几何级数验证）
- 其余 `ecf_candidates_2025.json` 中标 `structural` 的 22 条候选，均无官方明文；只能作为复核提示，不能作为正式 ECF 口径。

### 4.3 对计划中“官方明示 ECF 0 条”的校正

`docs/plans/rubric-as-code.md` §14 写“这 3 条评分点原文都没有明示 ECF，标为 reviewer_inferred；官方明示 ECF 为 0 条”。如果这句话只指 3 条 confirmed 候选（2025-Q2-B P4、2025-Q6-A P3/P5），这 3 条本身确实没有官方 ECF 明文；但若作为 2025 题组的全局结论，则不成立：

- 2025 SG 至少有上表 7 处官方明示“consistent / imported / incorrect interval”条款；
- 现有依赖图只标了 5 条 explicit，其中 2 条还是 prerequisite；Q2-D P9、Q4-D P9、Q5-A P3、Q5-D P9、Q6-A P4 的官方 ECF 没有进图或未标 explicit；
- 计划文字写“39 条边”，当前 `ecf_dependencies_2025.json` 只有 32 条边；candidate summary 写 explicit=4、图里 explicit=5，版本口径不一致，需要先对版本。

建议把计划措辞改为：“3 条 confirmed 候选均无官方明示；2025 SG 另有 7 处官方明示 ECF，当前 ECF 图尚未完整覆盖；structural 候选均为评审推断。”

## 5. 系统性问题与数据缺口

### 5.1 数据完整性

1. **dependsOn 全空**：`rubrics_v2_2025.json` 108 个 unit 全部 `dependsOn:[]`，但 `ecf_dependencies_2025.json` 有 32 条边；至少 3 条官方“must have earned”前置没有写进 rubric（2025-Q3-C P6→P5、2025-Q3-D P9→P8、2025-Q5-C P7→P6）。当前判分聚合不 gate 后续项，但缺证据提示和 ECF 都会失真。
2. **重复 taskId**：2025-Q1-A、2025-Q3-C 两套定义冲突；pilot 的 dependsOn 与官方相反。需要合并或加后缀。
3. **2024 覆盖不足**：2024 只编译 3/22 个 part；本报告无法对 2024 其余 19 个 part 做 unit 级审计。若目标是“2024/2025 全量”，需要先补编译。

### 5.2 源数据错误（不是 rubric 本身）

1. **2024-Q5**：`ap_calc_bc_frq_2022_2024.json` 的 statement 写 `h(x)=∫₀ˣ(1+(f′(t))²)dt`，answer 写 `37`，均缺根号。官方 2024 SG p.15 为 `h(x)=∫₀ˣ√(1+(f′(t))²)dt`、`h′(π)=√37`。这解释了“原 rubric 写 37”的来源；compiled answer 已修为 `37^(1/2)`，但 setup 仍留着 37。
2. **2024-Q2**：源 JSON 仍写 `x′=8−2t、y′=1.2t−20`（并注明已被官方否决），官方 p.5 为 `x′=8t−t²、y′=−t+√(t^1.2+20)`。本题 rubric 的 shape 只写了 `prime(x,2)/prime(y,2)`，未被错误公式直接污染，但后续重编译会踩坑，应补正源题面。

## 6. 统计与结论

### 6.1 计数

| 项目 | 数量 |
| --- | ---: |
| 唯一 taskId | 27（2024 3 + 2025 24） |
| 唯一 unit | 60（2024 6 + 2025 54） |
| match | 32 |
| mismatch | 18 |
| needs check | 10 |
| unit 级问题合计 | 28 |
| 源数据错误 | 2（2024-Q5、2024-Q2） |
| 系统性问题 | 4（重复 taskId、dependsOn 全空、ECF 图/口径不一致、2024 覆盖不足） |
| 发现问题合计 | 34 |

### 6.2 结论

- **答案本身**：2025 的 54 个 unit 未发现数值/符号答案算错；2024 的 6 个 unit 中，2024-Q5 answer 已正确，但 setup 仍错，2024-Q1/Q2 的答案等价形式与证据类型有错。
- **最需要先修的 6 项**：2024-Q5 setup、2024-Q1 units 点、2024-Q2 `12.304`、2025-Q1-D `11.441`、2025-Q2-B `2.066`、2025-Q5-A P3 的 4/−8 一致答案。
- **ECF 结论**：官方明示不是 0 条；2025 SG 至少 7 处。现有 ECF 图只覆盖了其中一部分，且把 2 条 prerequisite 标成 explicit。后续 ECF 计分预览不能把“官方明示 0 条”当作前提。
- **未做**：未改 `train/eval/private` 的 rubric 数据，未改 `scripts/` 下的评分代码；本报告只给 patch 建议。
