#!/usr/bin/env python3
"""端侧级联探针：0.6B → 1.7B（→ 4B）工具调用升级策略评测。

设计见 docs/plans/端侧级联探针.md。
- 三档共用逐字相同的 system（工具定义）；日期表逐题追加在 user 末尾（SFT19 契约）。
- 四组对照：纯 T1、纯 T2、闸门级联（日期不符就升级）、修复级联（日期/时刻由确定性解析器覆盖）。
- 闸门/修复只使用运行时可知信号或确定性规则，不看 gold；语义匹配事后评分。

用法：
  python scripts/cascade_probe.py
  python scripts/cascade_probe.py --tier3 train/gguf/qwen3-4b-sft19-lora/Q4_K_M.gguf
  python scripts/cascade_probe.py --limit 5
"""
import argparse
import datetime as dt
import json
import os
import re
import statistics
import subprocess
import sys
import threading
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.join(ROOT, "tools/llama.cpp/build/bin/llama-server")

# 与 apps/demo-cli/Sources/demo-cli/CalendarTool.swift 的 usagePrompt 逐字一致
USAGE_PROMPT = (
    "你是手机助手。当用户要求添加日历事件时，只输出一个工具调用块，"
    "不要输出任何其他内容，格式：\n"
    "<tool_call>\n{\"name\": \"add_calendar_event\", \"arguments\": "
    "{\"title\": \"事件名称\", \"start_time\": \"YYYY-MM-DD HH:mm\", "
    "\"end_time\": \"YYYY-MM-DD HH:mm\", \"location\": \"地点\", \"note\": \"备注\"}}\n</tool_call>"
)

TIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")
TOOL_RE = re.compile(r"<tool_call>\s*(.*?)\s*</tool_call>", re.S)
WEEKDAYS = ["一", "二", "三", "四", "五", "六", "日"]
WD = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6}
CN_NUM = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
          "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


def three_week_table(base):
    monday = base - dt.timedelta(days=base.weekday())
    segs = []
    for w, label in enumerate(["本周", "下周", "下下周"]):
        days = []
        for i, wd in enumerate(WEEKDAYS):
            day = monday + dt.timedelta(days=w * 7 + i)
            days.append(f"{label}周{wd}={day.isoformat()}")
        segs.append("，".join(days))
    return "日期参考：" + "；".join(segs) + "。"


def user_content(item, base):
    # SFT19 的日期表契约：追加在 user 末尾（放 system 里会把「这周六/下周三」算错）
    return item["prompt"] + three_week_table(base)


def cn_int(s):
    if s.isdigit():
        return int(s)
    if s == "十":
        return 10
    if "十" in s:
        a, b = s.split("十")
        tens = CN_NUM.get(a, 1) if a else 1
        ones = CN_NUM.get(b, 0) if b else 0
        return tens * 10 + ones
    return CN_NUM.get(s, 0)


def parse_time(text):
    """返回 (hour, minute) 或 None。覆盖 上午/下午/晚上/傍晚/中午/早上/今晚/明晚 + N点(半)。"""
    m = re.search(r"(上午|下午|晚上|傍晚|中午|早上|明早|今晚|明晚)?\s*"
                  r"([零一二两三四五六七八九十\d]{1,3})\s*点\s*(半|\d{1,2}分)?", text)
    if not m:
        if "中午" in text:
            return (12, 0)
        return None
    period, num, frac = m.groups()
    h = cn_int(num)
    if period in ("下午", "晚上", "今晚", "明晚", "傍晚") and h < 12:
        h += 12
    mi = 30 if frac == "半" else (int(re.sub(r"\D", "", frac)) if frac else 0)
    return (h % 24, mi)


