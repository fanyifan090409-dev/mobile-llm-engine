#!/usr/bin/env python3
"""用训练后的 HF 模型跑 FRQ 抽取任务（不依赖 llama.cpp/手机）。

输入 tasks.json（frq_extract_bench.py 产物），输出 results.jsonl。
仅用于训练后快速验收；正式端侧验收仍走 GGUF + iPhone。
"""
import argparse
import json
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--tokenizer", default="models/Qwen3-1.7B")
    ap.add_argument("--tasks", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-new-tokens", type=int, default=640)
    args = ap.parse_args()

    tasks = json.loads(Path(args.tasks).read_text(encoding="utf-8"))
    tok = AutoTokenizer.from_pretrained(args.tokenizer)
    model = AutoModelForCausalLM.from_pretrained(
        args.model, dtype=torch.bfloat16, attn_implementation="sdpa", device_map="cuda:0")
    model.eval()

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    with torch.inference_mode():
        for i, task in enumerate(tasks):
            messages = [{"role": "user", "content": task["prompt"]}]
            inputs = tok.apply_chat_template(
                messages, add_generation_prompt=True, tokenize=True,
                enable_thinking=False, return_tensors="pt").to("cuda:0")
            prompt_len = inputs["input_ids"].shape[1]
            generated = model.generate(
                **inputs, max_new_tokens=args.max_new_tokens,
                do_sample=False, eos_token_id=tok.eos_token_id,
                pad_token_id=tok.pad_token_id or tok.eos_token_id)
            text = tok.decode(generated[0][prompt_len:], skip_special_tokens=True)
            rows.append({"task_id": task["id"], "output": text})
            if (i + 1) % 5 == 0 or i + 1 == len(tasks):
                print(f"{i + 1}/{len(tasks)}", flush=True)

    out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    print(f"wrote {len(rows)} -> {out}")


if __name__ == "__main__":
    main()