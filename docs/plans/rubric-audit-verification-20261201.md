# FRQ Rubric 审计复核报告（2024/2025 批）

- 日期：2026-12-01
- 分支：`research/math-grading`（worktree `90ee-math`）
- 复核对象：`docs/plans/rubric-audit-20261201.md` 的关键结论（P0 全量 + P1 + ECF + 系统性项）
- 权威源（下载日期 2026-12-01，页码一律为 PDF 页码，与审计一致）：
  - 2024 SG：<https://apcentral.collegeboard.org/media/pdf/ap24-sg-calculus-bc.pdf>（23 页；扫描件，文本层公式残缺，关键页按页面图像人工核对）
  - 2025 SG：<https://apcentral.collegeboard.org/media/pdf/ap25-sg-calculus-bc.pdf>（27 页；含可用文本层，公式页抽查图像）
- 数据：`train/eval/private/rubrics_v2.json`、`rubrics_v2_2025.json`、`ap_calc_bc_frq_2022_2024.json` 只读，未改动；本报告只给 patch 建议
- 运行时实测：`scripts/rubric_verifiers.py` + `scripts/grade_rubric.py`，环境 sympy 1.14.0 + antlr4-python3-runtime 4.11.0（与项目 `.venv` 同版本、同 Python 3.14）；实测用例见第 4 节

## 0. 结论摘要

共复核 52 条 claim：**confirmed 48 / uncertain 3 / rejected 1**。

一句话结论：审计对评分点边界的判断（2024-Q1 差+商、2024-Q1 units、2024-Q2 的 12.304、2025 的 11.441 与 2.066、三条 "must have earned"、7 条官方 ECF）全部成立；唯一被推翻的是 **2024-Q5 answer 判 "match"**——数据字面是 `37^(1/2)`，但在当前 Python 判分链路里它被解析成 **37**，正好是审计认为已修掉的那个错值。

三个最重要的影响：

1. **2024-Q5**：写 `37` 得 2/2，写 `√37`/`\sqrt{37}` 只得 1/2 或 0/2（实测）。这是当前 2024 三个任务里唯一"正确答案被判错、错误答案被判对"同时存在的 unit。
2. **2024-Q1-A**：裸 `-4` 得 2/2（官方 0/2）；反过来，官方可给分的 `-4 degrees Celsius per minute` 因解析失败只拿 1/2（实测）。P2 既是假阳性也是假阴性。
3. **三条 "must have earned"（Q3-C P6→P5、Q3-D P9→P8、Q5-C P7→P6）**：前置在数据里没写；但**只加 `dependsOn` 不解决问题**——`dependsOn` 在 `grade_rubric.py:227-232` 只生成 `missingPrerequisites` 提示，不 gate 得分；且 Q3-C P6 有官方例外（`95·2+125·6+156·2` 可无 P5 拿 P6），硬 gate 会误伤。

## 1. P0 逐条复核

判定口径：**confirmed** = 官方原文支持审计的说法且当前实现确如所述；**uncertain** = 官方原文不足以证明（多为评审推断）或本 worktree 缺证据；**rejected** = 与官方或实测相反。

