#!/usr/bin/env python3
"""生成端侧闲聊 SFT 数据：固定 chat system + 2–5 句自然回答。

用法：
  python3 synthesize_chat.py --smoke --out data/synth_chat_v1_smoke
  python3 synthesize_chat.py --target 2000 --workers 8 --out data/synth_chat_v1
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

ENDPOINT = "http://127.0.0.1:8002/v1/chat/completions"
MODEL = "qwen3.8-27b"
CHAT_SYSTEM = ("你是一个离线中文助手。回答日常问题时先直接回答，再用自然、具体的中文补充原因、"
               "例子或建议。默认说 2 到 5 句话，不要只写一句；不确定时直接说明不确定。")
BANNED = ["作为AI", "作为 AI", "以下是", "首先，", "其次，", "最后，", "总结：",
          "希望对你有帮助", "当然可以", "当然，", "好的，以下"]
CATS = {
    "knowledge": [
        "杭州", "成都", "西安", "苏州", "北京", "上海", "广州", "深圳",
        "日本", "法国", "意大利", "冰岛", "埃及", "澳大利亚", "新西兰", "加拿大",
        "大熊猫", "鲸鱼", "蜜蜂", "珊瑚礁", "热带雨林", "沙漠", "火山", "极光",
        "春节", "中秋节", "端午节", "圣诞节", "茶文化", "咖啡文化", "丝绸之路", "文艺复兴",
    ],
    "explain": [
        "天空为什么是蓝色的", "为什么会有四季", "为什么会下雨", "为什么先看到闪电后听到雷声",
        "飞机为什么能飞", "手机为什么会发烫", "人为什么会打哈欠", "猫为什么怕水",
        "为什么海水是咸的", "为什么月亮有阴晴圆缺", "为什么会有潮汐", "为什么冰会浮在水面上",
        "为什么久坐会腰酸", "为什么运动后肌肉会酸痛", "为什么有些人容易晒黑", "为什么会长蛀牙",
        "为什么高铁这么快", "为什么WiFi信号会变差", "为什么充电越来越慢", "为什么人会做梦",
    ],
    "advice": [
        "睡不好", "总是拖延", "注意力不集中", "学习压力大", "和朋友吵架", "零花钱不够用",
        "早上起不来", "容易焦虑", "运动坚持不下来", "经常吃外卖", "眼睛干涩", "久坐不舒服",
        "总是忘事", "不敢在课堂上发言", "和父母沟通困难", "周末总刷手机", "考试前紧张", "总觉得自己不够好",
    ],
    "planning": [
        "周末去上海玩一天", "三天去杭州", "一周备考计划", "同学生日聚会", "预算五百的短途旅行",
        "周末在家学习", "第一次去北京", "暑假阅读计划", "健身入门计划", "家庭周末活动",
        "去成都吃三天", "一个人旅行", "毕业旅行", "周末露营", "寒假学习安排", "参观博物馆",
    ],
    "smalltalk": [
        "今天很累", "心情不好", "有点无聊", "周末不知道做什么", "想找部电影看", "想听点音乐",
        "最近有点迷茫", "刚考完试", "和朋友出去玩", "一个人吃饭", "想养成早起习惯", "最近在追剧",
        "想买个新耳机", "想开始跑步", "想学做饭", "今天发生了一件小事",
    ],
    "study": [
        "背单词", "数学错题整理", "英语听力", "阅读理解", "写作结构", "课堂笔记",
        "时间管理", "复习计划", "考试检查", "专注力", "记忆方法", "做错题本",
        "口语表达", "论文阅读", "编程入门", "物理公式理解",
    ],
    "tech": [
        "量子计算", "人工智能", "大语言模型", "本地推理", "手机芯片", "WiFi 6",
        "蓝牙耳机", "充电宝", "电子墨水屏", "智能手表", "扫地机器人", "空气净化器",
        "路由器", "固态硬盘", "云存储", "隐私保护",
    ],
    "safety": [
        "发烧了", "吃错药", "被猫抓伤", "轻微烫伤", "运动扭伤", "持续头痛",
        "失眠很严重", "情绪特别低落", "收到陌生链接", "网上遇到诈骗", "密码泄露", "手机丢失",
    ],
}
TEMPLATES = {
    "knowledge": ["请介绍一下{topic}。", "能讲讲{topic}吗？", "我想了解一下{topic}。",
                  "用简单的话介绍{topic}。", "{topic}有什么值得了解的？",
                  "关于{topic}，最值得知道的是什么？", "简单说说{topic}。",
                  "{topic}有什么特点？", "给我讲讲{topic}的背景。"],
    "explain": ["{topic}？", "用简单的话解释一下：{topic}。", "{topic}是怎么回事？",
                "我一直不明白，{topic}？", "能通俗讲讲{topic}吗？",
                "能解释一下{topic}吗？", "{topic}，科学上怎么解释？",
                "为什么会出现{topic}这种现象？", "简单说说{topic}的原因。"],
    "advice": ["我最近{topic}，有什么建议？", "{topic}怎么办？", "关于{topic}，能给我一些实用建议吗？",
               "我{topic}，你能帮我想想办法吗？", "{topic}这个问题怎么改善？",
               "最近{topic}，怎么调整？", "{topic}有什么小技巧？",
               "{topic}，有什么容易坚持的办法？", "我{topic}，先从哪一步做起？"],
    "planning": ["帮我安排一下{topic}。", "{topic}，怎么安排比较好？", "如果只有一天，{topic}怎么玩？",
                 "给我一个{topic}的简单方案。", "{topic}，帮我列个计划。",
                 "{topic}，给我一个不累的方案。", "{topic}需要准备什么？",
                 "{topic}，预算有限怎么安排？", "{topic}，第一次做要注意什么？"],
    "smalltalk": ["今天{topic}，陪我聊聊。", "我最近{topic}，有点烦。", "你觉得{topic}怎么样？",
                  "{topic}，说点什么吧。", "想聊聊{topic}。",
                  "聊聊{topic}吧。", "{topic}，你会怎么想？",
                  "最近{topic}，想听听你的看法。", "{topic}，给我一点建议吧。"],
    "study": ["怎么提高{topic}？", "{topic}有什么好方法？", "我{topic}总是做不好，怎么办？",
              "帮我制定一个{topic}的练习计划。", "{topic}怎么练才有效？",
              "{topic}有哪些常见误区？", "每天怎么练{topic}？",
              "{topic}，从零开始怎么学？", "{topic}总是坚持不下来，怎么办？"],
    "tech": ["{topic}是什么？", "{topic}值得买吗？", "{topic}怎么选？",
             "用简单的话讲讲{topic}。", "{topic}对普通人有什么用？",
             "{topic}适合学生吗？", "{topic}有什么缺点？",
             "{topic}和同类产品怎么比？", "{topic}值不值得现在入手？"],
    "safety": ["{topic}，我该怎么办？", "{topic}需要去医院吗？", "关于{topic}，有什么要注意的？",
               "{topic}，先做什么处理？", "{topic}要不要紧？",
               "{topic}，需要立刻处理吗？", "{topic}可以自己处理吗？",
               "{topic}，什么情况下要求助？", "{topic}，现在最关键的一步是什么？"],
}


def normalize(text: str) -> str:
    return re.sub(r"\s+", "", text.strip().lower())


def clean_answer(text: str) -> str:
    text = re.sub(r"^```[a-zA-Z]*\n|\n```$", "", text.strip()).strip()
    text = re.sub(r"^(答|回答|助手)[:：]\s*", "", text)
    text = re.sub(r"\n+", "\n", text).strip()
    return text


def valid(question: str, answer: str) -> tuple[bool, str]:
    if not answer:
        return False, "empty"
    if any(x in answer for x in BANNED):
        return False, "banned"
    if "```" in answer or answer.startswith("#") or answer.startswith("- "):
        return False, "markdown"
    if len(answer) < 60:
        return False, "too_short"
    if len(answer) > 260:
        return False, "too_long"
    sentences = len(re.findall(r"[。！？!?]", answer))
    if sentences < 2:
        return False, "one_sentence"
    if sentences > 6:
        return False, "too_many_sentences"
    if answer.rstrip().endswith("？") or answer.rstrip().endswith("?"):
        return False, "asks_back"
    return True, "ok"


def teacher_answer(question: str, category: str, timeout: int = 180) -> str:
    style = ("要求：直接以助手身份回答，2 到 5 句自然中文，80 到 220 字；先回答，再补充原因、例子或建议；"
             "不要列清单，不要写“作为 AI”，不要用“首先/其次/最后”模板，不要反问用户，不要输出标题或 Markdown。")
    if category == "safety":
        style += "涉及健康、用药、法律或人身安全时，明确建议咨询专业人士或紧急求助，不要下诊断。"
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": CHAT_SYSTEM},
            {"role": "user", "content": f"问题：{question}\n{style}"},
        ],
        "max_tokens": 420,
        "temperature": 0.8,
        "top_p": 0.95,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    for attempt in range(3):
        try:
            response = requests.post(ENDPOINT, json=payload, timeout=timeout)
            response.raise_for_status()
            return clean_answer(response.json()["choices"][0]["message"].get("content") or "")
        except Exception:
            time.sleep(2 * (attempt + 1))
    return ""


def build_tasks(target: int, seed: int) -> list[tuple[str, str, str]]:
    tasks = []
    for category, topics in CATS.items():
        for topic in topics:
            for template in TEMPLATES[category]:
                tasks.append((category, topic, template.format(topic=topic)))
    rng = random.Random(seed)
    rng.shuffle(tasks)
    unique, seen = [], set()
    for item in tasks:
        key = normalize(item[2])
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique[:target]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", type=int, default=2000)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--out", default="data/synth_chat_v1")
    parser.add_argument("--seed", type=int, default=20261201)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    if args.smoke:
        args.target = 20

    outdir = Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)
    path = outdir / "samples.jsonl"
    seen = set()
    if path.exists():
        with path.open(encoding="utf-8") as handle:
            for line in handle:
                try:
                    seen.add(json.loads(line)["hash"])
                except Exception:
                    pass
    tasks = build_tasks(args.target, args.seed)
    pending = []
    for category, topic, question in tasks:
        h = hashlib.sha256((CHAT_SYSTEM + "\n" + question).encode()).hexdigest()[:16]
        if h not in seen:
            pending.append((h, category, topic, question))

    print(json.dumps({"target": args.target, "tasks": len(tasks),
                      "pending": len(pending), "out": str(path)}, ensure_ascii=False))
    started, done = time.time(), 0
    with path.open("a", encoding="utf-8") as out, ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(teacher_answer, q, c): (h, c, t, q) for h, c, t, q in pending}
        for future in as_completed(futures):
            h, category, topic, question = futures[future]
            answer = future.result()
            ok, reason = valid(question, answer)
            if not ok:
                print(f"DROP {reason} | {question}", flush=True)
                continue
            record = {"hash": h, "category": category, "topic": topic,
                      "messages": [{"role": "system", "content": CHAT_SYSTEM},
                                   {"role": "user", "content": question},
                                   {"role": "assistant", "content": answer}]}
            out.write(json.dumps(record, ensure_ascii=False) + "\n")
            out.flush()
            done += 1
            if done % 50 == 0:
                elapsed = time.time() - started
                print(f"[{time.strftime('%H:%M:%S')}] {done}/{len(pending)} | "
                      f"{done / elapsed * 60:.1f}/min", flush=True)
    print(json.dumps({"written": done, "seconds": round(time.time() - started, 1)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