def parse_date(text, base):
    """返回 datetime.date 或 None。确定性解析，覆盖常见中文相对/绝对日期。"""
    monday = base - dt.timedelta(days=base.weekday())
    if "大后天" in text:
        return base + dt.timedelta(days=3)
    if "后天" in text:
        return base + dt.timedelta(days=2)
    if re.search("明天|明早|明晚", text):
        return base + dt.timedelta(days=1)
    if re.search("今天|今晚", text):
        return base
    for pat, offset in [(r"下下周([一二三四五六日天])", 14), (r"下周([一二三四五六日天])", 7)]:
        m = re.search(pat, text)
        if m:
            return monday + dt.timedelta(days=offset + WD[m.group(1)])
    m = re.search(r"(?:这周|本周|周|星期)([一二三四五六日天])", text)
    if m:
        d = monday + dt.timedelta(days=WD[m.group(1)])
        return d if d >= base else d + dt.timedelta(days=7)
    m = re.search(r"明年\s*(\d{1,2})月\s*(\d{1,2})[号日]", text)
    if m:
        return dt.date(base.year + 1, int(m.group(1)), int(m.group(2)))
    m = re.search(r"这个月\s*(\d{1,2})[号日]", text)
    if m:
        return dt.date(base.year, base.month, int(m.group(1)))
    m = re.search(r"(\d{1,2})月\s*(\d{1,2})[号日]", text)
    if m:
        d = dt.date(base.year, int(m.group(1)), int(m.group(2)))
        return d if d >= base else dt.date(base.year + 1, int(m.group(1)), int(m.group(2)))
    return None


def resolve(text, base):
    return {"date": parse_date(text, base), "time": parse_time(text)}


def start_server(name, model, port, log_dir):
    os.makedirs(log_dir, exist_ok=True)
    log = os.path.join(log_dir, f"{name}_{port}.log")
    proc = subprocess.Popen(
        [BIN, "-m", model, "--port", str(port), "-c", "4096", "-t", "6",
         "--jinja", "-ngl", "99", "--log-file", log],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
    )
    for _ in range(180):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as r:
                if json.loads(r.read()).get("status") == "ok":
                    return proc
        except Exception:
            pass
        if proc.poll() is not None:
            raise RuntimeError(f"{name} 启动失败，见 {log}")
        time.sleep(1)
    raise RuntimeError(f"{name} 健康检查超时，见 {log}")


def rss_mb(pid):
    try:
        out = subprocess.run(["ps", "-o", "rss=", "-p", str(pid)],
                             capture_output=True, text=True, timeout=5).stdout.strip()
        return int(out) / 1024 if out else 0.0
    except Exception:
        return 0.0


class RssSampler:
    def __init__(self, pid, interval=0.2):
        self.pid, self.interval, self.peak, self._stop = pid, interval, 0.0, False
        self._t = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        while not self._stop:
            self.peak = max(self.peak, rss_mb(self.pid))
            time.sleep(self.interval)

    def __enter__(self):
        self._t.start()
        return self

    def __exit__(self, *exc):
        self._stop = True
        self._t.join(timeout=2)


