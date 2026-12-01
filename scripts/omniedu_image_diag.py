#!/usr/bin/env python3
"""OmniEdu-4B 页面图诊断对拍（一次性实验，不作为生产入口）。

读取 tasks.jsonl（每行含 image 相对路径与 prompt），把页面图以 data URL
发给 vLLM 的 OpenAI 兼容接口，落盘原始输出与解析后的 JSON。
"""
import argparse
import base64
import json
import re
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

JSON_BLOCK = re.compile(r"\{.*\}", re.S)


def extract_json(text):
    if not text:
        return None
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except Exception:
        m = JSON_BLOCK.search(text)
        if not m:
            return None
        try:
            return json.loads(m.group(0))
        except Exception:
            return None


def call_one(rec, base_url, model, max_tokens, root):
    image_path = root / rec["image"]
    mime = "image/png" if image_path.suffix.lower() == ".png" else "image/jpeg"
    b64 = base64.b64encode(image_path.read_bytes()).decode()
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "你是严格的 AP 微积分阅卷助教，只输出一个 JSON 对象。"},
            {"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                {"type": "text", "text": rec["prompt"]},
            ]},
        ],
        "temperature": 0,
        "top_p": 1,
        "max_tokens": max_tokens,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    req = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=300) as resp:
        data = json.load(resp)
    choice = data["choices"][0]
    content = choice["message"].get("content") or ""
    return {
        "task_id": rec["task_id"],
        "output": content,
        "parsed": extract_json(content),
        "finish_reason": choice.get("finish_reason"),
        "usage": data.get("usage"),
        "ms": int((time.time() - t0) * 1000),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", required=True)
    ap.add_argument("--root", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--base-url", default="http://127.0.0.1:8010/v1")
    ap.add_argument("--model", default="omniedu-4b")
    ap.add_argument("--max-tokens", type=int, default=640)
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args()

    root = Path(args.root)
    tasks = [json.loads(line) for line in Path(args.tasks).read_text(encoding="utf-8").splitlines() if line.strip()]
    out = Path(args.out)
    done = set()
    if out.exists():
        for line in out.read_text(encoding="utf-8").splitlines():
            if line.strip():
                done.add(json.loads(line)["task_id"])
    todo = [t for t in tasks if t["task_id"] not in done]
    print(f"tasks={len(tasks)} done={len(done)} todo={len(todo)}", flush=True)

    with out.open("a", encoding="utf-8") as f, ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(call_one, rec, args.base_url, args.model, args.max_tokens, root): rec for rec in todo}
        for i, fut in enumerate(as_completed(futures), 1):
            rec = futures[fut]
            try:
                row = fut.result()
            except Exception as e:
                row = {"task_id": rec["task_id"], "output": "", "parsed": None, "error": repr(e), "ms": 0}
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            print(f"[{i}/{len(todo)}] {row['task_id']} finish={row.get('finish_reason')} ms={row.get('ms')}", flush=True)


if __name__ == "__main__":
    main()