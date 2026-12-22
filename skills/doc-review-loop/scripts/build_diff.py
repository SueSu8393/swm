#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_diff.py — 生成「对照稿」：原文与终稿逐块对齐，改动内联高亮。

用法:
    python build_diff.py <原blocks.json 或 原文件> <新blocks.json 或 新文件> -o diff.html

特性:
  - 段级对齐（difflib），再对修改段做字/词级内联 diff
  - 表格按行对齐，改动单元格内联高亮
  - 输出单文件 HTML，无外部依赖
"""

import sys
import os
import re
import json
import html
import difflib

HERE = os.path.dirname(os.path.abspath(__file__))
CJK = re.compile(r'[\u4e00-\u9fff]')

CSS = """
:root{
  --bg:#f7f7f5;--panel:#fff;--ink:#1f2328;--sub:#6b7280;--line:#e5e7eb;
  --del:#dc2626;--del-bg:#fde8e8;--ins:#0d7a4f;--ins-bg:#e6f6ee;
  --accent:#2563eb;--shadow:0 1px 3px rgba(0,0,0,.06),0 8px 24px rgba(0,0,0,.06);
}
@media (prefers-color-scheme: dark){
  :root{--bg:#14161a;--panel:#1c1f24;--ink:#e6e8eb;--sub:#9aa4b2;--line:#2c3138;
    --del:#f87171;--del-bg:#3a1d1d;--ins:#4ade80;--ins-bg:#123023;
    --accent:#60a5fa;--shadow:0 1px 2px rgba(0,0,0,.5),0 8px 24px rgba(0,0,0,.4);}
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
  font-family:-apple-system,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;
  font-size:15px;line-height:1.8}
.bar{position:sticky;top:0;z-index:20;background:var(--panel);border-bottom:1px solid var(--line);
  padding:10px 24px;display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.bar h1{font-size:15px;margin:0;flex:1 1 auto;min-width:120px;font-weight:600;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.chip{font-size:12px;padding:3px 10px;border-radius:999px;font-weight:600}
.chip.mod{background:#eef2ff;color:#4338ca}
.chip.ins{background:var(--ins-bg);color:var(--ins)}
.chip.del{background:var(--del-bg);color:var(--del)}
@media (prefers-color-scheme: dark){
  .chip.mod{background:#232a45;color:#a5b4fc}
}
.wrap{max-width:900px;margin:24px auto 80px;background:var(--panel);border:1px solid var(--line);
  border-radius:10px;padding:40px 48px;box-shadow:var(--shadow)}
h2,h3,h4{line-height:1.45;margin:1.3em 0 .5em;font-weight:650}
h2{font-size:23px}h3{font-size:19px}h4{font-size:16px}
p{margin:.5em 0}
.blk{position:relative;padding:3px 0}
.blk.chg{padding-left:12px;border-left:3px solid var(--accent)}
.tag{position:absolute;left:-52px;top:4px;font-size:10px;padding:1px 6px;border-radius:4px;
  background:#eef2ff;color:#4338ca;font-weight:600}
@media (max-width:760px){.tag{position:static;display:inline-block;margin-right:6px;left:auto}}
del{background:var(--del-bg);color:var(--del);text-decoration:line-through;text-decoration-thickness:1.5px}
ins{background:var(--ins-bg);color:var(--ins);text-decoration:none;border-bottom:1.5px solid var(--ins)}
.delblk{color:var(--del);background:var(--del-bg);text-decoration:line-through;opacity:.85;
  border-left:3px solid var(--del);padding-left:12px}
.insblk{background:var(--ins-bg);border-left:3px solid var(--ins);padding-left:12px}
table{border-collapse:collapse;width:100%;margin:.8em 0;font-size:13.5px;display:block;overflow-x:auto}
th,td{border:1px solid var(--line);padding:7px 10px;text-align:left;vertical-align:top}
th{background:var(--bg);font-weight:600;white-space:nowrap}
tr.chg td{background:#fbfbff}
@media (prefers-color-scheme: dark){tr.chg td{background:#1b1f2b}}
.legend{display:flex;gap:18px;font-size:12.5px;color:var(--sub);padding:8px 24px 0;max-width:900px;margin:0 auto}
.legend span b{font-weight:600}
.empty{color:var(--sub);text-align:center;padding:60px}
"""


# ---------- 读取 ----------

def load(path):
    if path.lower().endswith('.json'):
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    sys.path.insert(0, HERE)
    import extract_doc
    ext = os.path.splitext(path)[1].lower()
    if ext == '.docx':
        blocks, kind = extract_doc.extract_docx(path), 'docx'
    elif ext in ('.xlsx', '.xlsm'):
        blocks, kind = extract_doc.extract_xlsx(path), 'xlsx'
    elif ext in ('.md', '.markdown'):
        blocks, kind = extract_doc.extract_text(path, True), 'md'
    else:
        blocks, kind = extract_doc.extract_text(path, False), 'txt'
    return {"source": os.path.abspath(path), "kind": kind,
            "title": os.path.splitext(os.path.basename(path))[0], "blocks": blocks}


def block_text(b):
    if b['type'] == 'table':
        parts = [' | '.join(b.get('header') or [])]
        for r in b.get('rows') or []:
            parts.append(' | '.join(r.get('cells') or []))
        return '\n'.join(parts)
    return b.get('text', '')


# ---------- 对齐 ----------

def similarity(a, b):
    if not a and not b:
        return 1.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def align(old_blocks, new_blocks):
    """返回 ops 列表: [{'op': 'equal'|'mod'|'ins'|'del', 'old': b|None, 'new': b|None}]"""
    a = [block_text(b) for b in old_blocks]
    b = [block_text(x) for x in new_blocks]
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    ops = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            for k in range(i2 - i1):
                ops.append({'op': 'equal', 'old': old_blocks[i1 + k], 'new': new_blocks[j1 + k]})
        elif tag == 'replace':
            old_seg = old_blocks[i1:i2]
            new_seg = new_blocks[j1:j2]
            n = min(len(old_seg), len(new_seg))
            for k in range(n):
                ratio = similarity(block_text(old_seg[k]), block_text(new_seg[k]))
                if ratio >= 0.35:
                    ops.append({'op': 'mod', 'old': old_seg[k], 'new': new_seg[k]})
                else:
                    ops.append({'op': 'del', 'old': old_seg[k], 'new': None})
                    ops.append({'op': 'ins', 'old': None, 'new': new_seg[k]})
            for k in range(n, len(old_seg)):
                ops.append({'op': 'del', 'old': old_seg[k], 'new': None})
            for k in range(n, len(new_seg)):
                ops.append({'op': 'ins', 'old': None, 'new': new_seg[k]})
        elif tag == 'delete':
            for k in range(i2 - i1):
                ops.append({'op': 'del', 'old': old_blocks[i1 + k], 'new': None})
        elif tag == 'insert':
            for k in range(j2 - j1):
                ops.append({'op': 'ins', 'old': None, 'new': new_blocks[j1 + k]})
    return ops


# ---------- 内联 diff ----------

def tokenize(text):
    if CJK.search(text):
        return list(text)
    return re.findall(r'\S+|\s+', text)


def inline_merged(old_text, new_text):
    """单栏 redline：等值照原样，删除包 <del>，新增包 <ins>，替换先删后增。"""
    a, b = tokenize(old_text), tokenize(new_text)
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    out = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            out.append(html.escape(''.join(a[i1:i2])))
        elif tag == 'delete':
            out.append('<del>' + html.escape(''.join(a[i1:i2])) + '</del>')
        elif tag == 'insert':
            out.append('<ins>' + html.escape(''.join(b[j1:j2])) + '</ins>')
        else:
            out.append('<del>' + html.escape(''.join(a[i1:i2])) + '</del>'
                       + '<ins>' + html.escape(''.join(b[j1:j2])) + '</ins>')
    return ''.join(out)


# ---------- 渲染 ----------

def wrap_tag(level):
    return f'h{max(2, min(level or 2, 4))}'


def render_text_block(b, inner=None):
    text = inner if inner is not None else html.escape(b.get('text', ''))
    tag = wrap_tag(b.get('level', 2)) if b['type'] == 'heading' else 'p'
    return f'<{tag}>{text}</{tag}>'


def render_table(b):
    """渲染表格块。单元格可以是字符串，或 {'__v__':原文,'__h__':已渲染HTML}。"""
    out = ['<table>']
    if b.get('sheet'):
        out.append(f'<caption style="text-align:left;font-size:12px;color:#6b7280;padding-bottom:4px">'
                   f'工作表：{html.escape(b["sheet"])}</caption>')
    head = b.get('header') or []
    if head:
        out.append('<thead><tr>' + ''.join(f'<th>{html.escape(h or "")}</th>' for h in head) + '</tr></thead>')
    out.append('<tbody>')
    changed = b.get('__changed__') or set()
    for i, r in enumerate(b.get('rows') or []):
        cls = ' class="chg"' if i in changed else ''
        cells = []
        for c in r.get('cells') or []:
            if isinstance(c, dict):
                cells.append(f'<td>{c.get("__h__") or html.escape(c.get("__v__") or "")}</td>')
            else:
                cells.append(f'<td>{html.escape(c or "")}</td>')
        out.append(f'<tr{cls}>' + ''.join(cells) + '</tr>')
    out.append('</tbody></table>')
    return ''.join(out)


def diff_table(old_b, new_b):
    """行级对齐 + 单元格内联 diff，返回渲染好的新表 HTML。"""
    a = [' | '.join(r.get('cells') or []) for r in old_b.get('rows') or []]
    b = [' | '.join(r.get('cells') or []) for r in new_b.get('rows') or []]
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    rows, changed = [], set()
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            for k in range(j2 - j1):
                rows.append(new_b['rows'][j1 + k])
        elif tag == 'replace':
            n = min(i2 - i1, j2 - j1)
            for k in range(n):
                old_r, new_r = old_b['rows'][i1 + k], new_b['rows'][j1 + k]
                cells = []
                width = max(len(old_r['cells']), len(new_r['cells']))
                for ci in range(width):
                    oc = old_r['cells'][ci] if ci < len(old_r['cells']) else ''
                    nc = new_r['cells'][ci] if ci < len(new_r['cells']) else ''
                    if oc == nc:
                        cells.append(nc)
                    else:
                        nh = inline_merged(oc, nc)
                        cells.append({'__v__': nc, '__h__': nh})
                rows.append({'id': new_r['id'], 'cells': cells})
                changed.add(len(rows) - 1)
            for k in range(n, j2 - j1):
                rows.append(new_b['rows'][j1 + k])
        elif tag == 'insert':
            for k in range(j2 - j1):
                rows.append(new_b['rows'][j1 + k]); changed.add(len(rows) - 1)
    view = {'type': 'table', 'header': new_b.get('header') or [],
            'rows': rows, 'sheet': new_b.get('sheet'), '__changed__': changed}
    return render_table(view)


def diff_table_deleted(old_b):
    """整表无对应项时，按删除样式渲染。"""
    out = ['<table style="opacity:.75">']
    head = old_b.get('header') or []
    if head:
        out.append('<thead><tr>' + ''.join(
            f'<th style="color:#dc2626;text-decoration:line-through">{html.escape(h or "")}</th>' for h in head) + '</tr></thead>')
    out.append('<tbody>')
    for r in old_b.get('rows') or []:
        out.append('<tr>' + ''.join(
            f'<td style="color:#dc2626;text-decoration:line-through">{html.escape(c or "")}</td>'
            for c in r.get('cells') or []) + '</tr>')
    out.append('</tbody></table>')
    return ''.join(out)


def render_block(b, mode, old_b=None):
    """mode: equal|mod|ins|del"""
    cls = 'blk' + (' chg' if mode == 'mod' else '')
    tag = ''
    if mode == 'mod':
        tag = '<span class="tag">改</span>'
    elif mode == 'ins':
        tag = '<span class="tag" style="background:#e6f6ee;color:#0d7a4f">增</span>'
    elif mode == 'del':
        tag = '<span class="tag" style="background:#fde8e8;color:#dc2626">删</span>'

    if b['type'] == 'table':
        if mode == 'mod' and old_b:
            body = diff_table(old_b, b)
        elif mode == 'del':
            body = diff_table_deleted(b)
        else:
            body = render_table(b)
    else:
        if mode == 'mod' and old_b:
            body = render_text_block(b, inline_merged(old_b.get('text', ''), b.get('text', '')))
        elif mode == 'del':
            body = f'<p class="delblk">{html.escape(b.get("text", ""))}</p>'
        elif mode == 'ins':
            body = f'<div class="insblk">{render_text_block(b)}</div>'
        else:
            body = render_text_block(b)

    return f'<div class="{cls}">{tag}{body}</div>'


def build_html(ops, title, old_title):
    n_mod = sum(1 for o in ops if o['op'] == 'mod')
    n_ins = sum(1 for o in ops if o['op'] == 'ins')
    n_del = sum(1 for o in ops if o['op'] == 'del')

    parts = []
    for o in ops:
        if o['op'] == 'equal':
            parts.append(render_block(o['new'], 'equal'))
        elif o['op'] == 'mod':
            parts.append(render_block(o['new'], 'mod', o['old']))
        elif o['op'] == 'ins':
            parts.append(render_block(o['new'], 'ins'))
        elif o['op'] == 'del':
            parts.append(render_block(o['old'], 'del'))

    body = ''.join(parts) if parts else '<div class="empty">两版内容一致，没有改动。</div>'
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>对照稿 · {html.escape(title)}</title>
<style>{CSS}</style></head>
<body>
<div class="bar">
  <h1>对照稿 · {html.escape(title)}</h1>
  <span class="chip mod">修改 {n_mod}</span>
  <span class="chip ins">新增 {n_ins}</span>
  <span class="chip del">删除 {n_del}</span>
</div>
<div class="legend">
  <span><b>原文删除</b> <del>示例</del></span>
  <span><b>新稿内容</b> <ins>示例</ins></span>
  <span>共 {len(ops)} 个块，其中 {n_mod + n_ins + n_del} 处改动</span>
</div>
<div class="wrap">{body}</div>
</body></html>"""


def main():
    if len(sys.argv) < 3:
        print('用法: python build_diff.py <原文件/原blocks.json> <新文件/新blocks.json> -o diff.html')
        sys.exit(2)
    old_path, new_path = sys.argv[1], sys.argv[2]
    out = sys.argv[sys.argv.index('-o') + 1] if '-o' in sys.argv else os.path.join(os.getcwd(), 'diff.html')
    old_doc, new_doc = load(old_path), load(new_path)
    ops = align(old_doc['blocks'], new_doc['blocks'])
    htmlstr = build_html(ops, new_doc.get('title') or old_doc.get('title', '文档'), old_doc.get('title', ''))
    with open(out, 'w', encoding='utf-8') as f:
        f.write(htmlstr)
    print(f"OK -> {out}  (修改 {sum(1 for o in ops if o['op']=='mod')} / "
          f"新增 {sum(1 for o in ops if o['op']=='ins')} / 删除 {sum(1 for o in ops if o['op']=='del')})")


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    main()
