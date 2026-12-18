"""把《社会世界模型词表》Excel 的页签 1 解析为供前端浏览的层级 JSON。

源表采用"纵向合并单元格"的树形排版：同一父节点会跨越多行，
子节点只填写自己所在层级及以下的单元格。部分单元格虽然未合并，
但连续多行重复同一名称，语义上与合并等价。解析规则：

1. 从第 5 行开始读取，按 13 个层级列自上而下继承（fill-down）；
2. 某一层名称与当前节点相同且与上一行连续时，视为同一节点的延续；
3. 某一层名称变化时，其下所有层级重置，随后逐层建立子节点；
4. 拆分单元格中的 "// 注解"、换行注解与 "（详见表 X）" 引用；
5. 完全没有层级内容的空行、以及只重复上一行的行不计入路径。

输出 ``data/vocab/swm_vocab.json``，由 app/services/vocabulary.py 读取。

用法：
    python scripts/import_vocab.py
    python scripts/import_vocab.py --source "D:/xxx.xlsx" --out data/vocab/swm_vocab.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

try:
    import openpyxl
except ImportError:  # pragma: no cover - 只在需要重新导入时提示
    sys.exit("需要 openpyxl：python -m pip install openpyxl")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SOURCE = Path(
    os.getenv(
        "SWM_VOCAB_XLSX",
        r"C:\Users\einst\Desktop\本体\Kingsware\【本体建模】社会世界模型词表词典 - 20261201-V1.xlsx",
    )
)
DEFAULT_OUT = BASE_DIR / "data" / "vocab" / "swm_vocab.json"

LEVEL_COUNT = 13
FIRST_DATA_ROW = 5
PLACEHOLDER_NAMES = {"—", "-", "－", "–", "——"}

_REF_RE = re.compile(r"[（(]\s*详见[^）)]*[）)]")
_EMPTY_PAREN_RE = re.compile(r"[（(]\s*[）)]")


def split_label(raw: str) -> tuple[str, str]:
    """把一个单元格拆成（词条名, 注解）。"""

    text = str(raw).replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return "", ""

    notes: list[str] = []
    head, sep, tail = text.partition("//")
    if sep:
        notes.append(tail.strip())

    lines = [line.strip() for line in head.split("\n")]
    name = lines[0] if lines else ""
    notes.extend(line for line in lines[1:] if line)

    refs = _REF_RE.findall(name)
    if refs:
        name = _REF_RE.sub("", name).strip()
        notes.extend(ref.strip() for ref in refs)

    name = _EMPTY_PAREN_RE.sub("", name).strip()
    note = "\n".join(part for part in notes if part).strip()
    return name, note


def read_level_rows(ws) -> tuple[list[dict[int, str]], int]:
    """读取页签 1 的数据区，返回每行的层级原始值与源表最大行号。"""

    rows: list[dict[int, str]] = []
    for values in ws.iter_rows(min_row=FIRST_DATA_ROW, values_only=True):
        level_cells: dict[int, str] = {}
        for level in range(1, LEVEL_COUNT + 1):
            column = level + 1  # B=序号，C=第1层…… O=第13层
            value = values[column] if column < len(values) else None
            if value is not None and str(value).strip():
                level_cells[level] = str(value).strip()
        rows.append(level_cells)
    return rows, ws.max_row


def build_tree(rows: list[dict[int, str]]) -> tuple[dict, dict]:
    """把逐行层级表还原为树。返回 (root, meta)。"""

    nodes: list[dict] = []
    current_name: dict[int, str | None] = {level: None for level in range(1, LEVEL_COUNT + 1)}
    current_id: dict[int, int | None] = {level: None for level in range(1, LEVEL_COUNT + 1)}
    empty_rows: list[int] = []
    duplicate_rows: list[int] = []
    source_rows = 0

    def create_node(level: int, name: str, note: str, row: int) -> dict:
        parent_id = current_id[level - 1] if level > 1 else None
        node = {
            "id": len(nodes) + 1,
            "level": level,
            "name": name,
            "note": note,
            "row": row,
            "children": [],
        }
        nodes.append(node)
        if parent_id is not None:
            nodes[parent_id - 1]["children"].append(node)
        current_id[level] = node["id"]
        return node

    for offset, level_cells in enumerate(rows):
        row = FIRST_DATA_ROW + offset
        if not level_cells:
            empty_rows.append(row)
            continue

        source_rows += 1
        added = False

        for level in range(1, LEVEL_COUNT + 1):
            raw = level_cells.get(level)
            if raw is None:
                continue

            name, note = split_label(raw)
            if not name:
                name = raw

            if current_name[level] == name and current_id[level] is not None:
                # 连续的重复名称 = 同一节点的延续，不新建
                continue

            create_node(level, name, note, row)
            current_name[level] = name
            for deeper in range(level + 1, LEVEL_COUNT + 1):
                current_name[deeper] = None
                current_id[deeper] = None
            added = True

        if not added:
            duplicate_rows.append(row)

    leaf_count = sum(1 for node in nodes if not node["children"])
    root = nodes[0]
    meta = {
        "data_rows": source_rows,
        "empty_rows": len(empty_rows),
        "duplicate_rows": len(duplicate_rows),
        "unique_paths": leaf_count,
        "node_total": len(nodes),
        "level_count": LEVEL_COUNT,
        "max_depth": max(node["level"] for node in nodes),
        "distinct_names": len({node["name"] for node in nodes}),
        "notes": sum(1 for node in nodes if node["note"]),
        "placeholders": sum(1 for node in nodes if node["name"] in PLACEHOLDER_NAMES),
    }
    return {"root": root, "meta": meta, "nodes": nodes}


def annotate_codes(nodes: list[dict]) -> None:
    """为每个节点写入层级编码，例如 1.2.4.1。"""

    stack = [(nodes[0], "1")]
    while stack:
        node, code = stack.pop()
        node["code"] = code
        children = node["children"]
        for index in range(len(children) - 1, -1, -1):
            child = children[index]
            stack.append((child, f"{code}.{index + 1}"))


def compute_subtree(node: dict, depth: int = 1) -> tuple[int, int, int]:
    """后序计算子树规模（节点数、叶子路径数、最大深度）。"""

    if not node["children"]:
        node["_subtree"] = {"nodes": 1, "leaves": 1, "depth": depth}
        return 1, 1, depth

    total = 1
    leaves = 0
    max_depth = depth
    for child in node["children"]:
        child_total, child_leaves, child_depth = compute_subtree(child, depth + 1)
        total += child_total
        leaves += child_leaves
        max_depth = max(max_depth, child_depth)
    node["_subtree"] = {"nodes": total, "leaves": leaves, "depth": max_depth}
    return total, leaves, max_depth


def subtree_names(node: dict) -> set[str]:
    names: set[str] = set()
    stack = [node]
    while stack:
        current = stack.pop()
        names.add(current["name"])
        stack.extend(current["children"])
    return names


def build_summary(nodes: list[dict], meta: dict) -> dict:
    by_level: dict[int, list[dict]] = defaultdict(list)
    for node in nodes:
        by_level[node["level"]].append(node)

    leaves_by_level: Counter[int] = Counter(
        node["level"] for node in nodes if not node["children"]
    )
    name_sets: dict[int, set[str]] = defaultdict(set)
    for node in nodes:
        name_sets[node["level"]].add(node["name"])

    levels = []
    for level in range(1, LEVEL_COUNT + 1):
        level_nodes = by_level.get(level, [])
        levels.append(
            {
                "level": level,
                "label": f"第{level}层",
                "nodes": len(level_nodes),
                "names": len(name_sets[level]),
                "leaves": leaves_by_level.get(level, 0),
            }
        )

    branches = []
    for branch in nodes[0]["children"]:
        stats = branch.get("_subtree", {})
        level_children = [
            {
                "id": child["id"],
                "name": child["name"],
                "level": child["level"],
                "nodes": child.get("_subtree", {}).get("nodes", 1),
                "leaves": child.get("_subtree", {}).get("leaves", 0),
            }
            for child in branch["children"]
        ]
        branches.append(
            {
                "id": branch["id"],
                "name": branch["name"],
                "level": branch["level"],
                "note": branch["note"],
                "nodes": stats.get("nodes", 1),
                "leaves": stats.get("leaves", 1),
                "names": len(subtree_names(branch)),
                "depth": stats.get("depth", branch["level"]),
                "children": level_children,
            }
        )

    return {**meta, "levels": levels, "branches": branches}


def strip_private(node: dict) -> dict:
    node.pop("_subtree", None)
    for child in node["children"]:
        strip_private(child)
    return node


def main() -> None:
    parser = argparse.ArgumentParser(description="导入社会世界模型词表 Excel 页签 1")
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE, help="源 xlsx 路径")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="输出 JSON 路径")
    parser.add_argument("--sheet", type=int, default=0, help="页签序号（默认第 1 个）")
    args = parser.parse_args()

    source: Path = args.source
    if not source.exists():
        sys.exit(f"源文件不存在：{source}")

    print(f"读取：{source}")
    workbook = openpyxl.load_workbook(source, data_only=True)
    worksheet = workbook.worksheets[args.sheet]
    print(f"页签：{worksheet.title}（{worksheet.max_row} 行 × {worksheet.max_column} 列）")

    rows, max_row = read_level_rows(worksheet)
    workbook.close()

    tree = build_tree(rows)
    root = tree["root"]
    nodes = tree["nodes"]

    if not nodes:
        sys.exit("没有解析到任何词条，请检查源表结构")

    annotate_codes(nodes)
    compute_subtree(root)
    summary = build_summary(nodes, tree["meta"])

    source_mtime = datetime.fromtimestamp(source.stat().st_mtime).astimezone()
    generated_at = datetime.now().astimezone()

    meta = {
        "title": "社会世界模型词表",
        "subtitle": "基于社会世界模型 SWM 的十三层词表词典",
        "source_file": source.name,
        "source_sheet": worksheet.title,
        "source_rows": max_row,
        "source_updated": source_mtime.isoformat(timespec="seconds"),
        "generated_at": generated_at.isoformat(timespec="seconds"),
        "sheet_index": args.sheet + 1,
        **summary,
    }

    payload = {"meta": meta, "root": strip_private(root)}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    print(f"节点 {meta['node_total']}，词形 {meta['distinct_names']}，唯一路径 {meta['unique_paths']}")
    print(f"空行 {meta['empty_rows']}，重复行 {meta['duplicate_rows']}，注解 {meta['notes']}")
    print(f"输出：{args.out}（{args.out.stat().st_size / 1024 / 1024:.2f} MB）")


if __name__ == "__main__":
    main()
