"""本体存储、默认社会世界模型与导入导出编排。

SQLite 中每行保存一个完整本体（JSON 文档），读写都经过 :mod:`app.services.owl`
做规范化、公理推导与校验，保证页面编辑、导入、导出使用同一份语义模型。
"""

from __future__ import annotations

import copy
import json
import re
import uuid
from datetime import datetime
from typing import Any

from .. import db
from . import ontology_artifacts, owl

DEFAULT_ONTOLOGY_ID = "swm-social-world"
DEFAULT_IRI = "https://ontology.kingsware.cn/swm/social-world"
DEFAULT_PREFIX = "swm"
# 记录内置本体种子签名：生成脚本重新生成后，下次访问自动重建内置本体
SEED_SETTING_KEY = "ontology_seed_signature"
# 内置本体允许用户删除；记下删除标记，避免下一次访问时又被自动种子重建。
SEED_DELETED_SETTING_KEY = "ontology_seed_deleted"

_VALID_ID = re.compile(r"^[A-Za-z_\u4e00-\u9fff][\w\u4e00-\u9fff.\-]*$")
_MAX_TEXT = 4000


# ---------------------------------------------------------------------------
# 默认社会世界模型（demo）：后续导入真实 OWL 后，页面会自动使用导入数据
# ---------------------------------------------------------------------------
def _class(
    ident: str,
    label: str,
    comment: str,
    *,
    parents: list[str] | None = None,
    disjoints: list[str] | None = None,
    restrictions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "id": ident,
        "label": label,
        "comment": comment,
        "parents": parents or [],
        "equivalents": [],
        "disjoints": disjoints or [],
        "restrictions": restrictions or [],
        "annotations": [],
    }


def _object_property(
    ident: str,
    label: str,
    domain: list[str],
    range_: list[str],
    comment: str,
    *,
    parents: list[str] | None = None,
    inverse: str = "",
    characteristics: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "id": ident,
        "label": label,
        "comment": comment,
        "parents": parents or [],
        "domain": domain,
        "range": range_,
        "inverse": inverse,
        "characteristics": characteristics or [],
        "annotations": [],
    }


def _data_property(
    ident: str,
    label: str,
    domain: list[str],
    range_: str,
    comment: str,
    *,
    functional: bool = False,
    parents: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "id": ident,
        "label": label,
        "comment": comment,
        "parents": parents or [],
        "domain": domain,
        "range": range_,
        "functional": functional,
        "annotations": [],
    }


def _assertion(property_: str, value: str, value_type: str = "literal", datatype: str = "") -> dict[str, Any]:
    return {
        "property": property_,
        "value": value,
        "value_type": value_type,
        "datatype": datatype,
        "lang": "",
    }


def _individual(
    ident: str,
    label: str,
    types: list[str],
    assertions: list[dict[str, Any]],
    comment: str = "",
) -> dict[str, Any]:
    return {
        "id": ident,
        "label": label,
        "comment": comment,
        "types": types,
        "assertions": assertions,
        "annotations": [],
    }


