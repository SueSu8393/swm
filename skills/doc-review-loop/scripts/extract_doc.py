#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
extract_doc.py — 把文档解析成「可批注块」JSON。

支持 docx / xlsx / md / txt / markdown / csv。
只依赖 Python 标准库（zipfile + xml.etree），不写任何系统目录。

用法:
    python extract_doc.py <输入文件> [-o blocks.json]

输出 blocks.json 结构:
{
  "source": "...", "kind": "docx|xlsx|md|txt",
  "title": "...", "created": "...",
  "blocks": [
     {"id":"b1","type":"heading","level":1,"text":"...","sentences":[...]},
     {"id":"b2","type":"para","text":"...","sentences":[...]},
     {"id":"b3","type":"listitem","text":"...","sentences":[...]},
     {"id":"b4","type":"table","header":[...],
      "rows":[{"id":"b4r1","cells":[...]}]}
  ]
}
"""

import sys
import os
import re
import json
import zipfile
from xml.etree import ElementTree as ET

# ---------- 通用 ----------

# 中文/英文句子切分：按句末标点切，保留标点
SENT_RE = re.compile(r'[^。！？!?；;\n]*[。！？!?；;]?[^。！？!?；;\n]*')

def split_sentences(text: str):
    """把一段文本切成句子数组，用于精确定位批注锚点。"""
    parts = []
    buf = ''
    for ch in text:
        buf += ch
        if ch in '。！？!?；;\n':
            s = buf.strip()
            if s:
                parts.append(s)
            buf = ''
    if buf.strip():
        parts.append(buf.strip())
    return parts or ([text.strip()] if text.strip() else [])

def clean(s: str) -> str:
    # 合并多余空白，去掉零宽字符
    s = s.replace('\u200b', '').replace('\xa0', ' ')
    s = re.sub(r'[ \t]+', ' ', s)
    return s.strip()

# ---------- DOCX ----------

NS_W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'

def _docx_para_text(p_el):
    """取段落文本：拼接所有 w:t，并在 w:tab / w:br 处补空格。"""
    out = []
    for node in p_el.iter():
        tag = node.tag
        if tag == NS_W + 't':
            out.append(node.text or '')
        elif tag in (NS_W + 'tab',):
            out.append('\t')
        elif tag in (NS_W + 'br', NS_W + 'cr'):
            out.append('\n')
    return ''.join(out)

def _docx_para_style(p_el):
    """读段落样式名与大纲级别，用于识别标题。"""
    style = ''
    ppr = p_el.find(NS_W + 'pPr')
    if ppr is not None:
        ps = ppr.find(NS_W + 'pStyle')
        if ps is not None:
            style = ps.get(NS_W + 'val', '') or ''
        # 大纲级别
        ol = ppr.find(NS_W + 'outlineLvl')
        if ol is not None:
            lvl = ol.get(NS_W + 'val')
            if lvl is not None and lvl.isdigit():
                return style, int(lvl) + 1
    m = re.match(r'(?i)^heading\s*(\d)$', style) or re.match(r'(?i)^标题\s*(\d)$', style)
    if m:
        return style, int(m.group(1))
    if style.lower() == 'title':
        return style, 1
    return style, 0

def extract_docx(path):
    blocks = []
    with zipfile.ZipFile(path) as z:
        try:
            xml = z.read('word/document.xml')
        except KeyError:
            raise RuntimeError('不是有效的 docx：缺 word/document.xml')
    root = ET.fromstring(xml)
    body = root.find(NS_W + 'body')
    if body is None:
        return blocks

    bid = 0
    for child in body:
        tag = child.tag
        if tag == NS_W + 'p':
            text = clean(_docx_para_text(child))
            if not text:
                continue
            style, level = _docx_para_style(child)
            bid += 1
            if level:
                blocks.append({"id": f"b{bid}", "type": "heading", "level": level,
                               "text": text, "sentences": split_sentences(text)})
            else:
                # 粗略识别列表
                ppr = child.find(NS_W + 'pPr')
                btype = None
                if ppr is not None:
                    numpr = ppr.find(NS_W + 'numPr')
                    if numpr is not None:
                        btype = "listitem"
                blocks.append({"id": f"b{bid}", "type": btype or "para",
                               "text": text, "sentences": split_sentences(text)})
        elif tag == NS_W + 'tbl':
            bid += 1
            rows = []
            header = []
            for ri, tr in enumerate(child.findall(NS_W + 'tr')):
                cells = []
                for tc in tr.findall(NS_W + 'tc'):
                    ct = clean(' '.join(_docx_para_text(p) for p in tc.findall(NS_W + 'p')))
                    cells.append(ct)
                if ri == 0:
                    header = cells
                else:
                    rows.append({"id": f"b{bid}r{ri}", "cells": cells})
            blocks.append({"id": f"b{bid}", "type": "table", "header": header, "rows": rows})
    return blocks

# ---------- XLSX ----------

NS_S = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
NS_R = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
NS_PKGREL = '{http://schemas.openxmlformats.org/package/2006/relationships}'

def _col_index(ref: str) -> int:
    """A1 -> 0, B1 -> 1 ... 用于按列排序。"""
    m = re.match(r'([A-Z]+)', ref or '')
    if not m:
        return 0
    n = 0
    for ch in m.group(1):
        n = n * 26 + (ord(ch) - 64)
    return n - 1

def extract_xlsx(path):
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        # 共享字符串
        shared = []
        if 'xl/sharedStrings.xml' in names:
            sroot = ET.fromstring(z.read('xl/sharedStrings.xml'))
            for si in sroot.findall(NS_S + 'si'):
                shared.append(''.join(t.text or '' for t in si.iter(NS_S + 't')))
        # sheet 名 -> 文件路径
        wb = ET.fromstring(z.read('xl/workbook.xml'))
        rels = ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
        relmap = {}
        for rel in rels:
            relmap[rel.get('Id')] = rel.get('Target')
        sheets = []
        sheets_el = wb.find(NS_S + 'sheets')
        if sheets_el is None:
            return blocks
        for sh in list(sheets_el):
            name = sh.get('name')
            rid = sh.get(NS_R + 'id')
            target = (relmap.get(rid, '') or '').replace('\\', '/')
            target = target.lstrip('/')
            if target and not target.startswith('xl/'):
                target = 'xl/' + target.lstrip('./')
            sheets.append((name, target))
        blocks = []
        for si_idx, (sname, target) in enumerate(sheets):
            if target not in names:
                continue
            sroot = ET.fromstring(z.read(target))
            data = sroot.find(NS_S + 'sheetData')
            if data is None:
                continue
            rows_raw = []
            for row in data.findall(NS_S + 'row'):
                cells = {}
                for c in row.findall(NS_S + 'c'):
                    ref = c.get('r') or ''
                    t = c.get('t')
                    v = c.find(NS_S + 'v')
                    isel = c.find(NS_S + 'is')
                    val = ''
                    if t == 's' and v is not None:
                        idx = int(v.text or '0')
                        val = shared[idx] if 0 <= idx < len(shared) else ''
                    elif t == 'inlineStr' and isel is not None:
                        val = ''.join(x.text or '' for x in isel.iter(NS_S + 't'))
                    elif v is not None:
                        val = v.text or ''
                    cells[_col_index(ref)] = clean(val)
                if not cells:
                    continue
                width = max(cells) + 1 if cells else 0
                rows_raw.append([cells.get(i, '') for i in range(width)])
            if not rows_raw:
                continue
            maxw = max(len(r) for r in rows_raw)
            norm = [r + [''] * (maxw - len(r)) for r in rows_raw]
            header = norm[0]
            body_rows = [{"id": f"s{si_idx+1}r{i+1}", "cells": r} for i, r in enumerate(norm[1:])]
            blocks.append({"id": f"s{si_idx+1}", "type": "table", "sheet": sname,
                           "header": header, "rows": body_rows})
    return blocks

# ---------- 纯文本 / Markdown ----------

def extract_text(path, is_md: bool):
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        raw = f.read()
    blocks = []
    bid = 0
    lines = raw.split('\n')
    para_buf = []

    def flush():
        nonlocal bid, para_buf
        if para_buf:
            text = clean(' '.join(para_buf))
            if text:
                bid += 1
                blocks.append({"id": f"b{bid}", "type": "para",
                               "text": text, "sentences": split_sentences(text)})
            para_buf = []

    in_code = False
    for line in lines:
        s = line.rstrip()
        if is_md and s.strip().startswith('```'):
            in_code = not in_code
            flush()
            continue
        if in_code:
            continue
        if not s.strip():
            flush()
            continue
        if is_md:
            m = re.match(r'^(#{1,6})\s+(.*)$', s)
            if m:
                flush()
                bid += 1
                blocks.append({"id": f"b{bid}", "type": "heading", "level": len(m.group(1)),
                               "text": clean(m.group(2)), "sentences": split_sentences(clean(m.group(2)))})
                continue
            m = re.match(r'^\s*([-*+]|\d+[.)])\s+(.*)$', s)
            if m:
                flush()
                bid += 1
                txt = clean(m.group(2))
                blocks.append({"id": f"b{bid}", "type": "listitem",
                               "text": txt, "sentences": split_sentences(txt)})
                continue
        para_buf.append(s.strip())
    flush()
    return blocks

# ---------- 入口 ----------

def main():
    if len(sys.argv) < 2:
        print("用法: python extract_doc.py <输入文件> [-o blocks.json]")
        sys.exit(2)
    src = sys.argv[1]
    out = None
    if '-o' in sys.argv:
        out = sys.argv[sys.argv.index('-o') + 1]
    if not os.path.exists(src):
        print(f"文件不存在: {src}")
        sys.exit(2)
    ext = os.path.splitext(src)[1].lower()
    if ext == '.docx':
        blocks = extract_docx(src); kind = 'docx'
    elif ext in ('.xlsx', '.xlsm'):
        blocks = extract_xlsx(src); kind = 'xlsx'
    elif ext in ('.md', '.markdown'):
        blocks = extract_text(src, True); kind = 'md'
    elif ext in ('.txt', '.csv'):
        blocks = extract_text(src, False); kind = 'txt'
    else:
        print(f"不支持的格式: {ext}（支持 docx/xlsx/md/txt/csv）")
        sys.exit(2)

    doc = {
        "source": os.path.abspath(src),
        "kind": kind,
        "title": os.path.splitext(os.path.basename(src))[0],
        "block_count": len(blocks),
        "blocks": blocks,
    }
    js = json.dumps(doc, ensure_ascii=False, indent=2)
    if out:
        with open(out, 'w', encoding='utf-8') as f:
            f.write(js)
        print(f"OK blocks={len(blocks)} -> {out}")
    else:
        sys.stdout.write(js)

if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    main()
