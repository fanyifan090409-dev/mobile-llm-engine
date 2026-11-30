#!/usr/bin/env python3
"""1.7B claim 对齐：文本步骤 -> 选证据编号或 NONE。"""
import argparse
import json
import re
import time
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

SYSTEM = ("你是证据对齐器，不是解题者。只判断学生步骤中哪一条最可能对应给定评分点；"
          "不要计算、不要判断对错、不要补步骤。只输出 JSON。")


def extract_json(text):
    match = re.search(r"\{.*\}", text or "", re.S)
    if not match:
        return {}
    try:
        return json.loads(match.group(0))
    except Exception:
        return {}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="/home/ubuntu/llm-mobile/models/Qwen3-1.7B")
    parser.add_argument("--requests", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--max-new-tokens", type=int, default=96)
    args = parser.parse_args()

    torch.set_num_threads(64)
    tokenizer = AutoTokenizer.from_pretrained(args.model, trust_remote_code=True)
    model = AutoModelForCausalLM.from_pretrained(
        args.model, torch_dtype=torch.float32, low_cpu_mem_usage=True, trust_remote_code=True
    ).eval()

    requests = [json.loads(line) for line in Path(args.requests).read_text(encoding="utf-8").splitlines()
                if line.strip()]
    results = []
    for index, request in enumerate(requests, start=1):
        started = time.time()
        messages = [{"role": "system", "content": SYSTEM},
                    {"role": "user", "content": request["prompt"]}]
        try:
            text = tokenizer.apply_chat_template(messages, tokenize=False,
                                                 add_generation_prompt=True,
                                                 enable_thinking=False)
        except TypeError:
            text = tokenizer.apply_chat_template(messages, tokenize=False,
                                                 add_generation_prompt=True)
        inputs = tokenizer(text, return_tensors="pt")
        with torch.no_grad():
            generated = model.generate(**inputs, max_new_tokens=args.max_new_tokens,
                                       do_sample=False)
        decoded = tokenizer.decode(generated[0][inputs["input_ids"].shape[1]:],
                                   skip_special_tokens=True).strip()
        obj = extract_json(decoded)
        results.append({"id": request["id"], "decoded": decoded,
                        "found": obj.get("found"),
                        "index": obj.get("index"),
                        "reason": obj.get("reason", ""),
                        "seconds": round(time.time() - started, 1)})
        print(f"[{index}/{len(requests)}] {request['id']} {results[-1]['seconds']}s "
              f"found={results[-1]['found']} index={results[-1]['index']}", flush=True)
    Path(args.out).write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in results) + "\n",
        encoding="utf-8")
    print(f"wrote {args.out}: {len(results)} rows")


if __name__ == "__main__":
    main()
