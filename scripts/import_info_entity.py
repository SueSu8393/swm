"""将《社会世界模型词表词典》Excel 导入信息实体库。

用法::

    python scripts/import_info_entity.py
    python scripts/import_info_entity.py --source "D:\\path\\to\\book.xlsx"

除第一个页签（统计页）外，其余 9 个页签都会写入 ``app/data/info_entity.db``：

* 社会世界模型词典        13 级树，13632 个节点，带完整定义
* 表1-行业本体            门类 / 大类 / 中类 / 小类 四层树
* 表2-领域本体-S          政府侧领域明细表
* 表2-领域本体-市场监管领域  三级领域树
* 表2-领域本体-I65…       软件和信息技术服务业领域表
* 表2-领域本体-J6621…     商业银行服务领域表
* 表3-层级本体            政府侧 / 市场侧层级链
* 表4-区域本体-区县级     省 / 地 / 县行政区划表
* 表4-区域本体-区县以下   街道 / 镇 / 乡行政区划表
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

import openpyxl

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SOURCE = Path(
    r"C:\Users\einst\Desktop\本体\Kingsware\【本体建模】社会世界模型词表词典 - 20261201-V1 - 副本.xlsx"
)
DEFAULT_OUTPUT = BASE_DIR / "app" / "data" / "info_entity.db"

DICT_SHEET = "社会世界模型词典"
INDUSTRY_SHEET = "表1-行业本体"
DOMAIN_S_SHEET = "表2-领域本体-S"
MARKET_SHEET = "表2-领域本体-市场监管领域"
I65_SHEET = "表2-领域本体-I65软件和信息技术服务业"
BANK_SHEET = "表2-领域本体-J6621商业银行服务"
LEVEL_SHEET = "表3-层级本体"
REGION_COUNTY_SHEET = "表4-区域本体-区县级"
REGION_BELOW_SHEET = "表4-区域本体-区县以下"

# 归一化后仍保留在字段中的占位值
EMPTY_TOKENS = {"", "/", "—", "-", "……"}


def text(value: object) -> str:
    """把单元格转换为去首尾空白的文本，保留前导 0 的编码。"""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def split_note(raw: str) -> tuple[str, str]:
    """把 ``名称//备注`` 拆成名称与备注，名称中的换行一并清理。"""
    raw = raw.strip()
    if not raw:
        return "", ""
    parts = re.split(r"\s*//\s*", raw, maxsplit=1)
    name = re.sub(r"\s+", " ", parts[0]).strip()
    note = re.sub(r"\s*\n\s*", " ", parts[1]).strip() if len(parts) == 2 else ""
    return name, note


def merge_spans(sheet) -> tuple[dict[tuple[int, int], tuple[int, int]], set[tuple[int, int]]]:
    """返回 (合并区域左上角 -> 行跨度, 合并区域内部单元格集合)。"""
    spans: dict[tuple[int, int], tuple[int, int]] = {}
    inside: set[tuple[int, int]] = set()
    for rng in sheet.merged_cells.ranges:
        spans[(rng.min_row, rng.min_col)] = (rng.min_row, rng.max_row)
        for row in range(rng.min_row, rng.max_row + 1):
            for col in range(rng.min_col, rng.max_col + 1):
                if (row, col) != (rng.min_row, rng.min_col):
                    inside.add((row, col))
    return spans, inside


# ---------------------------------------------------------------------------
# 各页签解析
# ---------------------------------------------------------------------------
def parse_dictionary(sheet) -> list[dict]:
    spans, inside = merge_spans(sheet)
    nodes: list[dict] = []
    stack: list[int | None] = [None] * 14

    for row in range(3, sheet.max_row + 1):
        for level in range(1, 14):
            col = 2 * level + 1
            if (row, col) in inside:
                continue
            raw = text(sheet.cell(row=row, column=col).value)
            if not raw:
                continue
            name, note = split_note(raw)
            if not name:
                continue
            if level > 1 and stack[level - 1] is None:
                raise ValueError(f"词典第 {row} 行第 {level} 层缺少父节点")
            start, end = spans.get((row, col), (row, row))
            nodes.append(
                {
                    "id": len(nodes) + 1,
                    "parent_id": stack[level - 1] if level > 1 else None,
                    "level": level,
                    "name": name,
                    "note": note,
                    "definition": text(sheet.cell(row=row, column=col + 1).value),
                    "row_start": start,
                    "row_end": end,
                }
            )
            stack[level] = nodes[-1]["id"]
            for deeper in range(level + 1, 14):
                stack[deeper] = None

    return nodes


