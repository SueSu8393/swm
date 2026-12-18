"""初始化就绪：项目、两本账、门禁与基线快照。

本模块把《领域知识工程初始化条件》中的两类初始化条件落成可运行的最小业务层：

* 客体账：预置信息资源库条目 + 主题知识条目；
* 主体账：自然人工程师与数字人（数字角色）；
* 一道门：范围锁定、客体就绪、主体就绪后，方可冻结基线快照。

它不替代既有 SWM 本体与词表；所有关系通过枚举、代码和说明与既有语义对齐。
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from datetime import datetime
from typing import Any

from .. import db


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _fingerprint(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()[:24]


class DkeError(Exception):
    """可直接映射为 HTTP 错误的业务异常。"""

    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.message = message


# ---------------------------------------------------------------------------
# 原稿模型目录（仅采用原稿的稳定名称与结构；不复制原稿中的估算数据）
# ---------------------------------------------------------------------------
LIBRARY_GROUPS = ("内容与知识类", "主体与运行要素类")

LIBRARIES: tuple[dict[str, Any], ...] = (
    {"code": "party_docs", "name": "党的文献库", "group": "内容与知识类", "flow": "目标约束 · 任务赋值", "in_m01": True, "base": "m01 已列分类；尚未形成持久化馆藏"},
    {"code": "two_sessions", "name": "两会文件库", "group": "内容与知识类", "flow": "目标约束 · 任务赋值", "in_m01": True, "base": "m01 已列分类；尚未形成持久化馆藏"},
    {"code": "policies", "name": "政策措施库", "group": "内容与知识类", "flow": "目标约束 · 任务赋值", "in_m01": True, "base": "m01 以「专项政策」列示；尚无持久化馆藏"},
    {"code": "leadership", "name": "领导指示库", "group": "内容与知识类", "flow": "目标约束 · 任务赋值", "in_m01": True, "base": "m01 已列分类；尚未形成持久化馆藏"},
    {"code": "laws", "name": "法律法规库", "group": "内容与知识类", "flow": "知识制导", "in_m01": True, "base": "m01 已列分类；尚未形成持久化馆藏"},
    {"code": "standards", "name": "标准规范库", "group": "内容与知识类", "flow": "知识制导", "in_m01": True, "base": "m01 已列分类；尚未形成持久化馆藏"},
    {"code": "research", "name": "科学研究库", "group": "内容与知识类", "flow": "知识制导", "in_m01": True, "base": "m01 已列分类；尚未形成持久化馆藏"},
    {"code": "typical_events", "name": "典型事件库", "group": "内容与知识类", "flow": "问题驱动 · 事实激活", "in_m01": True, "base": "m01 已列分类；尚未形成持久化馆藏"},
    {"code": "justice", "name": "司法执法库", "group": "内容与知识类", "flow": "问题驱动 · 事实激活", "in_m01": True, "base": "m01 已列分类；尚未形成持久化馆藏"},
    {"code": "dynamics", "name": "综合动态库", "group": "内容与知识类", "flow": "问题驱动 · 事实激活", "in_m01": True, "base": "m01 已列分类；尚未形成持久化馆藏"},
    {"code": "foreign", "name": "国外资源库", "group": "内容与知识类", "flow": "知识制导（亦含事实）", "in_m01": True, "base": "m01 以「国外资源」列示；尚无持久化馆藏"},
    {"code": "legal_persons", "name": "法人信息资源库", "group": "主体与运行要素类", "flow": "两系统：主体等要素", "in_m01": False, "base": "底座仅有银行、企业等组织样例，未接法人主库"},
    {"code": "population", "name": "人口信息资源库", "group": "主体与运行要素类", "flow": "两系统：主体等要素", "in_m01": False, "base": "底座未接入；敏感个人信息须另行授权与脱敏"},
    {"code": "geospatial", "name": "空间地理信息资源库", "group": "主体与运行要素类", "flow": "两系统：空间等要素", "in_m01": False, "base": "底座已有行政区划代码、层级等基础表，可作主数据起点"},
    {"code": "goods", "name": "物品信息资源库", "group": "主体与运行要素类", "flow": "两系统：客体等要素", "in_m01": False, "base": "底座未接入；后续可对接物品编码、产品目录"},
    {"code": "social_credit", "name": "社会信用信息资源库", "group": "主体与运行要素类", "flow": "两系统五要素（按内容映射）", "in_m01": False, "base": "底座未接入；来源与更新须合规审查"},
    {"code": "statistics", "name": "统计信息资源库", "group": "主体与运行要素类", "flow": "两系统五要素（按内容映射）", "in_m01": False, "base": "底座未接入；是量化指标基线与现状值的重要来源"},
    {"code": "ict", "name": "ICT 技术资源库", "group": "主体与运行要素类", "flow": "知识制导（技术、产品、工程）", "in_m01": False, "base": "底座未接入；可纳入模型、工具与软件资产目录"},
)
LIBRARY_BY_CODE = {item["code"]: item for item in LIBRARIES}

SEVEN_ELEMENTS: tuple[dict[str, str], ...] = (
    {"key": "主动系统", "en": "ACTIVE SYSTEM", "hint": "施行行动、主导行动的一方（默认公共管理／党政）"},
    {"key": "对象系统", "en": "OBJECT SYSTEM", "hint": "接受作用的一方；供需角色依时空相对"},
    {"key": "问题驱动", "en": "PROBLEM DRIVEN", "hint": "现象—根源—症结；对象系统的负价值状态"},
    {"key": "目标约束", "en": "GOAL CONSTRAINT", "hint": "对问题解决范围与程度的有限锁定"},
    {"key": "事实激活", "en": "FACT ACTIVATION", "hint": "正在发生的事实触发监测与认知"},
    {"key": "知识制导", "en": "KNOWLEDGE GUIDANCE", "hint": "以描述性、程序性知识产生判断与方案"},
    {"key": "任务赋值", "en": "TASK ASSIGNMENT", "hint": "把其余六元逐级赋到具体实例"},
)
ELEMENT_KEYS = tuple(item["key"] for item in SEVEN_ELEMENTS)
ELEMENT_ALIASES = {
    "主动系统": "主动系统",
    "政务系统": "主动系统",
    "公共管理系统": "主动系统",
    "对象系统": "对象系统",
    "被动系统": "对象系统",
    "问题驱动": "问题驱动",
    "问题": "问题驱动",
    "目标约束": "目标约束",
    "目标": "目标约束",
    "事实激活": "事实激活",
    "事实": "事实激活",
    "知识制导": "知识制导",
    "知识": "知识制导",
    "任务赋值": "任务赋值",
    "任务": "任务赋值",
}

FOUR_CAPABILITIES: tuple[dict[str, str], ...] = (
    {"key": "需求还原", "method": "需求基线", "deliverable": "原话稿、整编稿"},
    {"key": "情报整编", "method": "m01 形式化搜集", "deliverable": "十八库、情报整编成果"},
    {"key": "知识萃取", "method": "m02 主题化标引", "deliverable": "信息本体网、主题知识库"},
    {"key": "逻辑呈现", "method": "m06 / m08 表达与呈现", "deliverable": "框线图、领导文稿"},
)
CAPABILITY_KEYS = tuple(item["key"] for item in FOUR_CAPABILITIES)

# 示例试点在创建时带上的最小必需库集合；真实项目可在创建时自行勾选。
DEFAULT_REQUIRED = ["party_docs", "policies", "laws", "typical_events", "dynamics"]

GENRE_TO_LIBRARY: tuple[tuple[tuple[str, ...], str], ...] = (
    (("领导指示", "讲话", "批示"), "leadership"),
    (("党的文献", "党代会", "全委会", "全会"), "party_docs"),
    (("两会", "人大", "政协"), "two_sessions"),
    (("法律法规", "条例", "办法", "法规", "法律", "规章"), "laws"),
    (("标准", "规范"), "standards"),
    (("科学研究", "论文", "学术", "科研"), "research"),
    (("典型事件", "事件", "案例"), "typical_events"),
    (("司法", "执法", "裁判", "判决"), "justice"),
    (("综合动态", "动态", "新闻", "资讯"), "dynamics"),
    (("国外", "国际", "境外"), "foreign"),
    (("政策", "通知", "意见", "决定", "措施", "方案", "公文"), "policies"),
)

SCOPE_FIELDS: tuple[tuple[str, str], ...] = (
    ("industry", "行业"),
    ("domain", "领域"),
    ("level", "层级"),
    ("region", "区域"),
    ("target_user", "目标用户"),
    ("task_boundary", "任务边界"),
)

STATE_COPY: dict[str, dict[str, str]] = {
    "exploring": {"code": "exploring", "label": "探索", "en": "EXPLORING", "desc": "先锁定四全底图与任务边界。"},
    "scope_locked": {"code": "scope_locked", "label": "范围已明确", "en": "SCOPE LOCKED", "desc": "范围已锁定，继续补齐客体与主体两本账。"},
    "ready_to_release": {"code": "ready_to_release", "label": "待放行", "en": "READY TO RELEASE", "desc": "两轴就绪，可由责任人批准并冻结基线快照。"},
    "released": {"code": "released", "label": "已放行", "en": "BASELINE RELEASED", "desc": "基线快照已冻结，可进入正式设计与生产。"},
}


DEMO_PROJECT = {
    "id": "prj_demo_fair_competition",
    "name": "公平竞争审查 · 初始化试点（示例）",
    "description": "用于体验「两本账 → 就绪门禁 → 基线快照」的示例项目。它只有范围定义，没有任何已核验证据；请新建真实项目或亲手补齐账本。",
    "industry": "公共管理、社会保障和社会组织 / 国家机构 / 国家行政机构 / 经济事务管理机构",
    "domain": "市场监督管理 / 竞争政策协调 / 公平竞争审查",
    "level": "中央",
    "region": "全国",
    "target_user": "市场监管总局竞争政策协调司及各级公平竞争审查机构（试点）",
    "task_boundary": "对涉及市场主体经济活动的政策措施开展公平竞争审查，识别地方保护、市场分割、准入退出壁垒等问题。",
    "deliverables": "形式逻辑框线图、顶层设计说明文稿及证据清单",
    "required_libraries": DEFAULT_REQUIRED,
    "is_demo": 1,
}


# ---------------------------------------------------------------------------
# 行对象与基础校验
# ---------------------------------------------------------------------------
def _decode_project(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    data = dict(row)
    raw = data.pop("required_libraries_json", "[]") or "[]"
    try:
        required = json.loads(raw)
    except json.JSONDecodeError:
        required = []
    data["required_libraries"] = [code for code in required if code in LIBRARY_BY_CODE]
    data["is_demo"] = bool(data.get("is_demo"))
    return data


def _decode_resource(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    data = dict(row)
    raw = data.pop("metadata_json", "{}") or "{}"
    try:
        data["metadata"] = json.loads(raw)
    except json.JSONDecodeError:
        data["metadata"] = {}
    data["is_sample"] = bool(data.get("is_sample"))
    library = LIBRARY_BY_CODE.get(data.get("library_code", ""), {})
    data["library_name"] = library.get("name", data.get("library_code", ""))
    data["library_flow"] = library.get("flow", "")
    return data


def _decode_knowledge(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    data = dict(row)
    data["is_sample"] = bool(data.get("is_sample"))
    return data


def _decode_actor(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    data = dict(row)
    raw = data.pop("capabilities_json", "[]") or "[]"
    try:
        caps = json.loads(raw)
    except json.JSONDecodeError:
        caps = []
    data["capabilities"] = [c for c in caps if c in CAPABILITY_KEYS]
    return data


def _decode_run(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    data = dict(row)
    raw = data.pop("result_json", "{}") or "{}"
    try:
        data["result"] = json.loads(raw)
    except json.JSONDecodeError:
        data["result"] = {}
    return data


def _validate_required(codes: list[str]) -> list[str]:
    result: list[str] = []
    for code in codes:
        if code not in LIBRARY_BY_CODE:
            raise DkeError(400, f"未知的资源库类型：{code}")
        if code not in result:
            result.append(code)
    if not result:
        raise DkeError(400, "至少选择一个试点必需库")
    return result


def _ensure_project(conn: sqlite3.Connection, project_id: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM dke_projects WHERE id = ?", (project_id,)).fetchone()
    if not row:
        raise DkeError(404, f"初始化项目 {project_id} 不存在")
    return row


def _norm(value: Any, limit: int = 0) -> str:
    text = str(value or "").strip()
    return text[:limit] if limit else text


def _safe_url(value: Any) -> str:
    text = _norm(value, 1000)
    return text if text.lower().startswith(("http://", "https://")) else ""


# ---------------------------------------------------------------------------
# 项目 CRUD 与示例种子
# ---------------------------------------------------------------------------
def seed_demo_project() -> bool:
    """首次建立 DKE 表时写入一个明确标注为示例的试点范围，不伪造任何证据。"""

    with db.get_conn() as conn:
        sentinel = conn.execute("SELECT value FROM app_settings WHERE key = 'dke_seeded'").fetchone()
        count = conn.execute("SELECT COUNT(*) FROM dke_projects").fetchone()[0]
        if sentinel or count:
            return False
        now = _now()
        project = DEMO_PROJECT
        conn.execute(
            """
            INSERT INTO dke_projects
              (id,name,description,industry,domain,level,region,target_user,task_boundary,deliverables,
               required_libraries_json,is_demo,created_at,updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                project["id"], project["name"], project["description"], project["industry"], project["domain"],
                project["level"], project["region"], project["target_user"], project["task_boundary"],
                project["deliverables"], _json(project["required_libraries"]), 1, now, now,
            ),
        )
        conn.execute(
            "INSERT INTO app_settings (key,value,updated_at) VALUES ('dke_seeded',?,?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
            (now, now),
        )
        return True