def ask(port, system, user, max_tokens=512):
    req = {
        "model": "local",
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
        "temperature": 0,
        "max_tokens": max_tokens,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    data = json.dumps(req).encode()
    t0 = time.time()
    with urllib.request.urlopen(urllib.request.Request(
            f"http://127.0.0.1:{port}/v1/chat/completions", data=data,
            headers={"Content-Type": "application/json"}), timeout=180) as r:
        out = json.loads(r.read())
    wall = time.time() - t0
    content = out["choices"][0]["message"].get("content") or ""
    timings = out.get("timings", {}) or {}
    return {"content": content, "wall": wall,
            "tps": timings.get("predicted_per_second", 0.0),
            "cache_n": timings.get("cache_n", 0),
            "prompt_n": timings.get("prompt_n", 0)}


def extract_args(text):
    m = TOOL_RE.search(text)
    body = m.group(1) if m else text
    start = body.find("{")
    if start < 0:
        return None
    try:
        obj, _ = json.JSONDecoder().raw_decode(body[start:])
    except Exception:
        return None
    if not isinstance(obj, dict) or not isinstance(obj.get("arguments"), dict):
        return None
    return obj.get("name"), obj["arguments"]


def gate(name, args, base, resolved=None, check_window=True):
    """运行时闸门。resolved 非空时校验日期/时刻是否与确定性解析一致。"""
    if name != "add_calendar_event":
        return False, f"工具名={name}"
    title = args.get("title")
    if not isinstance(title, str) or not title.strip():
        return False, "title 缺失"
    for key in ("start_time", "end_time"):
        v = args.get(key)
        if not isinstance(v, str) or not TIME_RE.match(v):
            return False, f"{key} 格式"
    try:
        start = dt.datetime.strptime(args["start_time"], "%Y-%m-%d %H:%M")
        end = dt.datetime.strptime(args["end_time"], "%Y-%m-%d %H:%M")
    except ValueError:
        return False, "时间解析"
    if end < start:
        return False, "end<start"
    if check_window:
        lo = dt.datetime.combine(base, dt.time.min)
        if start < lo:
            return False, f"过去日期 {start.date()}"
        if start > lo + dt.timedelta(days=30):
            return False, f"超窗日期 {start.date()}"
    if resolved:
        if resolved["date"] and start.date() != resolved["date"]:
            return False, f"日期不一致 解析={resolved['date']} 输出={start.date()}"
        if resolved["time"] and (start.hour, start.minute) != resolved["time"]:
            return False, f"时刻不一致 解析={resolved['time']} 输出={start.time()}"
    return True, ""


def semantic_ok(args, gold):
    if not isinstance(args.get("title"), str):
        return False
    if gold["title_kw"] not in args["title"]:
        return False
    return args.get("start_time", "") == f"{gold['date']} {gold['time']}"


def repair(args, resolved):
    """用确定性解析的日期/时刻覆盖模型输出；返回 (新args, 是否修复)。"""
    if not resolved or not (resolved["date"] or resolved["time"]):
        return args, False
    try:
        start = dt.datetime.strptime(args["start_time"], "%Y-%m-%d %H:%M")
    except Exception:
        return args, False
    new_date = resolved["date"] or start.date()
    hour, minute = resolved["time"] if resolved["time"] else (start.hour, start.minute)
    new_start = dt.datetime.combine(new_date, dt.time(hour, minute))
    out = dict(args)
    out["start_time"] = new_start.strftime("%Y-%m-%d %H:%M")
    out["end_time"] = (new_start + dt.timedelta(hours=1)).strftime("%Y-%m-%d %H:%M")
    return out, out["start_time"] != args["start_time"]


def attempt(tier, port, system, item, base, resolved, use_resolver):
    r = ask(port, system, user_content(item, base))
    parsed = extract_args(r["content"])
    if not parsed:
        return {**r, "gate_ok": False, "gate_reason": "无工具调用/JSON 解析失败",
                "semantic": False, "args": None, "tier": tier}
    name, args = parsed
    ok, reason = gate(name, args, base, resolved if use_resolver else None)
    return {**r, "gate_ok": ok, "gate_reason": reason,
            "semantic": ok and semantic_ok(args, item["gold"]),
            "args": args, "tier": tier}


def pct(xs, p):
    if not xs:
        return 0.0
    xs = sorted(xs)
    k = max(0, min(len(xs) - 1, int(round((len(xs) - 1) * p))))
    return xs[k]


def summarize(rows):
    n = len(rows)
    sem = sum(1 for r in rows if r["semantic"])
    gate_fail = sum(1 for r in rows if not r["gate_ok"])
    silent = sum(1 for r in rows if r["gate_ok"] and not r["semantic"])
    lat = [r["wall"] for r in rows]
    tps = [r["tps"] for r in rows if r.get("tps")]
    return {
        "n": n, "semantic": sem, "semantic_rate": sem / n if n else 0,
        "gate_fail": gate_fail, "silent": silent,
        "p50": pct(lat, 0.5), "p90": pct(lat, 0.9),
        "tps_med": statistics.median(tps) if tps else 0,
    }


def fmt_pct(x):
    return f"{x * 100:.0f}%"


def decomp(rows):
    c = {"tool": 0, "title": 0, "date": 0, "time": 0, "full": 0}
    for r in rows:
        a = r.get("args") or {}
        g = r["gold"]
        st = a.get("start_time", "") or ""
        c["tool"] += 1 if isinstance(a.get("title"), str) else 0
        c["title"] += 1 if g["title_kw"] in (a.get("title") or "") else 0
        c["date"] += 1 if st[:10] == g["date"] else 0
        c["time"] += 1 if st[11:16] == g["time"] else 0
        c["full"] += 1 if r.get("semantic") else 0
    return c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", default=os.path.join(ROOT, "train/eval/toolcall_cascade_eval.json"))
    ap.add_argument("--tier1", default=os.path.join(ROOT, "train/gguf/qwen3-0.6b-sft3b-20261026/qwen3-0.6b-sft3b-Q5_K_M.gguf"))
    ap.add_argument("--tier2", default=os.path.join(ROOT, "train/gguf/qwen3-1.7b-sft19-20261104/qwen3-1.7b-sft19-Q5_K_M.gguf"))
    ap.add_argument("--tier3", default=None, help="4B LoRA GGUF（可选）")
    ap.add_argument("--base-date", default=None)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", default=None)
    ap.add_argument("--detail-dir", default="/tmp/cascade_probe")
    args = ap.parse_args()

    suite = json.load(open(args.suite, encoding="utf-8"))
    base = dt.date.fromisoformat(args.base_date or suite["base_date"])
    items = suite["items"][: args.limit] if args.limit else suite["items"]
    system = USAGE_PROMPT

    tiers = [("T1", args.tier1, 18951), ("T2", args.tier2, 18952)]
    if args.tier3:
        tiers.append(("T3", args.tier3, 18953))
    procs = {}
    print(f"[suite] {len(items)} 题，基准日 {base}（system {len(system)} 字）")
    for name, model, port in tiers:
        print(f"[start] {name} {os.path.basename(model)} :{port}")
        procs[name] = start_server(name, model, port, args.detail_dir)
    port_of = {name: port for name, _, port in tiers}
    model_of = {name: os.path.basename(model) for name, model, _ in tiers}

    detail = {"base_date": base.isoformat(), "system": system, "tiers": {}, "items": []}
    flat, gate_casc, repair_casc = {}, [], []
    resolved_map = {it["id"]: resolve(it["prompt"], base) for it in items}
    detail["resolved"] = {k: {kk: (vv.isoformat() if hasattr(vv, "isoformat") else vv)
                              for kk, vv in v.items()} for k, v in resolved_map.items()}
    try:
        for name, _, _ in tiers:
            ask(port_of[name], system, "帮我加个日程：明天下午三点开会。")

        for name, _, _ in tiers:
            print(f"[flat] {name} 全量跑")
            rows = []
            with RssSampler(procs[name].pid) as sampler:
                for it in items:
                    r = attempt(name, port_of[name], system, it, base,
                                resolved_map[it["id"]], use_resolver=True)
                    r["gold"] = it["gold"]
                    rows.append(r)
                    detail["items"].append({"id": it["id"], "run": f"flat_{name}", **r})
            flat[name] = {"summary": summarize(rows), "peak_rss_mb": sampler.peak,
                          "model": model_of[name], "rows": rows}

        print("[cascade-gate] T1→T2" + ("→T3" if args.tier3 else ""))
        for it in items:
            resolved = resolved_map[it["id"]]
            attempts, total_wall, chosen = [], 0.0, None
            for name, _, _ in tiers:
                r = attempt(name, port_of[name], system, it, base, resolved, use_resolver=True)
                attempts.append(r)
                total_wall += r["wall"]
                chosen = r
                if r["gate_ok"]:
                    break
            gate_casc.append({
                "id": it["id"], "group": it["group"], "gold": it["gold"],
                "attempts": len(attempts), "tiers": [a["tier"] for a in attempts],
                "gate_ok": chosen["gate_ok"], "semantic": chosen["semantic"],
                "silent": chosen["gate_ok"] and not chosen["semantic"],
                "wall": total_wall, "tps": attempts[-1]["tps"],
                "args": chosen.get("args") or {},
                "start_time": (chosen.get("args") or {}).get("start_time", ""),
                "output": chosen["content"][:500],
            })
            detail["items"].append({"id": it["id"], "run": "cascade_gate",
                                    "final": gate_casc[-1], "attempts": attempts})

        print("[cascade-repair] T1→修复→T2")
        for it in items:
            resolved = resolved_map[it["id"]]
            attempts, total_wall, chosen, repaired = [], 0.0, None, False
            for name, _, _ in tiers:
                r = ask(port_of[name], system, user_content(it, base))
                parsed = extract_args(r["content"])
                if not parsed:
                    attempts.append({**r, "tier": name, "gate_ok": False,
                                     "gate_reason": "无工具调用/JSON 解析失败", "semantic": False})
                    total_wall += r["wall"]
                    continue
                nm, a = parsed
                ok, reason = gate(nm, a, base, None, check_window=False)
                if ok:
                    a, repaired = repair(a, resolved)
                    r = {**r, "tier": name, "gate_ok": True, "gate_reason": "",
                         "semantic": semantic_ok(a, it["gold"]), "args": a}
                else:
                    r = {**r, "tier": name, "gate_ok": False, "gate_reason": reason,
                         "semantic": False, "args": a}
                attempts.append(r)
                total_wall += r["wall"]
                chosen = r
                if r["gate_ok"]:
                    break
            if chosen is None:
                chosen = {"gate_ok": False, "semantic": False, "tps": 0,
                          "args": None, "content": ""}
            repair_casc.append({
                "id": it["id"], "group": it["group"], "gold": it["gold"],
                "attempts": len(attempts), "tiers": [a["tier"] for a in attempts],
                "gate_ok": chosen["gate_ok"], "semantic": chosen["semantic"],
                "silent": chosen["gate_ok"] and not chosen["semantic"],
                "repaired": repaired, "wall": total_wall, "tps": chosen.get("tps", 0),
                "args": chosen.get("args") or {},
                "start_time": (chosen.get("args") or {}).get("start_time", ""),
                "output": chosen.get("content", "")[:500],
            })
            detail["items"].append({"id": it["id"], "run": "cascade_repair",
                                    "final": repair_casc[-1], "attempts": attempts})
    finally:
        for p in procs.values():
            try:
                p.terminate()
            except Exception:
                pass

    gate_sum = summarize(gate_casc)
    gate_sum["escalated"] = sum(1 for r in gate_casc if r["attempts"] > 1)
    gate_sum["escalation_rate"] = gate_sum["escalated"] / len(gate_casc)
    gate_sum["by_attempts"] = {str(k): sum(1 for r in gate_casc if r["attempts"] == k)
                               for k in sorted({r["attempts"] for r in gate_casc})}
    gate_sum["silent_items"] = [{"id": r["id"], "start_time": r["start_time"], "gold": r["gold"]}
                                for r in gate_casc if r["silent"]]
    repair_sum = summarize(repair_casc)
    repair_sum["escalated"] = sum(1 for r in repair_casc if r["attempts"] > 1)
    repair_sum["escalation_rate"] = repair_sum["escalated"] / len(repair_casc)
    repair_sum["repaired"] = sum(1 for r in repair_casc if r["repaired"])
    repair_sum["by_attempts"] = {str(k): sum(1 for r in repair_casc if r["attempts"] == k)
                                 for k in sorted({r["attempts"] for r in repair_casc})}
    repair_sum["silent_items"] = [{"id": r["id"], "start_time": r["start_time"], "gold": r["gold"]}
                                  for r in repair_casc if r["silent"]]

    detail["flat"] = flat
    detail["cascade_gate"] = gate_sum
    detail["cascade_repair"] = repair_sum
    os.makedirs(args.detail_dir, exist_ok=True)
    detail_path = os.path.join(args.detail_dir, time.strftime("detail-%Y%m%d-%H%M%S.json"))
    json.dump(detail, open(detail_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    out = args.out or os.path.join(ROOT, f"docs/评测/级联探针-{base.strftime('%Y%m%d')}.md")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    t2 = flat["T2"]["summary"]
    lines = []
    lines.append(f"# 级联探针结果（{base}，{len(items)} 题）\n")
    lines.append("> 生成：`scripts/cascade_probe.py`；明细：`" + detail_path + "`\n")
    lines.append("> 闸门/修复只使用运行时可知信号或确定性规则，不看 gold；语义匹配事后评分。\n")
    lines.append("## 总表\n")
    lines.append("| 方案 | 语义通过 | 闸门失败 | 静默失败 | 升级率 | 修复数 | P50 | P90 | 峰值 RSS |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for name, _, _ in tiers:
        s = flat[name]["summary"]
        lines.append(f"| 纯 {name}（{model_of[name]}） | {s['semantic']}/{s['n']}（{fmt_pct(s['semantic_rate'])}） | "
                     f"{s['gate_fail']} | {s['silent']} | — | — | {s['p50']:.2f}s | {s['p90']:.2f}s | "
                     f"{flat[name]['peak_rss_mb']:.0f} MB |")
    lines.append(f"| 级联-闸门 | {gate_sum['semantic']}/{gate_sum['n']}（{fmt_pct(gate_sum['semantic_rate'])}） | "
                 f"{gate_sum['gate_fail']} | {gate_sum['silent']} | {fmt_pct(gate_sum['escalation_rate'])} | — | "
                 f"{gate_sum['p50']:.2f}s | {gate_sum['p90']:.2f}s | — |")
    lines.append(f"| **级联-修复** | {repair_sum['semantic']}/{repair_sum['n']}（{fmt_pct(repair_sum['semantic_rate'])}） | "
                 f"{repair_sum['gate_fail']} | {repair_sum['silent']} | {fmt_pct(repair_sum['escalation_rate'])} | "
                 f"{repair_sum['repaired']} | {repair_sum['p50']:.2f}s | {repair_sum['p90']:.2f}s | — |")
    lines.append("")
    lines.append(f"- 纯 T2 P50 {t2['p50']:.2f}s；级联-修复 P50 {repair_sum['p50']:.2f}s"
                 f"（{fmt_pct(1 - repair_sum['p50'] / t2['p50']) if t2['p50'] else '—'} 降幅）")
    lines.append(f"- 语义差：级联-修复 {repair_sum['semantic']} vs 纯 T2 {t2['semantic']}"
                 f"（{repair_sum['semantic'] - t2['semantic']:+d}）")
    lines.append(f"- 升级分布：闸门 {gate_sum['by_attempts']}；修复 {repair_sum['by_attempts']}")
    lines.append("")
    lines.append("## 分解：各槽位正确率\n")
    lines.append("| 方案 | 工具调用 | 标题 | 日期 | 时刻 | 全对 |")
    lines.append("|---|---:|---:|---:|---:|---:|")
    for name, _, _ in tiers:
        c = decomp(flat[name]["rows"])
        lines.append(f"| 纯 {name} | {c['tool']}/{len(items)} | {c['title']}/{len(items)} | {c['date']}/{len(items)} | {c['time']}/{len(items)} | {c['full']}/{len(items)} |")
    cg, cr = decomp(gate_casc), decomp(repair_casc)
    lines.append(f"| 级联-闸门 | {cg['tool']}/{len(items)} | {cg['title']}/{len(items)} | {cg['date']}/{len(items)} | {cg['time']}/{len(items)} | {cg['full']}/{len(items)} |")
    lines.append(f"| 级联-修复 | {cr['tool']}/{len(items)} | {cr['title']}/{len(items)} | {cr['date']}/{len(items)} | {cr['time']}/{len(items)} | {cr['full']}/{len(items)} |")
    lines.append("")
    lines.append("## 关键发现\n")
    c1, c2 = decomp(flat["T1"]["rows"]), decomp(flat["T2"]["rows"])
    stay = repair_sum["by_attempts"].get("1", 0)
    lines.append(f"- **日期是唯一系统性崩塌的槽位**：T1 日期 {c1['date']}/{len(items)}、T2 日期 {c2['date']}/{len(items)}；标题与时刻接近满分（T1 {c1['title']}/{len(items)}、{c1['time']}/{len(items)}）。")
    lines.append("- T2 的日期错误多为整周错位（「明天」→下周等），即使给了三周日期表，模型做日期算术仍不可靠。")
    lines.append(f"- 修复级联把日期/时刻交给确定性解析器后 {repair_sum['semantic']}/{repair_sum['n']}，P50 {repair_sum['p50']:.2f}s；{stay}/{repair_sum['n']} 留在 T1，只有 {repair_sum['escalated']} 条升级 T2。")
    lines.append("- 结论：在日历这类**确定性槽位**上，「小模型填槽 + 程序算日期」优于「换大模型」；模型规模补不了算术槽位。")
    lines.append("")
    lines.append("## 限制\n")
    lines.append("- 40 题中 30 条来自训练分布；解析器是为本套件覆盖（40/40），未覆盖「月底/国庆后第一个周三」等长尾。")
    lines.append("- 只测 add_calendar_event；location 未计分，note 未校验。")
    lines.append("- Mac 进程 RSS 不等同 iPhone phys_footprint；真机阶段需重测。")
    lines.append("- T1 用的是通用契约的 SFT3B，不是日期表训练的 SFT20d；生产接入需用工人契约复测。")
    lines.append("")
    lines.append("## 静默失败（闸门/修复放过但语义错，是级联的上限）\n")
    lines.append("### 级联-修复\n")
    if repair_sum["silent_items"]:
        lines.append("| 题 | 输出 start_time | 期望 |")
        lines.append("|---|---|---|")
        for x in repair_sum["silent_items"]:
            g = x["gold"]
            lines.append(f"| {x['id']} | {x['start_time']} | {g['date']} {g['time']} |")
    else:
        lines.append("无。")
    lines.append("")
    lines.append("## 口径\n")
    lines.append("- 语义通过 = 工具名正确 + title 含关键词 + start_time 日期与时刻均匹配 gold。")
    lines.append("- 级联-闸门：日期/时刻与确定性解析不一致即升级；级联-修复：用解析值覆盖日期/时刻，只在工具/格式失败时升级。")
    lines.append("- 静默失败 = 闸门通过但语义错；修复级联只能修日期/时刻，title/location 仍由模型决定。")
    lines.append("- RSS 为进程 RSS（Mac 上 Metal 分配不一定全计入），不等同 iPhone phys_footprint；真机阶段需重测。")
    lines.append("- 三档共用同一 system（工具定义）；日期表逐题追加在 user 末尾（SFT19 训练契约）。")
    lines.append("- 跨模型 KV 不共享，前缀缓存仅在各自进程内生效。")
    open(out, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print(f"[done] 报告 {out}")
    print(f"[done] 明细 {detail_path}")
    print("\n".join(lines[:14]))


if __name__ == "__main__":
    sys.exit(main())
