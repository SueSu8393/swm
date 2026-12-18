#!/usr/bin/env python
"""由《社会世界模型词表词典》Excel 生成 SWM 社会世界模型本体与挂载 OWL。

输入页签
--------
* ``社会世界模型词表``／``社会世界模型词典``：十三层词表与逐条定义，构成词表骨架；
* ``表1-行业本体``：门类 / 大类，作为「行业」底图的下位概念；
* ``表2-领域本体-市场监管领域``：一级 / 二级 / 三级领域，作为「政府侧领域」示例分支；
* ``表3-层级本体``：政府侧 / 市场侧层级；
* ``表4-区域本体-区县级``：省级行政区，生成为个体。

输出 ``data/ontology/``
------------------------
* ``swm-social-world.json``：核心本体（工作台默认本体，词表前五层 + 四张附表数据）
* ``swm-social-world.owl`` / ``.ttl``：核心本体 OWL 文件
* ``swm-vocabulary.owl`` / ``.ttl``：完整十三层词表 OWL（13,000+ 个概念类，供 Protégé 使用）
* ``manifest.json``：挂载清单（页面读取并渲染「OWL 已挂载」面板）

用法::

    python scripts/build_swm_ontology.py
    python scripts/build_swm_ontology.py --source "D:/xxx.xlsx" --out-dir data/ontology
    python scripts/build_swm_ontology.py --skip-vocabulary      # 只生成核心本体
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(BASE_DIR))

try:
    import openpyxl
except ImportError:  # pragma: no cover - 只在重新生成时提示
    sys.exit("需要 openpyxl：python -m pip install openpyxl")

import import_info_entity as ie

from app.services import owl
from app.services.ontology import (
    DEFAULT_IRI,
    DEFAULT_PREFIX,
    normalize_model,
)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

DEFAULT_SOURCE = Path(
    os.getenv(
        "SWM_ONTOLOGY_XLSX",
        r"C:\Users\einst\Desktop\本体\Kingsware\【本体建模】社会世界模型词表词典 - 20261201-V1.xlsx",
    )
)
DEFAULT_OUT = BASE_DIR / "data" / "ontology"

VOCAB_SHEET = "社会世界模型词表"
DICT_SHEET = "社会世界模型词典"
INDUSTRY_SHEET = "表1-行业本体"
MARKET_SHEET = "表2-领域本体-市场监管领域"
LEVEL_SHEET = "表3-层级本体"
REGION_SHEET = "表4-区域本体-区县级"

CORE_MAX_LEVEL = 5
MAX_COMMENT = 1500

# 词表前五层中「粒度阶梯」节点：它们不是上位概念（如「省级」并不是「中央」的子类），
# 实际数据由表1 / 表3 / 表4 展开，因此核心本体改为按附表建立概念与个体。
LADDER_CODES = {
    "1.1.1.1": "门类",       # 行业 → 门类（20）
    "1.1.1.1.1": "大类",     # 门类 → 大类（17）
    "1.1.3.1.1": "中央",     # 政府侧 → 中央
    "1.1.3.2.1": "总部",     # 市场侧 → 总部
    "1.1.4.1": "省级",       # 区域 → 省级（32）
    "1.1.4.1.1": "地级",     # 省级 → 地级（333）
}

_TABLE_REF_RE = re.compile(r"[（(]\s*详见[^）)]*[）)]")
_TRAILING_PAREN_RE = re.compile(r"\s*[（(][^（）()]*[）)]\s*$")
_EMPTY_PAREN_RE = re.compile(r"[（(]\s*[）)]")


# ---------------------------------------------------------------------------
# 文本工具
# ---------------------------------------------------------------------------
def clean_label(raw: str) -> tuple[str, list[str]]:
    """把词表单元格名称清理为可读标签，返回（标签, 被剥离的括注）。"""

    text = re.sub(r"\s+", " ", str(raw or "")).strip()
    notes: list[str] = []
    for match in _TABLE_REF_RE.finditer(text):
        notes.append(match.group(0).strip())
    text = _TABLE_REF_RE.sub("", text).strip()

    while True:
        match = _TRAILING_PAREN_RE.search(text)
        if not match:
            break
        removed = match.group(0).strip()
        candidate = text[: match.start()].strip()
        if not candidate:
            break
        notes.append(removed)
        text = candidate

    text = _EMPTY_PAREN_RE.sub("", text).strip()
    text = text.strip(" ·—-")
    return text or str(raw or "").strip(), notes


def shorten(text: str, limit: int = MAX_COMMENT) -> str:
    text = re.sub(r"[ \t]+", " ", str(text or "")).strip()
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def human_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{size} B"


# ---------------------------------------------------------------------------
# 词表树
# ---------------------------------------------------------------------------
def build_tree(nodes: list[dict]) -> tuple[dict[int, dict], dict[int, list[dict]], dict[int, str]]:
    by_id = {node["id"]: node for node in nodes}
    children: dict[int, list[dict]] = defaultdict(list)
    for node in nodes:
        if node["parent_id"]:
            children[node["parent_id"]].append(node)

    code: dict[int, str] = {}

    def walk(node: dict, prefix: str) -> None:
        code[node["id"]] = prefix
        for index, child in enumerate(children[node["id"]]):
            walk(child, f"{prefix}.{index + 1}")

    roots = [node for node in nodes if not node["parent_id"]]
    for index, root in enumerate(roots):
        walk(root, "1" if index == 0 else f"r{index + 1}")
    return by_id, children, code


def class_id(code: str) -> str:
    return "swmC" + code.replace(".", "_")


def node_annotations(node: dict, code: str) -> list[dict[str, str]]:
    annotations = [{"property": "skos:notation", "value": code, "lang": ""}]
    cleaned, _ = clean_label(node["name"])
    raw = re.sub(r"\s+", " ", str(node["name"])).strip()
    if raw and raw != cleaned:
        annotations.append({"property": "skos:altLabel", "value": raw, "lang": "zh"})
    if node.get("note"):
        annotations.append({"property": "skos:scopeNote", "value": shorten(node["note"]), "lang": "zh"})
    return annotations


def class_record(
    ident: str,
    label: str,
    comment: str,
    parents: list[str] | None = None,
    *,
    annotations: list[dict[str, str]] | None = None,
    restrictions: list[dict] | None = None,
    disjoints: list[str] | None = None,
) -> dict:
    return {
        "id": ident,
        "label": label,
        "comment": shorten(comment),
        "parents": parents or [],
        "equivalents": [],
        "disjoints": disjoints or [],
        "restrictions": restrictions or [],
        "annotations": annotations or [],
    }


def data_property(
    ident: str,
    label: str,
    domain: list[str],
    range_: str,
    comment: str,
    *,
    functional: bool = False,
) -> dict:
    return {
        "id": ident,
        "label": label,
        "comment": comment,
        "parents": [],
        "domain": domain,
        "range": range_,
        "functional": functional,
        "annotations": [],
    }


def object_property(
    ident: str,
    label: str,
    domain: list[str],
    range_: list[str],
    comment: str,
    *,
    inverse: str = "",
    characteristics: list[str] | None = None,
) -> dict:
    return {
        "id": ident,
        "label": label,
        "comment": comment,
        "parents": [],
        "domain": domain,
        "range": range_,
        "inverse": inverse,
        "characteristics": characteristics or [],
        "annotations": [],
    }


# ---------------------------------------------------------------------------
# 核心本体
# ---------------------------------------------------------------------------
def build_core(
    workbook,
    *,
    source_name: str,
    generated_at: datetime,
    signature: str,
) -> tuple[dict, dict]:
    """组装核心本体模型并返回（模型, 统计）。"""

    dict_nodes = ie.parse_dictionary(workbook[DICT_SHEET])
    _by_id, children, codes = build_tree(dict_nodes)
    roots = [node for node in dict_nodes if not node["parent_id"]]
    if not roots:
        raise SystemExit("词典页签没有解析到根节点")
    root = roots[0]

    # 1) 词表前五层（去掉粒度阶梯节点及其后代）
    dropped: set[int] = set()
    for node in dict_nodes:
        code = codes[node["id"]]
        ladder = LADDER_CODES.get(code)
        if ladder is None:
            continue
        cleaned, _ = clean_label(node["name"])
        if not cleaned.startswith(ladder):
            continue
        stack = [node]
        while stack:
            current = stack.pop()
            dropped.add(current["id"])
            stack.extend(children[current["id"]])

    classes: list[dict] = []
    seen_ids: set[str] = set()

    def add_class(record: dict) -> None:
        if record["id"] in seen_ids:
            raise SystemExit(f"概念类标识重复：{record['id']}")
        seen_ids.add(record["id"])
        classes.append(record)

    for node in dict_nodes:
        if node["level"] > CORE_MAX_LEVEL or node["id"] in dropped:
            continue
        code = codes[node["id"]]
        label, _ = clean_label(node["name"])
        parent_id = node["parent_id"]
        parents = [class_id(codes[parent_id])] if parent_id else []
        definition = node.get("definition") or ""
        comment = f"{definition}" if definition else f"词表第 {node['level']} 层词条：{label}"
        add_class(
            class_record(
                class_id(code),
                label,
                shorten(comment),
                parents,
                annotations=node_annotations(node, code),
            )
        )

    core_anchor: dict[str, str] = {
        "社会世界模型": class_id(codes[root["id"]]),
        "社会底图": class_id("1.1"),
        "任务范式": class_id("1.2"),
        "信息表达": class_id("1.3"),
        "行业": class_id("1.1.1"),
        "领域": class_id("1.1.2"),
        "层级": class_id("1.1.3"),
        "区域": class_id("1.1.4"),
        "政府侧": class_id("1.1.3.1"),
        "市场侧": class_id("1.1.3.2"),
        "政府侧领域": class_id("1.1.2.1"),
        "需求侧领域": class_id("1.1.2.2"),
        "主动系统": class_id("1.2.1"),
        "对象系统": class_id("1.2.7"),
        "知识制导": class_id("1.2.5"),
        "程序性知识": class_id("1.2.5.1"),
        "知识信息": class_id("1.3.1"),
        "事实信息": class_id("1.3.2"),
        "主体": class_id("1.2.1.1"),
        "行为": class_id("1.2.1.2"),
        "客体": class_id("1.2.1.3"),
        "时间": class_id("1.2.1.4"),
        "空间": class_id("1.2.1.5"),
        "组织": class_id("1.2.1.1.1"),
        "自然人": class_id("1.2.1.1.2"),
        "资源客体": class_id("1.2.1.3.1"),
        "产品客体": class_id("1.2.1.3.2"),
        "时点": class_id("1.2.1.4.1"),
    }
    for name, ident in core_anchor.items():
        if ident not in seen_ids:
            raise SystemExit(f"核心锚点缺失：{name}（{ident}）")

    # 2) 表1-行业本体：门类（20）与大类
    industry_nodes = ie.parse_industry(workbook[INDUSTRY_SHEET])
    industry_added = 0
    for node in industry_nodes:
        if node["level"] not in (1, 2):
            continue
        ident = f"swmInd_{node['code']}"
        if node["level"] == 1:
            parents = [core_anchor["行业"]]
            kind = "行业门类"
        else:
            parents = [f"swmInd_{node['parent_id']}"]
            kind = "行业大类"
        add_class(
            class_record(
                ident,
                node["name"],
                f"{kind} {node['code']}：{node['name']}（表1-行业本体，第 {node['level']} 级）",
                parents,
                annotations=[{"property": "skos:notation", "value": node["code"], "lang": ""}],
            )
        )
        industry_added += 1

    # 3) 表2-领域本体-市场监管领域：一级 / 二级 / 三级领域
    market_nodes = ie.parse_market(workbook[MARKET_SHEET])
    market_added = 0
    for node in market_nodes:
        ident = f"swmDom_{node['id']}"
        if node["level"] == 1:
            parents = [core_anchor["政府侧领域"]]
        else:
            parents = [f"swmDom_{node['parent_id']}"]
        add_class(
            class_record(
                ident,
                node["name"],
                f"{node['level']} 级领域：{node['name']}（表2-领域本体-市场监管领域）",
                parents,
                annotations=[{"property": "skos:notation", "value": f"市场监管/{node['level']}", "lang": ""}],
            )
        )
        market_added += 1

    # 4) 表3-层级本体：政府侧 / 市场侧层级
    hierarchy = ie.parse_hierarchy(workbook[LEVEL_SHEET])
    hierarchy_added = 0
    for chain in hierarchy:
        side = chain["side"]
        parent = core_anchor["政府侧"] if "政府" in side else core_anchor["市场侧"]
        for index, name in enumerate(chain["levels"], start=1):
            ident = f"swmLevel_{'gov' if '政府' in side else 'mkt'}_{index}"
            add_class(
                class_record(
                    ident,
                    name,
                    f"{side}第 {index} 级：{name}（表3-层级本体）",
                    [parent],
                    annotations=[{"property": "skos:notation", "value": f"{side}/{index}", "lang": ""}],
                )
            )
            hierarchy_added += 1

    # 5) 表4-区域本体：区域层级概念 + 省级行政区个体
    region_levels = [
        ("swmRegion_prov", "省级行政区", "表4-区域本体 省级（GB/T 2260 前两位）"),
        ("swmRegion_city", "地级行政区", "表4-区域本体 地级（省以下地级市 / 地区 / 自治州）"),
        ("swmRegion_county", "县级行政区", "表4-区域本体 县级（市辖区 / 县 / 县级市）"),
        ("swmRegion_street", "乡级行政区", "表4-区域本体-区县以下 街道 / 镇 / 乡"),
    ]
    for ident, label, comment in region_levels:
        add_class(
            class_record(
                ident,
                label,
                comment,
                [core_anchor["区域"]],
                annotations=[{"property": "skos:notation", "value": ident.rsplit("_", 1)[-1], "lang": ""}],
            )
        )

    region_rows = ie.parse_table(workbook[REGION_SHEET], 11)
    provinces: dict[str, dict] = {}
    for row in region_rows:
        if len(row) < 10:
            continue
        level, _, prov_name, _, _, _, _, code, roman, letter = row[:10]
        if level != "省级" or not prov_name or not code:
            continue
        provinces.setdefault(code, {"name": prov_name, "code": code, "roman": roman, "letter": letter})

    individuals: list[dict] = []
    for code, province in sorted(provinces.items()):
        assertions = [
            {"property": "hasAdminCode", "value": code, "value_type": "literal", "datatype": "xsd:string", "lang": ""},
        ]
        if province["roman"]:
            assertions.append(
                {"property": "hasRomanizedName", "value": province["roman"], "value_type": "literal", "datatype": "xsd:string", "lang": ""}
            )
        if province["letter"]:
            assertions.append(
                {"property": "hasLetterCode", "value": province["letter"], "value_type": "literal", "datatype": "xsd:string", "lang": ""}
            )
        individuals.append(
            {
                "id": f"swmRegion_{code}",
                "label": province["name"],
                "comment": f"省级行政区：{province['name']}（GB/T 2260 行政区划代码 {code}，表4-区域本体）",
                "types": ["swmRegion_prov"],
                "assertions": assertions,
                "annotations": [],
            }
        )

    # 6) 关系
    object_properties = [
        object_property("hasPart", "包含", [core_anchor["社会世界模型"]], [core_anchor["社会世界模型"]],
                        "整体与部分之间的组成关系；社会世界模型由社会底图、任务范式与信息表达构成。",
                        inverse="partOf", characteristics=["Transitive"]),
        object_property("partOf", "隶属于", [core_anchor["社会世界模型"]], [core_anchor["社会世界模型"]],
                        "部分对整体的隶属关系，与「包含」互逆。", inverse="hasPart"),
        object_property("hasSubject", "涉及主体", [core_anchor["任务范式"]], [core_anchor["主体"]],
                        "任务范式中的系统所涉及的主体（组织或自然人）。"),
        object_property("performs", "实施", [core_anchor["主体"]], [core_anchor["行为"]],
                        "主体实施某一行为。"),
        object_property("actsOn", "作用于", [core_anchor["行为"]], [core_anchor["客体"]],
                        "行为作用于客体的整体关系。"),
        object_property("produces", "产出", [core_anchor["行为"]], [core_anchor["产品客体"]],
                        "行为产出生成客体——产品。"),
        object_property("uses", "使用", [core_anchor["行为"]], [core_anchor["资源客体"]],
                        "行为使用利用客体——资源。"),
        object_property("governedBy", "受…约束", [core_anchor["行为"]], [core_anchor["程序性知识"]],
                        "行为受法律、法规、标准、规范等程序性知识约束。"),
        object_property("occursIn", "发生于", [core_anchor["行为"]], [core_anchor["空间"]],
                        "行为发生的空间。"),
        object_property("occursAt", "发生于时点", [core_anchor["行为"]], [core_anchor["时点"]],
                        "行为发生的时点。"),
        object_property("expresses", "表达", [core_anchor["信息表达"]], [core_anchor["社会底图"]],
                        "信息表达对社会底图（行业 / 领域 / 层级 / 区域）的表达。"),
        object_property("locatedIn", "位于", [core_anchor["组织"]], [core_anchor["区域"]],
                        "组织所在区域。"),
    ]

    data_properties = [
        data_property("hasVocabularyCode", "词表编码", [core_anchor["社会世界模型"]], "xsd:string",
                      "词表中该概念的层级编码，例如 1.2.1.1。", functional=True),
        data_property("hasVocabularyLevel", "词表层级", [core_anchor["社会世界模型"]], "xsd:integer",
                      "词表中该概念所处的层级（1–13）。", functional=True),
        data_property("hasIndustryCode", "行业代码", [core_anchor["行业"]], "xsd:string",
                      "GB/T 4754 行业分类代码（门类 / 大类）。", functional=True),
        data_property("hasAdminCode", "行政区划代码", [core_anchor["区域"]], "xsd:string",
                      "GB/T 2260 行政区划代码。", functional=True),
        data_property("hasRomanizedName", "罗马字母拼写", [core_anchor["区域"]], "xsd:string",
                      "行政区划的罗马字母拼写。"),
        data_property("hasLetterCode", "字母码", [core_anchor["区域"]], "xsd:string",
                      "行政区划的两位字母码。", functional=True),
    ]

    # 7) 类限制（Protégé 中显示为 SubClassOf Restriction）
    restrictions = {
        core_anchor["主动系统"]: [{"on_property": "hasSubject", "kind": "some", "filler": core_anchor["主体"], "cardinality": None}],
        core_anchor["对象系统"]: [{"on_property": "hasSubject", "kind": "some", "filler": core_anchor["主体"], "cardinality": None}],
        core_anchor["行为"]: [{"on_property": "actsOn", "kind": "some", "filler": core_anchor["客体"], "cardinality": None}],
        core_anchor["组织"]: [{"on_property": "locatedIn", "kind": "some", "filler": core_anchor["区域"], "cardinality": None}],
        core_anchor["区域"]: [{"on_property": "hasPart", "kind": "some", "filler": "swmRegion_prov", "cardinality": None}],
        core_anchor["知识信息"]: [{"on_property": "expresses", "kind": "some", "filler": core_anchor["社会底图"], "cardinality": None}],
    }
    for record in classes:
        extra = restrictions.get(record["id"])
        if extra:
            record["restrictions"] = extra

    # 8) 自定义公理
    axioms = [
        {"id": "swm-ax-1", "type": "DisjointClasses", "subject": core_anchor["社会底图"], "object": core_anchor["任务范式"],
         "predicate": "", "note": "社会底图、任务范式、信息表达构成三大支柱，两两互斥。"},
        {"id": "swm-ax-2", "type": "DisjointClasses", "subject": core_anchor["社会底图"], "object": core_anchor["信息表达"],
         "predicate": "", "note": ""},
        {"id": "swm-ax-3", "type": "DisjointClasses", "subject": core_anchor["任务范式"], "object": core_anchor["信息表达"],
         "predicate": "", "note": ""},
        {"id": "swm-ax-4", "type": "DisjointClasses", "subject": core_anchor["政府侧"], "object": core_anchor["市场侧"],
         "predicate": "", "note": "层级分为政府侧与市场侧两类。"},
        {"id": "swm-ax-5", "type": "DisjointClasses", "subject": core_anchor["知识信息"], "object": core_anchor["事实信息"],
         "predicate": "", "note": "知识信息与事实信息是信息表达的两个互斥分支。"},
        {"id": "swm-ax-6", "type": "DisjointClasses", "subject": core_anchor["行业"], "object": core_anchor["领域"],
         "predicate": "", "note": "社会底图的四个维度互不混同。"},
        {"id": "swm-ax-7", "type": "DisjointClasses", "subject": core_anchor["层级"], "object": core_anchor["区域"],
         "predicate": "", "note": ""},
    ]

    # 9) 元信息
    table_sheets = [name for name in workbook.sheetnames if name != VOCAB_SHEET]
    description = (
        "由《社会世界模型词表词典》生成的社会世界模型本体：以社会底图（行业 / 领域 / 层级 / 区域）、"
        "任务范式（主动系统 / 问题 / 目标 / 任务 / 知识 / 事实 / 对象系统）与信息表达（知识信息 / 事实信息）"
        "三大支柱组织社会世界的静态结构与动态过程，并以表1 行业门类 / 大类、表2 市场监管领域、"
        "表3 层级、表4 省级行政区个体承载实际分类数据。"
    )
    annotations = [
        {"property": "dcterms:identifier", "value": signature, "lang": ""},
        {"property": "dcterms:source", "value": f"{source_name}（{len(table_sheets) + 1} 个页签）", "lang": ""},
        {"property": "dcterms:created", "value": generated_at.strftime("%Y-%m-%d"), "lang": ""},
        {
            "property": "skos:note",
            "value": "完整十三层词表另存为 swm-vocabulary.owl 并挂载于 /ontology/swm-vocabulary.owl。",
            "lang": "zh",
        },
    ]

    model = {
        "meta": {
            "name": "社会世界模型 SWM 本体",
            "iri": DEFAULT_IRI,
            "prefix": DEFAULT_PREFIX,
            "description": description,
            "version": "1.0.0",
            "annotations": annotations,
        },
        "classes": classes,
        "object_properties": object_properties,
        "data_properties": data_properties,
        "individuals": individuals,
        "axioms": axioms,
    }

    stats = {
        "classes": len(classes),
        "object_properties": len(object_properties),
        "data_properties": len(data_properties),
        "individuals": len(individuals),
        "axioms": len(axioms),
        "core_levels": CORE_MAX_LEVEL,
        "industry": industry_added,
        "market_domains": market_added,
        "hierarchy_levels": hierarchy_added,
        "regions": len(individuals),
    }
    return model, stats


# ---------------------------------------------------------------------------
# 完整十三层词表（供 OWL 挂载）
# ---------------------------------------------------------------------------
def build_vocabulary(workbook) -> tuple[dict, dict]:
    nodes = ie.parse_dictionary(workbook[DICT_SHEET])
    _by_id, _children, codes = build_tree(nodes)
    roots = [node for node in nodes if not node["parent_id"]]

    classes: list[dict] = []
    for node in nodes:
        code = codes.get(node["id"], "")
        label, _ = clean_label(node["name"])
        ident = f"swmV{node['id']}"
        parents = [f"swmV{node['parent_id']}"] if node["parent_id"] else []
        annotations = [{"property": "skos:notation", "value": code, "lang": ""}]
        raw = re.sub(r"\s+", " ", str(node["name"])).strip()
        if raw and raw != label:
            annotations.append({"property": "skos:altLabel", "value": shorten(raw, 500), "lang": "zh"})
        if node.get("note"):
            annotations.append({"property": "skos:scopeNote", "value": shorten(node["note"], 500), "lang": "zh"})
        classes.append(
            {
                "id": ident,
                "label": label,
                "comment": shorten(node.get("definition") or "", 4000),
                "parents": parents,
                "equivalents": [],
                "disjoints": [],
                "restrictions": [],
                "annotations": annotations,
            }
        )

    model = {
        "meta": {
            "name": "社会世界模型词表（十三层）",
            "iri": "https://ontology.kingsware.cn/swm/vocabulary",
            "prefix": "swmv",
            "description": (
                "《社会世界模型词表词典》全量十三层词表导出的 OWL 概念体系，"
                "每个概念保留词表编码、原始名称与完整定义。"
            ),
            "version": "1.0.0",
            "annotations": [
                {"property": "dcterms:source", "value": "【本体建模】社会世界模型词表词典 - 20261201-V1.xlsx", "lang": ""},
                {"property": "skos:note", "value": "与工作台默认的核心本体 swm-social-world 配套使用。", "lang": "zh"},
            ],
        },
        "classes": classes,
        "object_properties": [],
        "data_properties": [],
        "individuals": [],
        "axioms": [],
    }
    stats = {
        "classes": len(classes),
        "roots": len(roots),
        "max_level": max((node["level"] for node in nodes), default=0),
        "definitions": sum(1 for node in classes if node["comment"]),
        "class_total": len(classes),
    }
    return model, stats


# ---------------------------------------------------------------------------
# 写文件
# ---------------------------------------------------------------------------
def write_text(path: Path, text: str) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path.stat().st_size


def file_entry(
    key: str,
    label: str,
    fmt: str,
    filename: str,
    path: Path,
    description: str,
    media_type: str,
) -> dict:
    stat = path.stat()
    return {
        "key": key,
        "label": label,
        "format": fmt,
        "filename": filename,
        "url": f"/ontology/{filename}",
        "media_type": media_type,
        "description": description,
        "bytes": stat.st_size,
        "size": human_size(stat.st_size),
        "updated": datetime.fromtimestamp(stat.st_mtime).astimezone().isoformat(timespec="seconds"),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="由社会世界模型词表词典生成 SWM 本体与 OWL 挂载文件")
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE, help="源 xlsx 路径")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT, help="输出目录")
    parser.add_argument("--skip-vocabulary", action="store_true", help="跳过十三层词表 OWL（体积较大）")
    args = parser.parse_args()

    source: Path = args.source
    if not source.exists():
        sys.exit(f"源文件不存在：{source}")

    generated_at = datetime.now().astimezone()
    print(f"读取：{source}")
    workbook = openpyxl.load_workbook(source, data_only=True)
    print(f"页签：{len(workbook.sheetnames)} 个")
    sheet_info = [
        {"name": worksheet.title, "rows": worksheet.max_row, "columns": worksheet.max_column}
        for worksheet in workbook.worksheets
    ]

    # 先组装模型，再以「不含标识本身」的内容摘要作为签名，最后回填标识。
    model, stats = build_core(
        workbook,
        source_name=source.name,
        generated_at=generated_at,
        signature="",
    )
    payload = json.dumps(model, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    signature = "swm-excel-" + hashlib.sha1(payload.encode("utf-8")).hexdigest()[:12]
    model["meta"]["annotations"][0]["value"] = signature
    model = normalize_model(model)
    warnings = owl.validate_model(model)
    if warnings:
        for warning in warnings[:20]:
            print(f"  ! {warning}")
        sys.exit(f"核心本体校验失败：{len(warnings)} 条提示")

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    core_json = out_dir / "swm-social-world.json"
    write_text(core_json, json.dumps(model, ensure_ascii=False, indent=1) + "\n")
    write_text(out_dir / "swm-social-world.owl", owl.model_to_rdfxml(model))
    write_text(out_dir / "swm-social-world.ttl", owl.model_to_turtle(model))

    files = [
        file_entry(
            "core-owl",
            "社会世界模型本体 · RDF/XML",
            "RDF/XML (.owl)",
            "swm-social-world.owl",
            out_dir / "swm-social-world.owl",
            "工作台默认本体：词表前五层 + 表1 行业 / 表2 领域 / 表3 层级 / 表4 省级行政区个体。",
            "application/rdf+xml",
        ),
        file_entry(
            "core-ttl",
            "社会世界模型本体 · Turtle",
            "Turtle (.ttl)",
            "swm-social-world.ttl",
            out_dir / "swm-social-world.ttl",
            "同一份核心本体的 Turtle 序列化，便于脚本与图数据库导入。",
            "text/turtle",
        ),
        file_entry(
            "core-json",
            "社会世界模型本体 · JSON",
            "SWM JSON (.json)",
            "swm-social-world.json",
            out_dir / "swm-social-world.json",
            "工作台种子数据，可直接通过「导入 OWL / JSON」重建本体。",
            "application/json",
        ),
    ]

    vocab_stats: dict = {}
    if args.skip_vocabulary:
        print("跳过十三层词表 OWL")
    else:
        vocabulary, vocab_stats = build_vocabulary(workbook)
        vocab_owl = out_dir / "swm-vocabulary.owl"
        vocab_ttl = out_dir / "swm-vocabulary.ttl"
        write_text(vocab_owl, owl.model_to_rdfxml(vocabulary))
        write_text(vocab_ttl, owl.model_to_turtle(vocabulary))
        files.extend(
            [
                file_entry(
                    "vocab-owl",
                    "社会世界模型词表 · 十三层全量",
                    "RDF/XML (.owl)",
                    "swm-vocabulary.owl",
                    vocab_owl,
                    f"完整十三层词表（{vocab_stats['classes']:,} 个概念类，含逐条定义），适合在 Protégé 中浏览；站内可在「信息本体网」逐层浏览。",
                    "application/rdf+xml",
                ),
                file_entry(
                    "vocab-ttl",
                    "社会世界模型词表 · Turtle",
                    "Turtle (.ttl)",
                    "swm-vocabulary.ttl",
                    vocab_ttl,
                    "全量词表的 Turtle 序列化。",
                    "text/turtle",
                ),
            ]
        )

    workbook.close()

    source_stat = source.stat()
    manifest = {
        "generated_at": generated_at.isoformat(timespec="seconds"),
        "generator": "scripts/build_swm_ontology.py",
        "signature": signature,
        "namespace": DEFAULT_IRI + "#",
        "ontology_iri": DEFAULT_IRI,
        "prefix": DEFAULT_PREFIX,
        "source": {
            "file": source.name,
            "path": str(source),
            "bytes": source_stat.st_size,
            "size": human_size(source_stat.st_size),
            "updated": datetime.fromtimestamp(source_stat.st_mtime).astimezone().isoformat(timespec="seconds"),
            "sheets": sheet_info,
        },
        "stats": {
            "core": stats,
            "vocabulary": vocab_stats,
            "core_annotations": sum(
                len(entity.get("annotations") or [])
                for key in ("classes", "object_properties", "data_properties", "individuals")
                for entity in model.get(key) or []
            ),
            "core_axioms": len(owl.derive_axioms(model)),
        },
        "files": files,
    }
    write_text(out_dir / "manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")

    print(f"核心本体：{stats['classes']} 个概念类 / {stats['object_properties']} 条关系 / "
          f"{stats['data_properties']} 个函数 / {stats['individuals']} 个个体 / {stats['axioms']} 条公理")
    if vocab_stats:
        print(f"全量词表：{vocab_stats['classes']:,} 个概念类")
    print(f"签名：{signature}")
    print(f"输出目录：{out_dir}")
    for entry in files:
        print(f"  - {entry['filename']:<28} {entry['size']:>10}")


if __name__ == "__main__":
    main()
