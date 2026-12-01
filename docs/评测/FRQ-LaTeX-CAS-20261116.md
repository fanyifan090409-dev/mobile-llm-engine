# FRQ 确定性 LaTeX 解析 + CAS 评测（2026-11-16）

## 结论

- **受控输入（10×4 共 40 条）**：纯文本和真 LaTeX 两种写法都拿到 **40/40**；最终答案解析 40/40、最终答案一致 40/40、五态/证书一致 40/40。
- **CAS 自检 11/11**：字符串不同但数学等价的分数、根式、积分全部判同；全量 80 条判分加自检耗时 **0.78 秒**（本机）。
- **直接吃 1.7B 原始输出（40 条）**：最终答案能解析 37/40、答案五态一致 29/40；setup 五态只有 11/40。比 JSON 契约的 0/40 好，但仍不够用于真实批改。
- **结论**：确定性解析解决了“LaTeX 写法不同/等号右侧/±/积分符号”的等价问题；解决不了“模型不写最终答案、写错答案、把 √ 或积分上限抄丢”。下一步优先约束解码或抽取 LoRA，而不是继续堆正则。

## 方法

新增两个脚本：

- `scripts/latex_cas_grader.py`
  - 从受控文本抽 `$...$` 数学块/步骤表达式/最终答案；
  - Unicode 数学符号（`∫ √ ∞ π ′ ² ₀` 等）转 LaTeX；
  - SymPy `parse_latex` 解析，CAS 做结构/数值等价；
  - 接现有 rubric 五态（`met/partial/notShown/wrong/needsHuman`）和证书。
- `scripts/latex_cas_raw_eval.py`
  - 直接读 `results.jsonl` 的模型原始输出，不要求 JSON；
  - 扫 `$...$` 和 `aligned` 块拆表达式，按最后一个 `最终答案` / `≈` / 等式兜底抽答案；
  - 用 CAS 对官方答案判对错，并与 10×4 期望五态对拍。

判分口径：

- 先比对规范化文本；不同则 CAS 比对；
- 数值容差 `1e-4`（相对）；
- 积分/根式允许结构相等；
- `wrong` 只在“找到了相关表达式但 CAS 明确不等”时给出，解析不了一律 `needsHuman`，不误杀。

## 结果

### 1. 受控 10×4

| 模式 | 最终答案解析 | 最终答案一致 | 五态/证书一致 | full | jump | wrong | subjective |
|---|---:|---:|---:|---:|---:|---:|---:|
| 纯文本 | 40/40 | 40/40 | 40/40 | 10/10 | 10/10 | 10/10 | 10/10 |
| 真 LaTeX | 40/40 | 40/40 | 40/40 | 10/10 | 10/10 | 10/10 | 10/10 |

匹配来源：

- 纯文本：exact 100 次、refuted 10 次；
- LaTeX：exact 70 次、CAS 30 次、refuted 10 次。

说明：真 LaTeX 模式把表达式写成 `\frac{}{}`、`\int_{}^{}`、`\sqrt{}`，因此有 30 次是“字符串不同但 CAS 判同”，不是文本碰巧相等。

### 2. CAS 自检

11 组全部 `verified`：

| 学生写法 | 期望 | 结果 |
|---|---|---|
| `(69-85)/4` | `-4` | verified |
| `1+6**2` | `37` | verified |
| `144/3` | `48` | verified |
| `\frac{1}{2}` | `0.5` | verified |
| `\frac{2}{4}` | `\frac{1}{2}` | verified |
| `2\sqrt{2}` | `\sqrt{8}` | verified |
| `\sqrt{2}` | `1.41421356237` | verified |
| `30\cdot 0.15+30\cdot 0.10+15\cdot 0.05` | `8.25` | verified |
| `\int_{1}^{4} |x'(t)| dt` | `∫₁⁴ |x′(t)| dt` | verified |
| `\frac{1}{4}\int_{0}^{4} C(t) dt` | `(1/4)∫₀⁴ C(t)dt` | verified |
| `\int_{2}^{\infty} e^{4-2x} dx` | `∫₂^∞ e^(4−2x)dx` | verified |