| # | 审计 claim | 官方原文（页码） | 判定 | 当前 rubric 位置 | 影响（实测） |
| --- | --- | --- | --- | --- | --- |
| A1 | 2024-Q5 setup 官方第一点是含根号的 FTC 表达式 `√(1+(f′(x))²)` | 2024 SG p.15：「A response of `√(1+(f′(π))²)` earns the first point.」 | confirmed | `rubrics_v2.json:225-237`（`kind:numeric`，`value:"1+6²"`） | setup 只认 37；`√(1+(f′)²)` 无法解析→needsHuman |
| A2 | `√(1+6²)` 单独写官方给两点 | 2024 SG p.15：「A response of `√(1+6²)` alone earns both points.」 | confirmed | 同上 | 当前写 `√37` 只拿 answer 1 分 |
| A3 | 当前 setup 与官方 P1 不符，正确学生只拿 1 分 | 同 A1/A2；另「`h′(x)=√(1+(f′(x))²)=√37` … earns at most 1 of the 2 points.」 | confirmed | `rubrics_v2.json:225-237`、`:240-255` | 实测：`√37` → 1/2，`37` → 2/2 |
| A4 | 2024-Q5 answer 判 match，"rubric answer 已修正" | 2024 SG p.15 answer = `√37` | **rejected** | `rubrics_v2.json:247`（`value:"37^(1/2)"`） | `latex_expr("37^(1/2)")` → `37^(\frac{1}{2})`，sympy 丢指数 → 期望值 = **37**；实测 `\sqrt{37}` 判 wrong、`6.0828` 判 wrong、`37` 判 met |
| A5 | 2024-Q1 P1 必须"差 + 商" | 2024 SG p.2：「To earn the first point a response must include a difference and a quotient as the supporting work.」 | confirmed | `rubrics_v2.json:155-167`（`numeric`，`(69−85)/4`） | 官方接受的三种式子都能通过（数值均 = −4），但同时放行裸 `−4` |
| A6 | 2024-Q1 P2 是 units；只写单位不给 | 2024 SG p.2：「A response that presents only units without a numerical approximation for C′(5) does not earn the second point.」「also earned for 'degrees per minute' attached to a numerical value.」 | confirmed | `rubrics_v2.json:170-185`（`numeric`，`-4`） | `-4`（无单位）→ met；`-4 degrees Celsius per minute` → unknown（英文单位短语解析失败） |
| A7 | 裸 −4 两项全 met | 2024 SG p.2（P1 要差商、P2 要单位） | confirmed | 同上两 unit | 实测 `-4` → 2/2 `verified`；官方应 0/2 |
| A8 | 2024-Q2 P1 接受 `√(x′(t)²+y′(t)²)` 一般式；"仅精确答案"也给两点 | 2024 SG p.5：「The first point is earned for the expression `√(x′(2)²+y′(2)²)`, `√(x′(t)²+y′(t)²)`, or equivalent.」「A response that presents just the exact answer, `√(144+(−2+√(2^1.2+20))²)`, earns both points.」 | confirmed | `rubrics_v2.json:193-199`（`shape: sqrt(prime(x,2)**2+prime(y,2)**2)`） | 两种官方写法均 refuted（实测） |
| A9 | 当前 shape 只匹配 t=2 形式 | 同 A8 | confirmed | 同上 | `\sqrt{(x'(2))^2+(y'(2))^2}` → verified；一般式、精确答案式 → refuted |
| A10 | 2024-Q2 P2 官方 answer `12.305`（or `12.304`） | 2024 SG p.5：「The second point is earned only for the answer 12.305 (or 12.304) regardless of whether the first point is earned.」 | confirmed | `rubrics_v2.json:202-217` | — |
| A11 | 当前 12.304 被 5e-4 容差排除 | 同 A10 | confirmed | `rubrics_v2.json:209-214` | 实测差 0.001 ≥ 5e-4 → refuted |
| A12 | 2025-Q1-D P9 官方 `t=11.442`（or `11.441`） | 2025 SG p.5：「maximum at time t = 11.442 (or 11.441) weeks.」 | confirmed | `rubrics_v2_2025.json:135-152` | — |
| A13 | 当前排除 `11.441` | 同 A12 | confirmed | `:144`、`:147-149` | 实测 `t=11.441` → refuted；整题 0/3 |
| A14 | `allowBare=true` 与 "Answer with supporting work" 冲突 | 2025 SG p.5 行标签为 "Answer with supporting work"；但同页明说局部论证/错误全局论证 "does not earn P8 but is eligible for P9 with the correct answer"，未明写"裸答案不得 P9" | **uncertain** | `:150`（`allowBareValue:true`，lhs=`t` 为单符号） | 实测裸 `11.442` → met。官方依据是行标签推断，不是明文 |
| A15 | 2025-Q2-B P4 官方 `2.067`（or `2.066`） | 2025 SG p.7：「The area is 2.067 (or 2.066).」；p.7 另注 P4 "with or without supporting work" | confirmed | `rubrics_v2_2025.json:204-221` | — |
| A16 | 当前排除 `2.066` | 同 A15 | confirmed | `:212-217` | 实测 2.066 → P4 wrong，整题 0/3 |
| A17 | Q3-C P6 前置 "must have earned P5" | 2025 SG p.13：「To be eligible for P6, a response must have earned P5.」 | confirmed | `rubrics_v2_2025.json:368-385` | — |
| A18 | Q3-C P6 特殊值 `95·2+125·6+156·2` 可不拿 P5 而拿 P6 | 2025 SG p.13：「Special case: A response of 95·2 + 125·6 + 156·2 earns P6 but does not earn P5.」 | confirmed | 同上（标题未写该例外） | 硬 gate 会误伤该写法 |
| A19 | 当前未编码前置，裸 1252 也拿 P6 | 同 A17；另「If any of the six factors is incorrect, the response does not earn P6.」 | confirmed | `:368`（`dependsOn:[]`、`kind:numeric`） | 实测裸 `1252` → P6 met，1/2 |
| A20 | Q3-D P9 前置 "must have earned P8" | 2025 SG p.14：「To be eligible for P9, a response must have earned P8.」 | confirmed | `rubrics_v2_2025.json:415-432` | — |
| A21 | 当前 `dependsOn` 为空 | 同 A20 | confirmed | `:418` | 实测裸 `1300` → P9 met，1/3 |
| A22 | Q5-C P7 前置 "must have earned P6" | 2025 SG p.22：「To earn P7, a response must have earned P6 and must explicitly connect the error bound with 0.01」 | confirmed | `rubrics_v2_2025.json:696-706` | — |
| A23 | 当前 `dependsOn` 为空 | 同 A22 | confirmed | `:699` | 无自动影响：P6/P7 都是 `manual` → needsHuman（0 分），只是复核提示缺失 |
| A24 | 2025 SG 有 7 条官方明示 consistent/imported/incorrect-interval 条款 | 见第 3 节逐条原文 | confirmed | — | 影响 ECF 口径，不影响单点判分 |
| A25 | 现有 ECF 图只标 5 条 explicit，其中 2 条实为 prerequisite | 无官方依据（graph 文件） | **uncertain** | 文件不在本 worktree | `ecf_dependencies_2025.json`、`ecf_candidates_2025.json` 在本 worktree 不存在，无法核对 |
| A26 | 计划写"39 条边"，实际 JSON 只有 32 条边 | 同上 | **uncertain** | `docs/plans/rubric-as-code.md:202`（"39 条边 / 32 个下游 unit"） | 计划原文本身可读成"39 条边指向 32 个下游 unit"，与"39 vs 32 条边"不是同一命题；缺 JSON 无法判定 |
| A27 | 计划"官方明示 ECF 为 0 条"作为全局结论不成立 | 2025 SG 7 条明文（第 3 节） | confirmed | `docs/plans/rubric-as-code.md:207`、`:212` | 字面确为全局表述，应改写 |