def create_project(data: dict[str, Any]) -> dict[str, Any]:
    name = _norm(data.get("name"), 160)
    if not name:
        raise DkeError(400, "项目名称不能为空")
    raw_required = data.get("required_libraries")
    required = _validate_required(list(DEFAULT_REQUIRED if raw_required is None else raw_required))
    project_id = "prj_" + uuid.uuid4().hex[:10]
    now = _now()
    fields = {
        "description": _norm(data.get("description"), 1200),
        "industry": _norm(data.get("industry"), 300),
        "domain": _norm(data.get("domain"), 300),
        "level": _norm(data.get("level"), 120),
        "region": _norm(data.get("region"), 160),
        "target_user": _norm(data.get("target_user"), 500),
        "task_boundary": _norm(data.get("task_boundary"), 1500),
        "deliverables": _norm(data.get("deliverables"), 600),
    }
    with db.get_conn() as conn:
        conn.execute(
            """
            INSERT INTO dke_projects
              (id,name,description,industry,domain,level,region,target_user,task_boundary,deliverables,
               required_libraries_json,is_demo,created_at,updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                project_id, name, fields["description"], fields["industry"], fields["domain"], fields["level"],
                fields["region"], fields["target_user"], fields["task_boundary"], fields["deliverables"],
                _json(required), 0, now, now,
            ),
        )
    return get_project_detail(project_id)


def update_project(project_id: str, data: dict[str, Any]) -> dict[str, Any]:
    allowed = {"name", "description", "industry", "domain", "level", "region", "target_user", "task_boundary", "deliverables"}
    with db.get_conn() as conn:
        _ensure_project(conn, project_id)
        updates: dict[str, Any] = {}
        for key in allowed:
            if key in data and data[key] is not None:
                val = _norm(data[key], 1500)
                if key == "name":
                    val = _norm(data[key], 160)
                    if not val:
                        raise DkeError(400, "项目名称不能为空")
                updates[key] = val
        if "required_libraries" in data and data["required_libraries"] is not None:
            updates["required_libraries_json"] = _json(_validate_required(list(data["required_libraries"])))
        if not updates:
            return get_project_detail(project_id)
        updates["updated_at"] = _now()
        sets = ", ".join(f"{key} = ?" for key in updates)
        conn.execute(f"UPDATE dke_projects SET {sets} WHERE id = ?", [*updates.values(), project_id])
    return get_project_detail(project_id)


def _fetch_rows(conn: sqlite3.Connection, project_id: str) -> dict[str, list[Any]]:
    return {
        "resources": conn.execute(
            "SELECT * FROM dke_resource_items WHERE project_id = ? ORDER BY CASE status WHEN 'pending' THEN 0 WHEN 'verified' THEN 1 ELSE 2 END, id DESC",
            (project_id,),
        ).fetchall(),
        "knowledge": conn.execute(
            "SELECT * FROM dke_knowledge_items WHERE project_id = ? ORDER BY CASE status WHEN 'pending' THEN 0 WHEN 'verified' THEN 1 ELSE 2 END, id DESC",
            (project_id,),
        ).fetchall(),
        "actors": conn.execute(
            "SELECT * FROM dke_actors WHERE project_id = ? ORDER BY CASE status WHEN 'pending' THEN 0 WHEN 'verified' THEN 1 ELSE 2 END, id DESC",
            (project_id,),
        ).fetchall(),
        "runs": conn.execute("SELECT * FROM dke_runs WHERE project_id = ? ORDER BY id DESC LIMIT 50", (project_id,)).fetchall(),
        "snapshots": conn.execute("SELECT * FROM dke_snapshots WHERE project_id = ? ORDER BY id DESC", (project_id,)).fetchall(),
    }


def _compute_readiness(
    project: dict[str, Any],
    resources: list[dict[str, Any]],
    knowledge: list[dict[str, Any]],
    actors: list[dict[str, Any]],
    snapshots: list[dict[str, Any]],
) -> dict[str, Any]:
    required = project["required_libraries"]
    scope_missing = [label for key, label in SCOPE_FIELDS if not str(project.get(key) or "").strip()]
    scope_ready = not scope_missing

    # 正式证据仅计入人工核验通过、且不是内置样例的条目。
    verified_resources = [r for r in resources if r["status"] == "verified" and not r["is_sample"]]
    verified_knowledge = [k for k in knowledge if k["status"] == "verified" and not k["is_sample"]]
    natural = [a for a in actors if a["kind"] == "natural" and a["status"] == "verified"]
    digital = [a for a in actors if a["kind"] == "digital" and a["status"] == "verified"]

    per_library: dict[str, dict[str, int]] = {
        code: {"verified": 0, "pending": 0, "rejected": 0, "sample_pending": 0, "total": 0}
        for code in LIBRARY_BY_CODE
    }
    for r in resources:
        bucket = per_library[r["library_code"]]
        bucket["total"] += 1
        if r["is_sample"] and r["status"] == "pending":
            bucket["sample_pending"] += 1
        else:
            bucket[r["status"]] += 1

    covered_libraries = [c for c in required if per_library[c]["verified"] > 0]
    missing_libraries = [c for c in required if c not in covered_libraries]
    library_gate = bool(required) and not missing_libraries

    theme_counts: dict[str, dict[str, int]] = {key: {"verified": 0, "pending": 0, "rejected": 0} for key in ELEMENT_KEYS}
    for k in knowledge:
        if k["element"] in theme_counts:
            theme_counts[k["element"]][k["status"]] += 1
    covered_elements = [key for key in ELEMENT_KEYS if theme_counts[key]["verified"] > 0]
    missing_elements = [key for key in ELEMENT_KEYS if key not in covered_elements]
    theme_gate = not missing_elements

    object_ready = library_gate and theme_gate

    natural_caps: set[str] = set()
    for a in natural:
        natural_caps.update(a["capabilities"])
    covered_caps = [c for c in CAPABILITY_KEYS if c in natural_caps]
    missing_caps = [c for c in CAPABILITY_KEYS if c not in natural_caps]
    natural_gate = bool(natural) and not missing_caps
    digital_gate = bool(digital) and any(_norm(a.get("credential")) for a in digital)
    subject_ready = natural_gate and digital_gate

    formal_ready = scope_ready and object_ready and subject_ready
    released = bool(snapshots)
    state_key = "released" if released else ("ready_to_release" if formal_ready else ("scope_locked" if scope_ready else "exploring"))

    blockers: list[dict[str, str]] = []
    if not scope_ready:
        blockers.append({"axis": "scope", "code": "scope_missing", "title": "项目范围尚未锁定", "detail": "请补齐：" + "、".join(scope_missing)})
    if not library_gate:
        names = "、".join(LIBRARY_BY_CODE[c]["name"] for c in missing_libraries)
        blockers.append({
            "axis": "object", "code": "libraries_missing",
            "title": f"预置信息资源库还缺 {len(missing_libraries)} 个必需库的有效证据",
            "detail": "以下库尚无已核验的非样例条目：" + (names or "未选择必需库"),
        })
    if not theme_gate:
        blockers.append({
            "axis": "object", "code": "theme_missing",
            "title": f"主题知识库还缺 {len(missing_elements)} 个任务范式要素",
            "detail": "尚缺已核验覆盖：" + "、".join(missing_elements),
        })
    if not natural_gate:
        detail = "尚无已核验的自然人工程师。" if not natural else "已核验自然人的基础能力尚缺：" + "、".join(missing_caps)
        blockers.append({"axis": "subject", "code": "natural_capabilities", "title": "自然人基础能力未覆盖四项", "detail": detail})
    if not digital_gate:
        detail = "尚无已核验的数字角色。" if not digital else "数字角色尚未登记模型与知识绑定说明。"
        blockers.append({"axis": "subject", "code": "digital_actor", "title": "数字角色尚未就绪", "detail": detail})

    sample_count = sum(1 for r in resources if r["is_sample"]) + sum(1 for k in knowledge if k["is_sample"])
    latest = None
    if snapshots:
        raw = snapshots[0]
        try:
            summary = json.loads(raw["summary_json"])
        except (json.JSONDecodeError, TypeError):
            summary = {}
        latest = {
            "id": raw["id"],
            "project_id": raw["project_id"],
            "note": raw["note"],
            "created_by": raw["created_by"],
            "created_at": raw["created_at"],
            "digest": raw["digest"],
            "summary": summary,
        }

    return {
        "state": STATE_COPY[state_key],
        "scope": {"ready": scope_ready, "missing": scope_missing},
        "object": {
            "ready": object_ready, "library_gate": library_gate, "theme_gate": theme_gate,
            "required_libraries": required, "covered_libraries": covered_libraries, "missing_libraries": missing_libraries,
            "library_progress": round(100 * len(covered_libraries) / len(required)) if required else 0,
            "verified_resources": len(verified_resources), "pending_resources": sum(1 for r in resources if r["status"] == "pending"),
            "per_library": per_library,
            "theme_covered": covered_elements, "theme_missing": missing_elements, "theme_counts": theme_counts,
            "theme_total": len(ELEMENT_KEYS), "theme_progress": round(100 * len(covered_elements) / len(ELEMENT_KEYS)),
        },
        "subject": {
            "ready": subject_ready, "natural_gate": natural_gate, "digital_gate": digital_gate,
            "natural_verified": len(natural), "digital_verified": len(digital),
            "capabilities_covered": covered_caps, "capabilities_missing": missing_caps,
            "capability_progress": round(100 * len(covered_caps) / len(CAPABILITY_KEYS)),
        },
        "counts": {
            "resources": len(resources), "knowledge": len(knowledge), "actors": len(actors), "runs": None, "snapshots": len(snapshots),
            "samples": sample_count,
        },
        "formal_ready": formal_ready,
        "released": released,
        "snapshot": latest,
        "blockers": blockers,
    }


def get_project_detail(project_id: str) -> dict[str, Any]:
    with db.get_conn() as conn:
        raw_project = _ensure_project(conn, project_id)
        project = _decode_project(raw_project)
        raw = _fetch_rows(conn, project_id)
    resources = [_decode_resource(row) for row in raw["resources"]]
    knowledge = [_decode_knowledge(row) for row in raw["knowledge"]]
    actors = [_decode_actor(row) for row in raw["actors"]]
    runs = [_decode_run(row) for row in raw["runs"]]
    snapshots = raw["snapshots"]
    readiness = _compute_readiness(project, resources, knowledge, actors, snapshots)
    readiness["counts"]["runs"] = len(raw["runs"])
    return {
        "project": project,
        "readiness": readiness,
        "resources": resources,
        "knowledge": knowledge,
        "actors": actors,
        "runs": runs,
        "snapshots": readiness["released"] and [readiness["snapshot"]] or [],
    }


def list_projects() -> list[dict[str, Any]]:
    with db.get_conn() as conn:
        rows = conn.execute("SELECT id FROM dke_projects ORDER BY is_demo ASC, created_at ASC, id ASC").fetchall()
    items: list[dict[str, Any]] = []
    for row in rows:
        detail = get_project_detail(row["id"])
        project = detail["project"]
        readiness = detail["readiness"]
        items.append({
            "id": project["id"], "name": project["name"], "is_demo": project["is_demo"],
            "description": project["description"], "state": readiness["state"],
            "readiness": readiness, "required_library_count": len(project["required_libraries"]),
        })
    return items


def get_overview() -> dict[str, Any]:
    projects = list_projects()
    # 示例项目优先作为首页演示入口；真实项目优先？若已有真实项目，则首页展示最近创建/访问无法知道，展示真实首个更相关。
    real_projects = [p for p in projects if not p["is_demo"]]
    featured = real_projects[-1] if real_projects else (projects[0] if projects else None)
    return {
        "projects": projects,
        "total": len(projects),
        "featured": featured,
        "released": sum(1 for p in projects if p["readiness"]["released"]),
        "ready": sum(1 for p in projects if p["readiness"]["formal_ready"]),
    }


def catalog_payload() -> dict[str, Any]:
    return {
        "libraries": [dict(item) for item in LIBRARIES],
        "groups": list(LIBRARY_GROUPS),
        "elements": [dict(item) for item in SEVEN_ELEMENTS],
        "capabilities": [dict(item) for item in FOUR_CAPABILITIES],
        "default_required": list(DEFAULT_REQUIRED),
    }


# ---------------------------------------------------------------------------
# 客体账：资源条目与主题知识条目
# ---------------------------------------------------------------------------
def add_resource(project_id: str, data: dict[str, Any]) -> dict[str, Any]:
    library_code = _norm(data.get("library_code"))
    if library_code not in LIBRARY_BY_CODE:
        raise DkeError(400, "请选择十八库中的有效资源库")
    title = _norm(data.get("title"), 500)
    if not title:
        raise DkeError(400, "资源标题不能为空")
    origin = _norm(data.get("origin")) or "open"
    if origin not in {"open", "closed"}:
        raise DkeError(400, "来源属性只能为 open 或 closed")
    now = _now()
    metadata = {k: _norm(v, 2000) for k, v in data.items() if k not in {"library_code", "title", "origin"} and v not in (None, "")}
    with db.get_conn() as conn:
        _ensure_project(conn, project_id)
        cur = conn.execute(
            """
            INSERT INTO dke_resource_items
              (project_id,library_code,title,source_url,publisher,published_at,genre,summary,metadata_json,origin,status,is_sample,created_by,created_at,updated_at,verified_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                project_id, library_code, title, _safe_url(data.get("source_url")), _norm(data.get("publisher"), 300),
                _norm(data.get("published_at"), 80), _norm(data.get("genre"), 120), _norm(data.get("summary"), 3000),
                json.dumps(metadata, ensure_ascii=False), origin, "pending", 0, "manual", now, now, "",
            ),
        )
        row = conn.execute("SELECT * FROM dke_resource_items WHERE id = ?", (cur.lastrowid,)).fetchone()
    return _decode_resource(row)


