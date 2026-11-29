#!/usr/bin/env python3
"""4B 定点重读：按判分器的证据请求，从页面读出候选作答（不判对错）。

输入 requests.jsonl：{"id","image","prompt"}
输出 results.jsonl：{"id","decoded","candidates","seconds"}
"""
import argparse
import json
import re
import time
from pathlib import Path

import torch
from PIL import Image
from peft import PeftModel
from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration


def extract_json(text):
    if not text:
        return {}
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        return {}
    try:
        return json.loads(match.group(0))
    except Exception:
        return {}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="/home/ubuntu/llm-mobile/models/Omni-Edu-4B-BF16")
    parser.add_argument("--adapter", default="")
    parser.add_argument("--requests", required=True)
    parser.add_argument("--root", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--max-new-tokens", type=int, default=120)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--dtype", default="bfloat16")
    args = parser.parse_args()

    torch.set_num_threads(64)
    dtype = torch.bfloat16 if args.dtype == "bfloat16" else torch.float32
    processor = AutoProcessor.from_pretrained(args.model, trust_remote_code=True)
    model = Qwen3_5ForConditionalGeneration.from_pretrained(
        args.model, torch_dtype=dtype, low_cpu_mem_usage=True, trust_remote_code=True
    )
    if args.adapter:
        model = PeftModel.from_pretrained(model, args.adapter)
    model.eval().to(args.device)

    requests = [json.loads(line) for line in Path(args.requests).read_text(encoding="utf-8").splitlines()
                if line.strip()]
    results = []
    for index, request in enumerate(requests, start=1):
        started = time.time()
        image = Image.open(Path(args.root) / request["image"]).convert("RGB")
        messages = [{"role": "user", "content": [
            {"type": "image", "image": image},
            {"type": "text", "text": request["prompt"]},
        ]}]
        text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = processor(text=text, images=[image], return_tensors="pt").to(args.device)
        with torch.no_grad():
            generated = model.generate(**inputs, max_new_tokens=args.max_new_tokens, do_sample=False)
        new_tokens = generated[:, inputs["input_ids"].shape[1]:]
        decoded = processor.tokenizer.batch_decode(new_tokens, skip_special_tokens=True)[0].strip()
        obj = extract_json(decoded)
        candidates = obj.get("candidates") or []
        if isinstance(candidates, str):
            candidates = [candidates]
        results.append({"id": request["id"], "decoded": decoded,
                        "candidates": candidates,
                        "seconds": round(time.time() - started, 1)})
        print(f"[{index}/{len(requests)}] {request['id']} {results[-1]['seconds']}s "
              f"candidates={candidates}", flush=True)

    Path(args.out).write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in results) + "\n",
        encoding="utf-8")
    print(f"wrote {args.out}: {len(results)} rows")


if __name__ == "__main__":
    main()