## 2. 其余条目复核（P1 + 审计判 match 的抽样）

| # | 审计 claim | 官方原文（页码） | 判定 | 当前 rubric 位置 | 影响（实测/静态） |
| --- | --- | --- | --- | --- | --- |
| B1 | 2025-Q1-A P1/P2 match | 2025 SG p.3：P1 需正确积分 + 除以 4 的证据；P2 "with or without supporting work" | confirmed | `:9-17`、`:19-36` | 无 |
| B2 | Q1-B P3 是过程点，`finalAnswer` 错位 | 2025 SG p.4：P3 可由表达式或值 1.282 获得；「neither P3 nor P4 is earned by just presenting t = 1.282.」 | confirmed | `:42-57`（`evidenceTarget:finalAnswer`） | 只在步骤写 1.282 → 漏（`grade_rubric.py:71` 只取 finalAnswer）；写 `t=1.282` 反而 unknown |
| B3 | Q1-B P4 裸答案也给分 | 2025 SG p.4：「P4 is earned for the correct answer supported by the appropriate equation.」 | confirmed | `:59-76` | 实测裸 `2.154` → met |
| B4 | Q1-C P6 "出现 lim C(t) 即不给" 无法用 numeric 编码 | 2025 SG p.4：「A response that includes lim C(t) is not eligible to earn P6.」 | confirmed | `:92-109` | 0 会 met，排除条件只能人工 |
| B5 | Q2-A P1 裸 1.031 可 met；精确式需支持 | 2025 SG p.7：「An exact answer of dr/dθ = 4sin(1.3)cos(1.3) … earns P1.」「To earn P1, a response must indicate differentiation of r and provide the correct answer.」 | confirmed | `:161-178`（numeric，finalAnswer） | 精确式解析失败→unknown；裸 1.031 → met |
| B6 | Q2-C P7 裸 0.955 可 met | 2025 SG p.9 行标签 "Answer with supporting work"；P6 有"local argument 可 P7"的放宽 | confirmed | `:247-267`（`allowBareValue:true`，lhs=`θ`） | 实测裸 `0.955` → met |
| B7 | Q2-D P9 官方 ECF：`[answer from part A]·15` 拿 P8+P9 | 2025 SG p.10：「A response of 1.031·15 or [answer from part A]·15 earns both P8 and P9.」 | confirmed | `:283-300`（numeric 15.465） | 一致值（如 13.5）→ refuted |
| B8 | Q3-A P1/P2 match | 2025 SG p.11：P1 = answer + difference and quotient；P2 = correct units（可无附着） | confirmed | `:306-314`、`:316-326` | 无。注意与 2024-Q1 P2 规则不同（2024 要求 units 附在数值上） |
| B9 | Q3-B P3/P4 match | 2025 SG p.12：P3 需"because differentiable"；P4 需端点比较 + 连续 + "yes"；且 P4 不依赖 P3 | confirmed | `:332-340`、`:342-352` | `dependsOn:[]` 与官方一致 |
| B10 | Q4-A P2 官方也接受 `f(8)=1` | 2025 SG p.16：「A response that does not earn P1 can earn P2 with an implied application of the FTC (e.g., g′(8) = 1 or f(8) = 1).」 | confirmed | `:448-468`（lhs=`g′(8)`） | `f(8)=1` 的结构签名与 `g′(8)` 不符 → unknown（不判错，但漏分） |
| B11 | Q4-B P3 `exact` 会把"考虑 −6/12"计入而误判 | 2025 SG p.17：「P3 is earned only for an answer of x = −3, x = 3, and x = 6. … Consideration of x = −6 or of x = 12 does not impact scoring.」 | confirmed | `:474-492`（`mode:exact`） | 实测写出 −6 或 12 → refuted（假阴性） |
| B12 | Q4-B P4 特殊情形未编码 | 2025 SG p.17：「Special case: A response with two of the three correct x-values with correct reasoning and no other/additional values … earns P4 but not P3.」 | confirmed | `:494-504`（manual） | 标题未写该情形；人工复核会漏规则 |
| B13 | Q4-C P5/P6 `allowBare=true` 与官方相反但暂未误判 | 2025 SG p.18：「Unlabeled values do not earn either P5 or P6.」 | confirmed | `:510-528`、`:530-550` | 实测裸 `9`/`-9π/2` → unknown（`rubric_verifiers.py:605` 对复合 lhs 强制标注），字段仍应改 false |
| B14 | Q4-D P8 标题缺 "no other x-values" | 2025 SG p.19：「…for each of g(−6), g(0), g(6), and g(12) (and no other x-values).」 | confirmed | `:566-574` | 人工口径缺失 |
| B15 | Q4-D P9 官方 ECF 可沿用 C 部分导入值 | 2025 SG p.19：「For P8, values of g(0) and g(12) can be imported from part C. A response can earn P9 with an answer that is consistent with the imported values.」 | confirmed | `:576-596` | 一致值（如 `x=12`）→ refuted |
| B16 | Q5-A P3 官方允许 4 / −8 | 2025 SG p.21：「Such a response is eligible for P3 for a consistent answer of f″(1) = 4 or f″(1) = −8, respectively…」 | confirmed | `:622-642` | 实测 4、−8 → refuted |
| B17 | Q5-B P4/P5 官方 ECF；P5 禁止展开式与 >2 次项 | 2025 SG p.22：「P4 and P5 can be earned with an answer consistent with incorrect values…」「Any terms of degree greater than two or '+⋯' does not earn P5.」「expanded/simplified form … earns P4 but not P5.」 | confirmed | `:648-662`、`:664-680`（`mode:subset`） | 实测：ECF 一致值 refuted（假阴性）；展开式 `−9/2x²+11x−15/2` 与三次项 → P5 verified（假阳性） |
| B18 | Q5-D P9 官方 ECF | 2025 SG p.23：「A response that imports an incorrect value for f′(1) from part A or part B is eligible to earn P9 with a consistent answer.」 | confirmed | `:722-738` | 一致值 → refuted |
| B19 | Q6-A P5 倒数比值不得 P5 | 2025 SG p.25：「A response that presents any of these reciprocal ratios earns P1 and is eligible for P2, P3, and P4, but not P5.」 | confirmed | `:795-805`（manual） | 标题未写；靠人工 |
| B20 | Q6-D P9 官方 ECF（match） | 2025 SG p.27：「P9 can be earned with a response consistent with an incorrect interval of convergence imported from part A.」 | confirmed | `:861-871`（manual，标题已写） | 无 |
| B21 | 2025 文件 108 个 unit 全部 `dependsOn:[]` | — | confirmed | 全文件 | `jq` 计数：108/108 为空（含 2026 的 54 个） |
| B22 | 重复 taskId：2025-Q1-A、2025-Q3-C、2026-Q5-D | — | confirmed | `rubrics_v2.json:259`、`:291`、`:329` | pilot 的 Q1-A P2 依赖 P1、Q3-C P6 依赖 P5，与官方不符 |
| B23 | 2024-Q5 源数据缺根号 | 2024 SG p.15 被积函数为 `√(1+(f′(t))²)` | confirmed | `ap_calc_bc_frq_2022_2024.json`（Q5 statement/answer 均无根号，answer 写 37） | 直接解释了 setup 的 37 从哪来 |
| B24 | 2024-Q2 源数据导数式错误 | 2024 SG p.5：`x′(t)=8t−t²`、`y′(t)=−t+√(t^1.2+20)` | confirmed | 同上（源 JSON 注明"已被官方否决"） | 当前 shape 未被污染，但重编译会踩坑 |
| B25 | 未发现 points 与官方分值冲突 | 两套 SG 每题 9 个 1 分点 | confirmed | 全部 unit `points:1` | 抽样一致 |