def _build_default() -> dict[str, Any]:
    classes = [
        _class("SocialWorld", "社会世界", "社会世界模型根概念，覆盖人、组织、产品、行为、事件与物理实体的整体语义空间。"),
        _class("SocialEntity", "社会实体", "在社会世界中可被识别、描述与关联的对象总称。", parents=["SocialWorld"]),
        _class("SocialActor", "社会行动者", "能够产生意图并实施社会行为的实体。", parents=["SocialEntity"]),
        _class("Person", "人", "自然人，是客户、用户与员工的共同上位概念。", parents=["SocialActor"]),
        _class("User", "用户", "使用产品、服务或平台的自然人。", parents=["Person"]),
        _class(
            "Customer",
            "客户",
            "购买或消费产品与服务的个人或组织；在本体中作为个人客户建模。",
            parents=["User"],
            disjoints=["Employee"],
            restrictions=[{"on_property": "hasRole", "kind": "some", "filler": "CustomerRole", "cardinality": None}],
        ),
        _class(
            "Employee",
            "员工",
            "受组织雇佣并承担岗位职责的人。",
            parents=["Person"],
            disjoints=["Customer"],
            restrictions=[{"on_property": "hasRole", "kind": "some", "filler": "EmployeeRole", "cardinality": None}],
        ),
        _class(
            "Organization",
            "组织",
            "由多人协作构成、具有目标与治理结构的社会行动者。",
            parents=["SocialActor"],
            restrictions=[{"on_property": "hasMember", "kind": "some", "filler": "Person", "cardinality": None}],
        ),
        _class("Enterprise", "企业", "以产品与服务生产、交付为目标的组织。", parents=["Organization"]),
        _class("Department", "部门", "组织内部承担特定职能的分支。", parents=["Organization"]),
        _class("SocialObject", "社会对象", "被社会行动者生产、拥有、交换或消费的对象总称。", parents=["SocialEntity"]),
        _class("Product", "产品", "可被生产、交付与消费的有形或数字化产品。", parents=["SocialObject"], disjoints=["Service"]),
        _class("Service", "服务", "依托产品、人员或平台交付的社会对象。", parents=["SocialObject"], disjoints=["Product"]),
        _class("KnowledgeAsset", "知识资产", "可复用的领域知识、模型、语料与规则集合。", parents=["SocialObject"]),
        _class("ValueProposition", "价值主张", "面向客户需求的价值承诺与收益组合。", parents=["SocialObject"]),
        _class("SocialRole", "社会角色", "行动者在特定社会关系或场景中承担的职责身份。", parents=["SocialEntity"]),
        _class("CustomerRole", "客户角色", "客户在消费关系中承担的角色。", parents=["SocialRole"]),
        _class("EmployeeRole", "员工角色", "员工在组织中承担的角色。", parents=["SocialRole"]),
        _class("SocialBehavior", "社会行为", "行动者在社会世界中实施的有目的活动。", parents=["SocialEntity"]),
        _class("ProductionBehavior", "生产行为", "围绕产品设计、生成、开发、交付与运维的行为。", parents=["SocialBehavior"]),
        _class("CommerceBehavior", "商务行为", "围绕触达、引流、获客、转化与复购的行为。", parents=["SocialBehavior"]),
        _class("InteractionBehavior", "交互行为", "行动者与产品、服务、组织之间的交互活动。", parents=["SocialBehavior"]),
        _class("SocialEvent", "社会事件", "在特定时空发生、可被观测与追溯的社会事实。", parents=["SocialEntity"]),
        _class("PhysicalEntity", "物理实体", "社会世界在物理空间中的承载实体。", parents=["SocialEntity"]),
        _class("Device", "设备", "承载计算、感知或交互能力的物理实体。", parents=["PhysicalEntity"]),
        _class("Facility", "设施", "支撑生产、办公与服务的物理场所。", parents=["PhysicalEntity"]),
        _class("Scenario", "业务场景", "由目标、角色、任务与约束构成的社会业务情境。", parents=["SocialWorld"]),
        _class(
            "Task",
            "任务",
            "在场景中为达成目标而需要完成的工作单元。",
            parents=["SocialWorld"],
            restrictions=[{"on_property": "requiresCapability", "kind": "some", "filler": "Capability", "cardinality": None}],
        ),
        _class("Capability", "能力", "完成任务、交付价值所需的可复用能力。", parents=["SocialEntity"]),
        _class("Resource", "资源", "产品生产与社会运行所依赖的输入要素。", parents=["SocialEntity"]),
        _class("Norm", "社会规范", "约束社会行为与关系的规则、制度与合规要求。", parents=["SocialEntity"]),
        _class("Intent", "意图", "行动者实施行为时追求的目标状态。", parents=["SocialEntity"]),
        _class("State", "状态", "实体在某一时刻的可观测属性取值组合。", parents=["SocialEntity"]),
        _class("SocialRelation", "社会关系", "连接两个及以上社会实体的可计算关系实例。", parents=["SocialEntity"]),
    ]
    classes[0]["annotations"] = [
        {"property": "rdfs:seeAlso", "value": "https://www.w3.org/TR/owl2-primer/", "lang": ""},
        {"property": "skos:definition", "value": "以人、组织、产品与行为为核心的企业社会世界语义底座。", "lang": "zh"},
    ]

    object_properties = [
        _object_property("hasPart", "包含", ["SocialEntity"], ["SocialEntity"], "整体与部分之间的组成关系。", characteristics=["Transitive"]),
        _object_property("hasRole", "担任角色", ["Person"], ["SocialRole"], "人担任某一社会角色。", inverse="heldBy"),
        _object_property("heldBy", "由…担任", ["SocialRole"], ["Person"], "角色由某个人担任。", inverse="hasRole"),
        _object_property("belongsTo", "隶属于", ["Person"], ["Organization"], "个人隶属于某个组织。", inverse="hasMember"),
        _object_property("hasMember", "拥有成员", ["Organization"], ["Person"], "组织拥有某个成员。", inverse="belongsTo"),
        _object_property("employs", "雇佣", ["Organization"], ["Person"], "组织与员工之间的雇佣关系。"),
        _object_property("collaboratesWith", "协作", ["SocialActor"], ["Organization"], "行动者与组织之间的协作关系。", characteristics=["Symmetric"]),
        _object_property("participatesIn", "参与", ["SocialActor"], ["SocialEvent"], "行动者参与某个社会事件。"),
        _object_property("performs", "执行", ["SocialActor"], ["SocialBehavior"], "行动者实施某种社会行为。"),
        _object_property("produces", "产出", ["SocialActor"], ["Product"], "行动者生产某种产品。"),
        _object_property("provides", "提供", ["Organization"], ["Service"], "组织对外提供服务。"),
        _object_property("consumes", "消费", ["Customer"], ["Service"], "客户消费某种服务。"),
        _object_property("owns", "拥有", ["SocialActor"], ["SocialEntity"], "行动者拥有某个社会实体。"),
        _object_property("requires", "依赖", ["Product"], ["Resource"], "产品对资源存在依赖。"),
        _object_property("realizes", "实现", ["Product"], ["ValueProposition"], "产品承载并实现价值主张。"),
        _object_property("affects", "影响", ["SocialBehavior"], ["SocialEntity"], "社会行为对社会实体产生影响。"),
        _object_property("triggers", "触发", ["SocialEvent"], ["SocialBehavior"], "社会事件触发后续社会行为。"),
        _object_property("precedes", "先于", ["SocialEvent"], ["SocialEvent"], "事件之间的先后顺序。", characteristics=["Transitive"]),
        _object_property("governedBy", "受…约束", ["SocialEntity"], ["Norm"], "社会实体受规范约束。"),
        _object_property("intends", "意图指向", ["SocialActor"], ["Intent"], "行动者的行为指向特定意图。"),
        _object_property("hasState", "处于状态", ["SocialEntity"], ["State"], "实体在某一时刻的状态。"),
        _object_property("relatedTo", "关联", ["SocialEntity"], ["SocialEntity"], "社会实体之间的通用关联。"),
        _object_property("locatedIn", "位于", ["PhysicalEntity"], ["Facility"], "物理实体所在的设施。"),
        _object_property("supports", "支撑", ["Capability"], ["Task"], "能力对任务形成支撑。"),
        _object_property("requiresCapability", "需要能力", ["Task"], ["Capability"], "任务需要特定能力。"),
        _object_property("defines", "定义", ["Scenario"], ["Task"], "场景定义其包含的任务。"),
        _object_property("involves", "涉及", ["SocialRelation"], ["SocialEntity"], "关系实例涉及的实体。"),
        _object_property("hasRelation", "具有关系", ["SocialEntity"], ["SocialRelation"], "实体拥有的关系实例。"),
    ]

    data_properties = [
        _data_property("hasName", "名称", ["SocialEntity"], "xsd:string", "实体的可读名称。", functional=True),
        _data_property("hasIdentifier", "标识", ["SocialEntity"], "xsd:string", "实体的唯一业务标识。", functional=True),
        _data_property("hasDescription", "描述", ["SocialEntity"], "xsd:string", "实体的自然语言描述。"),
        _data_property("createdAt", "创建时间", ["SocialEntity"], "xsd:dateTime", "实体创建的时间。", functional=True),
        _data_property("hasStatus", "状态值", ["SocialEntity"], "xsd:string", "实体的当前状态取值。", functional=True),
        _data_property("hasQuantity", "数量", ["SocialEntity"], "xsd:integer", "实体的数量属性。"),
        _data_property("hasAmount", "金额", ["SocialObject"], "xsd:decimal", "社会对象涉及的金额。"),
        _data_property("hasEmail", "邮箱", ["Person"], "xsd:string", "自然人的电子邮箱。"),
        _data_property("hasScore", "评分", ["Product"], "xsd:decimal", "产品的评分或价值评分。"),
        _data_property("hasWeight", "权重", ["SocialRelation"], "xsd:decimal", "关系实例的权重。"),
        _data_property("hasPhone", "电话", ["Person"], "xsd:string", "自然人的联系电话。"),
    ]

    individuals = [
        _individual(
            "ZhangSan",
            "张三",
            ["Person"],
            [
                _assertion("hasName", "张三"),
                _assertion("hasEmail", "zhang.san@kingsware.cn"),
                _assertion("hasIdentifier", "EMP-0001"),
                _assertion("hasRole", "EmployeeRole", "iri"),
            ],
        ),
        _individual(
            "LiSi",
            "李四",
            ["Employee"],
            [
                _assertion("hasName", "李四"),
                _assertion("hasEmail", "li.si@kingsware.cn"),
                _assertion("belongsTo", "Kingsware", "iri"),
            ],
        ),
        _individual(
            "Kingsware",
            "金智维",
            ["Enterprise"],
            [
                _assertion("hasName", "金智维"),
                _assertion("hasIdentifier", "91440400MA4UK9WQ3A"),
                _assertion("hasPhone", "400-880-1234"),
            ],
        ),
        _individual(
            "EastRegion",
            "华东事业部",
            ["Department"],
            [_assertion("hasName", "华东事业部"), _assertion("belongsTo", "Kingsware", "iri")],
        ),
        _individual(
            "CustomerA",
            "客户A",
            ["Customer"],
            [
                _assertion("hasName", "客户A"),
                _assertion("hasScore", "92.5", datatype="xsd:decimal"),
                _assertion("hasAmount", "1280000.00", datatype="xsd:decimal"),
                _assertion("hasRole", "CustomerRole", "iri"),
            ],
        ),
        _individual(
            "CustomerB",
            "客户B",
            ["Customer"],
            [_assertion("hasName", "客户B"), _assertion("hasScore", "87.0", datatype="xsd:decimal")],
        ),
        _individual(
            "SmartService",
            "智能客服",
            ["Service"],
            [_assertion("hasName", "智能客服"), _assertion("hasAmount", "680000.00", datatype="xsd:decimal")],
        ),
        _individual(
            "AgentPlatform",
            "智能体平台",
            ["Product"],
            [
                _assertion("hasName", "智能体平台"),
                _assertion("hasScore", "4.8", datatype="xsd:decimal"),
                _assertion("realizes", "CustomerValue", "iri"),
            ],
        ),
        _individual(
            "OrderEvent",
            "订单事件",
            ["SocialEvent"],
            [_assertion("hasName", "订单事件"), _assertion("hasStatus", "已完成")],
        ),
        _individual(
            "PurchaseBehavior",
            "采购行为",
            ["CommerceBehavior"],
            [_assertion("hasName", "采购行为"), _assertion("affects", "CustomerA", "iri")],
        ),
        _individual(
            "CustomerValue",
            "客户价值主张",
            ["ValueProposition"],
            [_assertion("hasName", "客户价值主张"), _assertion("hasDescription", "以智能体降低知识生产与交付成本。")],
        ),
        _individual(
            "DevCapability",
            "智能体开发能力",
            ["Capability"],
            [_assertion("hasName", "智能体开发能力")],
        ),
        _individual(
            "KnowledgeBase",
            "领域知识库",
            ["KnowledgeAsset"],
            [_assertion("hasName", "领域知识库"), _assertion("hasStatus", "运行中")],
        ),
        _individual(
            "SalesScenario",
            "销售转化场景",
            ["Scenario"],
            [_assertion("hasName", "销售转化场景"), _assertion("hasStatus", "规划中")],
        ),
    ]

    custom_axioms = [
        {
            "id": "swm-ax-1",
            "type": "DisjointClasses",
            "subject": "Customer",
            "object": "Employee",
            "predicate": "",
            "note": "客户与员工是互斥的社会角色。",
        },
        {
            "id": "swm-ax-2",
            "type": "InverseOf",
            "subject": "employs",
            "object": "belongsTo",
            "predicate": "",
            "note": "雇佣与被隶属在语义上互逆。",
        },
        {
            "id": "swm-ax-3",
            "type": "SubPropertyOf",
            "subject": "hasRole",
            "object": "relatedTo",
            "predicate": "",
            "note": "角色关系是社会关联的一种特化。",
        },
        {
            "id": "swm-ax-4",
            "type": "SubPropertyOf",
            "subject": "governedBy",
            "object": "relatedTo",
            "predicate": "",
            "note": "规范约束属于社会关联。",
        },
        {
            "id": "swm-ax-5",
            "type": "DisjointClasses",
            "subject": "Service",
            "object": "KnowledgeAsset",
            "predicate": "",
            "note": "服务与知识资产在概念上互斥。",
        },
    ]

    return {
        "meta": {
            "name": "社会世界模型 SWM",
            "iri": DEFAULT_IRI,
            "prefix": DEFAULT_PREFIX,
            "description": (
                "以人、组织、产品、行为与事件为核心，描述企业社会世界中的实体、关系与运行规律，"
                "为智能体提供可计算的语义底座。"
            ),
            "version": "1.0.0",
            "annotations": [
                {"property": "rdfs:seeAlso", "value": "https://www.w3.org/TR/owl2-primer/", "lang": ""},
            ],
        },
        "classes": classes,
        "object_properties": object_properties,
        "data_properties": data_properties,
        "individuals": individuals,
        "axioms": custom_axioms,
    }


