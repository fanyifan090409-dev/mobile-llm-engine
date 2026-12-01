#!/usr/bin/env python3
"""在 OmniEdu-4B BF16 上训练“看图抄最终答案”的 LoRA。

训练目标只有 student_final，不训练判分/错因。
数据行：{id, image, prompt, target}；image 相对 dataset root。
"""
import argparse
import json
import random
from pathlib import Path

import torch
from PIL import Image, ImageEnhance
from peft import LoraConfig, get_peft_model
from torch.utils.data import Dataset
from transformers import (
    AutoProcessor,
    Qwen3_5ForConditionalGeneration,
    Trainer,
    TrainingArguments,
)


class ReaderDataset(Dataset):
    def __init__(self, path, root, processor, limit=None, augment=False):
        self.rows = [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]
        if limit:
            self.rows = self.rows[:limit]
        self.root = Path(root)
        self.processor = processor
        self.tok = processor.tokenizer
        self.augment = augment

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, i):
        r = self.rows[i]
        image = Image.open(self.root / r["image"]).convert("RGB")
        if self.augment:
            # 轻度几何/光度扰动；不裁掉答案区域
            if random.random() < 0.8:
                image = image.rotate(random.uniform(-2.5, 2.5), resample=Image.BICUBIC, expand=False, fillcolor=(255, 255, 255))
            if random.random() < 0.5:
                image = ImageEnhance.Brightness(image).enhance(random.uniform(0.9, 1.1))
            if random.random() < 0.5:
                image = ImageEnhance.Contrast(image).enhance(random.uniform(0.9, 1.1))
        messages = [{"role": "user", "content": [
            {"type": "image", "image": image},
            {"type": "text", "text": r["prompt"]},
        ]}]
        prompt_text = self.processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        prompt = self.processor(text=prompt_text, images=[image], return_tensors="pt")
        answer = r["target"].strip() + self.tok.eos_token
        ans_ids = self.tok(answer, add_special_tokens=False, return_tensors="pt").input_ids
        input_ids = torch.cat([prompt["input_ids"], ans_ids], dim=1)
        attention = torch.ones_like(input_ids)
        labels = torch.full_like(input_ids, -100)
        labels[:, prompt["input_ids"].shape[1]:] = ans_ids
        out = {
            "input_ids": input_ids[0],
            "attention_mask": attention[0],
            "labels": labels[0],
            "pixel_values": prompt["pixel_values"],
            "image_grid_thw": prompt["image_grid_thw"],
        }
        if "mm_token_type_ids" in prompt:
            pad = torch.zeros((1, ans_ids.shape[1]), dtype=prompt["mm_token_type_ids"].dtype)
            out["mm_token_type_ids"] = torch.cat([prompt["mm_token_type_ids"], pad], dim=1)[0]
        return out


def collate(batch):
    out = {}
    for k in batch[0]:
        if k in ("pixel_values",):
            out[k] = torch.cat([b[k] for b in batch], dim=0)
        elif k == "image_grid_thw":
            out[k] = torch.cat([b[k] for b in batch], dim=0)
        else:
            out[k] = torch.stack([b[k] for b in batch], dim=0)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="/home/ubuntu/llm-mobile/models/Omni-Edu-4B-BF16")
    ap.add_argument("--train", default="/dev/shm/omniedu_reader_20261127/train.jsonl")
    ap.add_argument("--root", default="/dev/shm/omniedu_reader_20261127")
    ap.add_argument("--out", default="/home/ubuntu/llm-mobile/checkpoints/omniedu-reader-lora-20261127")
    ap.add_argument("--epochs", type=float, default=2)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--r", type=int, default=16)
    ap.add_argument("--alpha", type=int, default=32)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--max-steps", type=int, default=-1)
    ap.add_argument("--augment", action="store_true")
    args = ap.parse_args()

    processor = AutoProcessor.from_pretrained(args.model, trust_remote_code=True)
    processor.tokenizer.padding_side = "right"
    model = Qwen3_5ForConditionalGeneration.from_pretrained(
        args.model, torch_dtype=torch.bfloat16, low_cpu_mem_usage=True, trust_remote_code=True
    )
    model.config.use_cache = False
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.enable_input_require_grads()

    lora = LoraConfig(
        r=args.r, lora_alpha=args.alpha, lora_dropout=0.05, bias="none",
        task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    )
    model = get_peft_model(model, lora)
    model.print_trainable_parameters()

    ds = ReaderDataset(args.train, args.root, processor, limit=args.limit or None, augment=args.augment)
    targs = TrainingArguments(
        output_dir=args.out,
        per_device_train_batch_size=1,
        gradient_accumulation_steps=8,
        num_train_epochs=args.epochs,
        max_steps=args.max_steps,
        learning_rate=args.lr,
        warmup_steps=2,
        lr_scheduler_type="cosine",
        logging_steps=1,
        save_strategy="epoch" if args.max_steps < 0 else "no",
        save_total_limit=2,
        bf16=True,
        report_to="none",
        remove_unused_columns=False,
        dataloader_num_workers=0,
        gradient_checkpointing=True,
        optim="adamw_torch",
        max_grad_norm=1.0,
        ddp_find_unused_parameters=False,
    )
    trainer = Trainer(model=model, args=targs, train_dataset=ds, data_collator=collate)
    trainer.train()
    model.save_pretrained(args.out)
    processor.save_pretrained(args.out)
    print("saved", args.out)


if __name__ == "__main__":
    main()