"""信息实体库 · 数据访问层。

数据来自 ``scripts/import_info_entity.py`` 生成的 ``app/data/info_entity.db``，
除《社会世界模型词表词典》第一个统计页签外，其余 9 个工作表全部入库：

* 词典 / 行业 / 市场监管领域：树形结构，按 parent 逐层下钻；
* 政府侧领域 / I65 / 商业银行 / 区县级 / 区县以下：明细表，服务端分页与检索；
* 层级本体：政府侧与市场侧两条层级链。
"""

from __future__ import annotations

import json
import sqlite3
import threading
import urllib.parse
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from ..config import INFO_ENTITY_DB

DATASETS: list[dict[str, Any]] = [
    {
        "key": "dictionary",
        "name": "社会世界模型词典",
        "short": "词典",
        "en": "SOCIAL WORLD MODEL DICTIONARY",
        "sheet": "社会世界模型词典",
        "mode": "tree",
        "accent": "cyan",
        "unit": "节点",
        "stat": "dictionary",
        "desc": "以「社会世界模型」为根，展开社会底图、任务范式、信息表达三大分支，最深 13 层；每个节点都带词源学、其他学科与领域知识工程三层定义。",
        "tags": ["13 级", "3 层定义", "全文可检索"],
        "level_names": {1: "总模型", 2: "分支", 3: "子域"},
    },
    {
        "key": "industry",
        "name": "行业本体",
        "short": "行业",
        "en": "INDUSTRY ONTOLOGY",
        "sheet": "表1-行业本体",
        "mode": "tree",
        "accent": "teal",
        "unit": "节点",
        "stat": "industry",
        "desc": "按《国民经济行业分类》展开的门类、大类、中类、小类四层行业树，共 1,382 个最小细分行业。",
        "tags": ["20 门类", "97 大类", "1,382 小类"],
        "level_names": {1: "门类", 2: "大类", 3: "中类", 4: "小类"},
    },
    {
        "key": "domain-s",
        "name": "领域本体 · 政府侧",
        "short": "政府侧领域",
        "en": "GOVERNMENT DOMAIN",
        "sheet": "表2-领域本体-S",
        "mode": "table",
        "accent": "violet",
        "unit": "行",
        "stat": "domain_s",
        "table": "domain_s_rows",
        "desc": "政府侧领域本体明细：按部委、司局、处室与职责逐级拆解公共管理、社会保障和社会组织门类。源表说明：数据由大模型从互联网开源资料采集，准确性与完整性待定；分类按部委—司局—处室—职责四级提取。",
        "tags": ["部委 / 司局 / 处室", "职责细类"],
        "columns": [
            {"key": "c2_code", "label": "大类代码", "hidden": True},
            {"key": "c2_name", "label": "大类", "width": 12},
            {"key": "c3_code", "label": "中类代码", "hidden": True},
            {"key": "c3_name", "label": "中类", "width": 12},
            {"key": "c4_code", "label": "小类代码", "hidden": True},
            {"key": "c4_name", "label": "小类名称", "width": 12},
            {"key": "org1", "label": "一级组织机构", "width": 8},
            {"key": "org2", "label": "二级组织机构", "width": 8},
            {"key": "org3", "label": "三级组织机构", "width": 8},
            {"key": "domain1", "label": "领域大类", "width": 8},
            {"key": "domain2", "label": "领域中类", "width": 8},
            {"key": "domain3", "label": "领域小类", "width": 8},
            {"key": "domain4", "label": "领域细类", "width": 16},
        ],
        "search": ["c2_code", "c2_name", "c3_code", "c3_name", "c4_code", "c4_name", "org1", "org2", "org3", "domain1", "domain2", "domain3", "domain4"],
        "filters": [{"key": "org1", "label": "一级组织机构", "column": "org1"}],
    },
    {
        "key": "market",
        "name": "领域本体 · 市场监管",
        "short": "市场监管",
        "en": "MARKET SUPERVISION DOMAIN",
        "sheet": "表2-领域本体-市场监管领域",
        "mode": "tree",
        "accent": "amber",
        "unit": "节点",
        "stat": "market",
        "desc": "市场监管领域的领域本体：1 个一级领域、16 个二级领域、121 个三级领域，按领域层级逐级展开。",
        "tags": ["1 一级", "16 二级", "121 三级"],
        "level_names": {1: "一级领域", 2: "二级领域", 3: "三级领域"},
    },
    {
        "key": "i65",
        "name": "领域本体 · 软件与信息技术服务",
        "short": "软件与信息服务",
        "en": "SOFTWARE & IT SERVICES DOMAIN",
        "sheet": "表2-领域本体-I65软件和信息技术服务业",
        "mode": "table",
        "accent": "blue",
        "unit": "行",
        "stat": "i65",
        "table": "i65_rows",
        "desc": "软件和信息技术服务业 20 家企业组织架构样本：行业、一级领域、二级领域、三级领域与职责说明。",
        "tags": ["20 家企业", "组织架构样本"],
        "columns": [
            {"key": "industry", "label": "行业 / 企业", "width": 16},
            {"key": "level1", "label": "一级领域", "width": 15},
            {"key": "level2", "label": "二级领域", "width": 16},
            {"key": "level3", "label": "三级领域", "width": 11},
            {"key": "duty", "label": "职责说明", "wide": True, "width": 42},
        ],
        "search": ["industry", "level1", "level2", "level3", "duty"],
        "filters": [{"key": "industry", "label": "行业 / 企业", "column": "industry"}],
    },
    {
        "key": "bank",
        "name": "领域本体 · 商业银行",
        "short": "商业银行",
        "en": "COMMERCIAL BANK DOMAIN",
        "sheet": "表2-领域本体-J6621商业银行服务",
        "mode": "table",
        "accent": "gold",
        "unit": "行",
        "stat": "bank",
        "table": "bank_rows",
        "desc": "商业银行服务领域本体：公司金融、渠道运营、国际结算、风险管理等 5 个一级领域及其职责事项。",
        "tags": ["5 个一级领域", "职责事项"],
        "columns": [
            {"key": "level1", "label": "一级领域", "width": 12},
            {"key": "level2", "label": "二级领域", "width": 14},
            {"key": "level3", "label": "三级领域", "width": 16},
            {"key": "level4", "label": "四级领域", "width": 18},
            {"key": "min_domain", "label": "最小领域", "width": 20},
            {"key": "leaf", "label": "叶子层级", "width": 20},
        ],
        "search": ["bank", "level1", "level2", "level3", "level4", "min_domain", "leaf"],
        "filters": [{"key": "level1", "label": "一级领域", "column": "level1"}],
    },
    {
        "key": "hierarchy",
        "name": "层级本体",
        "short": "层级",
        "en": "HIERARCHY ONTOLOGY",
        "sheet": "表3-层级本体",
        "mode": "board",
        "accent": "cyan",
        "unit": "条链",
        "stat": "hierarchy",
        "desc": "全层级的政府侧与市场侧参照：政府侧从中央到村级 6 级，市场侧从总部到八级 8 级。",
        "tags": ["政府侧 6 级", "市场侧 8 级"],
    },
    {
        "key": "region-county",
        "name": "区域本体 · 区县级",
        "short": "区县级",
        "en": "REGION · COUNTY LEVEL",
        "sheet": "表4-区域本体-区县级",
        "mode": "table",
        "accent": "violet",
        "unit": "行",
        "stat": "region_county",
        "table": "region_county_rows",
        "desc": "省、地、县三级行政区划本体，含 6 位数字码、罗马字母拼写与字母码。",
        "tags": ["34 个省级", "330 个地级", "2,865 个县级"],
        "columns": [
            {"key": "level", "label": "层级", "width": 8},
            {"key": "prov_code", "label": "省级代码", "width": 8},
            {"key": "prov_name", "label": "省级名称", "width": 10},
            {"key": "city_code", "label": "地级代码", "width": 8},
            {"key": "city_name", "label": "地级名称", "width": 10},
            {"key": "county_code", "label": "县级代码", "width": 8},
            {"key": "county_name", "label": "县级名称", "width": 10},
            {"key": "code6", "label": "数字码(6位)", "width": 8},
            {"key": "roman", "label": "罗马字母拼写", "width": 10},
            {"key": "letters", "label": "字母码", "width": 6},
            {"key": "note", "label": "备注", "wide": True, "width": 14},
        ],
        "search": ["prov_name", "city_name", "county_name", "code6", "roman", "letters", "note"],
        "filters": [
            {"key": "prov_name", "label": "省级", "column": "prov_name"},
            {"key": "level", "label": "层级", "column": "level"},
        ],
    },
    {
        "key": "region-below",
        "name": "区域本体 · 区县以下",
        "short": "区县以下",
        "en": "REGION · BELOW COUNTY",
        "sheet": "表4-区域本体-区县以下",
        "mode": "table",
        "accent": "teal",
        "unit": "行",
        "stat": "region_below",
        "table": "region_below_rows",
        "desc": "区县以下的街道、镇、乡三级区划本体，含 9 位行政区划码、类别与所属区县。",
        "tags": ["9,183 街道", "21,438 镇", "7,997 乡"],
        "columns": [
            {"key": "level", "label": "层级", "width": 10},
            {"key": "prov_name", "label": "省级", "width": 8},
            {"key": "city_name", "label": "地级", "width": 7},
            {"key": "county_name", "label": "县级", "width": 8},
            {"key": "code9", "label": "9位行政区划码", "width": 10},
            {"key": "code6", "label": "前段6位码", "width": 8},
            {"key": "seq3", "label": "后段3位序", "width": 7},
            {"key": "category", "label": "类别", "width": 6},
            {"key": "name", "label": "区划名称", "width": 16},
            {"key": "note", "label": "备注", "wide": True, "width": 20},
        ],
        "search": ["prov_name", "city_name", "county_name", "code9", "code6", "seq3", "category", "name", "note"],
        "filters": [
            {"key": "prov_name", "label": "省级", "column": "prov_name"},
            {"key": "category", "label": "类别", "column": "category"},
        ],
    },
]

