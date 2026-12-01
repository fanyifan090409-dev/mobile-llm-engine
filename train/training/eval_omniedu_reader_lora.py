#!/usr/bin/env python3
"""评测 OmniEdu reader LoRA：看图输出 student_final，和 val target 对拍。"""
import argparse
import json
import re
from pathlib import Path

import torch
from PIL import Image
from peft import PeftModel
from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration


def extract_json(text):
    if not text:
        return None
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


def nums(s):
    return re.findall(r"-?\d+(?:\.\d+)?", str(s or "").replace("−", "-").replace(",", "."))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="/home/ubuntu/llm-mobile/models/Omni-Edu-4B-BF16")
    ap.add_argument("--adapter", default="")
    ap.add_argument("--val", default="/dev/shm/omniedu_reader_20261127/val.jsonl")
    ap.add_argument("--root", default="/dev/shm/omniedu_reader_20261127")
    ap.add_argument("--out", default="/dev/shm/reader_eval.jsonl")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    processor = AutoProcessor.from_pretrained(args.model, trust_remote_code=True)
    model = Qwen3_5ForConditionalGeneration.from_pretrained(
        args.model, torch_dtype=torch.bfloat16, low_cpu_mem_usage=True, trust_remote_code=True
    )
    if args.adapter:
        model = PeftModel.from_pretrained(model, args.adapter)
    model.eval().to("cuda")

    rows = [json.loads(l) for l in Path(args.val).read_text(encoding="utf-8").splitlines() if l.strip()]
    if args.limit:
        rows = rows[:args.limit]
    out = []
    for r in rows:
        image = Image.open(Path(args.root) / r["image"]).convert("RGB")
        messages = [{"role": "user", "content": [
            {"type": "image", "image": image},
            {"type": "text", "text": r["prompt"]},
        ]}]
        text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inp = processor(text=text, images=[image], return_tensors="pt").to("cuda")
        with torch.no_grad():
            gen = model.generate(**inp, max_new_tokens=160, do_sample=False)
        new = gen[:, inp["input_ids"].shape[1]:]
        decoded = processor.tokenizer.batch_decode(new, skip_special_tokens=True)[0].strip()
        obj = extract_json(decoded) or {}
        pred = obj.get("student_final")
        target = json.loads(r["target"]).get("student_final")
        exact = pred == target
        num_ok = None
        if nums(target):
            num_ok = all(n in nums(pred) for n in nums(target)) if pred else False
        out.append({"id": r["id"], "target": target, "pred": pred,
                    "decoded": decoded, "exact": exact, "numeric_all": num_ok})
        print(r["id"], "exact=", exact, "num=", num_ok, "pred=", repr(pred), flush=True)
    Path(args.out).write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in out) + "\n", encoding="utf-8")
    print("summary", {"n": len(out), "exact": sum(1 for x in out if x["exact"]),
                      "numeric_all": sum(1 for x in out if x["numeric_all"] is True)})


if __name__ == "__main__":
    main()