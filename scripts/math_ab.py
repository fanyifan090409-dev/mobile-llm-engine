#!/usr/bin/env python3
"""中文 AP 数学横评：math_eval.json 子集（每类前 N 题），原生 vs SFT 同题同 prompt。
输出 outputs.json 供 train/eval/score_math_eval.py 判分。
"""
import argparse, json, os, signal, subprocess, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.join(ROOT, 'tools/llama.cpp/build/bin/llama-server')
PORT = 18932
EVAL = os.path.join(ROOT, 'train/eval/math_eval.json')
PROMPT = (
    "请解答下面这道题。严格按以下格式输出：\n"
    "【思路】先用 2-4 句说明解题规划；\n"
    "【解答】分步编号写出详细步骤；\n"
    "【答案】只写最终结果（数值或表达式），不要解释。\n"
    "题目：\n{problem}"
)
MODELS = {
    'base0.6': os.path.join(ROOT, 'train/nightly/work/orig-Q8_0.gguf'),
    'sft0.6':  os.path.join(ROOT, 'train/gguf/qwen3-0.6b-sft3b-20261026/qwen3-0.6b-sft3b-Q5_K_M.gguf'),
    'sft1.7':  os.path.join(ROOT, 'train/gguf/qwen3-1.7b-sft19-20261104/qwen3-1.7b-sft19-Q5_K_M.gguf'),
    'sft4b':   os.path.join(ROOT, 'models/4b-eval/qwen3-4b-sft19-Q5_K_M.gguf'),
    'base4b':  os.path.join(ROOT, 'models/4b-eval/qwen3-4b-base-Q4_K_M.gguf'),
}


def pick(per_cat, eval_path=EVAL):
    cases = json.load(open(eval_path, encoding='utf-8'))
    by = {}
    for c in cases:
        by.setdefault(c['category'], []).append(c)
    out = []
    for cat, lst in by.items():
        out += lst[:per_cat]
    return out


def start(path, log, ngl=0):
    p = subprocess.Popen([BIN, '-m', path, '--port', str(PORT), '-c', '4096', '-t', '6',
                          '--jinja', '-ngl', str(ngl), '--log-file', log],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(180):
        try:
            urllib.request.urlopen(f'http://127.0.0.1:{PORT}/health', timeout=2)
            return p
        except Exception:
            time.sleep(1)
    raise RuntimeError('server start failed')


def stop(p):
    try:
        os.killpg(os.getpgid(p.pid), signal.SIGTERM)
    except Exception:
        pass
    time.sleep(2)


def chat(q, max_tokens=512):
    body = json.dumps({'messages': [{'role': 'user', 'content': q}], 'temperature': 0,
                       'max_tokens': max_tokens, 'chat_template_kwargs': {'enable_thinking': False}}).encode()
    req = urllib.request.Request(f'http://127.0.0.1:{PORT}/v1/chat/completions', data=body,
                                 headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.load(r)['choices'][0]['message'].get('content') or ''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--models', default='base0.6,sft0.6,sft1.7')
    ap.add_argument('--per-cat', type=int, default=10)
    ap.add_argument('--ngl', type=int, default=0, help='GPU 层数（Mac Metal 用 99）')
    ap.add_argument('--eval', default=EVAL, help='题库 JSON')
    ap.add_argument('--tag', default='', help='输出目录前缀（/tmp/math_ab_<tag>_<model>）')
    ap.add_argument('--max-tokens', type=int, default=512)
    args = ap.parse_args()
    cases = pick(args.per_cat, args.eval)
    print('cases', len(cases), flush=True)
    for name in args.models.split(','):
        proc = start(MODELS[name], f'/tmp/llama_srv_{name}_math.log', ngl=args.ngl)
        res = []
        try:
            for i, c in enumerate(cases, 1):
                t0 = time.time()
                try:
                    text = chat(PROMPT.format(problem=c['problem']), max_tokens=args.max_tokens)
                except Exception as e:
                    text = f'__ERROR__ {e}'
                res.append({'id': c['id'], 'category': c['category'], 'problem': c['problem'],
                            'answer_type': c['answer_type'], 'output': text})
                print(f'  {name} {i}/{len(cases)} {time.time()-t0:.1f}s', flush=True)
        finally:
            stop(proc)
        outdir = f'/tmp/math_ab_{args.tag + "_" if args.tag else ""}{name}'
        os.makedirs(outdir, exist_ok=True)
        json.dump({'model': os.path.basename(MODELS[name]), 'results': res},
                  open(os.path.join(outdir, 'outputs.json'), 'w'), ensure_ascii=False, indent=1)
        print('saved', outdir, flush=True)


if __name__ == '__main__':
    main()