def parse_industry(sheet) -> list[dict]:
    nodes: dict[str, dict] = {}
    order = 0
    for row in range(2, sheet.max_row + 1):
        chain = [
            (1, text(sheet.cell(row=row, column=1).value), text(sheet.cell(row=row, column=2).value)),
            (2, text(sheet.cell(row=row, column=3).value), text(sheet.cell(row=row, column=4).value)),
            (3, text(sheet.cell(row=row, column=5).value), text(sheet.cell(row=row, column=6).value)),
            (4, text(sheet.cell(row=row, column=7).value), text(sheet.cell(row=row, column=8).value)),
        ]
        parent: str | None = None
        for level, code, name in chain:
            if not code:
                continue
            if code not in nodes:
                nodes[code] = {
                    "id": code,
                    "parent_id": parent,
                    "level": level,
                    "name": name,
                    "code": code,
                    "sort": order,
                }
                order += 1
            elif nodes[code]["parent_id"] != parent:
                raise ValueError(f"行业编码 {code} 出现多个父节点")
            parent = code
    return list(nodes.values())


def parse_table(sheet, max_col: int, *, start_row: int = 2) -> list[list[str]]:
    rows: list[list[str]] = []
    for row in range(start_row, sheet.max_row + 1):
        values = [text(sheet.cell(row=row, column=col).value) for col in range(1, max_col + 1)]
        if any(values):
            rows.append(values)
    return rows


def parse_i65(sheet) -> list[list[str]]:
    spans, _ = merge_spans(sheet)
    fill: dict[tuple[int, int], str] = {}
    for (start_row, col), (_, end_row) in spans.items():
        value = text(sheet.cell(row=start_row, column=col).value)
        if not value:
            continue
        for row in range(start_row, end_row + 1):
            fill[(row, col)] = value

    rows: list[list[str]] = []
    for row in range(2, sheet.max_row + 1):
        values = []
        for col in range(1, 7):
            value = text(sheet.cell(row=row, column=col).value) or fill.get((row, col), "")
            values.append(value)
        if any(values[1:]):
            rows.append(values)
    return rows


def parse_market(sheet) -> list[dict]:
    nodes: dict[str, dict] = {}
    order = 0
    for row in range(2, sheet.max_row + 1):
        chain = [
            text(sheet.cell(row=row, column=1).value),
            text(sheet.cell(row=row, column=2).value),
            text(sheet.cell(row=row, column=3).value),
        ]
        parent = None
        for level, name in enumerate(chain, start=1):
            if not name:
                continue
            key = f"{level}:" + " / ".join(chain[:level])
            if key not in nodes:
                node_id = f"m{order + 1}"
                nodes[key] = {
                    "id": node_id,
                    "parent_id": parent,
                    "level": level,
                    "name": name,
                    "sort": order,
                }
                order += 1
            parent = nodes[key]["id"]
    return list(nodes.values())


def parse_hierarchy(sheet) -> list[dict]:
    chains: list[dict] = []
    for row in range(2, sheet.max_row + 1):
        side = text(sheet.cell(row=row, column=1).value)
        if not side:
            continue
        levels = []
        for col in range(2, sheet.max_column + 1):
            value = text(sheet.cell(row=row, column=col).value)
            if value and value not in EMPTY_TOKENS:
                levels.append(value)
        chains.append({"side": side, "levels": levels})
    return chains