_DEFAULT_CACHE: dict[str, Any] | None = None


def default_ontology() -> dict[str, Any]:
    """内置默认本体：优先使用由词表生成的产物，缺失时回退到内置演示模型。"""

    generated = ontology_artifacts.default_model()
    if generated:
        return copy.deepcopy(generated)
    global _DEFAULT_CACHE
    if _DEFAULT_CACHE is None:
        _DEFAULT_CACHE = _build_default()
    return copy.deepcopy(_DEFAULT_CACHE)


def default_signature() -> str:
    """默认产物的签名，用于判断内置本体是否需要重建。"""

    return ontology_artifacts.signature(ontology_artifacts.default_model())


# ---------------------------------------------------------------------------
# 规范化
# ---------------------------------------------------------------------------
def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _text(value: Any, limit: int = _MAX_TEXT) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        value = str(value)
    return value.strip()[:limit]


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    result: list[str] = []
    for item in value:
        if item is None:
            continue
        text = _text(item, 200)
        if text and text not in result:
            result.append(text)
    return result


def _annotations(value: Any) -> list[dict[str, str]]:
    if not isinstance(value, list):
        return []
    result: list[dict[str, str]] = []
    seen: set[tuple[str, str, str]] = set()
    for item in value:
        if not isinstance(item, dict):
            continue
        prop = _text(item.get("property"), 120)
        text = _text(item.get("value"), 2000)
        lang = _text(item.get("lang"), 16)
        if not prop or not text:
            continue
        key = (prop, text, lang)
        if key in seen:
            continue
        seen.add(key)
        result.append({"property": prop, "value": text, "lang": lang})
    return result