def review_resource(resource_id: int, status: str) -> dict[str, Any]:
    if status not in {"pending", "verified", "rejected"}:
        raise DkeError(400, "无效的审核状态")
    with db.get_conn() as conn:
        row = conn.execute("SELECT * FROM dke_resource_items WHERE id = ?", (resource_id,)).fetchone()
        if not row:
            raise DkeError(404, "资源条目不存在")
        if status == "verified" and row["is_sample"]:
            raise DkeError(409, "这条记录来自内置样例（is_sample），不能核验为正式证据；请登记真实来源，或由模型基于已核验素材重新生成。")
        now = _now()
        conn.execute(
            "UPDATE dke_resource_items SET status = ?, updated_at = ?, verified_at = ? WHERE id = ?",
            (status, now, now if status == "verified" else "", resource_id),
        )
        updated = conn.execute("SELECT * FROM dke_resource_items WHERE id = ?", (resource_id,)).fetchone()
    return _decode_resource(updated)


def add_knowledge(project_id: str, data: dict[str, Any]) -> dict[str, Any]:
    element = _norm(data.get("element"))
    if element not in ELEMENT_KEYS:
        raise DkeError(400, "主题知识必须归入任务范式七元素之一")
    label = _norm(data.get("label"), 500)
    if not label:
        raise DkeError(400, "知识条目标题不能为空")
    evidence = _norm(data.get("evidence"), 4000)
    if not evidence:
        raise DkeError(400, "请填写原文依据或来源说明")
    now = _now()
    fingerprint = "manual:" + uuid.uuid4().hex
    with db.get_conn() as conn:
        _ensure_project(conn, project_id)
        cur = conn.execute(
            """
            INSERT INTO dke_knowledge_items
              (project_id,element,label,summary,evidence,source_stage,is_sample,status,fingerprint,created_at,updated_at,verified_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                project_id, element, label, _norm(data.get("summary"), 4000), evidence, "manual", 0, "pending",
                fingerprint, now, now, "",
            ),
        )
        row = conn.execute("SELECT * FROM dke_knowledge_items WHERE id = ?", (cur.lastrowid,)).fetchone()
    return _decode_knowledge(row)


def review_knowledge(item_id: int, status: str) -> dict[str, Any]:
    if status not in {"pending", "verified", "rejected"}:
        raise DkeError(400, "无效的审核状态")
    with db.get_conn() as conn:
        row = conn.execute("SELECT * FROM dke_knowledge_items WHERE id = ?", (item_id,)).fetchone()
        if not row:
            raise DkeError(404, "知识条目不存在")
        if status == "verified" and row["is_sample"]:
            raise DkeError(409, "这条知识候选来自内置样例（is_sample），不能核验为正式证据；请在项目中手工登记有依据的知识，或使用模型基于真实素材标引。")
        now = _now()
        conn.execute(
            "UPDATE dke_knowledge_items SET status = ?, updated_at = ?, verified_at = ? WHERE id = ?",
            (status, now, now if status == "verified" else "", item_id),
        )
        updated = conn.execute("SELECT * FROM dke_knowledge_items WHERE id = ?", (item_id,)).fetchone()
    return _decode_knowledge(updated)


# ---------------------------------------------------------------------------
# 主体账：自然人工程师与数字人
# ---------------------------------------------------------------------------
def add_actor(project_id: str, data: dict[str, Any]) -> dict[str, Any]:
    kind = _norm(data.get("kind"))
    if kind not in {"natural", "digital"}:
        raise DkeError(400, "主体类型只能为 natural 或 digital")
    name = _norm(data.get("name"), 120)
    role = _norm(data.get("role"), 160)
    if not name or not role:
        raise DkeError(400, "请填写姓名／角色名与职责角色")
    caps = [c for c in dict.fromkeys(data.get("capabilities") or []) if c in CAPABILITY_KEYS]
    now = _now()
    with db.get_conn() as conn:
        _ensure_project(conn, project_id)
        cur = conn.execute(
            """
            INSERT INTO dke_actors
              (project_id,kind,name,role,capabilities_json,credential,status,created_at,updated_at,verified_at)
            VALUES (?,?,?,?,?,?,?,?,?,?)
            """,
            (project_id, kind, name, role, _json(caps), _norm(data.get("credential"), 1500), "pending", now, now, ""),
        )
        row = conn.execute("SELECT * FROM dke_actors WHERE id = ?", (cur.lastrowid,)).fetchone()
    return _decode_actor(row)


def review_actor(actor_id: int, status: str) -> dict[str, Any]:
    if status not in {"pending", "verified", "rejected"}:
        raise DkeError(400, "无效的审核状态")
    with db.get_conn() as conn:
        row = conn.execute("SELECT * FROM dke_actors WHERE id = ?", (actor_id,)).fetchone()
        if not row:
            raise DkeError(404, "主体档案不存在")
        if status == "verified":
            caps = json.loads(row["capabilities_json"] or "[]")
            if row["kind"] == "natural" and not caps:
                raise DkeError(409, "自然人工程师至少需要登记一项已具备的基础能力，才能核验。")
            if row["kind"] == "digital" and not _norm(row["credential"]):
                raise DkeError(409, "数字角色必须填写模型、知识绑定与工具边界说明，才能核验。")
        now = _now()
        conn.execute(
            "UPDATE dke_actors SET status = ?, updated_at = ?, verified_at = ? WHERE id = ?",
            (status, now, now if status == "verified" else "", actor_id),
        )
        updated = conn.execute("SELECT * FROM dke_actors WHERE id = ?", (actor_id,)).fetchone()
    return _decode_actor(updated)


# ---------------------------------------------------------------------------
# 工作台成果导入：m01 → 资源候选；m02 → 主题知识候选
# ---------------------------------------------------------------------------
def _pick(mapping: dict[str, Any], *names: str) -> str:
    for name in names:
        value = mapping.get(name)
        if value not in (None, ""):
            return str(value).strip()
    return ""


def infer_library(genre: str) -> str:
    text = str(genre or "").strip()
    for keywords, code in GENRE_TO_LIBRARY:
        if any(keyword in text for keyword in keywords):
            return code
    return "policies"


def _store_run(
    conn: sqlite3.Connection, project_id: str, method: str, stage: str, result: dict[str, Any], fingerprint: str
) -> tuple[int, bool]:
    """Return (run_id, newly_created)."""

    existing = conn.execute(
        "SELECT id FROM dke_runs WHERE project_id = ? AND method = ? AND stage = ? AND fingerprint = ?",
        (project_id, method, stage, fingerprint),
    ).fetchone()
    if existing:
        return existing["id"], False
    now = _now()
    cur = conn.execute(
        """
        INSERT INTO dke_runs (project_id,method,stage,source,model,title,result_json,fingerprint,created_at)
        VALUES (?,?,?,?,?,?,?,?,?)
        """,
        (
            project_id, method, stage, _norm(result.get("source"), 40) or "unknown", _norm(result.get("model"), 120),
            _norm(result.get("title"), 300), json.dumps(result, ensure_ascii=False), fingerprint, now,
        ),
    )
    return int(cur.lastrowid), True


def import_m01(project_id: str, result: dict[str, Any], library_code: str | None = None) -> dict[str, Any]:
    if not isinstance(result, dict) or not isinstance(result.get("data"), dict):
        raise DkeError(400, "m01 结果格式不正确：缺少 data 对象")
    stage = _norm(result.get("stage")) or "unknown"
    if stage not in {"requirement", "scope", "template", "execute"}:
        raise DkeError(400, f"未知的 m01 环节：{stage}")
    if library_code:
        if library_code not in LIBRARY_BY_CODE:
            raise DkeError(400, "指定的目标资源库无效")
    fp = _fingerprint({"method": "m01", "stage": stage, "data": result["data"]})
    is_sample = 1 if result.get("source") == "sample" else 0
    created_resources: list[dict[str, Any]] = []
    skipped = 0
    with db.get_conn() as conn:
        _ensure_project(conn, project_id)
        run_id, fresh = _store_run(conn, project_id, "m01", stage, result, fp)
        if fresh and stage == "execute":
            records = result["data"].get("records") or []
            if not isinstance(records, list):
                raise DkeError(400, "m01 execute 结果中的 records 应为数组")
            now = _now()
            for record in records:
                if not isinstance(record, dict):
                    continue
                title = _pick(record, "标题", "文献名称", "title")
                if not title:
                    title = "未命名线索（待补标题）"
                target = library_code or infer_library(_pick(record, "体裁", "genre"))
                url = _safe_url(_pick(record, "采集地址", "原始地址", "来源网址", "url"))
                duplicate = conn.execute(
                    "SELECT id FROM dke_resource_items WHERE project_id = ? AND library_code = ? AND title = ? AND source_url = ?",
                    (project_id, target, title, url),
                ).fetchone()
                if duplicate:
                    skipped += 1
                    continue
                genre = _pick(record, "体裁", "genre")
                cur = conn.execute(
                    """
                    INSERT INTO dke_resource_items
                      (project_id,library_code,title,source_url,publisher,published_at,genre,summary,metadata_json,origin,status,is_sample,created_by,created_at,updated_at,verified_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        project_id, target, title, url, _pick(record, "发布者", "发布机关", "制定机关", "publisher"),
                        _pick(record, "发布日期", "发布时间", "施行时间", "published_at"), genre,
                        _pick(record, "摘要", "内容", "summary"), json.dumps(record, ensure_ascii=False), "open", "pending",
                        is_sample, "m01·形式化搜集", now, now, "",
                    ),
                )
                created_resources.append({
                    "id": cur.lastrowid, "title": title, "library_code": target,
                    "library_name": LIBRARY_BY_CODE[target]["name"], "is_sample": bool(is_sample),
                })
    return {
        "method": "m01", "stage": stage, "run_id": run_id, "duplicate_run": not fresh,
        "resources_created": len(created_resources), "resources_skipped": skipped,
        "resources": created_resources, "is_sample": bool(is_sample),
    }


