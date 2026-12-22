#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
check_coverage.py — 交付前的机械自查。不判断内容好坏，只查"有没有漏"。

用法:
    python check_coverage.py annotations.json revision_ledger.json [--blocks blocks.json]

revision_ledger.json 由 WorkBuddy 在改完后填写，结构:
{
  "items": [
    {"annotation_id": 1, "status": "done|revised|rejected|blocked",
     "where": "b12 第2句", "before": "...", "after": "...", "note": "..."}
  ],
  "checks": {"facts":"pass|fail", "format":"pass|fail", "consistency":"pass|fail"}
}

退出码: 0 = 全部覆盖且自检项通过；1 = 有遗漏或自检失败（WorkBuddy 必须返工）。
"""

import sys
import json
import os


def norm(s):
    return (s or '').strip()


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if len(args) < 2:
        print("用法: python check_coverage.py <annotations.json> <revision_ledger.json>")
        sys.exit(2)
    ann_path, led_path = args[0], args[1]

    with open(ann_path, 'r', encoding='utf-8') as f:
        ann = json.load(f)
    with open(led_path, 'r', encoding='utf-8') as f:
        led = json.load(f)

    annotations = ann.get('annotations', ann if isinstance(ann, list) else [])
    items = led.get('items', [])
    by_id = {}
    for it in items:
        by_id[str(it.get('annotation_id'))] = it

    missing = []
    empty_after = []
    rejected = []
    for i, a in enumerate(annotations):
        aid = str(a.get('id', i + 1))
        it = by_id.get(aid)
        if it is None:
            missing.append(aid)
            continue
        st = it.get('status', '')
        if st in ('rejected', 'blocked'):
            rejected.append((aid, it.get('note', '')))
        if st in ('done', 'revised'):
            # question 无「改后文本」正常；delete 只有整段删除（scope=block）可以 after 为空，
            # 片段删除（scope=inline）必须给出删完剩下的句子文本
            no_after_ok = (a.get('type') == 'question'
                           or (a.get('type') == 'delete' and a.get('scope', 'block') == 'block'))
            if not norm(it.get('after')) and not no_after_ok:
                empty_after.append(aid)

    checks = led.get('checks', {})
    failed_checks = [k for k, v in checks.items() if str(v).lower() == 'fail']

    print(f"批注总数: {len(annotations)}")
    print(f"已处理: {len(annotations) - len(missing)}  未处理: {len(missing)}")
    print(f"未采纳/受阻: {len(rejected)}")
    if missing:
        print("✗ 未覆盖批注 id: " + ", ".join(missing))
    if empty_after:
        print("✗ 标记完成但 after 为空的批注 id: " + ", ".join(empty_after))
    if rejected:
        print("! 未采纳项（必须向用户说明理由）:")
        for aid, note in rejected:
            print(f"   - #{aid}: {note or '（无理由）'}")
    if failed_checks:
        print("✗ 自检未通过项: " + ", ".join(failed_checks))

    ok = (not missing) and (not empty_after) and (not failed_checks)
    # 未采纳项不阻断，但要求写理由
    for aid, note in rejected:
        if not norm(note):
            ok = False
    if ok and rejected:
        print("结论: PASS（含 %d 条未采纳/受阻项，交付时必须向用户逐条说明理由）" % len(rejected))
    else:
        print("结论: " + ("PASS 可交付" if ok else "FAIL 必须返工"))
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    main()
