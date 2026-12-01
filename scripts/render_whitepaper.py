#!/usr/bin/env python3
"""把白皮书 Markdown 转成可打印 HTML（轻量、无第三方依赖）。"""
from __future__ import annotations

import html
import re
import sys
from pathlib import Path


def inline(text: str) -> str:
    text = html.escape(text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', text)
    return text


def parse_table(lines: list[str]) -> str:
    rows = []
    for line in lines:
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        rows.append(cells)
    if len(rows) >= 2:
        rows = rows[2:]
    head, body = rows[0], rows[1:]
    output = ["<table><thead><tr>"]
    output += [f"<th>{inline(cell)}</th>" for cell in head]
    output.append("</tr></thead><tbody>")
    for row in body:
        output.append("<tr>")
        output += [f"<td>{inline(cell)}</td>" for cell in row]
        output.append("</tr>")
    output.append("</tbody></table>")
    return "".join(output)


def convert(markdown: str) -> str:
    lines = markdown.splitlines()
    output: list[str] = []
    paragraph: list[str] = []
    index = 0

    def flush_paragraph() -> None:
        nonlocal paragraph
        if paragraph:
            output.append(f"<p>{inline(' '.join(paragraph))}</p>")
            paragraph = []

    while index < len(lines):
        line = lines[index]
        stripped = line.strip()
        if not stripped:
            flush_paragraph()
            index += 1
            continue
        if stripped.startswith("```"):
            flush_paragraph()
            code = []
            index += 1
            while index < len(lines) and not lines[index].strip().startswith("```"):
                code.append(lines[index])
                index += 1
            output.append("<pre><code>" + html.escape("\n".join(code)) + "</code></pre>")
            index += 1
            continue
        if stripped.startswith("|") and index + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|$", lines[index + 1].strip()):
            flush_paragraph()
            table_lines = [line]
            index += 1
            while index < len(lines) and lines[index].strip().startswith("|"):
                table_lines.append(lines[index])
                index += 1
            output.append(parse_table(table_lines))
            continue
        if stripped.startswith("#"):
            flush_paragraph()
            level = len(stripped) - len(stripped.lstrip("#"))
            output.append(f"<h{level}>{inline(stripped[level:].strip())}</h{level}>")
            index += 1
            continue
        if stripped == "---":
            flush_paragraph()
            output.append("<hr>")
            index += 1
            continue
        if stripped.startswith(">"):
            flush_paragraph()
            output.append(f"<blockquote>{inline(stripped[1:].strip())}</blockquote>")
            index += 1
            continue
        if stripped.startswith("- "):
            flush_paragraph()
            items = []
            while index < len(lines) and lines[index].strip().startswith("- "):
                items.append(inline(lines[index].strip()[2:]))
                index += 1
            output.append("<ul>" + "".join(f"<li>{item}</li>" for item in items) + "</ul>")
            continue
        match = re.match(r"^\d+\.\s+(.*)$", stripped)
        if match:
            flush_paragraph()
            items = []
            while index < len(lines):
                match = re.match(r"^\d+\.\s+(.*)$", lines[index].strip())
                if not match:
                    break
                items.append(inline(match.group(1)))
                index += 1
            output.append("<ol>" + "".join(f"<li>{item}</li>" for item in items) + "</ol>")
            continue
        paragraph.append(stripped)
        index += 1
    flush_paragraph()
    return "\n".join(output)


def main() -> int:
    source = Path(sys.argv[1])
    target = Path(sys.argv[2])
    markdown = source.read_text(encoding="utf-8")
    body = convert(markdown)
    title = "垂直领域联合优化技术白皮书"
    page = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
:root{{--ink:#17181a;--muted:#666a70;--line:#d9dce1;--accent:#1f5f8b;--bg:#f6f7f8;--paper:#fff}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--ink);
font:16px/1.8 -apple-system,BlinkMacSystemFont,"PingFang SC","Songti SC",serif}}
.page{{max-width:860px;margin:0 auto;background:var(--paper);padding:64px 72px 90px;
box-shadow:0 10px 40px rgba(0,0,0,.06)}}
h1{{font:650 30px/1.35 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;
letter-spacing:-.02em;margin:0 0 10px}}
h2{{font:650 22px/1.45 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;
margin:42px 0 14px;padding-bottom:8px;border-bottom:1px solid var(--line)}}
h3{{font:600 18px/1.5 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;
margin:28px 0 8px}}
h4{{font:600 16px/1.5 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;margin:22px 0 6px}}
p{{margin:10px 0}} strong{{font-weight:650}} a{{color:var(--accent);text-decoration:none}}
hr{{border:0;border-top:1px solid var(--line);margin:30px 0}}
blockquote{{margin:16px 0;padding:12px 16px;background:#f2f6f9;border-left:3px solid var(--accent);
color:#28323a;font-family:-apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;font-size:14px}}
table{{width:100%;border-collapse:collapse;margin:16px 0 22px;font-size:14px;
font-family:-apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif}}
th,td{{border:1px solid var(--line);padding:8px 10px;text-align:left;vertical-align:top}}
th{{background:#f3f5f7;font-weight:600}} tbody tr:nth-child(even){{background:#fbfcfd}}
code{{font:13px/1.6 ui-monospace,SFMono-Regular,Menlo,monospace;background:#f1f3f5;
padding:1px 5px;border-radius:4px}}
pre{{background:#15181c;color:#e8edf2;padding:18px 20px;border-radius:8px;overflow:auto;
font:13px/1.65 ui-monospace,SFMono-Regular,Menlo,monospace;margin:18px 0}}
pre code{{background:none;color:inherit;padding:0}}
ul,ol{{margin:10px 0 14px 24px;padding:0}} li{{margin:5px 0}}
footer{{margin-top:42px;padding-top:14px;border-top:1px solid var(--line);color:var(--muted);
font:12px/1.6 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif}}
@media print{{
 body{{background:#fff}} .page{{box-shadow:none;padding:0;max-width:none}}
 h2{{break-before:page}} pre,table,blockquote{{break-inside:avoid}}
 @page{{size:A4;margin:18mm 16mm 20mm}}
}}
</style></head><body><div class="page">
{body}
<footer>EngineKit 技术白皮书 v1.0 · 2026-12-01 · 内部技术讨论稿</footer>
</div></body></html>"""
    target.write_text(page, encoding="utf-8")
    print(f"wrote {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