def _normalise_element(value: Any) -> str | None:
    return ELEMENT_ALIASES.get(_norm(value))


def _knowledge_candidates(stage: str, data: dict[str, Any]) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    if stage == "content":
        raw_system = _pick(data, "system") or _pick(data, "对象系统") or "对象系统"
        system = _normalise_element(raw_system)
        if system:
            elements = data.get("elements") or []
            parts = [f"{_pick(item, 'element', '要素')}：{_pick(item, 'value', '取值')}" for item in elements if isinstance(item, dict)]
            domain = _pick(data, "domain") or "未注明领域"
            task = _pick(data, "task") or "未注明任务"
            candidates.append({
                "element": system,
                "label": f"{domain} · {task}｜{raw_system}的内容标引",
                "summary": "；".join(parts),
                "evidence": "；".join(_pick(item, "evidence") for item in elements if isinstance(item, dict) and _pick(item, "evidence")),
                "source_stage": "content",
            })
    elif stage == "relation":
        for triple in data.get("triples") or []:
            if not isinstance(triple, dict):
                continue
            element = _normalise_element(triple.get("tail_element"))
            if not element:
                continue
            head, rel, tail = _pick(triple, "head"), _pick(triple, "relation"), _pick(triple, "tail")
            label = f"{head} —[{rel}]→ {tail}"
            summary = f"关系组：{_pick(triple, 'relation_group') or '未注明'}；尾要素：{_pick(triple, 'tail_element')}"
            candidates.append({"element": element, "label": label, "summary": summary, "evidence": _pick(triple, "evidence"), "source_stage": "relation"})
    elif stage == "ontology":
        for item in data.get("general_ontology") or []:
            if not isinstance(item, dict):
                continue
            system = _normalise_element(item.get("name"))
            if not system:
                continue
            children = [str(child) for child in (item.get("children") or [])]
            candidates.append({
                "element": system, "label": f"{item.get('name')}｜通用本体根",
                "summary": "下设要素：" + "、".join(children), "evidence": "m02 通用本体（L1）标引结果", "source_stage": "ontology",
            })
    return candidates