## 3. ECF：2025 SG 官方明示条款逐条

计数口径：按"独立条款"计 **7 条**（A24 成立）；若把 Q5-D P8 的 "correct (or imported) expression for the derivative" 单独算，可数到第 8 处"imported"用法。7 条覆盖的下游 unit 共 **11 个**：Q2-D P8/P9、Q4-D P8/P9、Q5-A P3、Q5-B P4/P5、Q5-D P8/P9、Q6-A P4、Q6-D P9。审计表里列了 8 个（不含三个 P8 的"输入可导入"），差额 Q2-D P8 / Q4-D P8 / Q5-D P8 属于同一批条款的输入侧，不是漏掉的条款。

| # | 页码 | 原文（verbatim） | 下游 unit | rubric 现状 |
| --- | --- | --- | --- | --- |
| E1 | p.10 | 「A response of 1.031·15 or [answer from part A]·15 earns both P8 and P9.」 | 2025-Q2-D P8/P9 | P9 只认 15.465（`:291`），P8 为 manual |
| E2 | p.19 | 「For P8, values of g(0) and g(12) can be imported from part C. A response can earn P9 with an answer that is consistent with the imported values.」 | 2025-Q4-D P8/P9 | P9 为 `equation_value x=0`（`:585`） |
| E3 | p.21 | 「The expression d²y/dx² = −2y dy/dx or … earns P2 but not P1. Such a response is eligible for P3 for a consistent answer of f″(1) = 4 or f″(1) = −8, respectively…」 | 2025-Q5-A P3 | 只认 −9（`:631`） |
| E4 | p.22 | 「P4 and P5 can be earned with an answer consistent with incorrect values of f′(1) and f″(1) imported from part A.」 | 2025-Q5-B P4/P5 | `mode:subset` 只认正确系数（`:656`、`:672`） |
| E5 | p.23 | 「A response that imports an incorrect value for f′(1) from part A or part B is eligible to earn P9 with a consistent answer.」（同页 P8 另允许 "correct (or imported) expression for the derivative"） | 2025-Q5-D P8/P9 | P9 只认 −0.47（`:730`） |
| E6 | p.25 | 「P4 is earned for considering both endpoints of the correct interval or both endpoints of an incorrect interval that has earned P3.」 | 2025-Q6-A P4 | manual，标题已写 ECF |
| E7 | p.27 | 「P9 can be earned with a response consistent with an incorrect interval of convergence imported from part A.」 | 2025-Q6-D P9 | manual，标题已写 ECF |

