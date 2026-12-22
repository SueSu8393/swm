#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_review.py — 把 blocks.json 注入审阅台模板，生成单文件 review.html。

用法:
    python build_review.py <blocks.json> [-o review.html]
    python build_review.py <源文件> [-o review.html]   # 自动调用 extract_doc 逻辑
    python build_review.py <当前版> -o review_v3.html --history v1.json,v2.json

--history 给出「上一版、上上版…」（从旧到新，用逗号分隔，不含当前版）。
页面会把「本轮改动」标成紫色、「上轮改动」标成橙色，用于多轮修订时快速定位。

输出是自包含 HTML（无外部依赖），用浏览器或 WorkBuddy 预览打开即可批注。
"""

import sys
import os
import json

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(HERE)
TEMPLATE = os.path.join(SKILL_ROOT, 'assets', 'review_template.html')


def load_blocks(path):
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def load_any(path):
    """文件或 blocks.json 都吃；源文件走 extract_doc。"""
    if path.lower().endswith('.json'):
        return load_blocks(path)
    sys.path.insert(0, HERE)
    import extract_doc
    ext = os.path.splitext(path)[1].lower()
    if ext == '.docx':
        return {"source": os.path.abspath(path), "kind": 'docx',
                "title": os.path.splitext(os.path.basename(path))[0],
                "blocks": extract_doc.extract_docx(path)}
    if ext in ('.xlsx', '.xlsm'):
        return {"source": os.path.abspath(path), "kind": 'xlsx',
                "title": os.path.splitext(os.path.basename(path))[0],
                "blocks": extract_doc.extract_xlsx(path)}
    md = ext in ('.md', '.markdown')
    return {"source": os.path.abspath(path), "kind": 'md' if md else 'txt',
            "title": os.path.splitext(os.path.basename(path))[0],
            "blocks": extract_doc.extract_text(path, md)}


def mark_history(docs):
    """docs: 从旧到新的版本列表，最后一个为当前版。
    给每块写 _rchg = 最后一次发生变动的轮次（0 表示从首版起未改）。"""
    sys.path.insert(0, HERE)
    import build_diff
    for b in docs[0]['blocks']:
        b['_rchg'] = 0
    for t in range(1, len(docs)):
        ops = build_diff.align(docs[t - 1]['blocks'], docs[t]['blocks'])
        for op in ops:
            nb = op.get('new')
            if nb is None:
                continue
            if op['op'] == 'equal':
                nb['_rchg'] = op['old'].get('_rchg', 0)
            else:
                nb['_rchg'] = t
    cur = docs[-1]
    for b in cur['blocks']:
        b['rchg'] = b.pop('_rchg', 0)
    cur['rounds'] = len(docs)
    if len(docs) >= 2:
        mark_table_cells(docs[-2], cur, len(docs) - 1)
    return cur


def table_cell_chg(old_b, new_b):
    """表格逐格对比，返回 {'rows': {rowId: [colIdx...] | '*'}, 'header': [colIdx...]}。
    返回 None 表示结构不可比（列数变了/行对不上），调用方退回整块标记。"""
    import difflib
    oh = old_b.get('header') or []
    nh = new_b.get('header') or []
    if len(oh) != len(nh):
        return None
    old_rows = old_b.get('rows') or []
    new_rows = new_b.get('rows') or []
    if not old_rows or not new_rows:
        return None
    a = [' | '.join(r.get('cells') or []) for r in old_rows]
    b = [' | '.join(r.get('cells') or []) for r in new_rows]
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    rows, header = {}, [i for i in range(len(nh)) if (oh[i] or '') != (nh[i] or '')]

    def cell_diff(orow, nrow):
        width = max(len(orow.get('cells') or []), len(nrow.get('cells') or []))
        oc, nc = orow.get('cells') or [], nrow.get('cells') or []
        return [ci for ci in range(width)
                if (oc[ci] if ci < len(oc) else '') != (nc[ci] if ci < len(nc) else '')]

    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            for k in range(j2 - j1):
                cols = cell_diff(old_rows[i1 + k], new_rows[j1 + k])
                if cols:
                    rows[new_rows[j1 + k]['id']] = cols
        elif tag == 'replace':
            n = min(i2 - i1, j2 - j1)
            for k in range(n):
                cols = cell_diff(old_rows[i1 + k], new_rows[j1 + k])
                if cols:
                    rows[new_rows[j1 + k]['id']] = cols
            for k in range(n, j2 - j1):        # 多出来的新行：整行算改动
                rows[new_rows[j1 + k]['id']] = '*'
        elif tag == 'insert':
            for k in range(j2 - j1):
                rows[new_rows[j1 + k]['id']] = '*'
    if not rows and not header:
        return {'rows': {}, 'header': []}
    return {'rows': rows, 'header': header}


def mark_table_cells(prev_doc, cur_doc, last_round):
    """只对「最后一轮改动过」的表格块补 cellchg，让页面把紫色缩到单元格/行。
    取不到可比结构时留空，前端自动退回整块紫。"""
    sys.path.insert(0, HERE)
    import build_diff
    ops = build_diff.align(prev_doc['blocks'], cur_doc['blocks'])
    for op in ops:
        nb = op.get('new')
        ob = op.get('old')
        if not nb or nb.get('type') != 'table':
            continue
        if nb.get('rchg') != last_round:
            continue
        if op['op'] != 'mod' or not ob or ob.get('type') != 'table':
            continue                              # 新增整表 → 整块紫，合理
        detail = table_cell_chg(ob, nb)
        if detail and (detail['rows'] or detail['header']):
            nb['cellchg'] = detail


def parse_args(argv):
    src, out, hist = None, None, []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == '-o':
            out = argv[i + 1]; i += 2
        elif a == '--history':
            hist = [p.strip() for p in argv[i + 1].split(',') if p.strip()]
            i += 2
        else:
            if src is None:
                src = a
            i += 1
    return src, out, hist


def build(doc, out_path):
    with open(TEMPLATE, 'r', encoding='utf-8') as f:
        html = f.read()
    # 安全注入：JSON 里若有 </script> 会截断，先转义
    data = json.dumps(doc, ensure_ascii=False)
    data = data.replace('</', '<\\/')
    html = html.replace('/*__DOC_DATA__*/', data)
    html = html.replace('__DOC_TITLE__', (doc.get('title') or '文档').replace('<', '').replace('>', ''))
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write(html)
    return out_path


def main():
    src, out, hist = parse_args(sys.argv[1:])
    if not src:
        print('用法: python build_review.py <blocks.json 或 源文件> [-o review.html] [--history v1.json,v2.json]')
        sys.exit(2)
    if not out:
        out = os.path.join(os.getcwd(), 'review.html')

    doc = load_any(src)
    if hist:
        docs = [load_any(p) for p in hist]
        docs.append(doc)
        doc = mark_history(docs)

    build(doc, out)
    extra = "（标出相对上一版的上轮修订）" if doc.get('rounds') else ''
    print(f"OK -> {out}{extra}")


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    main()