def _require_id(value: Any, kind: str) -> str:
    ident = _text(value, 200)
    if not ident:
        raise ValueError(f"{kind}缺少标识")
    if not _VALID_ID.match(ident) or ident.endswith("."):
        raise ValueError(f"{kind}标识不合法：{ident}（仅允许字母、数字、下划线、点与连字符，且不能以点结尾）")
    return ident


def normalize_model(payload: Any) -> dict[str, Any]:
    """校验并补齐前端提交的本体文档。"""

    if not isinstance(payload, dict):
        raise ValueError("本体数据必须是 JSON 对象")
    meta_raw = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
    meta = {
        "name": _text(meta_raw.get("name"), 120) or "未命名本体",
        "iri": _text(meta_raw.get("iri"), 500) or "https://ontology.kingsware.cn/ontology",
        "prefix": _text(meta_raw.get("prefix"), 40) or "onto",
        "description": _text(meta_raw.get("description"), 4000),
        "version": _text(meta_raw.get("version"), 60) or "0.1.0",
        "annotations": _annotations(meta_raw.get("annotations")),
    }
    if not re.match(r"^[A-Za-z][A-Za-z0-9+.-]*://", meta["iri"]) and not meta["iri"].startswith("urn:"):
        meta["iri"] = "https://ontology.kingsware.cn/" + re.sub(r"[^\w.-]", "-", meta["prefix"])
    if re.search(r"[\s<>\"{}|\\^`]", meta["iri"]):
        raise ValueError("命名空间 IRI 不能包含空格或 < > \" { } | \\ ^ ` 等字符")
    meta["prefix"] = re.sub(r"[^A-Za-z0-9_.-]", "", meta["prefix"])[:40] or "onto"

    model: dict[str, Any] = {
        "meta": meta,
        "classes": [],
        "object_properties": [],
        "data_properties": [],
        "individuals": [],
        "axioms": [],
    }

    for raw in payload.get("classes") or []:
        if not isinstance(raw, dict):
            continue
        model["classes"].append(
            {
                "id": _require_id(raw.get("id"), "概念类"),
                "label": _text(raw.get("label"), 120),
                "comment": _text(raw.get("comment"), 4000),
                "parents": _string_list(raw.get("parents")),
                "equivalents": _string_list(raw.get("equivalents")),
                "disjoints": _string_list(raw.get("disjoints")),
                "restrictions": _normalize_restrictions(raw.get("restrictions")),
                "annotations": _annotations(raw.get("annotations")),
            }
        )

    for raw in payload.get("object_properties") or []:
        if not isinstance(raw, dict):
            continue
        characteristics = [item for item in _string_list(raw.get("characteristics")) if item in owl.CHARACTERISTIC_URIS]
        model["object_properties"].append(
            {
                "id": _require_id(raw.get("id"), "关系"),
                "label": _text(raw.get("label"), 120),
                "comment": _text(raw.get("comment"), 4000),
                "parents": _string_list(raw.get("parents")),
                "domain": _string_list(raw.get("domain")),
                "range": _string_list(raw.get("range")),
                "inverse": _text(raw.get("inverse"), 200),
                "characteristics": characteristics,
                "annotations": _annotations(raw.get("annotations")),
            }
        )

    for raw in payload.get("data_properties") or []:
        if not isinstance(raw, dict):
            continue
        model["data_properties"].append(
            {
                "id": _require_id(raw.get("id"), "函数"),
                "label": _text(raw.get("label"), 120),
                "comment": _text(raw.get("comment"), 4000),
                "parents": _string_list(raw.get("parents")),
                "domain": _string_list(raw.get("domain")),
                "range": _text(raw.get("range"), 120) or "xsd:string",
                "functional": bool(raw.get("functional")),
                "annotations": _annotations(raw.get("annotations")),
            }
        )

    for raw in payload.get("individuals") or []:
        if not isinstance(raw, dict):
            continue
        model["individuals"].append(
            {
                "id": _require_id(raw.get("id"), "个体"),
                "label": _text(raw.get("label"), 120),
                "comment": _text(raw.get("comment"), 4000),
                "types": _string_list(raw.get("types")),
                "assertions": _normalize_assertions(raw.get("assertions")),
                "annotations": _annotations(raw.get("annotations")),
            }
        )

    seen_ids: set[str] = set()
    for key in ("classes", "object_properties", "data_properties", "individuals"):
        for entity in model[key]:
            if entity["id"] in seen_ids:
                raise ValueError(f"实体标识重复：{entity['id']}")
            seen_ids.add(entity["id"])

    for raw in payload.get("axioms") or []:
        if not isinstance(raw, dict):
            continue
        axiom_type = _text(raw.get("type"), 60) or "Custom"
        if axiom_type != "Custom" and axiom_type not in owl.CUSTOM_AXIOM_TYPES:
            raise ValueError(f"不支持的公理类型：{axiom_type}")
        subject = _text(raw.get("subject"), 200)
        obj = _text(raw.get("object"), 200)
        if not subject or not obj:
            raise ValueError("自定义公理必须指定主语和宾语")
        predicate = _text(raw.get("predicate"), 300)
        if axiom_type == "Custom":
            if not predicate:
                raise ValueError("自定义公理必须指定谓词")
            known_prefix = re.match(r"^(?:rdf|rdfs|owl|skos|dcterms|xsd):[A-Za-z_][\w.\-]*$", predicate)
            safe_iri = re.match(r"^(?:https?://|urn:)[^\s<>\"{}|\\^`]+$", predicate)
            if not (known_prefix or safe_iri):
                raise ValueError("自定义谓词需使用已知前缀，或提供完整的 http(s) / urn IRI")
        model["axioms"].append(
            {
                "id": _text(raw.get("id"), 100) or f"axiom-{uuid.uuid4().hex[:8]}",
                "type": axiom_type,
                "subject": subject,
                "object": obj,
                "predicate": predicate,
                "note": _text(raw.get("note"), 1000),
            }
        )

    return model