def import_m02(project_id: str, results: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(results, dict):
        raise DkeError(400, "m02 结果格式不正确")
    valid_keys = ("formal", "content", "relation", "ontology")
    present = {key: results[key] for key in valid_keys if isinstance(results.get(key), dict) and isinstance(results[key].get("data"), dict)}
    if not present:
        raise DkeError(400, "当前没有可保存的 m02 结果，请先生成至少一个环节")
    runs_new = 0
    runs_duplicate = 0
    created: list[dict[str, Any]] = []
    skipped = 0
    by_element: dict[str, int] = {}
    with db.get_conn() as conn:
        _ensure_project(conn, project_id)
        for stage in valid_keys:
            response = present.get(stage)
            if not response:
                continue
            fp_run = _fingerprint({"method": "m02", "stage": stage, "data": response["data"]})
            run_id, fresh = _store_run(conn, project_id, "m02", stage, response, fp_run)
            if not fresh:
                runs_duplicate += 1
                continue
            runs_new += 1
            is_sample = 1 if response.get("source") == "sample" else 0
            now = _now()
            for item in _knowledge_candidates(stage, response["data"]):
                fp = _fingerprint({"method": "m02", "stage": stage, **item})
                exists = conn.execute(
                    "SELECT id FROM dke_knowledge_items WHERE project_id = ? AND fingerprint = ?", (project_id, fp)
                ).fetchone()
                if exists:
                    skipped += 1
                    continue
                cur = conn.execute(
                    """
                    INSERT INTO dke_knowledge_items
                      (project_id,element,label,summary,evidence,source_stage,is_sample,status,fingerprint,created_at,updated_at,verified_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        project_id, item["element"], item["label"], item["summary"], item["evidence"], f"m02·{stage}", is_sample,
                        "pending", fp, now, now, "",
                    ),
                )
                created.append({"id": cur.lastrowid, "element": item["element"], "label": item["label"], "is_sample": bool(is_sample)})
                by_element[item["element"]] = by_element.get(item["element"], 0) + 1
    return {
        "method": "m02", "runs_saved": runs_new, "duplicate_runs": runs_duplicate,
        "knowledge_created": len(created), "knowledge_skipped": skipped, "by_element": by_element,
        "knowledge": created, "is_sample": any(r.get("source") == "sample" for r in present.values()),
    }


# ---------------------------------------------------------------------------
# 就绪门禁：冻结基线快照
# ---------------------------------------------------------------------------
def release_snapshot(project_id: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
    data = data or {}
    detail = get_project_detail(project_id)
    readiness = detail["readiness"]
    if not readiness["formal_ready"]:
        reasons = "；".join(f"{item['title']}：{item['detail']}" for item in readiness["blockers"]) or "存在未关闭的就绪阻塞项"
        raise DkeError(409, "尚未满足正式放行条件：" + reasons)
    created_by = _norm(data.get("created_by"), 100) or "项目负责人"
    note = _norm(data.get("note"), 1000) or "就绪门禁通过，冻结初始化基线。"
    summary = {
        "project": detail["project"],
        "readiness": readiness,
        "resources": [
            {"id": r["id"], "library_code": r["library_code"], "title": r["title"], "status": r["status"], "created_at": r["created_at"]}
            for r in detail["resources"] if r["status"] == "verified" and not r["is_sample"]
        ],
        "knowledge": [
            {"id": k["id"], "element": k["element"], "label": k["label"], "status": k["status"], "created_at": k["created_at"]}
            for k in detail["knowledge"] if k["status"] == "verified" and not k["is_sample"]
        ],
        "actors": [
            {"id": a["id"], "kind": a["kind"], "name": a["name"], "role": a["role"], "capabilities": a["capabilities"], "credential": a["credential"]}
            for a in detail["actors"] if a["status"] == "verified"
        ],
    }
    # Include only serializable data; metadata on resources is already decoded.
    summary["project"].pop("required_libraries_json", None)
    encoded = _json(summary)
    digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    now = _now()
    with db.get_conn() as conn:
        _ensure_project(conn, project_id)
        cur = conn.execute(
            "INSERT INTO dke_snapshots (project_id,note,created_by,summary_json,digest,created_at) VALUES (?,?,?,?,?,?)",
            (project_id, note, created_by, encoded, digest, now),
        )
        snapshot_id = cur.lastrowid
    return {"id": snapshot_id, "project_id": project_id, "note": note, "created_by": created_by, "created_at": now, "digest": digest}


# ---------------------------------------------------------------------------
# 预置构件中心：把十八库目录与项目账本合并成可直接渲染的视图
# ---------------------------------------------------------------------------
def library_view(detail: dict[str, Any] | None) -> list[dict[str, Any]]:
    readiness = detail["readiness"] if detail else None
    per_library = readiness["object"]["per_library"] if readiness else {}
    required = set(readiness["object"]["required_libraries"]) if readiness else set()
    items: list[dict[str, Any]] = []
    for index, meta in enumerate(LIBRARIES, start=1):
        counts = per_library.get(meta["code"], {"verified": 0, "pending": 0, "rejected": 0, "sample_pending": 0, "total": 0})
        if meta["code"] in required:
            status = "已覆盖" if counts["verified"] > 0 else ("待核验" if counts["pending"] + counts["sample_pending"] > 0 else "待补证")
        else:
            status = "非必需"
        items.append({
            **meta, "index": index, "counts": counts, "required": meta["code"] in required, "status": status,
            "basis_label": "m01 已列分类" if meta["in_m01"] else "七类主体与运行要素库",
        })
    return items