另有三条 "must have earned"（p.13 Q3-C P6←P5、p.14 Q3-D P9←P8、p.22 Q5-C P7←P6）与 p.12「A response does not need to earn P3 to be eligible for P4.」、p.16「P2 with an implied FTC」、p.9/p.19「local argument 不得 P6/P8 但仍可 P7/P9」——这些是前置/独立性条款，不是 ECF，建议在依赖图里用 `prerequisite` 区分（与审计 §4.1 末段一致）。

## 4. 运行时实测（新增证据）

方法：直接调用 `scripts/rubric_verifiers.py` 与 `grade_rubric.py` 的 `grade_task`，学生作答按 OCR 实际输出形态（LaTeX + 纯数值）双份测试。表格为当前链路结果 vs 官方应得。

| 场景 | 当前链路 | 官方 | 结论 |
| --- | --- | --- | --- |
| 2024-Q1-A：步骤只有 `-4`，final `-4` | 2/2 `verified` | 0/2（P1 无差商、P2 无单位） | 假阳性（严重） |
| 2024-Q1-A：`(69-85)/(7-3)` 步骤 + `-4 degrees Celsius per minute` final | 1/2（answer needsHuman） | 2/2 | 假阴性：英文单位短语解析失败 |
| 2024-Q5-A：步骤 `\sqrt{1+(f'(x))^{2}}`，final `√37` | 0/2（双 needsHuman） | 2/2 | 假阴性 |
| 2024-Q5-A：步骤 `37`，final `37` | 2/2 `verified` | 应为 1/2（只有 answer 分，且 answer 是错的） | 假阳性 |
| 2024-Q5-A：final `\sqrt{37}` | 1/2，answer 判 **wrong** | 2/2 | 假阴性且误判错 |
| 2024-Q2-A：`\sqrt{(x'(t))^2+(y'(t))^2}` + 12.305 | 1/2（setup wrong） | 2/2 | 假阴性 |
| 2024-Q2-A：只写精确答案式 + 12.305 | 1/2（setup wrong） | 2/2 | 假阴性 |
| 2024-Q2-A：final `12.304` | 1/2（answer wrong） | 2/2 | 假阴性 |
| 2025-Q1-D：final `t=11.441` | 0/3 | ≥1（P9） | 假阴性 |
| 2025-Q2-B：final `2.066` | 0/3（P4 wrong） | ≥1（P4） | 假阴性 |
| 2025-Q3-C：只写 `1252` | 1/2（P6 met） | P5/P6 均不给（未拿 P5） | 假阳性 |
| 2025-Q3-D：只写 `1300` | 1/3（P9 met） | P9 不给（未拿 P8） | 假阳性 |
| 2025-Q4-B：`x=−6, x=−3, x=3, x=6, x=12` | P3 refuted | P3 可给（端点"考虑"不影响） | 假阴性 |
| 2025-Q5-A：`f''(1)=4` / `f''(1)=−8` | refuted | 可给 P3 | 假阴性 |
| 2025-Q5-B：`-1+3(x-1)`（沿用错 f′(1)=3） | P4 refuted | 可给 P4 | 假阴性 |
| 2025-Q5-B：`−9/2x²+11x−15/2`（展开式） | P4/P5 均 verified | P4 给、P5 不给 | P5 假阳性 |
| 2025-Q5-B：`-1+2(x-1)-9/2(x-1)^2+5(x-1)^3` | P5 verified | 不给 P5 | 假阳性 |

