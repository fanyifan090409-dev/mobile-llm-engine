#!/usr/bin/env python3
"""真实 OCR 判分审计：官方答案 key vs 抽取 final/步骤证据。

输出四级证书：verified / partial / insufficientEvidence / needsReview。
这是 2 分审计（答案 1 + 证据 1），不是 AP 官方逐点分。
"""
import argparse
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
YEAR = {"2022", "2023", "2024", "2025", "2026"}
NUM = re.compile(r"-?\d+(?:\.\d+)?")
KEYWORDS = ["递增", "递减", "收敛", "发散", "高估", "低估", "是", "否", "弧长",
            "increasing", "decreasing", "converge", "diverge", "arc length"]


def norm(t):
    t = str(t or "").replace("−", "-").replace("–", "-")
    t = re.sub(r"(?<=\d),(?=\d)", ".", t)
    t = re.sub(r"(?<=\d)\s+(?=\d)", "", t)
    return t


def nums(t):
    out = []
    for n in NUM.findall(norm(t)):
        if n in YEAR or n in out:
            continue
        out.append(n)
    return out


def load_questions():
    out = {}
    for name in ("ap_calc_bc_frq_2022_2024.json", "ap_calc_bc_frq_2025_2026.json"):
        p = ROOT / "train/eval/private" / name
        if not p.exists():
            continue
        for q in json.loads(p.read_text(encoding="utf-8")).get("questions", []):
            for part in q.get("parts", []):
                out[(int(q["year"]), int(q["num"]), part.get("id", "").upper())] = {
                    "answer": part.get("answer", ""),
                    "points": part.get("points", []),
                }
    return out


def load_curated():
    p = ROOT / "train/eval/private/ocr_student_answers/official_keys_39.json"
    out = {}
    if not p.exists():
        return out
    for tid, key in json.loads(p.read_text(encoding="utf-8")).items():
        m = re.match(r"(\d{4})-Q(\d+)-.*-([A-D])$", tid)
        if not m:
            # sample 形式 2023-Q1-1A-A
            m = re.match(r"(\d{4})-Q(\d+)-[^-]+-([A-D])$", tid)
        if m:
            out[(int(m.group(1)), int(m.group(2)), m.group(3))] = key
    return out


def official_key(text):
    ns = nums(text)
    primary = None
    for n in ns:
        if "." in n or len(n) >= 3:
            primary = n
    if primary is None and ns:
        primary = ns[-1]
    kws = [k for k in KEYWORDS if k.lower() in str(text).lower()]
    return {"primary": primary, "numbers": ns, "keywords": kws}


def grade(official, final, steps, confidence, curated=None):
    key = official_key(official)
    key_source = "auto"
    if curated:
        key = {"primary": (curated.get("nums") or [None])[0],
               "numbers": curated.get("nums", []),
               "keywords": curated.get("kws", [])}
        key_source = "curated"
    f = norm(final)
    step_text = "\n".join(steps)
    final_ns = nums(f)
    primary = key["primary"]
    if primary:
        final_match = primary in final_ns
        evidence = primary in nums(step_text)
    else:
        kws = key["keywords"]
        final_match = bool(kws) and any(k.lower() in f.lower() for k in kws)
        evidence = bool(kws) and any(k.lower() in step_text.lower() for k in kws)
    # 自动 key 只有“多位小数/明确表达式”才允许 verified，避免整数误判
    strong_auto = bool(primary) and ("." in primary and len(primary.split(".")[-1]) >= 2)
    trusted = key_source == "curated" or strong_auto
    if final_match and evidence and trusted:
        cert = "verified"
    elif (final_match or evidence) and trusted:
        cert = "partial"
    elif evidence:
        cert = "partial" if final else "needsReview"
    elif final_match:
        cert = "needsReview"
    else:
        cert = "needsReview" if not final else "insufficientEvidence"
    if cert == "verified" and confidence in ("medium", "low"):
        cert = "partial"
    if not official:
        cert = "needsReview"
    return {
        "certificate": cert,
        "final_match": final_match,
        "evidence_present": evidence,
        "score": int(final_match) + int(evidence),
        "maxScore": 2,
        "official_primary": primary,
        "official_numbers": key["numbers"],
        "official_keywords": key["keywords"],
        "key_source": key_source,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", required=True)
    ap.add_argument("--meta", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    questions = load_questions()
    curated = load_curated()
    meta = json.loads(Path(args.meta).read_text(encoding="utf-8"))
    rows = []
    for line in Path(args.results).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        tid = r["task_id"]
        if tid not in meta:
            continue
        m = meta[tid]
        try:
            obj = json.loads(r["output"]) if r.get("output") else None
        except Exception:
            obj = None
        steps = [s.get("text", "") + " " + " ".join(s.get("expressions", []))
                 for s in (obj.get("steps", []) if isinstance(obj, dict) else [])]
        final = obj.get("final_answer") if isinstance(obj, dict) else None
        official = questions.get((int(m["year"]), int(m["number"]), m["part"]), {}).get("answer", "")
        res = grade(official, final, steps, m.get("final_confidence"),
                    curated.get((int(m["year"]), int(m["number"]), m["part"])))
        rows.append({"task_id": tid, "year": m["year"], "part": m["part"], "page": m["page"],
                     "final": final, "official_answer": official, "confidence": m.get("final_confidence"),
                     **res})
    Path(args.out).write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in rows) + "\n", encoding="utf-8")
    summary = Counter(x["certificate"] for x in rows)
    print(json.dumps({"tasks": len(rows), "certificates": dict(summary)}, ensure_ascii=False))


if __name__ == "__main__":
    main()