### 3. 直接吃 1.7B 原始输出

数据：`train/eval/private/frq_extract_10x4_20261116/results.jsonl`（SFT17 Q5，原抽取任务 40 条）。

| 指标 | 结果 |
|---|---:|
| 最终答案能解析 | 37/40 |
| 最终答案与官方答案 CAS 一致 | 20/40 |
| 答案五态与期望一致 | 29/40 |
| setup 五态与期望一致 | 11/40 |

分变体：

| 变体 | 最终解析 | 最终正确 | 答案五态一致 | setup 五态一致 |
|---|---:|---:|---:|---:|
| full | 9/10 | 7/10 | 7/10 | 5/10 |
| jump | 10/10 | 6/10 | 6/10 | 0/10 |
| wrong | 9/10 | 0/10 | 9/10 | 1/10 |
| subjective | 9/10 | 7/10 | 7/10 | 5/10 |

`wrong` 变体的“最终正确 0/10”是预期行为：这些输入本来就该判错，CAS 没有把它判成对。jump 的 setup 一致 0/10 不是解析器坏，而是模型在 jump 输入上仍在“解题”，没有按抽取契约只给最终答案。

## 失败样本

- `2026-Q5-D-full`：输出“学生已给出完整解答，直接输出结果即可”，没有答案，解析为 `None`；属于模型拒答/不执行。
- `2022-Q1-A-full`：输出在 `4.3 - ` 处截断，没有最终答案；解析器只能拿到最后一行残片，无法救回。
- `2024-Q2-A-full`：模型把 setup 抄成 `(x′(2)²+y′(2)²)`，丢了 `√`；CAS 明确判不等，setup 不通过。
- `2025-Q1-A-full`：模型把 setup 抄成 `(1/4)∫₀ C(t)dt`，丢了积分上限 `4`；CAS 判不等。
- `2024-Q5-A-full`：模型给 `5/6`，官方答案是 `37`；这是模型算错，不是解析问题。

## 限制

- 受控输入用的是已有 rubric 的表达式，不是真实学生手写/OCR 文本；OCR 噪声、断行、`\begin{aligned}` 嵌套还没压测。
- rubric v1 是每题 2 分的教学权重，不是官方 AP 分值；本轮只验证“五态/证书”一致性。
- `parse_latex` 不是完整 LaTeX 引擎；矩阵、分段函数、带单位的复杂表达式需要继续补。
- 原始输出测试里，setup 抽取依赖启发式扫块；模型自由发挥时无法保证找到 rubric 要求的证据。

## 下一步建议

1. **优先做约束解码**：用 GBNF/JSON Schema 强制输出 `{"steps":[{"text","expressions"}],"final_answer"}`，先让抽取成功率从 0/40 起来；确定性解析继续作为后验校验，不替代契约。
   - 已做：2026-11-16 接入 EngineKit GBNF，schema 最高 39/40、final 36/40，但 steps 仍只有 2/40；说明约束解码解决格式、不解决“复制学生步骤”。详见 `docs/评测/GBNF抽取-20261116.md`。
2. 若约束解码仍不稳，再做抽取 LoRA；训练目标就是短 JSON，不训练解题。
3. 用官方 scoring guide 校准 `maxPoints`，把 v1 的 2 分制换成真实 AP 分值。
4. 引擎侧把 `StepVerifier` 扩成 CAS 协议（数值/符号/积分），先接 Mac Python 服务，再决定是否下沉到端侧。

## 产物

- 脚本：`scripts/latex_cas_grader.py`、`scripts/latex_cas_raw_eval.py`
- 受控数据：`train/eval/private/frq_latex_cas_10x4_20261116/`
  - `inputs.json`、`report.json`、`summary.json`、`cas_selftest.json`
- 原始输出数据：`train/eval/private/frq_latex_cas_raw_20261116/`
  - `report.json`、`summary.json`
- 复跑：
  - `.venv/bin/python scripts/latex_cas_grader.py`
  - `.venv/bin/python scripts/latex_cas_raw_eval.py`