根因两条（都可静态定位）：

1. `scripts/rubric_verifiers.py` 的 `parse_expr` 先走 `parse_latex(latex_expr(text))`（`:116-124`）。`latex_expr("37^(1/2)")` 产出 `37^(\frac{1}{2})`，sympy 的 LaTeX 解析对"`^(`"后接括号组**静默丢指数**，结果 = 37；`_plausible` 只拦积分/绝对值/根号/多值，不拦这种退化，于是 2024-Q5 answer 实际等价于 `37`。同类写法还有 2026 的 `(3/4)(x−1)^(4/3)`（解析成 `(3/4)(x-1)`）与 `−(1/2)e^(4−2x)`（本例正常），属同一缺陷类，2026 不在本批范围但重编译前应排掉。
2. `grade_rubric.py:227-232` 的 `dependsOn` 只累加 `missingPrerequisites`，**不扣分、不 gate**；`evidence_candidates`（`:65-78`）对 `finalAnswer` 只读最终答案。因此"加 `dependsOn`"与"改 `evidenceTarget`"都必须配套聚合层规则才有判分效果。

另：Swift 侧 `engine/Sources/EngineKit/RubricV2Claim.swift` 自带递归下降数值解析器（`parsePower` 直接 `pow`），静态看不会把 `37^(1/2)` 退化成 37；本报告未编译验证，只作为"该缺陷限于 Python 链路"的提示。