def _normalize_restrictions(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    result: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        prop = _text(item.get("on_property"), 200)
        if not prop:
            continue
        kind = _text(item.get("kind"), 20) or "some"
        if kind not in owl.RESTRICTION_QUALIFIERS:
            kind = "some"
        cardinality = item.get("cardinality")
        try:
            cardinality = int(cardinality) if cardinality not in (None, "") else None
        except (TypeError, ValueError):
            cardinality = None
        if kind in ("min", "max", "exactly") and cardinality is None:
            cardinality = 1
        result.append(
            {
                "on_property": prop,
                "kind": kind,
                "filler": _text(item.get("filler"), 200),
                "cardinality": cardinality,
            }
        )
    return result


def _normalize_assertions(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    result: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        prop = _text(item.get("property"), 200)
        if not prop:
            continue
        result.append(
            {
                "property": prop,
                "value": _text(item.get("value"), 2000),
                "value_type": "iri" if item.get("value_type") == "iri" else "literal",
                "datatype": _text(item.get("datatype"), 120),
                "lang": _text(item.get("lang"), 16),
            }
        )
    return result


# ---------------------------------------------------------------------------
# 存储
# ---------------------------------------------------------------------------
_INITIALIZED = False
_SEEDED_SIGNATURE: str | None = None


def _ensure_storage() -> None:
    global _INITIALIZED
    if not _INITIALIZED:
        db.init_db()
        _INITIALIZED = True


def _row_to_summary(row: Any) -> dict[str, Any]:
    try:
        payload = json.loads(row["payload_json"])
    except (TypeError, json.JSONDecodeError):
        payload = {}
    meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
    return {
        "id": row["id"],
        "name": row["name"],
        "iri": row["iri"],
        "prefix": row["prefix"],
        "description": row["description"],
        "builtin": bool(row["builtin"]),
        "updated_at": row["updated_at"],
        "stats": owl.compute_stats(payload) if payload else {},
        "meta": meta,
    }


def _insert_default(conn: Any, payload: dict[str, Any]) -> None:
    meta = payload["meta"]
    conn.execute(
        """
        INSERT INTO ontologies (id, name, iri, prefix, description, payload_json, builtin, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, 1, ?)
        """,
        (
            DEFAULT_ONTOLOGY_ID,
            meta["name"],
            meta["iri"],
            meta["prefix"],
            meta["description"],
            json.dumps(payload, ensure_ascii=False),
            _now(),
        ),
    )


def _update_builtin(conn: Any, payload: dict[str, Any]) -> None:
    meta = payload["meta"]
    conn.execute(
        """
        UPDATE ontologies SET name = ?, iri = ?, prefix = ?, description = ?,
               payload_json = ?, builtin = 1, updated_at = ?
        WHERE id = ?
        """,
        (
            meta["name"],
            meta["iri"],
            meta["prefix"],
            meta["description"],
            json.dumps(payload, ensure_ascii=False),
            _now(),
            DEFAULT_ONTOLOGY_ID,
        ),
    )


def ensure_default() -> None:
    """确保内置本体存在：首次访问时写入，产物签名变化时自动重建。

    用户在内置本体上的编辑不会改变种子签名，因此不会被后续访问覆盖；
    只有重新运行 ``scripts/build_swm_ontology.py`` 生成了新版本，才会重建。
    用户主动删除内置本体后不再自动重建，由删除标记与已写入的种子签名共同约束。
    """

    global _SEEDED_SIGNATURE
    _ensure_storage()
    signature = default_signature()
    if _SEEDED_SIGNATURE == signature and signature:
        return

    try:
        stored_settings = db.get_settings()
    except Exception:  # pragma: no cover - 防御性兜底
        stored_settings = {}
    stored_signature = stored_settings.get(SEED_SETTING_KEY, "")
    seed_deleted = stored_settings.get(SEED_DELETED_SETTING_KEY, "") == "1"
    payload = default_ontology()

    with db.get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM ontologies WHERE id = ?", (DEFAULT_ONTOLOGY_ID,)
        ).fetchone()
        if row is None:
            if seed_deleted or stored_signature:
                _SEEDED_SIGNATURE = signature
                return
            _insert_default(conn, payload)
        elif row["builtin"] and stored_signature != signature and not seed_deleted:
            _update_builtin(conn, payload)

    if stored_signature != signature and not seed_deleted:
        db.set_settings({SEED_SETTING_KEY: signature})
    _SEEDED_SIGNATURE = "" if seed_deleted else signature


def list_ontologies() -> list[dict[str, Any]]:
    ensure_default()
    with db.get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM ontologies ORDER BY builtin DESC, updated_at DESC, name"
        ).fetchall()
    return [_row_to_summary(row) for row in rows]


