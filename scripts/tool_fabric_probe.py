#!/usr/bin/env python3
"""个人工具层最小探针：云端 ToolPlan → 本地校验/干跑 → 执行/证书。

用法：
  # 起 4B 服务（可选，测本机编译器）
  llama-server -m models/4b-eval/qwen3-4b-sft19-Q5_K_M.gguf --port 8143 -ngl 99 --jinja \
    --chat-template-kwargs '{"enable_thinking": false}' -c 4096
  python3 scripts/tool_fabric_probe.py --port 8143
"""
import argparse
import datetime as dt
import json
import os
import re
import subprocess
import time
import urllib.request
from fractions import Fraction

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAS_CLI = os.path.join(ROOT, "train/eval/cas_eval_cli.js")
BASE = dt.date(2026, 11, 16)  # 周一

MANIFEST = {
    "version": "1.0",
    "primitives": {
        "math.eval": {
            "description": "精确计算一个数学表达式，返回数值字符串",
            "args": {"expr": "string"},
            "returns": "string",
            "permissions": [],
        },
        "format.percent": {
            "description": "把已经是百分数的数值格式化为带 % 的字符串（如 17.5 -> 17.5%）",
            "args": {"value": "string|number"},
            "returns": "string",
            "permissions": [],
        },
        "date.next_weekday": {
            "description": "求下一个指定星期几的日期时间；weekday 周一起 1-7",
            "args": {"weekday": "int(1-7)", "time": "HH:mm"},
            "returns": "ISO8601",
            "permissions": [],
        },
        "reminder.create": {
            "description": "创建提醒事项（本地写入）",
            "args": {"content": "string", "remind_time": "ISO8601", "recurrence": "none|daily|weekly"},
            "returns": "id",
            "permissions": ["reminders.write"],
        },
    },
}

NEED = ("帮我做一个个人工具：输入本周总题数和错题数，算出错题率（百分比），"
        "并在每周五晚上 8 点提醒我整理错题。")

CLOUD_PLAN = {
    "name": "weekly_wrong_rate_reminder",
    "description": "计算错题率并在每周五 20:00 提醒整理错题",
    "version": 1,
    "inputs": {"total": "number", "wrong": "number"},
    "permissions": ["reminders.write"],
    "steps": [
        {"id": "rate", "primitive": "math.eval",
         "args": {"expr": "wrong / total * 100"}, "depends_on": ["total", "wrong"]},
        {"id": "next", "primitive": "date.next_weekday",
         "args": {"weekday": 5, "time": "20:00"}, "depends_on": []},
        {"id": "remind", "primitive": "reminder.create",
         "args": {"content": "本周错题率 {{rate}}%，记得整理错题",
                  "remind_time": "{{next}}", "recurrence": "weekly"},
         "depends_on": ["rate", "next"]},
    ],
    "tests": [{"inputs": {"total": 40, "wrong": 7}, "expect_rate": 17.5}],
}

BAD_PLAN = json.loads(json.dumps(CLOUD_PLAN))
BAD_PLAN["steps"][0]["primitive"] = "shell.exec"  # 不存在的原语
BAD_PLAN["permissions"] = []                       # 缺少 reminders.write


def interp(value, scope):
    if isinstance(value, str):
        for k, v in scope.items():
            value = value.replace("{{" + k + "}}", str(v))
    return value


def cas_eval(expr):
    p = subprocess.run(["node", CAS_CLI], input=json.dumps({"op": "eval", "expr": expr}),
                       capture_output=True, text=True, timeout=15)
    out = json.loads(p.stdout)
    if out.get("status") != "ok":
        raise ValueError(out.get("result", "CAS error"))
    return out["result"]


def next_weekday(weekday, hhmm, base=BASE):
    t = dt.datetime.strptime(hhmm, "%H:%M").time()
    delta = (weekday - base.isoweekday()) % 7
    if delta == 0:
        delta = 7  # 严格「下一个」
    return dt.datetime.combine(base + dt.timedelta(days=delta), t).isoformat()