# ---------------------------------------------------------------------------
# 建库
# ---------------------------------------------------------------------------
def build(source: Path, output: Path) -> dict:
    if not source.exists():
        raise SystemExit(f"找不到源文件：{source}")

    started = time.time()
    workbook = openpyxl.load_workbook(source, data_only=True, read_only=False)
    sheets = set(workbook.sheetnames)
    required = {
        DICT_SHEET,
        INDUSTRY_SHEET,
        DOMAIN_S_SHEET,
        MARKET_SHEET,
        I65_SHEET,
        BANK_SHEET,
        LEVEL_SHEET,
        REGION_COUNTY_SHEET,
        REGION_BELOW_SHEET,
    }
    missing = required - sheets
    if missing:
        raise SystemExit(f"缺少页签：{', '.join(sorted(missing))}")

    print("解析 社会世界模型词典 …")
    dictionary = parse_dictionary(workbook[DICT_SHEET])
    print(f"  {len(dictionary)} 个节点，深度 {max(node['level'] for node in dictionary)}")

    print("解析 表1-行业本体 …")
    industry = parse_industry(workbook[INDUSTRY_SHEET])
    print(f"  {len(industry)} 个节点")

    print("解析 表2-领域本体-S …")
    domain_s = parse_table(workbook[DOMAIN_S_SHEET], 15, start_row=3)
    print(f"  {len(domain_s)} 行")

    print("解析 表2-领域本体-市场监管领域 …")
    market = parse_market(workbook[MARKET_SHEET])
    print(f"  {len(market)} 个节点")

    print("解析 表2-领域本体-I65软件和信息技术服务业 …")
    i65 = parse_i65(workbook[I65_SHEET])
    print(f"  {len(i65)} 行")

    print("解析 表2-领域本体-J6621商业银行服务 …")
    bank = parse_table(workbook[BANK_SHEET], 8)
    print(f"  {len(bank)} 行")

    print("解析 表3-层级本体 …")
    hierarchy = parse_hierarchy(workbook[LEVEL_SHEET])
    print(f"  {len(hierarchy)} 条层级链")

    print("解析 表4-区域本体-区县级 …")
    region_county = parse_table(workbook[REGION_COUNTY_SHEET], 11)
    print(f"  {len(region_county)} 行")

    print("解析 表4-区域本体-区县以下 …")
    region_below = parse_table(workbook[REGION_BELOW_SHEET], 13)
    print(f"  {len(region_below)} 行")

    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + ".tmp")
    if temporary.exists():
        temporary.unlink()

    connection = sqlite3.connect(temporary)
    connection.executescript(
        """
        PRAGMA journal_mode = OFF;
        PRAGMA synchronous = OFF;

        CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);

        CREATE TABLE dict_nodes (
            id          INTEGER PRIMARY KEY,
            parent_id   INTEGER REFERENCES dict_nodes(id),
            level       INTEGER NOT NULL,
            name        TEXT NOT NULL,
            note        TEXT NOT NULL DEFAULT '',
            definition  TEXT NOT NULL DEFAULT '',
            row_start   INTEGER,
            row_end     INTEGER
        );
        CREATE INDEX idx_dict_parent ON dict_nodes(parent_id);

        CREATE TABLE industry_nodes (
            id          TEXT PRIMARY KEY,
            parent_id   TEXT REFERENCES industry_nodes(id),
            level       INTEGER NOT NULL,
            name        TEXT NOT NULL,
            code        TEXT NOT NULL,
            sort        INTEGER NOT NULL
        );
        CREATE INDEX idx_industry_parent ON industry_nodes(parent_id);

        CREATE TABLE market_nodes (
            id          TEXT PRIMARY KEY,
            parent_id   TEXT REFERENCES market_nodes(id),
            level       INTEGER NOT NULL,
            name        TEXT NOT NULL,
            sort        INTEGER NOT NULL
        );
        CREATE INDEX idx_market_parent ON market_nodes(parent_id);

        CREATE TABLE domain_s_rows (
            id       INTEGER PRIMARY KEY,
            c1_code  TEXT, c1_name TEXT,
            c2_code  TEXT, c2_name TEXT,
            c3_code  TEXT, c3_name TEXT,
            c4_code  TEXT, c4_name TEXT,
            org1     TEXT, org2    TEXT, org3    TEXT,
            domain1  TEXT, domain2 TEXT, domain3 TEXT, domain4 TEXT
        );

        CREATE TABLE i65_rows (
            id          INTEGER PRIMARY KEY,
            seq         TEXT,
            industry    TEXT,
            level1      TEXT,
            level2      TEXT,
            level3      TEXT,
            duty        TEXT
        );

        CREATE TABLE bank_rows (
            id          INTEGER PRIMARY KEY,
            seq         TEXT,
            bank        TEXT,
            level1      TEXT,
            level2      TEXT,
            level3      TEXT,
            level4      TEXT,
            min_domain  TEXT,
            leaf        TEXT
        );

        CREATE TABLE hierarchy_rows (
            side    TEXT NOT NULL,
            ord     INTEGER NOT NULL,
            name    TEXT NOT NULL,
            PRIMARY KEY (side, ord)
        );

        CREATE TABLE region_county_rows (
            id          INTEGER PRIMARY KEY,
            level       TEXT,
            prov_code   TEXT, prov_name TEXT,
            city_code   TEXT, city_name TEXT,
            county_code TEXT, county_name TEXT,
            code6       TEXT, roman TEXT, letters TEXT, note TEXT
        );

        CREATE TABLE region_below_rows (
            id          INTEGER PRIMARY KEY,
            level       TEXT,
            prov_code   TEXT, prov_name TEXT,
            city_code   TEXT, city_name TEXT,
            county_code TEXT, county_name TEXT,
            code9       TEXT, code6 TEXT, seq3 TEXT,
            category    TEXT, name TEXT, note TEXT
        );
        """
    )

    connection.executemany(
        "INSERT INTO dict_nodes (id, parent_id, level, name, note, definition, row_start, row_end)"
        " VALUES (:id, :parent_id, :level, :name, :note, :definition, :row_start, :row_end)",
        dictionary,
    )
    connection.executemany(
        "INSERT INTO industry_nodes (id, parent_id, level, name, code, sort)"
        " VALUES (:id, :parent_id, :level, :name, :code, :sort)",
        industry,
    )
    connection.executemany(
        "INSERT INTO market_nodes (id, parent_id, level, name, sort)"
        " VALUES (:id, :parent_id, :level, :name, :sort)",
        market,
    )
    connection.executemany(
        "INSERT INTO domain_s_rows (id, c1_code, c1_name, c2_code, c2_name, c3_code, c3_name,"
        " c4_code, c4_name, org1, org2, org3, domain1, domain2, domain3, domain4)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [(index, *row) for index, row in enumerate(domain_s, start=1)],
    )
    connection.executemany(
        "INSERT INTO i65_rows (id, seq, industry, level1, level2, level3, duty)"
        " VALUES (?,?,?,?,?,?,?)",
        [(index, *row) for index, row in enumerate(i65, start=1)],
    )
    connection.executemany(
        "INSERT INTO bank_rows (id, seq, bank, level1, level2, level3, level4, min_domain, leaf)"
        " VALUES (?,?,?,?,?,?,?,?,?)",
        [(index, *row) for index, row in enumerate(bank, start=1)],
    )
    connection.executemany(
        "INSERT INTO hierarchy_rows (side, ord, name) VALUES (?,?,?)",
        [
            (chain["side"], index, name)
            for chain in hierarchy
            for index, name in enumerate(chain["levels"], start=1)
        ],
    )
    connection.executemany(
        "INSERT INTO region_county_rows (id, level, prov_code, prov_name, city_code, city_name,"
        " county_code, county_name, code6, roman, letters, note)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        [(index, *row) for index, row in enumerate(region_county, start=1)],
    )
    connection.executemany(
        "INSERT INTO region_below_rows (id, level, prov_code, prov_name, city_code, city_name,"
        " county_code, county_name, code9, code6, seq3, category, name, note)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [(index, *row) for index, row in enumerate(region_below, start=1)],
    )

    stats = {
        "dictionary": len(dictionary),
        "industry": len(industry),
        "market": len(market),
        "domain_s": len(domain_s),
        "i65": len(i65),
        "bank": len(bank),
        "hierarchy": len(hierarchy),
        "region_county": len(region_county),
        "region_below": len(region_below),
    }
    metadata = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "source_file": source.name,
        "source_path": str(source),
        "source_size": source.stat().st_size,
        "source_mtime": datetime.fromtimestamp(source.stat().st_mtime).astimezone().isoformat(timespec="seconds"),
        "stats": stats,
        "definition_chars": sum(len(node["definition"]) for node in dictionary),
        "levels": max(node["level"] for node in dictionary),
        "industry_levels": {
            "1": sum(1 for node in industry if node["level"] == 1),
            "2": sum(1 for node in industry if node["level"] == 2),
            "3": sum(1 for node in industry if node["level"] == 3),
            "4": sum(1 for node in industry if node["level"] == 4),
        },
        "market_levels": dict(Counter(node["level"] for node in market)),
    }
    connection.execute(
        "INSERT INTO meta (key, value) VALUES (?, ?)",
        ("dataset", json.dumps(metadata, ensure_ascii=False)),
    )
    connection.commit()
    connection.execute("ANALYZE")
    connection.execute("VACUUM")
    connection.close()

    os.replace(temporary, output)

    elapsed = time.time() - started
    size_mb = output.stat().st_size / 1024 / 1024
    print(f"\n写入 {output}（{size_mb:.1f} MB，{elapsed:.1f}s）")
    print("节点/行统计：", json.dumps(stats, ensure_ascii=False))
    return metadata


def main() -> int:
    parser = argparse.ArgumentParser(description="导入社会世界模型词表词典到信息实体库")
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE, help="源 Excel 路径")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="输出 SQLite 路径")
    args = parser.parse_args()

    if not args.source.exists():
        print(f"源文件不存在：{args.source}", file=sys.stderr)
        return 2

    metadata = build(args.source, args.output)
    print(json.dumps(metadata, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
