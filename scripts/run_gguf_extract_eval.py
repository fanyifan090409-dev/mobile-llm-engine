#!/usr/bin/env python3
"""用 llama.cpp（GGUF + GBNF）跑抽取任务，模拟端侧采样链。

每道题单独起一次 llama-cli（带 grammar），贪心解码；不依赖手机上跑。
输出 results.jsonl：task_id / output（原始 stdout 里截出的 JSON）。
"""
import argparse
import json
import re
import subprocess
import time
from pathlib import Path

CHAT = "<|im_start|>user\n{prompt}<|im_end|>\n<|im_start|>assistant\n"
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def extract_json(text):
    text = ANSI.sub("", text)
    decoder = json.JSONDecoder()
    # 从后往前找能解析出 steps 的对象，避开 CLI 回显的 prompt
    for m in reversed(list(re.finditer(r"\{", text))):
        try:
            obj, _ = decoder.raw_decode(text[m.start():])
        except Exception:
            continue
        if isinstance(obj, dict) and "steps" in obj:
            return obj
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--llama-cli", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--grammar", required=True)
    ap.add_argument("--tasks", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-new-tokens", type=int, default=512)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", default="", help="逗号分隔的 task id")
    ap.add_argument("--shard", default="", help="i/n 分片")
    ap.add_argument("--threads", type=int, default=8)
    args = ap.parse_args()

    tasks = json.loads(Path(args.tasks).read_text(encoding="utf-8"))
    if args.only:
        wanted = {x.strip() for x in args.only.split(",") if x.strip()}
        tasks = [t for t in tasks if t["id"] in wanted]
    if args.shard:
        i, n = [int(x) for x in args.shard.split("/")]
        tasks = [t for k, t in enumerate(tasks) if k % n == i]
    if args.limit:
        tasks = tasks[: args.limit]
    out_path = Path(args.out)
    failed = 0
    t0 = time.time()
    with out_path.open("w", encoding="utf-8") as fh:
        for i, task in enumerate(tasks):
            prompt = CHAT.format(prompt=task["prompt"])
            cmd = [
                args.llama_cli, "-m", args.model, "--no-jinja",
                "-p", prompt, "--grammar-file", args.grammar,
                "-n", str(args.max_new_tokens), "--temp", "0", "-t", str(args.threads),
                "--no-display-prompt", "--log-disable", "--no-warmup", "-st",
            ]
            proc = subprocess.run(
                cmd, capture_output=True, stdin=subprocess.DEVNULL
            )
            # 模型可能输出半个多字节字符（被 n_predict 截断），不能严格解码
            stdout = proc.stdout.decode("utf-8", errors="replace")
            obj = extract_json(stdout)
            if obj is None:
                failed += 1
                print(f"[{i + 1}] {task['id']} PARSE_FAIL rc={proc.returncode}", flush=True)
            else:
                print(
                    f"[{i + 1}] {task['id']} steps={len(obj.get('steps', []))} "
                    f"final={obj.get('final_answer')!r}",
                    flush=True,
                )
            fh.write(
                json.dumps(
                    {
                        "task_id": task["id"],
                        "output": json.dumps(obj, ensure_ascii=False) if obj else "",
                        "raw_tail": stdout[-1200:],
                        "rc": proc.returncode,
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
            fh.flush()
    dt = time.time() - t0
    print(f"done {len(tasks)} tasks, parse_fail={failed}, {dt:.1f}s -> {out_path}")


if __name__ == "__main__":
    main()