DATASETS_BY_KEY = {dataset["key"]: dataset for dataset in DATASETS}


class InfoEntityError(RuntimeError):
    """信息实体库不可用。"""


# ---------------------------------------------------------------------------
# 连接与缓存
# ---------------------------------------------------------------------------
_lock = threading.RLock()
_cache: dict[str, Any] = {"mtime": None, "meta": None, "trees": {}}


def _db_mtime() -> float:
    try:
        return INFO_ENTITY_DB.stat().st_mtime
    except OSError as exc:  # pragma: no cover - 取决于部署环境
        raise InfoEntityError("信息实体库尚未导入，请运行 python scripts/import_info_entity.py") from exc


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    _db_mtime()
    uri = "file:" + urllib.parse.quote(INFO_ENTITY_DB.as_posix(), safe="/:") + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
    finally:
        connection.close()


def _read_metadata(connection: sqlite3.Connection) -> dict[str, Any]:
    row = connection.execute("SELECT value FROM meta WHERE key = 'dataset'").fetchone()
    return json.loads(row["value"]) if row else {}


def _like(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _facets(connection: sqlite3.Connection, dataset: dict[str, Any]) -> list[dict[str, Any]]:
    facets = []
    for config in dataset.get("filters", []):
        column = config["column"]
        rows = connection.execute(
            f"SELECT {column} AS value, COUNT(*) AS count FROM {dataset['table']}"
            f" WHERE {column} <> '' GROUP BY {column} ORDER BY count DESC, value ASC LIMIT 300"
        ).fetchall()
        facets.append(
            {
                "key": config["key"],
                "label": config["label"],
                "options": [{"value": row["value"], "count": row["count"]} for row in rows],
            }
        )
    return facets


def _build_meta(connection: sqlite3.Connection) -> dict[str, Any]:
    metadata = _read_metadata(connection)
    stats = metadata.get("stats", {})
    datasets = []
    for dataset in DATASETS:
        item = {key: value for key, value in dataset.items() if key not in {"stat", "table", "columns", "search", "filters", "level_names"}}
        item["count"] = stats.get(dataset["stat"], 0)
        item["count_label"] = f"{item['count']:,} {dataset['unit']}"
        if dataset["mode"] == "table":
            item["columns"] = dataset["columns"]
            item["facets"] = _facets(connection, dataset)
        if "level_names" in dataset:
            item["level_names"] = dataset["level_names"]
        datasets.append(item)

    totals = {
        "datasets": len(datasets),
        "dictionary": stats.get("dictionary", 0),
        "industry": stats.get("industry", 0),
        "market": stats.get("market", 0),
        "entries": sum(stats.get(key, 0) for key in ("domain_s", "i65", "bank", "region_county", "region_below")),
        "definitions": metadata.get("definition_chars", 0),
        "levels": metadata.get("levels", 13),
    }
    return {
        "generated_at": metadata.get("generated_at", ""),
        "source": {
            "file": metadata.get("source_file", ""),
            "sheet_count": 1 + len(datasets),
            "excluded": "社会世界模型词表（统计页签）",
            "size": metadata.get("source_size", 0),
        },
        "totals": totals,
        "datasets": datasets,
    }


def meta() -> dict[str, Any]:
    """返回页面所需的全部数据集元信息（带进程内缓存）。"""
    mtime = _db_mtime()
    with _lock:
        if _cache["mtime"] == mtime and _cache["meta"] is not None:
            return _cache["meta"]
        with _connect() as connection:
            built = _build_meta(connection)
        _cache.update({"mtime": mtime, "meta": built, "trees": {}})
        return built


def _get_dataset(key: str) -> dict[str, Any]:
    dataset = DATASETS_BY_KEY.get(key)
    if not dataset:
        raise KeyError(key)
    return dataset


# ---------------------------------------------------------------------------
# 树形数据
# ---------------------------------------------------------------------------
_TREE_SQL = {
    "dictionary": (
        "SELECT id, parent_id, level, name, note,"
        " (SELECT COUNT(*) FROM dict_nodes child WHERE child.parent_id = node.id) AS children"
        " FROM dict_nodes node ORDER BY id"
    ),
    "industry": (
        "SELECT id, parent_id, level, name, code,"
        " (SELECT COUNT(*) FROM industry_nodes child WHERE child.parent_id = node.id) AS children"
        " FROM industry_nodes node ORDER BY sort"
    ),
    "market": (
        "SELECT id, parent_id, level, name,"
        " (SELECT COUNT(*) FROM market_nodes child WHERE child.parent_id = node.id) AS children"
        " FROM market_nodes node ORDER BY sort"
    ),
}


def tree(key: str) -> dict[str, Any]:
    """返回整棵树的紧凑节点数组：[id, parent, level, name, note, child_count]。"""
    dataset = _get_dataset(key)
    if dataset["mode"] != "tree":
        raise ValueError("该数据集不是树形结构")
    mtime = _db_mtime()
    with _lock:
        trees = _cache["trees"]
        if mtime != _cache["mtime"]:
            trees = {}
            _cache.update({"mtime": mtime, "meta": None, "trees": trees})
        if key in trees:
            return trees[key]
    with _connect() as connection:
        nodes = []
        for row in connection.execute(_TREE_SQL[key]):
            note = row["note"] if key == "dictionary" else (row["code"] if key == "industry" else "")
            nodes.append([row["id"], row["parent_id"], row["level"], row["name"], note, row["children"]])
        payload = {
            "key": key,
            "mode": "tree",
            "count": len(nodes),
            "level_names": dataset.get("level_names", {}),
            "nodes": nodes,
        }
    with _lock:
        _cache["trees"][key] = payload
    return payload


def _path(connection: sqlite3.Connection, key: str, node_id: Any) -> list[dict[str, Any]]:
    if key == "dictionary":
        table, id_col = "dict_nodes", "id"
    elif key == "industry":
        table, id_col = "industry_nodes", "id"
    else:
        table, id_col = "market_nodes", "id"
    rows = connection.execute(
        f"WITH RECURSIVE up(id, parent_id, level, name, depth) AS ("
        f"  SELECT id, parent_id, level, name, 0 FROM {table} WHERE {id_col} = ?"
        f"  UNION ALL"
        f"  SELECT node.id, node.parent_id, node.level, node.name, up.depth + 1"
        f"  FROM {table} node JOIN up ON node.id = up.parent_id"
        f") SELECT id, level, name, depth FROM up ORDER BY depth DESC",
        (node_id,),
    ).fetchall()
    return [{"id": row["id"], "level": row["level"], "name": row["name"]} for row in rows]


def node(key: str, node_id: str) -> dict[str, Any]:
    dataset = _get_dataset(key)
    if dataset["mode"] != "tree":
        raise ValueError("该数据集不是树形结构")
    with _connect() as connection:
        if key == "dictionary":
            row = connection.execute(
                "SELECT id, parent_id, level, name, note, definition FROM dict_nodes WHERE id = ?",
                (node_id,),
            ).fetchone()
            if not row:
                raise KeyError(node_id)
            children = connection.execute(
                "SELECT COUNT(*) FROM dict_nodes WHERE parent_id = ?", (row["id"],)
            ).fetchone()[0]
            return {
                "key": key,
                "id": row["id"],
                "level": row["level"],
                "name": row["name"],
                "note": row["note"],
                "definition": row["definition"],
                "ancestors": _path(connection, key, row["id"]),
                "children": children,
            }
        if key == "industry":
            row = connection.execute(
                "SELECT id, parent_id, level, name, code FROM industry_nodes WHERE id = ?",
                (node_id,),
            ).fetchone()
            if not row:
                raise KeyError(node_id)
            children = connection.execute(
                "SELECT COUNT(*) FROM industry_nodes WHERE parent_id = ?", (row["id"],)
            ).fetchone()[0]
            return {
                "key": key,
                "id": row["id"],
                "level": row["level"],
                "name": row["name"],
                "code": row["code"],
                "ancestors": _path(connection, key, row["id"]),
                "children": children,
            }
        row = connection.execute(
            "SELECT id, parent_id, level, name FROM market_nodes WHERE id = ?", (node_id,)
        ).fetchone()
        if not row:
            raise KeyError(node_id)
        children = connection.execute(
            "SELECT COUNT(*) FROM market_nodes WHERE parent_id = ?", (row["id"],)
        ).fetchone()[0]
        return {
            "key": key,
            "id": row["id"],
            "level": row["level"],
            "name": row["name"],
            "ancestors": _path(connection, key, row["id"]),
            "children": children,
        }


# ---------------------------------------------------------------------------
# 词典检索
# ---------------------------------------------------------------------------
def search_dictionary(query: str, limit: int = 60) -> dict[str, Any]:
    query = query.strip()
    if not query:
        return {"query": query, "total": 0, "results": []}
    pattern = _like(query)
    limit = max(1, min(limit, 200))
    with _connect() as connection:
        total = connection.execute(
            "SELECT COUNT(*) FROM dict_nodes"
            " WHERE name LIKE ? ESCAPE '\\' OR note LIKE ? ESCAPE '\\' OR definition LIKE ? ESCAPE '\\'",
            (pattern, pattern, pattern),
        ).fetchone()[0]
        rows = connection.execute(
            "SELECT id, level, name, note, definition,"
            " CASE WHEN instr(definition, ?) > 0"
            "      THEN substr(definition, max(instr(definition, ?) - 36, 1), 160)"
            "      ELSE substr(definition, 1, 120) END AS snippet"
            " FROM dict_nodes"
            " WHERE name LIKE ? ESCAPE '\\' OR note LIKE ? ESCAPE '\\' OR definition LIKE ? ESCAPE '\\'"
            " ORDER BY CASE WHEN name LIKE ? ESCAPE '\\' THEN 0 WHEN note LIKE ? ESCAPE '\\' THEN 1 ELSE 2 END,"
            " level ASC, id ASC LIMIT ?",
            (query, query, pattern, pattern, pattern, pattern, pattern, limit),
        ).fetchall()
        parent_map = {
            row["id"]: (row["parent_id"], row["level"], row["name"])
            for row in connection.execute("SELECT id, parent_id, level, name FROM dict_nodes")
        }

    def path_for(node_id: int) -> list[dict[str, Any]]:
        chain: list[dict[str, Any]] = []
        current = node_id
        seen: set[int] = set()
        while current is not None and current in parent_map and current not in seen:
            seen.add(current)
            parent_id, level, name = parent_map[current]
            chain.append({"id": current, "level": level, "name": name})
            current = parent_id
        chain.reverse()
        return chain

    results = []
    for row in rows:
        snippet = row["snippet"] or ""
        results.append(
            {
                "id": row["id"],
                "level": row["level"],
                "name": row["name"],
                "note": row["note"],
                "snippet": snippet,
                "path": path_for(row["id"]),
            }
        )
    return {"query": query, "total": total, "results": results}


# ---------------------------------------------------------------------------
# 明细表
# ---------------------------------------------------------------------------
def rows(
    key: str,
    *,
    page: int = 1,
    page_size: int = 50,
    query: str = "",
    filters: dict[str, str] | None = None,
) -> dict[str, Any]:
    dataset = _get_dataset(key)
    if dataset["mode"] != "table":
        raise ValueError("该数据集不是明细表")
    page = max(1, page)
    page_size = max(10, min(page_size, 200))
    filters = filters or {}

    where: list[str] = []
    params: list[Any] = []
    if query.strip():
        pattern = _like(query.strip())
        search_clause = " OR ".join(f"{column} LIKE ? ESCAPE '\\'" for column in dataset["search"])
        where.append(f"({search_clause})")
        params.extend([pattern] * len(dataset["search"]))
    for config in dataset.get("filters", []):
        value = filters.get(config["key"], "").strip()
        if value:
            where.append(f"{config['column']} = ?")
            params.append(value)
    clause = (" WHERE " + " AND ".join(where)) if where else ""

    with _connect() as connection:
        total = connection.execute(f"SELECT COUNT(*) FROM {dataset['table']}{clause}", params).fetchone()[0]
        pages = max(1, (total + page_size - 1) // page_size)
        page = min(page, pages)
        offset = (page - 1) * page_size
        select = ", ".join(column["key"] for column in dataset["columns"])
        fetched = connection.execute(
            f"SELECT {select} FROM {dataset['table']}{clause} ORDER BY id LIMIT ? OFFSET ?",
            [*params, page_size, offset],
        ).fetchall()

    return {
        "key": key,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
        "columns": dataset["columns"],
        "rows": [[row[column["key"]] for column in dataset["columns"]] for row in fetched],
    }


# ---------------------------------------------------------------------------
# 层级链
# ---------------------------------------------------------------------------
def hierarchy() -> dict[str, Any]:
    with _connect() as connection:
        rows_data = connection.execute(
            "SELECT side, ord, name FROM hierarchy_rows"
            " ORDER BY CASE side WHEN '政府侧层级' THEN 0 ELSE 1 END, ord"
        ).fetchall()
    chains: list[dict[str, Any]] = []
    for row in rows_data:
        if not chains or chains[-1]["side"] != row["side"]:
            chains.append({"side": row["side"], "levels": []})
        chains[-1]["levels"].append(row["name"])
    return {"chains": chains}


def health() -> dict[str, Any]:
    with _connect() as connection:
        connection.execute("SELECT 1").fetchone()
    return {
        "status": "ok",
        "db": str(INFO_ENTITY_DB),
        "generated_at": meta()["generated_at"],
        "datasets": len(DATASETS),
    }
