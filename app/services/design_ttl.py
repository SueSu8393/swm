"""把设计项目的结构化建模内容导出为可解析的 OWL 2 Turtle（.ttl）。

只依赖标准库。标识采用可读 ASCII 前缀 + 确定性摘要，中文原文保留在 rdfs:label，
因此同一份设计数据重复导出得到稳定标识，且不依赖第三方 RDF 库即可在应用内运行。
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime
from typing import Any

DKE = "https://kingsware.com/swm/ontology/dke#"
BASE_PREFIX = "https://kingsware.com/swm/ontology/design/"
_ASCII_RE = re.compile(r"[^A-Za-z0-9_]+")


def _now() -> str:
    return datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S")


def _escape(value: Any) -> str:
    text = str(value or "")
    text = text.replace("\\", "\\\\").replace('"', '\\"')
    text = text.replace("\r", "\\r").replace("\n", "\\n").replace("\t", "\\t")
    return "".join(char if ord(char) >= 32 else f"\\u{ord(char):04x}" for char in text)


def _lit(value: Any) -> str:
    return f'"{_escape(value)}"'


def _zh(value: Any) -> str:
    return f"{_lit(value)}@zh"


def _digest(value: str) -> str:
    return hashlib.sha1(value.encode("utf-8")).hexdigest()[:10]


def _local(kind: str, value: Any) -> str:
    raw = str(value or "").strip()
    ascii_part = _ASCII_RE.sub("_", raw).strip("_")
    if ascii_part and len(ascii_part) <= 40 and re.match(r"^[A-Za-z]", ascii_part):
        return f"{kind}_{ascii_part}"
    return f"{kind}_{_digest(raw)}"


def _ref(value: Any) -> str:
    raw = str(value or "").strip()
    ascii_part = re.sub(r"[^A-Za-z0-9]+", "_", raw).strip("_")
    if ascii_part and len(ascii_part) <= 32:
        return ascii_part
    return _digest(raw)


def _triples(subject: str, types: list[str], props: list[tuple[str, str]]) -> str:
    lines = [f"{subject} a {', '.join(types)}"]
    for prop in props:
        if not prop:
            continue
        predicate, obj = prop
        if obj is not None:
            lines.append(f"    {predicate} {obj}")
    return " ;\n".join(lines) + " ."


def _rows(stage_values: dict[str, Any], key: str) -> list[dict[str, str]]:
    value = stage_values.get(key)
    if not isinstance(value, list):
        return []
    result: list[dict[str, str]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        cleaned = {str(k): str(v or "").strip() for k, v in item.items() if str(v or "").strip()}
        if cleaned:
            result.append(cleaned)
    return result


def _int_literal(value: Any, predicate: str) -> str | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    if re.fullmatch(r"-?\d+", raw):
        return f'"{raw}"^^xsd:integer'
    if re.fullmatch(r"-?\d+\.\d+", raw):
        return f'"{raw}"^^xsd:decimal'
    return _lit(raw)


def build_ttl(payload: dict[str, Any]) -> str:
    """payload 为 ``design_studio.get_project_payload`` 的返回值。"""

    project = payload["project"]
    skill = payload["skill"]
    values = payload.get("values") or {}
    project_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(project["id"]))
    project_name = project.get("name") or "未命名设计"
    status_label = "complete" if (payload.get("progress") or {}).get("complete") else "draft"
    now = _now()
    domain = values.get("domain") or {}
    macro = values.get("macro_modeling") or {}
    micro = values.get("micro_modeling") or {}
    product = values.get("universal_product_design") or {}
    delivery = values.get("delivery_product_design") or {}
    setting = values.get("user_setting") or {}

    lines: list[str] = [
        "# SWM 产品设计 · 领域模型（OWL 2 Turtle）",
        f"# 项目：{project_name}；由当前已保存数据实时导出，请以导出时刻数据为准。",
        "@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .",
        "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .",
        "@prefix owl: <http://www.w3.org/2002/07/owl#> .",
        "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .",
        "@prefix dcterms: <http://purl.org/dc/terms/> .",
        f"@prefix dke: <{DKE}> .",
        f"@prefix : <{BASE_PREFIX}{project_id}/> .",
        "",
        _triples(
            ":ontology",
            ["owl:Ontology"],
            [
                ("rdfs:label", _zh(f"{project_name} · 领域设计模型")),
                ("rdfs:comment", _lit(f"由 SWM 产品设计 Skill「{skill.get('name', '')}」实时导出；状态：{status_label}。")),
                ("owl:versionInfo", _lit(f"{skill.get('version', '1.0.0')} / {now}")),
                ("dcterms:source", _lit(skill.get("source") or "领域知识工程设计指南")),
                ("dcterms:created", _lit(project.get("created_at") or now)),
                ("dcterms:modified", _lit(project.get("updated_at") or now)),
                ("dke:designStatus", _lit(status_label)),
                ("dke:generatedAt", _lit(now)),
            ],
        ),
        "",
        _triples(
            ":domain",
            ["dke:Domain"],
            [
                ("rdfs:label", _zh(domain.get("domain_name") or project.get("domain") or "未命名领域")),
                ("dke:industryBoundary", _lit(domain.get("industry", ""))) if domain.get("industry") else None,
                ("dke:targetOrganization", _lit(domain.get("target_org", ""))) if domain.get("target_org") else None,
                ("rdfs:comment", _lit(domain.get("boundary", ""))) if domain.get("boundary") else None,
            ],
        ),
        "",
    ]
    # Remove pairs whose value is None (conditional annotations above).
    lines = [line for line in lines if line is not None]

    project_props: list[tuple[str, str]] = [
        ("rdfs:label", _zh(project_name)),
        ("dke:designSkill", _lit(skill.get("name") or "")),
        ("dke:skillVersion", _lit(project.get("skill_version") or skill.get("version") or "")),
        ("dke:designStatus", _lit(status_label)),
        ("dke:operatesIn", ":domain"),
    ]
    optional_text = [
        ("dke:businessGoal", domain.get("goal")),
        ("dke:domainBoundary", macro.get("domain_boundary")),
        ("dke:valueProposition", product.get("value_positioning")),
        ("dke:deliveryScope", delivery.get("scope")),
        ("dke:knowledgeAndInformation", delivery.get("knowledge_info")),
        ("dke:automationConfig", delivery.get("automation")),
        ("dke:interactionConfig", delivery.get("interaction")),
        ("dke:integrationConfig", delivery.get("integration")),
        ("dke:validationAndRelease", delivery.get("validation_release")),
    ]
    for predicate, value in optional_text:
        if str(value or "").strip():
            project_props.append((predicate, _lit(value)))
    lines.append(_triples(":thisProject", ["owl:NamedIndividual", "dke:DesignProject"], project_props))
    lines.append("")

    # ---- Macro: concepts, object properties, business rules -----------------
    concept_ids: dict[str, str] = {}
    concepts: list[dict[str, str]] = []
    for row in _rows(macro, "concepts"):
        name = row.get("name", "").strip()
        if not name:
            continue
        normalized = name.casefold()
        if normalized in concept_ids:
            continue
        cid = _local("Concept", name)
        concept_ids[normalized] = cid
        concepts.append({"name": name, "id": cid, "definition": row.get("definition", ""), "parent": row.get("parent", "")})

    extra_classes: list[dict[str, str]] = []
    for row in _rows(macro, "relations"):
        for key in ("subject", "object"):
            label = row.get(key, "").strip()
            if not label or label.casefold() in concept_ids:
                continue
            cid = _local("Concept", label)
            concept_ids[label.casefold()] = cid
            extra_classes.append({"name": label, "id": cid})

    for concept in concepts + extra_classes:
        props: list[tuple[str, str]] = [("rdfs:label", _zh(concept["name"]))]
        if concept.get("definition"):
            props.append(("rdfs:comment", _lit(concept["definition"])))
        if not concept.get("definition") and concept in extra_classes:
            props.append(("rdfs:comment", _lit("由核心关系引用补充的领域概念。")))
        parent_raw = str(concept.get("parent") or "").strip()
        if parent_raw:
            parent_id = concept_ids.get(parent_raw.casefold())
            if parent_id and parent_id != concept["id"]:
                props.append(("rdfs:subClassOf", ":" + parent_id))
        props.append(("dke:sourceStage", _lit("宏观建模")))
        lines.append(_triples(":" + concept["id"], ["owl:Class"], props))
        lines.append("")
    for concept in concepts:
        lines.append(f":thisProject dke:modelsConcept :{concept['id']} .")
    if concepts:
        lines.append("")

    properties: dict[str, dict[str, Any]] = {}
    for row in _rows(macro, "relations"):
        subject = row.get("subject", "").strip()
        predicate = row.get("predicate", "").strip()
        obj = row.get("object", "").strip()
        if not (subject and predicate and obj):
            continue
        sid = concept_ids.get(subject.casefold())
        oid = concept_ids.get(obj.casefold())
        if not sid or not oid:
            continue
        entry = properties.setdefault(predicate.casefold(), {"label": predicate, "domains": [], "ranges": [], "comments": []})
        if sid not in entry["domains"]:
            entry["domains"].append(sid)
        if oid not in entry["ranges"]:
            entry["ranges"].append(oid)
        if row.get("description") and row["description"] not in entry["comments"]:
            entry["comments"].append(row["description"])
    for entry in properties.values():
        pid = _local("Relation", entry["label"])
        props: list[tuple[str, str]] = [("rdfs:label", _zh(entry["label"]))]
        if entry["comments"]:
            props.append(("rdfs:comment", _lit("；".join(entry["comments"]))))
        props.extend(("rdfs:domain", ":" + item) for item in entry["domains"])
        props.extend(("rdfs:range", ":" + item) for item in entry["ranges"])
        lines.append(_triples(":" + pid, ["owl:ObjectProperty"], props))
        lines.append("")

    for index, row in enumerate(_rows(macro, "rules"), start=1):
        name = row.get("name") or row.get("statement") or f"规则 {index}"
        rid = "Rule_" + _digest(f"{name}|{index}")
        props = [("rdfs:label", _zh(name))]
        if row.get("statement"):
            props.append(("dke:ruleStatement", _lit(row["statement"])))
        if row.get("basis"):
            props.append(("dke:ruleBasis", _lit(row["basis"])))
        lines.append(_triples(":" + rid, ["owl:NamedIndividual", "dke:BusinessRule"], props))
        lines.append(f":thisProject dke:hasBusinessRule :{rid} .")
        lines.append("")

    # ---- User setting: role positions ---------------------------------------
    for index, row in enumerate(_rows(setting, "roles"), start=1):
        post = row.get("post") or f"角色 {index}"
        rid = "Role_" + _digest(f"{row.get('role_type', '')}|{post}|{row.get('department', '')}|{index}")
        props = [("rdfs:label", _zh(post))]
        for predicate, key in (
            ("dke:roleType", "role_type"),
            ("dke:department", "department"),
            ("dke:duty", "duty"),
        ):
            if row.get(key):
                props.append((predicate, _lit(row[key])))
        lines.append(_triples(":" + rid, ["owl:NamedIndividual", "dke:RolePosition"], props))
        lines.append(f":thisProject dke:hasRole :{rid} .")
        lines.append("")

    # ---- Micro: typical events ----------------------------------------------
    for index, row in enumerate(_rows(micro, "problem_events"), start=1):
        event = row.get("event") or f"问题事件 {index}"
        eid = "ProblemEvent_" + _digest(f"{event}|{index}")
        props = [("rdfs:label", _zh(event))]
        for predicate, key in (
            ("dke:phenomenon", "phenomenon"),
            ("dke:rootCause", "root_cause"),
            ("dke:crux", "crux"),
            ("dke:solution", "solution"),
        ):
            if row.get(key):
                props.append((predicate, _lit(row[key])))
        for predicate, key in (("dke:frequency", "frequency"), ("dke:impact", "impact")):
            literal = _int_literal(row.get(key), predicate)
            if literal:
                props.append((predicate, literal))
        lines.append(_triples(":" + eid, ["owl:NamedIndividual", "dke:ProblemEvent"], props))
        lines.append(f":thisProject dke:hasProblemEvent :{eid} .")
        lines.append("")
    for index, row in enumerate(_rows(micro, "goal_events"), start=1):
        goal = row.get("goal") or f"目标事件 {index}"
        eid = "GoalEvent_" + _digest(f"{goal}|{index}")
        props = [("rdfs:label", _zh(goal))]
        for predicate, key in (
            ("dke:targetState", "target_state"),
            ("dke:goalCondition", "condition"),
            ("dke:keyPath", "key_path"),
            ("dke:metric", "metric"),
        ):
            if row.get(key):
                props.append((predicate, _lit(row[key])))
        literal = _int_literal(row.get("weight"), "dke:weight")
        if literal:
            props.append(("dke:weight", literal))
        lines.append(_triples(":" + eid, ["owl:NamedIndividual", "dke:GoalEvent"], props))
        lines.append(f":thisProject dke:hasGoalEvent :{eid} .")
        lines.append("")

    # ---- Universal product: capability nodes --------------------------------
    capabilities: dict[str, str] = {}
    name_to_capability: dict[str, str] = {}
    for index, row in enumerate(_rows(product, "capabilities"), start=1):
        node = row.get("node") or f"CAP-{index}"
        name = row.get("name") or node
        cid = "Capability_" + _ref(node)
        if cid in capabilities.values():
            cid = f"{cid}_{index}"
        capabilities[node.casefold()] = cid
        name_to_capability[name.casefold()] = cid
        props = [("rdfs:label", _zh(name)), ("dke:nodeCode", _lit(node))]
        for predicate, key in (
            ("dke:capabilityType", "type"),
            ("dke:targetRole", "role"),
            ("dke:behaviorType", "behavior"),
            ("dke:ioDescription", "io"),
            ("dke:implementationCarrier", "carrier"),
        ):
            if row.get(key):
                props.append((predicate, _lit(row[key])))
        lines.append(_triples(":" + cid, ["owl:NamedIndividual", "dke:ProductCapability"], props))
        lines.append(f":thisProject dke:hasCapability :{cid} .")
        lines.append("")

    # ---- Delivery product: selected nodes and adaptations --------------------
    for index, row in enumerate(_rows(delivery, "selected_nodes"), start=1):
        ref = row.get("node_ref") or ""
        name = row.get("name") or ref or f"交付节点 {index}"
        did = "DeliveryNode_" + _ref(ref or name)
        if any(f":{did} a " in line for line in lines):
            did = f"{did}_{index}"
        props = [("rdfs:label", _zh(name))]
        if ref:
            props.append(("dke:nodeReference", _lit(ref)))
        if row.get("reason"):
            props.append(("dke:selectionReason", _lit(row["reason"])))
        if row.get("boundary"):
            props.append(("dke:deliveryBoundary", _lit(row["boundary"])))
        target = capabilities.get(ref.casefold()) or name_to_capability.get(name.casefold())
        if target:
            props.append(("dke:instantiates", ":" + target))
        lines.append(_triples(":" + did, ["owl:NamedIndividual", "dke:DeliveryNode"], props))
        lines.append(f":thisProject dke:hasDeliveryNode :{did} .")
        lines.append("")

    for index, row in enumerate(_rows(delivery, "adaptations"), start=1):
        item = row.get("item") or f"适配项 {index}"
        aid = "Adaptation_" + _digest(f"{item}|{index}")
        props = [("rdfs:label", _zh(item))]
        for predicate, key in (
            ("dke:adaptationType", "type"),
            ("dke:adaptationChange", "change"),
            ("dke:adaptationReason", "reason"),
        ):
            if row.get(key):
                props.append((predicate, _lit(row[key])))
        lines.append(_triples(":" + aid, ["owl:NamedIndividual", "dke:Adaptation"], props))
        lines.append(f":thisProject dke:hasAdaptation :{aid} .")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"