## 5. 与审计结论不一致 / 需要改写的地方

1. **2024-Q5 answer 不是 match**：数据字面已修正（`37^(1/2)`），但判分链路把它算成 37，等于"错误答案满分、正确答案 1 分"。审计应改判 mismatch，并与 setup 一起列为 P0 第一项。
2. **"dependsOn:['P5']" 不是 Q3-C P6 的正确修法**：官方有 `95·2+125·6+156·2` 例外，且运行时 `dependsOn` 不 gate。正确做法是"聚合层 gate + 例外白名单（或人工）"。
3. **Q5-C P7 的 P6 前置没有自动判分影响**：P6/P7 都是 `manual`，整题必然 needsHuman。它是复核提示缺失，不是分数错误，优先级应降到 P2。
4. **Q1-D P9"裸值不合'带过程'"属推断**：官方只给了行标签，同页还明确"局部论证也 eligible for P9"；建议标"评审推断"，不要写成官方规则。
5. **ECF 图的两处统计（5 条 explicit / 39 vs 32 条边）本轮无法验证**：`ecf_dependencies_2025.json`、`ecf_candidates_2025.json` 不在本 worktree。计划原文是"39 条边 / 32 个下游 unit"，本身不矛盾，需拿到 JSON 再定。
6. **审计口径修正**：`2025-Q1-B P3` 的 1.282 若写成 `t=1.282`，当前链路是 unknown 而不是 met（"neither P3 nor P4"在数值层天然成立），真正的漏分点是"只在步骤写 1.282"。

## 6. P0 patch 建议（只写建议，未改数据）

| unit | 建议 | 依据 |
| --- | --- | --- |
| 2024-Q5-A setup | 改 `manual`，标题写「FTC：`√(1+(f′(x))²)` 或 `√(1+6²)`；仅 `√(1+6²)` 也拿 P1+P2；`h′(x)=√(1+(f′)²)=√37` 最多 1 分」。不要用 `numeric 1+6²` | p.15 三条 Scoring notes |
| 2024-Q5-A answer | 期望值改成 `sqrt(37)`（该写法解析正常），并给 `√37` 补一条解析变体（`√(37)`、`\sqrt{37}` 已可解析，裸 `√37` 不行）；或直接 `manual` | 实测 37 满分、√37 判 wrong |
| 2024-Q1-A setup | 改 `manual` 或新增"差+商"结构检查；保留现有三种官方式子（`−16/(7−3)`、`(69−85)/(7−3)`、`(69−85)/4`） | p.2 P1 |
| 2024-Q1-A answer | 改 `manual`（units 必须附在数值上）；若要自动，需先让解析器接受 `degrees per minute`/`°C/min` 等英文单位尾巴 | p.2 P2 + 实测假阴性 |
| 2024-Q2-A setup | 增加 general-t 形态（`sqrt(prime(x,t)**2+prime(y,t)**2)` 之外再挂一个 `manual` 兜底），"仅精确答案"走人工两点 | p.5 |
| 2024-Q2-A answer | `value_set ["12.305","12.304"]`，`mode:anyOf`，`tolerance.abs=5e-4` | p.5 |
| 2025-Q1-D P9 | `value_set ["11.442","11.441"]`，`mode:anyOf`；是否 `allowBare=false` 由评审定（官方无明文） | p.5 |
| 2025-Q2-B P4 | `value_set ["2.067","2.066"]`，`mode:anyOf` | p.7 |
| 2025-Q3-C P5/P6 | P5 保持 manual；P6 改 `manual`（或 numeric + `requiresManualReview`），复核单写「须先拿 P5；例外：`95·2+125·6+156·2`」；聚合层加 P6⊂P5 的 gate + 例外 | p.13 |
| 2025-Q3-D P9 | 聚合层 gate：P8 未得则 P9 不给（标题已写，只差执行） | p.14 |
| 2025-Q5-C P7 | `dependsOn:["P6"]`（仅提示）；优先级 P2 | p.22 |
| 2025-Q5-A P3 | 改 `manual`，或 `value_set ["−9","4","−8"]` + 人工条件（仅 P2-only 路径有效） | p.21 |
| 2025-Q5-B P4/P5 | 改 `manual` 或加 ECF 变体；P5 必须拒绝展开式与 >2 次项（现 `subset` 会放行，建议先停用自动） | p.22 + 实测 |
| 2025-Q5-D P9 / 2025-Q4-D P9 / 2025-Q2-D P9 | 改 `manual` 或加"按上游答案换算"的一致值判定 | p.23 / p.19 / p.10 |
| 2025-Q4-B P3 | `mode:"allowedExtra"`，`values ["−3","3","6"]`，`allowed ["−6","−3","3","6","12"]` | p.17 |
| 2025-Q4-C P5/P6 | `allowBareValue:false`（数据卫生；运行时已由复合 lhs 兜住） | p.18 |
| 2025-Q4-D P8 | 标题补 "and no other x-values" | p.19 |
| 2025-Q6-A P5 | 标题补"倒数比值不得 P5"；`dependsOn:["P2","P3"]` 仅作提示 | p.25 |
| 2025-Q1-B P3/P4 | P3 改 `evidenceTarget:"any"` + `requiresManualReview`；P4 改 `manual` | p.4 |
| 2025-Q2-A P1 | 加 `requiresManualReview`（精确式给分、裸值不给） | p.7 |
| 2025-Q2-C P7 | `allowBareValue:false` + 人工 | p.9 |
| 2025-Q1-C P6 | 保留 numeric 0 作初筛 + `requiresManualReview`（lim C(t) 排除） | p.4 |
| 2025-Q4-A P2 | 加 `f(8)=1` 的第二形态或改 manual | p.16 |
| 2025-Q6-A P4 | 无（manual 且标题已含 ECF），只需在依赖图标 explicit | p.25 |