def _fetch_row(ontology_id: str) -> Any:
    with db.get_conn() as conn:
        return conn.execute("SELECT * FROM ontologies WHERE id = ?", (ontology_id,)).fetchone()


def get_ontology(ontology_id: str) -> dict[str, Any] | None:
    ensure_default()
    row = _fetch_row(ontology_id)
    if not row:
        return None
    try:
        payload = json.loads(row["payload_json"])
    except json.JSONDecodeError:
        payload = default_ontology()
    return {
        "id": ontology_id,
        "ontology": payload,
        "stats": owl.compute_stats(payload),
        "axioms": owl.derive_axioms(payload),
        "warnings": owl.validate_model(payload),
        "builtin": bool(row["builtin"]),
        "updated_at": row["updated_at"],
    }


def analyze(payload: Any) -> dict[str, Any]:
    try:
        model = normalize_model(payload)
    except ValueError as exc:
        try:
            stats = owl.compute_stats(payload if isinstance(payload, dict) else {})
        except Exception:  # pragma: no cover - 防御性兜底
            stats = {}
        return {"stats": stats, "axioms": [], "warnings": [str(exc)], "valid": False}
    return {
        "stats": owl.compute_stats(model),
        "axioms": owl.derive_axioms(model),
        "warnings": owl.validate_model(model),
        "valid": True,
    }


