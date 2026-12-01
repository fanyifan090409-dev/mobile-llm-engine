#!/usr/bin/env python3
"""端侧闲聊基线/回归：同一批问题跑多个 GGUF，统计字数、句数和一句话收尾率。"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHAT_SYSTEM = ("你是一个离线中文助手。回答日常问题时先直接回答，再用自然、具体的中文补充原因、"
               "例子或建议。默认说 2 到 5 句话，不要只写一句；不确定时直接说明不确定。")


def parse_answer(stdout: str, prompt: str) -> str:
    marker = "> " + prompt
    text = stdout.rsplit(marker, 1)[-1] if marker in stdout else stdout
    text = re.split(r"\n\n\[ Prompt:", text, maxsplit=1)[0]
    text = re.split(r"\n\nExiting\.\.\.", text, maxsplit=1)[0]
    return text.strip()


def metrics(answer: str) -> dict:
    sentences = len(re.findall(r"[。！？!?]", answer))
    return {"chars": len(answer), "sentences": sentences,
            "oneSentence": sentences <= 1}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", action="append", required=True,
                        help="name=path；可重复")
    parser.add_argument("--prompts", default=str(ROOT / "train/eval/chat_prompts_20261201.json"))
    parser.add_argument("--out", default=str(ROOT / "train/eval/private/chat_probe_20261201.json"))
    parser.add_argument("--max-tokens", type=int, default=384)
    parser.add_argument("--temp", type=float, default=0.7)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--llama-cli", default=str(ROOT / "tools/llama.cpp/build/bin/llama-cli"))
    parser.add_argument("--ngl", type=int, default=None)
    parser.add_argument("--enable-thinking", action="store_true")
    args = parser.parse_args()

    models = []
    for item in args.model:
        if "=" not in item:
            raise SystemExit(f"--model 需要 name=path：{item}")
        models.append(tuple(item.split("=", 1)))
    prompts = json.loads(Path(args.prompts).read_text(encoding="utf-8"))
    if args.limit:
        prompts = prompts[:args.limit]

    rows = []
    for name, model_path in models:
        for item in prompts:
            command = [
                args.llama_cli,
                "-m", model_path, "-sys", CHAT_SYSTEM, "-p", item["prompt"],
                "-n", str(args.max_tokens), "-c", "2048", "-st",
                "--no-display-prompt", "--temp", str(args.temp),
            ]
            if args.ngl is not None:
                command += ["-ngl", str(args.ngl)]
            if not args.enable_thinking:
                command += ["--chat-template-kwargs", '{"enable_thinking": false}']
            result = subprocess.run(command, capture_output=True, text=True, timeout=180)
            answer = parse_answer(result.stdout, item["prompt"])
            row = {"model": name, "modelPath": model_path, "id": item["id"],
                   "category": item["category"], "prompt": item["prompt"],
                   "answer": answer, **metrics(answer)}
            rows.append(row)
            print(f"[{name}] {item['id']} {row['chars']}字/{row['sentences']}句", flush=True)

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = {}
    for name, _ in models:
        subset = [row for row in rows if row["model"] == name]
        summary[name] = {
            "prompts": len(subset),
            "avgChars": round(statistics.mean(row["chars"] for row in subset), 1),
            "medianChars": statistics.median(row["chars"] for row in subset),
            "avgSentences": round(statistics.mean(row["sentences"] for row in subset), 2),
            "oneSentenceRate": round(sum(row["oneSentence"] for row in subset) / len(subset), 3),
        }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