两条通用护栏（比逐条修更有价值）：

1. **编译期校验**：`compile_rubrics`/`build_rubrics_from_points` 里对所有 `expected.value` 做一次 `parse_expr` + 数值回代，重点拦两类确认会出事的写法：`^(` 形式（`37^(1/2)`、`(x−1)^(4/3)`，sympy 静默丢指数）与裸 `√`（`√37` 解析失败）。上标 `²`/`³`/`ⁿ` 与 `−` 在装了 antlr 的环境能正常解析（未装则整体失败，属环境依赖，建议在门禁里断言 antlr 已装）。
2. **聚合层 gate 开关**：给 unit 增加 `gate:"prereq"` 语义并在 `grade_rubric.py` 聚合时执行，同时支持 `gateExceptions`（Q3-C P6 用）；不要复用 `dependsOn`。

## 7. 仍未解决的疑点

1. **ECF 依赖图无法核对**：`ecf_dependencies_2025.json`、`ecf_candidates_2025.json`、`ecf_review_decisions_20261130.json` 不在本 worktree（`git ls-files` 与 `train/` 均无）。审计 §4.3 关于 explicit 计数与边数的两条结论，需在持有这些产物的机器上重跑核对。本轮只能确认"官方 7 条"这一侧。
2. **`37^(1/2)` 类退化是否已影响既有报告**：`real_ocr_report_*.json` 不在本 worktree，无法判断历史上 2024-Q5 是否有学生因此被误判。建议在正式口径前重跑一次 2024-Q5。
3. **"带过程"类要求（Q1-D P9、Q2-C P7）的官方边界**：SG 只有行标签 "Answer with supporting work"，没有"裸答案不得分"的明文；本轮把"allowBare 与官方冲突"降为 uncertain，需评审定口径。
4. **2025-Q6-A P5 的官方依赖**：官方只说"倒数比值不得 P5"，未明写 P5 需要 P2/P3；`dependsOn:["P2","P3"]` 目前仍是评审推断。
5. **2024 覆盖缺口**：2024 只编译 3/22 个 part；本轮复核同样只覆盖这 3 个任务，其余 19 个 part 的 rubric 尚未存在（审计 §5.1 第 3 条成立）。
6. **Swift 侧未编译验证**：`RubricV2Claim.swift` 的数值解析器按代码判断不受 `^(` 影响，未跑 `swift test` 确认（本轮不改 `engine/`）。