def save_ontology(ontology_id: str, payload: Any) -> dict[str, Any]:
    ensure_default()
    row = _fetch_row(ontology_id)
    if not row:
        raise KeyError(ontology_id)
    model = normalize_model(payload)
    meta = model["meta"]
    with db.get_conn() as conn:
        conn.execute(
            """
            UPDATE ontologies SET name = ?, iri = ?, prefix = ?, description = ?,
                   payload_json = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                meta["name"],
                meta["iri"],
                meta["prefix"],
                meta["description"],
                json.dumps(model, ensure_ascii=False),
                _now(),
                ontology_id,
            ),
        )
    result = get_ontology(ontology_id)
    assert result is not None
    return result


def _slug(value: str, fallback: str = "ontology") -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return (slug or fallback)[:48]


def _unique_id(base: str) -> str:
    candidate = base
    index = 2
    while _fetch_row(candidate):
        candidate = f"{base}-{index}"
        index += 1
    return candidate


def create_ontology(
    *,
    name: str,
    iri: str = "",
    prefix: str = "",
    description: str = "",
    template: str = "blank",
    source_id: str = "",
) -> dict[str, Any]:
    ensure_default()
    name = _text(name, 120) or "新建本体"
    prefix = _text(prefix, 40) or _slug(name, "onto")
    iri = _text(iri, 500) or f"https://ontology.kingsware.cn/{_slug(prefix, 'onto')}"

    if template == "copy" and source_id:
        source = get_ontology(source_id)
        if not source:
            raise KeyError(source_id)
        payload = copy.deepcopy(source["ontology"])
        payload["meta"]["name"] = name
        payload["meta"]["iri"] = iri
        payload["meta"]["prefix"] = prefix
        if description:
            payload["meta"]["description"] = description
    else:
        payload = {
            "meta": {
                "name": name,
                "iri": iri,
                "prefix": prefix,
                "description": description,
                "version": "0.1.0",
                "annotations": [],
            },
            "classes": [],
            "object_properties": [],
            "data_properties": [],
            "individuals": [],
            "axioms": [],
        }

    model = normalize_model(payload)
    ontology_id = _unique_id(_slug(prefix, "ontology"))
    with db.get_conn() as conn:
        conn.execute(
            """
            INSERT INTO ontologies (id, name, iri, prefix, description, payload_json, builtin, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (
                ontology_id,
                model["meta"]["name"],
                model["meta"]["iri"],
                model["meta"]["prefix"],
                model["meta"]["description"],
                json.dumps(model, ensure_ascii=False),
                _now(),
            ),
        )
    result = get_ontology(ontology_id)
    assert result is not None
    return result


def delete_ontology(ontology_id: str) -> None:
    """删除任意本体库。

    内置示例库同样允许删除；删除后写入种子删除标记，刷新列表或重启服务都不会
    把它重新插回。保留种子签名是为了让仍在使用的旧库可继续按新产物重建。
    """

    ensure_default()
    row = _fetch_row(ontology_id)
    if not row:
        raise KeyError(ontology_id)
    with db.get_conn() as conn:
        conn.execute("DELETE FROM ontologies WHERE id = ?", (ontology_id,))
    if row["builtin"]:
        global _SEEDED_SIGNATURE
        db.set_settings({SEED_DELETED_SETTING_KEY: "1"})
        _SEEDED_SIGNATURE = ""


def reset_ontology(ontology_id: str) -> dict[str, Any]:
    ensure_default()
    row = _fetch_row(ontology_id)
    if not row:
        raise KeyError(ontology_id)
    if not row["builtin"]:
        raise ValueError("只有内置示例本体可以重置")
    payload = default_ontology()
    result = save_ontology(ontology_id, payload)
    signature = default_signature()
    if signature:
        global _SEEDED_SIGNATURE
        db.set_settings({SEED_SETTING_KEY: signature, SEED_DELETED_SETTING_KEY: ""})
        _SEEDED_SIGNATURE = signature
    return result


# ---------------------------------------------------------------------------
# 导入 / 导出
# ---------------------------------------------------------------------------
def detect_format(text: str, filename: str = "") -> str:
    # .owl 扩展名既可能是 RDF/XML，也可能是 Protégé 的 OWL/XML 序列化：先按内容识别
    if owl.is_owlxml(text):
        return "owlxml"
    suffix = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if suffix in ("json",):
        return "json"
    if suffix in ("ttl", "turtle"):
        return "turtle"
    if suffix in ("owl", "rdf", "xml", "owx"):
        return "rdfxml"
    stripped = text.lstrip("\ufeff \t\r\n")
    if stripped.startswith(("{", "[")):
        return "json"
    if stripped.startswith("<"):
        return "rdfxml"
    if re.search(r"(?im)^\s*(?:@prefix|@base|prefix|base)\s", text) or "@prefix" in text.lower():
        return "turtle"
    return "rdfxml"


def import_ontology(
    *,
    content: str,
    filename: str = "",
    fmt: str = "auto",
    target_id: str = "",
) -> dict[str, Any]:
    ensure_default()
    content = content.strip()
    if not content:
        raise ValueError("导入内容为空")
    fmt = (fmt or "auto").lower()
    if fmt == "auto":
        fmt = detect_format(content, filename)

    warnings: list[str] = []
    if fmt == "json":
        try:
            payload = json.loads(content)
        except json.JSONDecodeError as exc:
            raise ValueError(f"JSON 解析失败：{exc}") from exc
        if isinstance(payload, dict) and isinstance(payload.get("ontology"), dict):
            payload = payload["ontology"]
        if not isinstance(payload, dict) or not any(
            key in payload for key in ("classes", "object_properties", "data_properties", "individuals")
        ):
            raise ValueError("JSON 不是有效的本体文档")
        model = normalize_model(payload)
        warnings.append("已从 JSON 文档导入本体")
    else:
        stem = filename.rsplit(".", 1)[0] if filename else "导入本体"
        prefix_hint = _slug(stem, "imported")[:32].replace("-", "_") or "imported"
        triples = owl.parse_graph(content, fmt)
        if not triples:
            raise ValueError("未从文件中解析到任何 RDF 三元组")
        model, warnings = owl.model_from_triples(triples, name_hint=stem, prefix_hint=prefix_hint)

    if fmt != "json":
        entity_count = sum(
            len(model.get(key) or [])
            for key in ("classes", "object_properties", "data_properties", "individuals")
        )
        if entity_count == 0:
            detail = "；".join(dict.fromkeys(warnings))
            raise ValueError(
                "导入失败：未能从文件中识别出任何本体实体（概念类、对象属性、数据属性或个体）。"
                "请确认文件是 Protégé 导出的 OWL/XML、RDF/XML 或 Turtle 本体，并保持导入格式为「自动识别」。"
                + (f"（解析提示：{detail}）" if detail else "")
            )

    meta = model["meta"]
    if target_id:
        row = _fetch_row(target_id)
        if not row:
            raise KeyError(target_id)
        model["meta"]["name"] = meta["name"] if meta.get("name") else row["name"]
        saved = save_ontology(target_id, model)
        saved["warnings"] = list(dict.fromkeys([*warnings, *saved["warnings"]]))
        return saved

    ontology_id = _unique_id(_slug(meta.get("prefix") or meta.get("name") or "imported", "imported"))
    normalized = normalize_model(model)
    meta = normalized["meta"]
    with db.get_conn() as conn:
        conn.execute(
            """
            INSERT INTO ontologies (id, name, iri, prefix, description, payload_json, builtin, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (
                ontology_id,
                meta["name"],
                meta["iri"],
                meta["prefix"],
                meta["description"],
                json.dumps(normalized, ensure_ascii=False),
                _now(),
            ),
        )
    saved = get_ontology(ontology_id)
    assert saved is not None
    saved["warnings"] = list(dict.fromkeys([*warnings, *saved["warnings"]]))
    return saved


def export_ontology(ontology_id: str, fmt: str) -> tuple[str, str, str]:
    """返回 ``(content, media_type, filename)``。"""

    result = get_ontology(ontology_id)
    if not result:
        raise KeyError(ontology_id)
    model = result["ontology"]
    fmt = (fmt or "rdfxml").lower()
    prefix = re.sub(r"[^A-Za-z0-9_.-]", "_", model["meta"].get("prefix") or "ontology")[:48] or "ontology"
    if fmt in ("json", "swm"):
        content = json.dumps(model, ensure_ascii=False, indent=2)
        return content, "application/json", f"{prefix}.json"
    if fmt in ("turtle", "ttl"):
        return owl.model_to_turtle(model), "text/turtle; charset=utf-8", f"{prefix}.ttl"
    if fmt in ("rdfxml", "owl", "rdf", "xml"):
        return (
            owl.model_to_rdfxml(model),
            "application/rdf+xml; charset=utf-8",
            f"{prefix}.owl",
        )
    raise ValueError(f"不支持的导出格式：{fmt}")


def overview() -> dict[str, Any]:
    items = list_ontologies()
    return {
        "items": items,
        "default_id": DEFAULT_ONTOLOGY_ID,
        "total": len(items),
    }