def validate(plan, inputs, dry_run=True):
    errors, cert = [], []
    prims = MANIFEST["primitives"]
    if not isinstance(plan.get("steps"), list):
        return ["steps 不是数组"], cert
    for key in ("name", "version", "inputs", "permissions"):
        if key not in plan:
            errors.append(f"缺少字段 {key}")
    for k in (plan.get("inputs") or {}):
        if k not in inputs:
            errors.append(f"缺少输入 {k}")
    scope = dict(inputs)
    for step in plan["steps"]:
        sid, prim = step.get("id"), step.get("primitive")
        if not sid:
            errors.append("step 缺少 id")
            continue
        if prim not in prims:
            errors.append(f"{sid}: 未知原语 {prim}")
            continue
        for p in prims[prim].get("permissions", []):
            if p not in plan.get("permissions", []):
                errors.append(f"{sid}: 缺少权限 {p}")
        args = {k: interp(v, scope) for k, v in (step.get("args") or {}).items()}
        try:
            if prim == "math.eval":
                result = cas_eval(str(args["expr"]))
            elif prim == "format.percent":
                f = Fraction(str(args["value"]))
                val = float(f)
                txt = f"{val:.2f}".rstrip("0").rstrip(".")
                result = f"{txt}%"
            elif prim == "date.next_weekday":
                result = next_weekday(int(args["weekday"]), str(args["time"]))
            elif prim == "reminder.create":
                result = "dryrun_reminder_1" if dry_run else "created"
            else:
                result = None
            scope[sid] = result
            cert.append({"id": sid, "primitive": prim, "args": args,
                         "result": result, "status": "ok",
                         "verified": prim != "reminder.create"})
        except Exception as exc:
            errors.append(f"{sid}: {type(exc).__name__}: {exc}")
    return errors, cert


def run_tests(plan):
    out = []
    for t in plan.get("tests") or []:
        inp = t.get("input") or t.get("inputs") or {}
        exp = t.get("expected_error_rate", t.get("expect_rate"))
        _, cert = validate(plan, inp)
        rate = next((s["result"] for s in cert if s["primitive"] == "math.eval"), None)
        pct = next((s["result"] for s in cert if s["primitive"] == "format.percent"), None)
        ok = False
        if exp is not None:
            try:
                if pct is not None:
                    ok = pct.replace("%", "").strip() == str(exp).replace("%", "").strip()
                elif rate is not None:
                    ok = abs(float(Fraction(str(rate))) - float(str(exp).rstrip("%"))) < 1e-6
            except Exception:
                ok = False
        out.append({"input": inp, "expected": exp, "rate": rate, "ok": ok})
    return out


def ask_4b(port, need):
    system = ("你是工具编译器。只输出一个 JSON（ToolPlan），不要输出解释或 markdown。\n"
              "可用原语清单：\n" + json.dumps(MANIFEST, ensure_ascii=False) +
              "\n要求：steps 中每个对象含 id/primitive/args/depends_on；"
              "若要写提醒，顶层 permissions 必须含 reminders.write；"
              "输出 name/version/inputs/permissions/steps/tests。")
    req = {"model": "local", "messages": [{"role": "system", "content": system},
                                          {"role": "user", "content": need}],
           "temperature": 0, "max_tokens": 800,
           "chat_template_kwargs": {"enable_thinking": False}}
    t0 = time.time()
    with urllib.request.urlopen(urllib.request.Request(
            f"http://127.0.0.1:{port}/v1/chat/completions",
            data=json.dumps(req).encode(), headers={"Content-Type": "application/json"}),
            timeout=180) as r:
        txt = json.loads(r.read())["choices"][0]["message"].get("content") or ""
    return txt, time.time() - t0


def extract_json(text):
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    start = text.find("{")
    if start < 0:
        return None
    try:
        obj, _ = json.JSONDecoder().raw_decode(text[start:])
        return obj
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8143)
    ap.add_argument("--no-4b", action="store_true")
    ap.add_argument("--plan-file", default=None, help="Pro/云端生成的 ToolPlan JSON")
    args = ap.parse_args()

    plan = CLOUD_PLAN
    inputs = {"total": 40, "wrong": 7}
    if args.plan_file:
        plan = json.load(open(args.plan_file, encoding="utf-8"))
        print("cloud plan file:", args.plan_file)
        t0 = (plan.get("tests") or [{}])[0]
        inputs = t0.get("inputs") or t0.get("input") or inputs
    print("== 1. 云端计划（人工/大模型）")
    errs, cert = validate(plan, inputs)
    print("errors:", errs or "none")
    print(json.dumps(cert, ensure_ascii=False, indent=1))
    print("step results:", {s["id"]: s["result"] for s in cert})
    print("plan tests:", json.dumps(run_tests(plan), ensure_ascii=False))

    print("\n== 2. 坏计划（未知原语 + 缺权限）")
    bad_errs, _ = validate(BAD_PLAN, {"total": 40, "wrong": 7})
    print("errors:", bad_errs)

    if not args.no_4b:
        print("\n== 3. 4B 本机编译器（对照）")
        try:
            txt, secs = ask_4b(args.port, NEED)
            plan = extract_json(txt)
            print("raw:", txt[:300].replace("\n", " "))
            if plan is None:
                print("JSON 解析失败")
            else:
                e, c = validate(plan, {"total": 40, "wrong": 7})
                print("errors:", e or "none")
                print("steps:", [(s.get("id"), s.get("primitive")) for s in plan.get("steps", [])])
            print(f"耗时 {secs:.1f}s")
        except Exception as exc:
            print("4B 调用失败：", exc)


if __name__ == "__main__":
    main()