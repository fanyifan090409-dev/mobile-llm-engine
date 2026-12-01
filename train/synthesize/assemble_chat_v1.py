#!/usr/bin/env python3
"""拼装闲聊 SFT：chat 主数据 + 工具/日期/数学回放，输出 train/val。"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
from collections import Counter
from pathlib import Path


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            try:
                rows.append(json.loads(line))
            except Exception:
                pass
    return rows


def messages_hash(messages: list[dict]) -> str:
    return hashlib.sha256(json.dumps(messages, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


def normalize(text: str) -> str:
    return re.sub(r"\s+", "", text.strip().lower())


def load_excludes(path: str) -> set[str]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {normalize(item["prompt"]) for item in data}


def sample(rows: list[dict], count: int, rng: random.Random) -> list[dict]:
    if count >= len(rows):
        return list(rows)
    return rng.sample(rows, count)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", choices=["0.6b", "1.7b", "0.6b-v2", "1.7b-v2"], required=True)
    parser.add_argument("--chat", default="data/synth_chat_v1/samples.jsonl")
    parser.add_argument("--out", required=True)
    parser.add_argument("--seed", type=int, default=20261201)
    parser.add_argument("--max-chat-chars", type=int, default=260)
    parser.add_argument("--exclude-prompts", default="train/eval/chat_prompts_20261201.json")
    args = parser.parse_args()
    rng = random.Random(args.seed)
    root = Path.cwd()
    excludes = load_excludes(args.exclude_prompts) if Path(args.exclude_prompts).exists() else set()
    size = "1.7b" if args.profile.startswith("1.7b") else "0.6b"
    is_v2 = args.profile.endswith("-v2")
    if is_v2 and size == "0.6b":
        args.max_chat_chars = min(args.max_chat_chars, 180)

    chat = [row for row in load_jsonl(root / args.chat)
            if len(row["messages"][-1]["content"]) <= args.max_chat_chars
            and not any(normalize(item.get("content", "")) in excludes
                        for item in row["messages"] if item.get("role") == "user")]
    excluded_chat = len(load_jsonl(root / args.chat)) - len(chat)
    rng.shuffle(chat)
    if is_v2:
        chat = chat[:1100 if size == "1.7b" else 900]

    replay = []
    base = load_jsonl(root / "data/train_sft3b/train.jsonl")
    by_cat = {}
    for row in base:
        by_cat.setdefault(row.get("category", "misc"), []).append(row)
    if is_v2:
        counts = ([("schedule", 300), ("translate", 250), ("message", 100), ("summarize", 100)]
                  if size == "1.7b" else
                  [("schedule", 250), ("translate", 250), ("message", 100), ("summarize", 100)])
        for category, count in counts:
            replay += sample(by_cat.get(category, []), count, rng)
        replay += sample(load_jsonl(root / "data/train_sft20c_worker/train.jsonl"), 300, rng)
        if size == "1.7b":
            replay += sample(load_jsonl(root / "data/train_sft27e_cas/train.jsonl"), 150, rng)
    elif size == "1.7b":
        for category, count in [("schedule", 150), ("message", 50),
                                ("summarize", 50), ("translate", 50)]:
            replay += sample(by_cat.get(category, []), count, rng)
        replay += sample(load_jsonl(root / "data/train_sft20c_worker/train.jsonl"), 250, rng)
        replay += sample(load_jsonl(root / "data/train_sft27e_cas/train.jsonl"), 150, rng)
    else:
        for category, count in [("schedule", 150), ("message", 50),
                                ("summarize", 50), ("translate", 50)]:
            replay += sample(by_cat.get(category, []), count, rng)
        replay += sample(load_jsonl(root / "data/train_sft20c_worker/train.jsonl"), 250, rng)

    rows, seen = [], set()
    for row in chat + replay:
        messages = row.get("messages") or []
        if len(messages) < 2:
            continue
        key = messages_hash(messages)
        if key in seen:
            continue
        seen.add(key)
        rows.append(row)
    rng.shuffle(rows)
    val_n = max(30, int(len(rows) * 0.05))
    val, train = rows[:val_n], rows[val_n:]

    out = root / args.out
    out.mkdir(parents=True, exist_ok=True)
    for name, subset in [("train.jsonl", train), ("val.jsonl", val)]:
        with (out / name).open("w", encoding="utf-8") as handle:
            for row in subset:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    stats = {
        "profile": args.profile,
        "chat_source": args.chat,
        "chat_kept": len(chat),
        "chat_dropped_or_excluded": excluded_chat,
        "replay": len(replay),
        "train": len(train),
        "val": len(val),
        "categories": dict(Counter(row.get("category", "replay") for row in rows)),
    }
    (out / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
