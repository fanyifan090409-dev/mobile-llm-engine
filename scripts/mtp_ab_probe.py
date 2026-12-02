#!/usr/bin/env python3
"""010：Qwen3.5-2B MTP 基座 A/B（off vs draft-mtp）。

只做实验探针：不改 EngineKit 默认、不改模型目录。没有权重/运行时则输出 blocked。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL = ROOT / "train/gguf/qwen3.5-2b-mtp/Qwen3.5-2B-Q4_K_M.gguf"
DEFAULT_CLI = Path("/Users/fanyifan/Documents/Qoder/2026-10-23/90ee63b2/tools/llama.cpp/build-mtp/bin/llama-cli")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(4 * 1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def parse_stats(text: str) -> dict:
    prompt = re.search(r"Prompt:\s*([0-9.]+)\s*t/s", text)
    gen = re.search(r"Generation:\s*([0-9.]+)\s*t/s", text)
    return {"prompt_tps": float(prompt.group(1)) if prompt else 0.0,
            "decode_tps": float(gen.group(1)) if gen else 0.0}


def run_once(cli: Path, model: Path, prompt: str, max_tokens: int,
             mtp: bool, draft_max: int) -> dict:
    command = [str(cli), "-m", str(model), "-p", prompt,
               "-n", str(max_tokens), "-c", "4096", "-st",
               "--no-display-prompt", "--temp", "0", "-ngl", "99",
               "--chat-template-kwargs", '{"enable_thinking": false}']
    if mtp:
        command += ["--spec-type", "draft-mtp", "--spec-draft-n-max", str(draft_max)]
    started = time.time()
    result = subprocess.run(command, capture_output=True, text=True, timeout=600)
    elapsed = time.time() - started
    text = result.stdout + "\n" + result.stderr
    stats = parse_stats(text)
    answer = result.stdout
    if "> " + prompt in answer:
        answer = answer.rsplit("> " + prompt, 1)[-1]
    answer = answer.split("\n\nExiting")[0].strip()
    return {"mtp": mtp, "elapsed": elapsed, **stats,
            "returncode": result.returncode, "answer": answer,
            "error": text[-500:] if result.returncode != 0 else ""}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=str(DEFAULT_MODEL))
    parser.add_argument("--llama-cli", default=str(DEFAULT_CLI))
    parser.add_argument("--prompt", default="请用中文详细解释什么是动态规划，并举一个生活例子。")
    parser.add_argument("--max-tokens", type=int, default=192)
    parser.add_argument("--draft-max", type=int, default=6)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--out", default=str(ROOT / "train/eval/private/mtp_ab_20261202.json"))
    args = parser.parse_args()
    model, cli = Path(args.model), Path(args.llama_cli)
    payload = {
        "model": str(model), "cli": str(cli),
        "model_exists": model.exists(), "cli_exists": cli.exists(),
        "license": "Apache-2.0 (unsloth/Qwen3.5-2B-MTP-GGUF; upstream Qwen/Qwen3.5-2B)",
        "source": "https://www.modelscope.cn/models/unsloth/Qwen3.5-2B-MTP-GGUF",
        "runs": [],
        "blocked": None,
    }
    if model.exists():
        payload["model_sha256"] = sha256(model)
        payload["model_bytes"] = model.stat().st_size
        head = model.read_bytes()[:5_000_000]
        payload["nextn_metadata"] = b"nextn" in head
    if not model.exists():
        payload["blocked"] = "缺少 Qwen3.5-2B-MTP-Q4_K_M.gguf；不可分发验证未完成"
    elif not cli.exists():
        payload["blocked"] = f"缺少带 draft-mtp 的 llama-cli：{cli}"
    else:
        payload["model_sha256"] = sha256(model)
        payload["model_bytes"] = model.stat().st_size
        for mtp in (False, True):
            for _ in range(args.runs):
                payload["runs"].append(run_once(cli, model, args.prompt, args.max_tokens,
                                                mtp, args.draft_max))
    off = [r["decode_tps"] for r in payload["runs"] if not r["mtp"] and r["decode_tps"] > 0]
    on = [r["decode_tps"] for r in payload["runs"] if r["mtp"] and r["decode_tps"] > 0]
    if off and on:
        off.sort(); on.sort()
        payload["summary"] = {
            "off_p50": off[len(off) // 2], "on_p50": on[len(on) // 2],
            "off_max": off[-1], "on_max": on[-1],
            "p50_gain": on[len(on) // 2] / off[len(off) // 2] - 1,
            "outputs_equal": len({r["answer"] for r in payload["runs"] if r["returncode"] == 0}) <= 1,
        }
        payload["decision"] = "candidate" if payload["summary"]["p50_gain"] >= 0.20 else "kill"
    else:
        payload["decision"] = "blocked_or_negative"
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"blocked": payload["blocked"], "decision": payload.get("decision"),
                      "summary": payload.get("summary"), "out": str(out)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
