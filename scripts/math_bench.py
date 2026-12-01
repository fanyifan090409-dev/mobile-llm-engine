#!/usr/bin/env python3
"""GSM8K 同题横评：原生 Qwen3 vs 我们的 SFT，统一 prompt / temperature 0 / 上限 512 token。

用法: python scripts/math_bench.py --n 40 [--models base0.6,sft0.6,sft1.7]
输出: docs/评测/数学横评-<日期>.md 与 .csv，逐题明细落 /tmp/math_bench_<model>.jsonl
"""
import argparse, json, os, re, subprocess, sys, time, signal
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.join(ROOT, 'tools/llama.cpp/build/bin/llama-server')
DATA = '/tmp/gsm8k_test.jsonl'
PORT = 18931

MODELS = {
    'base0.6': os.path.join(ROOT, 'train/nightly/work/orig-Q8_0.gguf'),
    'sft0.6':  os.path.join(ROOT, 'train/gguf/qwen3-0.6b-sft3b-20261026/qwen3-0.6b-sft3b-Q5_K_M.gguf'),
    'sft1.7':  os.path.join(ROOT, 'train/gguf/qwen3-1.7b-sft19-20261104/qwen3-1.7b-sft19-Q5_K_M.gguf'),
}

SYSTEM = '你是一个数学解题助手。先简要推导，最后一行只写“答案：<数字>”。'
NUM = re.compile(r'-?\d[\d,]*\.?\d*')


def load(n):
    items = []
    with open(DATA) as f:
        for line in f:
            d = json.loads(line)
            gold = d['answer'].split('####')[-1].strip().replace(',', '')
            items.append({'q': d['question'], 'gold': gold})
            if len(items) >= n:
                break
    return items


def start(model_path, log):
    proc = subprocess.Popen(
        [BIN, '-m', model_path, '--port', str(PORT), '-c', '4096', '-t', '6',
         '--jinja', '-ngl', '0', '--log-file', log],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(120):
        try:
            urllib.request.urlopen(f'http://127.0.0.1:{PORT}/health', timeout=2)
            return proc
        except Exception:
            time.sleep(1)
    raise RuntimeError('server did not start: ' + model_path)


def stop(proc):
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except Exception:
        pass
    time.sleep(2)


def ask(q):
    body = json.dumps({
        'messages': [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': q}],
        'temperature': 0, 'max_tokens': 512, 'top_p': 1,
        'chat_template_kwargs': {'enable_thinking': False},
    }).encode()
    req = urllib.request.Request(f'http://127.0.0.1:{PORT}/v1/chat/completions', data=body,
                                 headers={'Content-Type': 'application/json'})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=300) as r:
        d = json.load(r)
    return d['choices'][0]['message']['content'], time.time() - t0


def last_number(text):
    if '答案：' in text:
        seg = text.split('答案：')[-1]
        m = NUM.search(seg)
        if m:
            return m.group(0).replace(',', '')
    nums = NUM.findall(text)
    return nums[-1].replace(',', '') if nums else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--n', type=int, default=40)
    ap.add_argument('--models', default='base0.6,sft0.6,sft1.7')
    args = ap.parse_args()
    items = load(args.n)
    results = {}
    for name in args.models.split(','):
        path = MODELS[name]
        log = f'/tmp/llama_srv_{name}.log'
        print(f'== {name} ==', flush=True)
        proc = start(path, log)
        rows, ok, lat = [], 0, []
        try:
            for i, it in enumerate(items, 1):
                try:
                    out, dt = ask(it['q'])
                except Exception as e:
                    out, dt = f'ERROR {e}', 0
                pred = last_number(out)
                hit = pred is not None and abs(float(pred) - float(it['gold'])) < 1e-6
                ok += hit
                lat.append(dt)
                rows.append({'i': i, 'gold': it['gold'], 'pred': pred, 'hit': hit, 'sec': round(dt, 1), 'out': out[-600:]})
                if i % 10 == 0:
                    print(f'  {i}/{len(items)} acc={ok}/{i}', flush=True)
        finally:
            stop(proc)
        with open(f'/tmp/math_bench_{name}.jsonl', 'w') as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + '\n')
        results[name] = {'acc': ok, 'n': len(items), 'avg_sec': sum(lat) / max(1, len(lat))}
        print(f'== {name}: {ok}/{len(items)} avg {results[name]["avg_sec"]:.1f}s', flush=True)
    print('SUMMARY ' + json.dumps(results, ensure_ascii=False))


if __name__ == '__main__':
    main()
