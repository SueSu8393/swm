"""产品设计工作台 · 业务服务。

提供指南目录读取、项目与工作底稿持久化、产品矩阵节点标定、评审台账、
设计确认、版本化发布、设计变更登记与完整报告/设计包导出。

设计原则：
* 指南规定的 I/P/O 与规则是只读依据；设计师在结构化交付物中填写项目事实。
* 所有关键状态由后端按规则校验，不信任前端传来的“已完成”。
* 版本只增不改：发布快照不可变；确认/发布后的基线只读，登记设计变更后才可编辑。
* 演示项目的所有数据均在 ``design_seed.py`` 中明确标注为虚构样例。
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from .. import db
from . import design_catalog as cat
from . import design_seed

ACTIVITY_LIMIT = 12
WEIGHTS = {"value": 0.35, "frequency": 0.25, "data_availability": 0.20, "feasibility": 0.20}
SCORE_KEYS = ("value", "frequency", "data_availability", "feasibility")
RECOMMEND_THRESHOLD = 80
INTERNAL_PERSPECTIVES = ("设计", "本体", "业务")
DEFAULT_SCORE = {
    "selected": "否",
    "value": "3",
    "frequency": "3",
    "data_availability": "3",
    "feasibility": "3",
    "exclusion": "无",
    "rationale": "",
}
PHASE_STATUS_LABEL = {"designing": "设计进行中", "confirmed": "已确认 · 待发布", "released": "已发布", "changing": "设计变更中"}


class DesignError(Exception):
    """面向 API 的可读业务错误。"""

    def __init__(self, message: str, *, status_code: int = 400, errors: list[str] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.errors = errors or []


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S")


def _ago(minutes: int = 0) -> str:
    return (datetime.now(timezone.utc).astimezone() - timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M:%S")


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _loads(raw: Any, fallback: Any) -> Any:
    if isinstance(raw, (dict, list)):
        return raw
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return fallback


# ---------------------------------------------------------------------------
# 工作底稿结构与校验
# ---------------------------------------------------------------------------
def _default_content(item: dict[str, Any]) -> dict[str, Any]:
    content: dict[str, Any] = {}
    for block in item["schema"]:
        if block["kind"] == "fields":
            content[block["id"]] = {field["key"]: "" for field in block["fields"]}
        elif block["kind"] == "table":
            rows: list[dict[str, str]] = []
            initial = block.get("initial_rows")
            if initial:
                for template in initial:
                    rows.append({col["key"]: _text(template.get(col["key"], "")) for col in block["columns"]})
            content[block["id"]] = rows
    return content


def normalize_content(item: dict[str, Any], raw: Any, *, strict: bool) -> dict[str, Any]:
    """仅保留 schema 声明的字段并清洗数据；strict=True 用于“保存并完成”的完整性校验。"""

    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise DesignError("交付物内容格式不正确", status_code=422, errors=["内容必须是对象"])
    errors: list[str] = []
    normalized: dict[str, Any] = {}
    for block in item["schema"]:
        block_id = block["id"]
        block_raw = raw.get(block_id, {})
        if block["kind"] == "fields":
            if block_raw is None:
                block_raw = {}
            if not isinstance(block_raw, dict):
                errors.append(f"「{block['title']}」格式不正确")
                normalized[block_id] = {}
                continue
            out_fields: dict[str, str] = {}
            for field in block["fields"]:
                value = _text(block_raw.get(field["key"], ""))
                out_fields[field["key"]] = value
                if strict and field["required"] and not value:
                    errors.append(f"「{field['label']}」未填写")
            normalized[block_id] = out_fields
        elif block["kind"] == "table":
            columns = block["columns"]
            initial = block.get("initial_rows")
            fixed = bool(block.get("fixed"))
            if fixed:
                if block_raw is None:
                    block_raw = copy.deepcopy(initial or [])
                if not isinstance(block_raw, list) or len(block_raw) != len(initial or []):
                    errors.append(f"「{block['title']}」为固定框架，必须保持 {len(initial or [])} 行，不得增删")
                    block_raw = copy.deepcopy(initial or [])
                rows_out: list[dict[str, str]] = []
                for index, template in enumerate(initial or []):
                    source = block_raw[index] if index < len(block_raw) and isinstance(block_raw[index], dict) else {}
                    row: dict[str, str] = {}
                    for col in columns:
                        key = col["key"]
                        value = _text(template.get(key, "")) if col.get("readonly") else _text(source.get(key, ""))
                        row[key] = value
                        if col.get("type") == "number" and value:
                            errors.extend(_check_number(value, block, index, col))
                        if col.get("options") and value and value not in col["options"]:
                            errors.append(f"「{block['title']}」第 {index + 1} 行「{col['label']}」取值不在允许范围")
                        if strict and col.get("required") and not value:
                            errors.append(f"「{block['title']}」第 {index + 1} 行「{col['label']}」未填写")
                    rows_out.append(row)
                normalized[block_id] = rows_out
                continue
            if block_raw is None:
                block_raw = []
            if not isinstance(block_raw, list):
                errors.append(f"「{block['title']}」格式不正确，应为行列表")
                normalized[block_id] = []
                continue
            rows_out = []
            for index, source in enumerate(block_raw):
                if not isinstance(source, dict):
                    errors.append(f"「{block['title']}」第 {index + 1} 行格式不正确")
                    continue
                row = {}
                has_content = False
                for col in columns:
                    key = col["key"]
                    value = _text(source.get(key, ""))
                    row[key] = value
                    if not col.get("readonly") and value:
                        has_content = True
                    if col.get("type") == "number" and value:
                        errors.extend(_check_number(value, block, index, col))
                    if col.get("options") and value and value not in col["options"]:
                        errors.append(f"「{block['title']}」第 {index + 1} 行「{col['label']}」取值不在允许范围")
                    if strict and col.get("required") and not value:
                        errors.append(f"「{block['title']}」第 {index + 1} 行「{col['label']}」未填写")
                if has_content:
                    rows_out.append(row)
            normalized[block_id] = rows_out
            if strict and len(rows_out) < int(block.get("min_rows", 1)):
                errors.append(f"「{block['title']}」至少需要 {block.get('min_rows', 1)} 行有效记录")
    if errors:
        unique = list(dict.fromkeys(errors))
        raise DesignError("交付物校验未通过，请补全后再保存", status_code=422, errors=unique[:40])
    return normalized


def _check_number(value: str, block: dict[str, Any], index: int, col: dict[str, Any]) -> list[str]:
    try:
        number = float(value)
        if not math.isfinite(number):
            raise ValueError
    except (TypeError, ValueError):
        return [f"「{block['title']}」第 {index + 1} 行「{col['label']}」必须为数字"]
    errors: list[str] = []
    if number < 0:
        errors.append(f"「{block['title']}」第 {index + 1} 行「{col['label']}」不能为负数")
    if col["key"] == "latency_ms" and (number <= 0 or not number.is_integer()):
        errors.append(f"「{block['title']}」第 {index + 1} 行「反馈时延（ms）」须为可测的正整数")
    return errors


# ---------------------------------------------------------------------------
# 项目读取与写入
# ---------------------------------------------------------------------------
def _project_dict(row: Any) -> dict[str, Any]:
    data = dict(row)
    data["is_sample"] = bool(data.get("is_sample"))
    return data


def _get_project(conn: Any, project_id: str) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM design_projects WHERE id = ?", (project_id,)).fetchone()
    if row is None:
        raise DesignError("设计项目不存在或已被删除", status_code=404)
    return _project_dict(row)


def _load_deliverables(conn: Any, project_id: str) -> dict[str, dict[str, Any]]:
    rows = conn.execute(
        "SELECT item_code, content_json, status, saved_at, completed_at FROM design_deliverables WHERE project_id = ?",
        (project_id,),
    ).fetchall()
    row_map = {row["item_code"]: row for row in rows}
    result: dict[str, dict[str, Any]] = {}
    for item in cat.ITEMS:
        code = item["code"]
        row = row_map.get(code)
        if row is None:
            content = _default_content(item)
            result[code] = {"status": "pending", "content": content, "saved_at": "", "completed_at": ""}
        else:
            result[code] = {
                "status": row["status"] if row["status"] in {"pending", "in_progress", "done"} else "pending",
                "content": _loads(row["content_json"], {}),
                "saved_at": row["saved_at"] or "",
                "completed_at": row["completed_at"] or "",
            }
    return result


def _log(conn: Any, project_id: str, kind: str, text: str, at: str | None = None) -> None:
    conn.execute(
        "INSERT INTO design_activities (project_id, kind, text, created_at) VALUES (?, ?, ?, ?)",
        (project_id, kind, text, at or _now()),
    )


def _touch(conn: Any, project_id: str) -> None:
    conn.execute("UPDATE design_projects SET updated_at = ? WHERE id = ?", (_now(), project_id))


def _require_editable(conn: Any, project_id: str) -> dict[str, Any]:
    project = _get_project(conn, project_id)
    if project["status"] in {"confirmed", "released"}:
        open_change = conn.execute(
            "SELECT 1 FROM design_changes WHERE project_id = ? AND status = 'open' LIMIT 1", (project_id,)
        ).fetchone()
        if open_change is None:
            raise DesignError(
                "当前设计已确认/发布，基线只读。如需修改，请先登记一项设计变更。",
                status_code=409,
            )
    return project


def list_projects() -> list[dict[str, Any]]:
    with db.get_conn() as conn:
        rows = conn.execute(
            """
            SELECT p.id, p.name, p.org_name, p.industry, p.domain, p.task, p.owner, p.description,
                   p.status, p.is_sample, p.created_at, p.updated_at,
                   SUM(CASE WHEN d.status = 'done' THEN 1 ELSE 0 END) AS done_count,
                   SUM(CASE WHEN d.status = 'in_progress' THEN 1 ELSE 0 END) AS in_progress_count
            FROM design_projects p
            LEFT JOIN design_deliverables d ON d.project_id = p.id
            GROUP BY p.id
            ORDER BY p.is_sample DESC, p.updated_at DESC, p.created_at DESC
            """
        ).fetchall()
    projects: list[dict[str, Any]] = []
    for row in rows:
        data = _project_dict(row)
        done = int(data.pop("done_count", 0) or 0)
        in_progress = int(data.pop("in_progress_count", 0) or 0)
        total = len(cat.ITEMS)
        data["stats"] = {
            "total": total,
            "done": done,
            "in_progress": in_progress,
            "pending": total - done - in_progress,
            "completion": round((done + 0.5 * in_progress) / total * 100),
        }
        data["status_label"] = PHASE_STATUS_LABEL.get(data["status"], data["status"])
        data["latest_version"] = ""
        projects.append(data)
    with db.get_conn() as conn:
        for project in projects:
            latest = conn.execute(
                "SELECT version FROM design_releases WHERE project_id = ? ORDER BY id DESC LIMIT 1", (project["id"],)
            ).fetchone()
            if latest:
                project["latest_version"] = latest["version"]
    return projects


def _insert_deliverables(conn: Any, project_id: str, statuses: dict[str, tuple[dict[str, Any], str, str, str]]) -> None:
    for item in cat.ITEMS:
        content, status, saved_at, completed_at = statuses[item["code"]]
        conn.execute(
            "INSERT INTO design_deliverables (project_id, item_code, content_json, status, saved_at, completed_at) VALUES (?, ?, ?, ?, ?, ?)",
            (project_id, item["code"], json.dumps(content, ensure_ascii=False), status, saved_at, completed_at),
        )


def create_project(fields: dict[str, Any]) -> dict[str, Any]:
    now = _now()
    name = _text(fields.get("name"))
    if len(name) < 2:
        raise DesignError("项目名称至少 2 个字符", status_code=422)
    if len(name) > 120:
        raise DesignError("项目名称不能超过 120 个字符", status_code=422)
    values = {key: _text(fields.get(key, "")) for key in ("org_name", "industry", "domain", "task", "owner", "description")}
    for key, label, limit in (("org_name", "目标组织机构", 120), ("industry", "最小行业", 120), ("domain", "领域", 120), ("task", "任务 / 问题 / 目标", 500), ("description", "项目说明", 1000)):
        if len(values[key]) > limit:
            raise DesignError(f"{label}长度不能超过 {limit} 个字符", status_code=422)
    project_id = f"dsg-{uuid.uuid4().hex[:10]}"
    if not values["owner"]:
        values["owner"] = "产品设计组"
    with db.get_conn() as conn:
        conn.execute(
            """
            INSERT INTO design_projects
                (id, name, org_name, industry, domain, task, owner, description, status, is_sample, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'designing', 0, ?, ?)
            """,
            (project_id, name, values["org_name"], values["industry"], values["domain"], values["task"], values["owner"], values["description"], now, now),
        )
        statuses: dict[str, tuple[dict[str, Any], str, str, str]] = {}
        for item in cat.ITEMS:
            statuses[item["code"]] = (_default_content(item), "pending", "", "")
        _insert_deliverables(conn, project_id, statuses)
        _log(conn, project_id, "创建", f"新建设计项目「{name}」，初始化 {len(cat.ITEMS)} 项工作底稿", now)
    return get_project_payload(project_id)


def seed_demo() -> bool:
    """首次启动写入演示样例；已有样例时不重复写入。"""

    project = design_seed.SAMPLE_PROJECT
    with db.get_conn() as conn:
        exists = conn.execute("SELECT 1 FROM design_projects WHERE id = ?", (project["id"],)).fetchone()
        if exists:
            return False
        now = _now()
        conn.execute(
            """
            INSERT INTO design_projects
                (id, name, org_name, industry, domain, task, owner, description, status, is_sample, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'designing', 1, ?, ?)
            """,
            (
                project["id"], project["name"], project["org_name"], project["industry"], project["domain"],
                project["task"], project["owner"], project["description"], _ago(3 * 24 * 60), now,
            ),
        )
        statuses: dict[str, tuple[dict[str, Any], str, str, str]] = {}
        done_set = set(design_seed.DONE_CODES)
        for index, item in enumerate(cat.ITEMS):
            code = item["code"]
            raw = design_seed.SAMPLE_CONTENTS.get(code, {})
            if code in done_set:
                content = normalize_content(item, raw, strict=True)
                stamp = _ago(40 + (len(cat.ITEMS) - index) * 14)
                statuses[code] = (content, "done", stamp, stamp)
            elif code == "5.7.2":
                content = normalize_content(item, raw, strict=False)
                statuses[code] = (content, "in_progress", _ago(36), "")
            else:
                content = normalize_content(item, raw, strict=False)
                statuses[code] = (content, "pending", "", "")
        _insert_deliverables(conn, project["id"], statuses)
        for offset, comment in enumerate(design_seed.SAMPLE_REVIEW_COMMENTS):
            stamp = _ago(150 - offset * 9)
            conn.execute(
                """
                INSERT INTO design_review_comments
                    (project_id, phase, perspective, reviewer, department, comment, status, resolution, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    project["id"], comment["phase"], comment["perspective"], comment["reviewer"], comment["department"],
                    comment["comment"], comment["status"], comment["resolution"], stamp, stamp,
                ),
            )
        activities = [
            ("完成", "完成 5.6.4 闭源信息优化：闭源规则、接口与专家经验回补，形成正式设计版 v1.0", 18),
            ("生成", "汇总 45 项前置成果，生成设计完整报告 r1", 24),
            ("评审", "内部评审已登记 4 条意见（设计、本体、业务视角），已闭环 3 条", 36),
            ("完成", "完成 5.4.4 三规则校验：10 项纳入当期，1 项列技术跟踪，2 项不选", 82),
            ("标定", "完成当期交付节点标定：10 个节点纳入，覆盖监测、决策支持、决策、执行、监督", 145),
            ("完成", "完成 4.2.4 / 4.3 产品矩阵：任务驱动 7 个、闭环行动 10 个功能节点", 210),
            ("创建", "从商务线索启动演示项目「对公信贷贷后风险闭环设计」", 3 * 24 * 60),
        ]
        for kind, text, minutes in reversed(activities):
            _log(conn, project["id"], kind, text, _ago(minutes))
    return True


# ---------------------------------------------------------------------------
# 计算视图：进度、矩阵、治理
# ---------------------------------------------------------------------------
def _phase_summary(deliverables: dict[str, dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, int]]:
    phases: list[dict[str, Any]] = []
    for meta in cat.PHASES:
        items = [item for item in cat.ITEMS if item["phase"] == meta["id"]]
        statuses = [deliverables[item["code"]]["status"] for item in items]
        done = statuses.count("done")
        in_progress = statuses.count("in_progress")
        pending = statuses.count("pending")
        total = len(items)
        progress = round((done + 0.5 * in_progress) / total * 100) if total else 0
        if done == total:
            state = "completed"
        elif done or in_progress:
            state = "active"
        else:
            state = "pending"
        data = dict(meta)
        data.update({
            "count": total,
            "done": done,
            "in_progress": in_progress,
            "pending": pending,
            "progress": progress,
            "state": state,
            "items": [item["code"] for item in items],
        })
        phases.append(data)
    all_statuses = [deliverable["status"] for deliverable in deliverables.values()]
    done = all_statuses.count("done")
    in_progress = all_statuses.count("in_progress")
    pending = all_statuses.count("pending")
    total = len(all_statuses)
    stats = {
        "total": total,
        "done": done,
        "in_progress": in_progress,
        "pending": pending,
        "completion": round((done + 0.5 * in_progress) / total * 100) if total else 0,
    }
    return phases, stats


def _safe_int(value: Any, default: int = 3) -> int:
    try:
        number = int(float(_text(value)))
    except (TypeError, ValueError):
        return default
    return number if 1 <= number <= 5 else default


def _score_fields(row: dict[str, Any]) -> dict[str, str]:
    selected = _text(row.get("selected", DEFAULT_SCORE["selected"]))
    if selected not in ("是", "否"):
        selected = "否"
    exclusion = _text(row.get("exclusion", DEFAULT_SCORE["exclusion"]))
    if exclusion not in cat.EXCLUSIONS:
        exclusion = "无"
    return {
        "selected": selected,
        "value": str(_safe_int(row.get("value"))),
        "frequency": str(_safe_int(row.get("frequency"))),
        "data_availability": str(_safe_int(row.get("data_availability"))),
        "feasibility": str(_safe_int(row.get("feasibility"))),
        "exclusion": exclusion,
        "rationale": _text(row.get("rationale", "")),
    }


def _weighted_score(score: dict[str, str]) -> int:
    raw = sum(WEIGHTS[key] * int(score[key]) for key in SCORE_KEYS) / 5 * 100
    return round(raw)


def _matrix_state(deliverables: dict[str, dict[str, Any]]) -> dict[str, Any]:
    def rows_of(code: str, block: str) -> list[dict[str, Any]]:
        content = deliverables.get(code, {}).get("content", {})
        rows = content.get(block, []) if isinstance(content, dict) else []
        return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []

    task_rows = rows_of("4.2.4", "nodes")
    action_rows = rows_of("4.3", "nodes")
    stored_scores = {row.get("node_id"): row for row in rows_of("5.1", "scores") if row.get("node_id")}
    candidates: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in task_rows:
        node_id = _text(row.get("node_id"))
        name = _text(row.get("feature"))
        if not node_id or not name or node_id in seen:
            continue
        seen.add(node_id)
        score = _score_fields(stored_scores.get(node_id, {}))
        score_value = _weighted_score(score)
        candidates.append({
            "node_id": node_id,
            "name": name,
            "kind": "task",
            "module": _text(row.get("module")),
            "scenario": _text(row.get("scenario")),
            "role_group": "",
            "behavior": "",
            "ipo_ref": "",
            "description": _text(row.get("value_goal")),
            "score": score,
            "score100": score_value,
            "excluded": score["exclusion"] != "无",
            "recommended": score["exclusion"] == "无" and score_value >= RECOMMEND_THRESHOLD,
            "has_score": node_id in stored_scores,
        })
    for row in action_rows:
        node_id = _text(row.get("node_id"))
        name = _text(row.get("agent_node"))
        if not node_id or not name or node_id in seen:
            continue
        seen.add(node_id)
        score = _score_fields(stored_scores.get(node_id, {}))
        score_value = _weighted_score(score)
        candidates.append({
            "node_id": node_id,
            "name": name,
            "kind": "action",
            "module": "",
            "scenario": "",
            "role_group": _text(row.get("role_group")),
            "behavior": _text(row.get("behavior")),
            "ipo_ref": _text(row.get("ipo_ref")),
            "description": _text(row.get("feature")),
            "score": score,
            "score100": score_value,
            "excluded": score["exclusion"] != "无",
            "recommended": score["exclusion"] == "无" and score_value >= RECOMMEND_THRESHOLD,
            "has_score": node_id in stored_scores,
        })
    selected = [c for c in candidates if c["score"]["selected"] == "是" and not c["excluded"]]
    selected_tasks = [c for c in selected if c["kind"] == "task"]
    selected_actions = [c for c in selected if c["kind"] == "action"]
    covered_behaviors = [b for b in cat.BEHAVIOR_TYPES if any(c["behavior"] == b for c in selected_actions)]
    covered_modules = [m for m in cat.TASK_MODULES if any(c["module"] == m for c in selected_tasks)]
    covered_roles = [r for r in cat.ROLE_TYPES if any(c["role_group"] == r for c in selected_actions)]
    gaps: list[str] = []
    if not selected:
        gaps.append("尚未选择任何节点")
    else:
        if not selected_tasks:
            gaps.append("缺少任务驱动节点：尚未由重大任务、问题或目标牵引")
        for behavior in cat.BEHAVIOR_TYPES:
            if behavior not in covered_behaviors:
                gaps.append(f"闭环行动链路缺少「{behavior}」类节点")
    return {
        "candidates": candidates,
        "task_nodes": [c for c in candidates if c["kind"] == "task"],
        "action_nodes": [c for c in candidates if c["kind"] == "action"],
        "selected_ids": [c["node_id"] for c in selected],
        "recommended_ids": [c["node_id"] for c in candidates if c["recommended"]],
        "selected_count": len(selected),
        "candidate_count": len(candidates),
        "coverage": {
            "task_modules": covered_modules,
            "behaviors": covered_behaviors,
            "roles": covered_roles,
            "gaps": gaps,
            "complete": not gaps,
        },
        "weights": WEIGHTS,
        "threshold": RECOMMEND_THRESHOLD,
    }


def _governance_state(
    conn: Any,
    project: dict[str, Any],
    deliverables: dict[str, dict[str, Any]],
    matrix: dict[str, Any],
) -> dict[str, Any]:
    project_id = project["id"]
    comments = [dict(row) for row in conn.execute(
        "SELECT * FROM design_review_comments WHERE project_id = ? ORDER BY id", (project_id,)
    ).fetchall()]
    sessions = [dict(row) for row in conn.execute(
        "SELECT * FROM design_review_sessions WHERE project_id = ? ORDER BY id", (project_id,)
    ).fetchall()]

    def by_phase(phase: str) -> list[dict[str, Any]]:
        return [item for item in comments if item["phase"] == phase]

    def session_of(phase: str) -> dict[str, Any] | None:
        found = [item for item in sessions if item["phase"] == phase]
        return found[-1] if found else None

    def status_of(code: str) -> str:
        return deliverables.get(code, {}).get("status", "pending")

    report_done = status_of("5.7.1") == "done"
    internal_comments = by_phase("internal")
    internal_open = sum(1 for item in internal_comments if item["status"] == "open")
    internal_closed = sum(1 for item in internal_comments if item["status"] == "closed")
    covered = [item for item in INTERNAL_PERSPECTIVES if any(
        c["perspective"] == item and c["status"] == "closed" for c in internal_comments
    )]
    missing_perspectives = [item for item in INTERNAL_PERSPECTIVES if item not in covered]
    internal_session = session_of("internal")
    internal_signed = internal_session is not None
    internal_blockers: list[str] = []
    if not report_done:
        internal_blockers.append("设计完整报告尚未生成")
    if internal_open:
        internal_blockers.append(f"还有 {internal_open} 条内部评审意见未闭环")
    if missing_perspectives:
        internal_blockers.append("内部评审尚未覆盖并闭环以下视角：" + "、".join(missing_perspectives))

    def line_state(phase: str) -> dict[str, Any]:
        items = by_phase(phase)
        disposed = [item for item in items if item["status"] in ("adopted", "rejected")]
        return {
            "comments": items,
            "total": len(items),
            "open": sum(1 for item in items if item["status"] == "open"),
            "adopted": sum(1 for item in items if item["status"] == "adopted"),
            "rejected": sum(1 for item in items if item["status"] == "rejected"),
            "disposed": len(disposed),
        }

    business = line_state("business")
    it_line = line_state("it")
    business_session = session_of("business")
    it_session = session_of("it")
    dual_complete = business_session is not None and it_session is not None
    dual_blockers: list[str] = []
    if not internal_signed:
        dual_blockers.append("内部评审尚未签出")
    if business["total"] == 0:
        dual_blockers.append("尚未登记目标用户业务线评审意见")
    if it_line["total"] == 0:
        dual_blockers.append("尚未登记目标用户 IT 线评审意见")
    if business["open"] or it_line["open"]:
        dual_blockers.append(f"双线评审还有 {business['open'] + it_line['open']} 条意见未标注采纳/不采纳及理由")
    confirm_row = conn.execute("SELECT * FROM design_confirmations WHERE project_id = ?", (project_id,)).fetchone()
    confirmation = dict(confirm_row) if confirm_row else None
    releases = []
    for row in conn.execute(
        "SELECT id, version, note, meta_json, digest, created_by, created_at FROM design_releases WHERE project_id = ? ORDER BY id DESC",
        (project_id,),
    ).fetchall():
        release = dict(row)
        release["meta"] = _loads(release.pop("meta_json", "{}"), {})
        releases.append(release)
    changes = [dict(row) for row in conn.execute(
        "SELECT * FROM design_changes WHERE project_id = ? ORDER BY CASE WHEN status = 'open' THEN 0 ELSE 1 END, id DESC",
        (project_id,),
    ).fetchall()]
    open_changes = [item for item in changes if item["status"] == "open"]
    editable = project["status"] not in {"confirmed", "released"} or bool(open_changes)
    lock_reason = "" if editable else "已确认/发布的设计基线只读。如需修改，请登记一项设计变更。"
    release_blockers: list[str] = []
    if project["status"] == "released" and not open_changes:
        release_blockers.append("当前已发布且无开放设计变更")
    else:
        for code in cat.PRE_RELEASE_CODES:
            status = status_of(code)
            if status != "done":
                label = "进行中" if status == "in_progress" else "待开始"
                release_blockers.append(f"{code}「{cat.ITEM_BY_CODE[code]['title']}」尚未完成（{label}）")
        if not internal_signed:
            release_blockers.append("内部评审尚未签出")
        if not dual_complete:
            release_blockers.append("目标用户业务＋IT 双线评审尚未完成")
        if confirmation is None:
            release_blockers.append("用户设计确认书尚未登记")
    blockers = list(dict.fromkeys(release_blockers))
    can_release = project["status"] != "released" and not blockers
    latest_release = releases[0] if releases else None
    gates = [
        {"key": "report", "label": "设计完整报告", "status": "done" if report_done else "pending", "detail": "已生成" if report_done else "待生成"},
        {"key": "internal", "label": "内部评审", "status": "done" if internal_signed else ("active" if report_done else "pending"), "detail": "已签出" if internal_signed else f"{internal_open} 条待闭环 / 已闭环 {internal_closed} 条"},
        {"key": "dual", "label": "用户双线评审", "status": "done" if dual_complete else ("active" if internal_signed else "pending"), "detail": "已完成" if dual_complete else f"待处理 {business['open'] + it_line['open']} 条"},
        {"key": "confirmation", "label": "用户设计确认", "status": "done" if confirmation else ("active" if dual_complete else "pending"), "detail": confirmation["doc_no"] if confirmation else "待办理"},
        {"key": "release", "label": "发布与移交", "status": "done" if releases else ("active" if confirmation else "pending"), "detail": latest_release["version"] if latest_release else "待发布"},
    ]
    return {
        "status_label": PHASE_STATUS_LABEL.get(project["status"], project["status"]),
        "editable": editable,
        "lock_reason": lock_reason,
        "open_changes": len(open_changes),
        "internal": {
            "comments": internal_comments,
            "open": internal_open,
            "closed": internal_closed,
            "covered": covered,
            "missing_perspectives": missing_perspectives,
            "signed": internal_signed,
            "session": internal_session,
            "can_sign": not internal_signed and not internal_blockers,
            "blockers": internal_blockers,
        },
        "business": business,
        "it": it_line,
        "dual": {
            "complete": dual_complete,
            "business_session": business_session,
            "it_session": it_session,
            "can_complete": internal_signed and not dual_complete and not dual_blockers,
            "blockers": dual_blockers,
        },
        "confirmation": confirmation,
        "releases": releases,
        "latest_release": latest_release,
        "changes": changes,
        "report": {"done": report_done},
        "release_blockers": blockers,
        "can_release": can_release,
        "gates": gates,
        "open_issues": sum(1 for item in comments if item["status"] == "open"),
        "matrix_ready": bool(matrix.get("coverage", {}).get("complete")),
    }


def get_project_payload(project_id: str) -> dict[str, Any]:
    with db.get_conn() as conn:
        project = _get_project(conn, project_id)
        deliverables = _load_deliverables(conn, project_id)
        phases, stats = _phase_summary(deliverables)
        matrix = _matrix_state(deliverables)
        governance = _governance_state(conn, project, deliverables, matrix)
        activities = [dict(row) for row in conn.execute(
            "SELECT id, kind, text, created_at FROM design_activities WHERE project_id = ? ORDER BY id DESC LIMIT ?",
            (project_id, ACTIVITY_LIMIT),
        ).fetchall()]
    project["status_label"] = governance["status_label"]
    return {
        "project": project,
        "stats": stats,
        "phases": phases,
        "deliverables": deliverables,
        "matrix": matrix,
        "governance": governance,
        "activities": activities,
        "catalog_version": "1216",
    }


# ---------------------------------------------------------------------------
# 工作底稿保存
# ---------------------------------------------------------------------------
def update_deliverable(project_id: str, item_code: str, content: Any, *, mark_done: bool) -> dict[str, Any]:
    item = cat.ITEM_BY_CODE.get(item_code)
    if item is None:
        raise DesignError("工作项不存在", status_code=404)
    if item.get("special"):
        raise DesignError("该项由指南受控流程驱动，请在产品矩阵或评审发布工作区办理。", status_code=400)
    with db.get_conn() as conn:
        _require_editable(conn, project_id)
        row = conn.execute(
            "SELECT status, content_json, completed_at FROM design_deliverables WHERE project_id = ? AND item_code = ?",
            (project_id, item_code),
        ).fetchone()
        if row is None:
            raise DesignError("工作底稿尚未初始化", status_code=404)
        normalized = normalize_content(item, content, strict=mark_done)
        now = _now()
        if mark_done:
            status = "done"
            completed_at = row["completed_at"] or now
        else:
            status = "done" if row["status"] == "done" else "in_progress"
            completed_at = row["completed_at"] if row["status"] == "done" else ""
        conn.execute(
            "UPDATE design_deliverables SET content_json = ?, status = ?, saved_at = ?, completed_at = ? WHERE project_id = ? AND item_code = ?",
            (json.dumps(normalized, ensure_ascii=False), status, now, completed_at, project_id, item_code),
        )
        _touch(conn, project_id)
        if mark_done:
            _log(conn, project_id, "完成", f"完成 {item_code}「{item['title']}」并保存交付物")
        else:
            _log(conn, project_id, "保存", f"保存 {item_code}「{item['title']}」工作底稿")
    return get_project_payload(project_id)


def update_matrix(project_id: str, rows: Any) -> dict[str, Any]:
    with db.get_conn() as conn:
        _require_editable(conn, project_id)
        deliverables = _load_deliverables(conn, project_id)
        matrix = _matrix_state(deliverables)
        candidates = matrix["candidates"]
        if not candidates:
            raise DesignError("产品矩阵尚无功能节点，请先完成 4.2.4 与 4.3，再标定当期节点。", status_code=409)
        if not isinstance(rows, list):
            raise DesignError("节点标定数据格式不正确", status_code=422)
        incoming: dict[str, dict[str, Any]] = {}
        for row in rows:
            if isinstance(row, dict) and _text(row.get("node_id")):
                incoming[_text(row.get("node_id"))] = row
        errors: list[str] = []
        normalized_rows: list[dict[str, str]] = []
        selected_count = 0
        for candidate in candidates:
            node_id = candidate["node_id"]
            label = f"{node_id}「{candidate['name']}」"
            source = incoming.get(node_id)
            if source is None:
                errors.append(f"{label} 缺少标定数据")
                continue
            score = _score_fields(source)
            for key in SCORE_KEYS:
                raw_value = source.get(key)
                try:
                    number = float(_text(raw_value))
                    if not number.is_integer() or not 1 <= int(number) <= 5:
                        raise ValueError
                except (TypeError, ValueError):
                    errors.append(f"{label} 的「{key}」必须为 1–5 的整数")
                    continue
                score[key] = str(int(number))
            if score["selected"] == "是" and score["exclusion"] != "无":
                errors.append(f"{label} 已被排除（{score['exclusion']}），不得纳入当期交付")
            if score["selected"] == "是" and not score["rationale"]:
                errors.append(f"{label} 纳入当期交付须填写选择理由")
            if score["exclusion"] != "无" and not score["rationale"]:
                errors.append(f"{label} 填写排除情形时须说明排除依据")
            if score["selected"] == "是":
                selected_count += 1
            normalized_rows.append({"node_id": node_id, **score})
        if errors:
            raise DesignError("节点标定校验未通过", status_code=422, errors=list(dict.fromkeys(errors))[:40])
        if selected_count == 0:
            raise DesignError("至少选择一个节点纳入当期交付", status_code=422)
        now = _now()
        conn.execute(
            "UPDATE design_deliverables SET content_json = ?, saved_at = ? WHERE project_id = ? AND item_code = '5.1'",
            (json.dumps({"scores": normalized_rows}, ensure_ascii=False), now, project_id),
        )
        new_matrix = _matrix_state(_load_deliverables(conn, project_id))
        complete = bool(new_matrix["coverage"]["complete"])
        previous = conn.execute(
            "SELECT status, completed_at FROM design_deliverables WHERE project_id = ? AND item_code = '5.1'", (project_id,)
        ).fetchone()
        new_status = "done" if complete else "in_progress"
        completed_at = (previous["completed_at"] if previous and previous["completed_at"] else now) if complete else ""
        conn.execute(
            "UPDATE design_deliverables SET status = ?, completed_at = ? WHERE project_id = ? AND item_code = '5.1'",
            (new_status, completed_at, project_id),
        )
        _touch(conn, project_id)
        if complete:
            _log(conn, project_id, "标定", f"完成 5.1 当期节点标定：{new_matrix['selected_count']} 个节点，闭环链路完整")
        else:
            gaps = "；".join(new_matrix["coverage"]["gaps"])
            _log(conn, project_id, "标定", f"保存 5.1 节点标定草稿：{new_matrix['selected_count']} 个节点；待补链路：{gaps}")
    return get_project_payload(project_id)


# ---------------------------------------------------------------------------
# 评审、确认、发布与变更
# ---------------------------------------------------------------------------
def add_review_comment(project_id: str, data: dict[str, Any]) -> dict[str, Any]:
    phase = _text(data.get("phase"))
    if phase not in {"internal", "business", "it"}:
        raise DesignError("评审条线不正确", status_code=422)
    reviewer = _text(data.get("reviewer"))
    comment = _text(data.get("comment"))
    department = _text(data.get("department"))
    if not reviewer or len(reviewer) > 80:
        raise DesignError("请填写评审人（不超过 80 字）", status_code=422)
    if not comment or len(comment) > 2000:
        raise DesignError("请填写评审意见（不超过 2000 字）", status_code=422)
    if phase == "internal":
        perspective = _text(data.get("perspective"))
        if perspective not in INTERNAL_PERSPECTIVES:
            raise DesignError("内部评审须标注设计、本体或业务视角", status_code=422)
    elif phase == "business":
        perspective = "业务"
    else:
        perspective = "IT"
    with db.get_conn() as conn:
        _require_editable(conn, project_id)
        if phase == "internal" and conn.execute(
            "SELECT 1 FROM design_review_sessions WHERE project_id = ? AND phase = 'internal' LIMIT 1", (project_id,)
        ).fetchone():
            raise DesignError("内部评审已签出，不可再新增意见；如确需变更，请登记独立设计变更并在变更流程中处理。", status_code=409)
        if phase in {"business", "it"} and conn.execute(
            "SELECT COUNT(DISTINCT phase) AS n FROM design_review_sessions WHERE project_id = ? AND phase IN ('business', 'it')",
            (project_id,),
        ).fetchone()["n"] >= 2:
            raise DesignError("目标用户双线评审已完成，不可再新增意见；如确需变更，请登记独立设计变更。", status_code=409)
        if phase != "internal":
            signatures = _governance_state(conn, _get_project(conn, project_id), _load_deliverables(conn, project_id), _matrix_state(_load_deliverables(conn, project_id)))
            if not signatures["internal"]["signed"]:
                raise DesignError("内部评审签出后方可登记目标用户业务线 / IT 线评审意见", status_code=409)
        now = _now()
        conn.execute(
            """
            INSERT INTO design_review_comments
                (project_id, phase, perspective, reviewer, department, comment, status, resolution, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 'open', '', ?, ?)
            """,
            (project_id, phase, perspective, reviewer, department, comment, now, now),
        )
        _touch(conn, project_id)
        phase_label = {"internal": "内部评审", "business": "目标用户业务线评审", "it": "目标用户 IT 线评审"}[phase]
        _log(conn, project_id, "评审", f"登记{phase_label}意见：{reviewer}")
    return get_project_payload(project_id)


def update_review_comment(project_id: str, comment_id: int, data: dict[str, Any]) -> dict[str, Any]:
    status = _text(data.get("status"))
    resolution = _text(data.get("resolution"))
    with db.get_conn() as conn:
        _require_editable(conn, project_id)
        row = conn.execute(
            "SELECT * FROM design_review_comments WHERE id = ? AND project_id = ?", (comment_id, project_id)
        ).fetchone()
        if row is None:
            raise DesignError("评审意见不存在", status_code=404)
        if row["phase"] == "internal" and conn.execute(
            "SELECT 1 FROM design_review_sessions WHERE project_id = ? AND phase = 'internal' LIMIT 1", (project_id,)
        ).fetchone():
            raise DesignError("内部评审已签出，意见已冻结；后续调整请走独立设计变更流程。", status_code=409)
        if row["phase"] in {"business", "it"} and conn.execute(
            "SELECT COUNT(DISTINCT phase) AS n FROM design_review_sessions WHERE project_id = ? AND phase IN ('business', 'it')",
            (project_id,),
        ).fetchone()["n"] >= 2:
            raise DesignError("目标用户双线评审已完成，意见已冻结；后续调整请走独立设计变更流程。", status_code=409)
        phase = row["phase"]
        if phase == "internal":
            if status not in {"closed", "open"}:
                raise DesignError("内部评审意见只能闭环或重新打开", status_code=422)
        else:
            if status not in {"adopted", "rejected", "open"}:
                raise DesignError("双线评审意见须标注为采纳或不采纳", status_code=422)
        if status != "open" and not resolution:
            if phase == "internal":
                raise DesignError("闭环内部评审问题须填写处理结果", status_code=422)
            raise DesignError("标注采纳或不采纳时须填写处理说明；不采纳的必须写明理由", status_code=422)
        if len(resolution) > 3000:
            raise DesignError("处理说明不能超过 3000 字", status_code=422)
        now = _now()
        conn.execute(
            "UPDATE design_review_comments SET status = ?, resolution = ?, updated_at = ? WHERE id = ? AND project_id = ?",
            (status, "" if status == "open" else resolution, now, comment_id, project_id),
        )
        _touch(conn, project_id)
        labels = {"closed": "闭环", "adopted": "采纳", "rejected": "不采纳", "open": "重新打开"}
        _log(conn, project_id, "评审", f"{labels[status]}评审意见 #{comment_id}：{row['reviewer']}")
    return get_project_payload(project_id)


def sign_internal_review(project_id: str, data: dict[str, Any]) -> dict[str, Any]:
    reviewer = _text(data.get("reviewer"))
    department = _text(data.get("department"))
    note = _text(data.get("note"))
    if not reviewer or len(reviewer) > 80:
        raise DesignError("请填写内部评审签出人（不超过 80 字）", status_code=422)
    with db.get_conn() as conn:
        _require_editable(conn, project_id)
        project = _get_project(conn, project_id)
        deliverables = _load_deliverables(conn, project_id)
        matrix = _matrix_state(deliverables)
        gov = _governance_state(conn, project, deliverables, matrix)
        internal = gov["internal"]
        if internal["signed"]:
            return get_project_payload(project_id)
        if internal["blockers"]:
            raise DesignError("内部评审尚不满足签出条件", status_code=409, errors=internal["blockers"])
        now = _now()
        conn.execute(
            "INSERT INTO design_review_sessions (project_id, phase, reviewer, department, conclusion, note, created_at) VALUES (?, 'internal', ?, ?, 'pass', ?, ?)",
            (project_id, reviewer, department, note, now),
        )
        conn.execute(
            "UPDATE design_deliverables SET status = 'done', saved_at = ?, completed_at = ? WHERE project_id = ? AND item_code = '5.7.2'",
            (now, now, project_id),
        )
        _touch(conn, project_id)
        _log(conn, project_id, "签出", f"内部评审签出：设计、本体、业务三视角已覆盖，问题全部闭环；签出人 {reviewer}")
    return get_project_payload(project_id)


def complete_dual_review(project_id: str, data: dict[str, Any]) -> dict[str, Any]:
    note = _text(data.get("note"))
    with db.get_conn() as conn:
        _require_editable(conn, project_id)
        project = _get_project(conn, project_id)
        deliverables = _load_deliverables(conn, project_id)
        matrix = _matrix_state(deliverables)
        gov = _governance_state(conn, project, deliverables, matrix)
        dual = gov["dual"]
        if dual["complete"]:
            return get_project_payload(project_id)
        if dual["blockers"]:
            raise DesignError("目标用户双线评审尚不满足完成条件", status_code=409, errors=dual["blockers"])
        now = _now()
        for phase, reviewer in (("business", "目标用户业务线评审组（工作台登记）"), ("it", "目标用户 IT 线评审组（工作台登记）")):
            conn.execute(
                "INSERT INTO design_review_sessions (project_id, phase, reviewer, department, conclusion, note, created_at) VALUES (?, ?, ?, '目标用户', 'pass', ?, ?)",
                (project_id, phase, reviewer, note, now),
            )
        conn.execute(
            "UPDATE design_deliverables SET status = 'done', saved_at = ?, completed_at = ? WHERE project_id = ? AND item_code = '5.7.3'",
            (now, now, project_id),
        )
        _touch(conn, project_id)
        _log(conn, project_id, "评审", "目标用户业务线、IT 线评审均已完成，意见逐条标注采纳/不采纳并留痕")
    return get_project_payload(project_id)


def save_confirmation(project_id: str, data: dict[str, Any]) -> dict[str, Any]:
    doc_no = _text(data.get("doc_no"))
    scope = _text(data.get("scope"))
    signer = _text(data.get("signer"))
    signed_at = _text(data.get("signed_at"))
    note = _text(data.get("note"))
    errors: list[str] = []
    if not doc_no or len(doc_no) > 80:
        errors.append("请填写确认书编号（不超过 80 字）")
    if not scope or len(scope) > 3000:
        errors.append("请填写经确认的设计范围与效力说明")
    if not signer or len(signer) > 80:
        errors.append("请填写用户确认人及其角色")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", signed_at):
        errors.append("确认日期须为 YYYY-MM-DD 格式")
    if errors:
        raise DesignError("用户设计确认信息不完整", status_code=422, errors=errors)
    with db.get_conn() as conn:
        _require_editable(conn, project_id)
        project = _get_project(conn, project_id)
        deliverables = _load_deliverables(conn, project_id)
        gov = _governance_state(conn, project, deliverables, _matrix_state(deliverables))
        if not gov["dual"]["complete"]:
            raise DesignError("内部评审签出且目标用户业务线、IT 线评审完成后，方可办理用户设计确认。", status_code=409, errors=gov["dual"]["blockers"])
        now = _now()
        conn.execute(
            """
            INSERT INTO design_confirmations (project_id, doc_no, scope, signer, signed_at, note, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(project_id) DO UPDATE SET
                doc_no = excluded.doc_no, scope = excluded.scope, signer = excluded.signer,
                signed_at = excluded.signed_at, note = excluded.note, updated_at = excluded.updated_at
            """,
            (project_id, doc_no, scope, signer, signed_at, note, now, now),
        )
        conn.execute("UPDATE design_projects SET status = 'confirmed', updated_at = ? WHERE id = ?", (now, project_id))
        conn.execute(
            "UPDATE design_deliverables SET status = 'done', saved_at = ?, completed_at = ? WHERE project_id = ? AND item_code = '5.7.4'",
            (now, now, project_id),
        )
        _log(conn, project_id, "确认", f"登记用户设计确认书 {doc_no}，确认人 {signer}；设计基线进入只读")
    return get_project_payload(project_id)


def register_change(project_id: str, data: dict[str, Any]) -> dict[str, Any]:
    title = _text(data.get("title"))
    reason = _text(data.get("reason"))
    affected = _text(data.get("affected"))
    impact = _text(data.get("impact"))
    if len(title) < 2 or len(title) > 120:
        raise DesignError("请填写变更标题（2–120 字）", status_code=422)
    if not reason:
        raise DesignError("请填写变更原因与依据", status_code=422)
    if len(reason) > 2000 or len(affected) > 500 or len(impact) > 2000:
        raise DesignError("变更信息超出长度限制", status_code=422)
    with db.get_conn() as conn:
        project = _get_project(conn, project_id)
        now = _now()
        conn.execute(
            "INSERT INTO design_changes (project_id, title, reason, affected, impact, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, 'open', ?, ?)",
            (project_id, title, reason, affected, impact, now, now),
        )
        new_status = "changing" if project["status"] in {"confirmed", "released"} else project["status"]
        conn.execute("UPDATE design_projects SET status = ?, updated_at = ? WHERE id = ?", (new_status, now, project_id))
        _log(conn, project_id, "变更", f"登记设计变更「{title}」：独立变更流程开启，基线解锁为可编辑")
    return get_project_payload(project_id)


def release_project(project_id: str, data: dict[str, Any]) -> dict[str, Any]:
    released_by = _text(data.get("released_by"))
    note = _text(data.get("note"))
    reusable_assets = _text(data.get("reusable_assets"))
    handoff_to = _text(data.get("handoff_to")) or "产品生成阶段"
    change_control = _text(data.get("change_control")) or "版本只增不覆盖；需求变更须登记独立设计变更单，经影响评估与复核后随增量版本发布。"
    errors: list[str] = []
    if not released_by or len(released_by) > 80:
        errors.append("请填写发布人（不超过 80 字）")
    if not reusable_assets or len(reusable_assets) > 3000:
        errors.append("请填写可复用资产清单及增购可复用范围")
    if len(note) > 2000 or len(handoff_to) > 80 or len(change_control) > 3000:
        errors.append("发布说明、移交对象或变更控制规程超出长度限制")
    if errors:
        raise DesignError("发布与移交信息不完整", status_code=422, errors=errors)
    with db.get_conn() as conn:
        project = _get_project(conn, project_id)
        deliverables = _load_deliverables(conn, project_id)
        gov = _governance_state(conn, project, deliverables, _matrix_state(deliverables))
        if project["status"] == "released" and not gov["open_changes"]:
            raise DesignError("当前已发布且无开放设计变更，不能重复发布同一版本。", status_code=409)
        if gov["release_blockers"]:
            raise DesignError("尚未满足内部发布与移交条件", status_code=409, errors=gov["release_blockers"])
        release_count = conn.execute("SELECT COUNT(*) AS n FROM design_releases WHERE project_id = ?", (project_id,)).fetchone()["n"]
        version = f"v1.{release_count}"
        now = _now()
        meta = {"reusable_assets": reusable_assets, "handoff_to": handoff_to, "change_control": change_control}
        project_row = _get_project(conn, project_id)
        snapshot_obj = {
            "format": "swm-design-package/1.0",
            "generated_at": now,
            "project": project_row,
            "deliverables": deliverables,
            "review_comments": [dict(row) for row in conn.execute("SELECT * FROM design_review_comments WHERE project_id = ? ORDER BY id", (project_id,)).fetchall()],
            "review_sessions": [dict(row) for row in conn.execute("SELECT * FROM design_review_sessions WHERE project_id = ? ORDER BY id", (project_id,)).fetchall()],
            "confirmation": dict(conn.execute("SELECT * FROM design_confirmations WHERE project_id = ?", (project_id,)).fetchone()),
            "release_meta": meta,
            "closed_changes": [dict(row) for row in conn.execute("SELECT * FROM design_changes WHERE project_id = ? AND status = 'open' ORDER BY id", (project_id,)).fetchall()],
        }
        snapshot_json = json.dumps(snapshot_obj, ensure_ascii=False, sort_keys=True)
        digest = hashlib.sha256(snapshot_json.encode("utf-8")).hexdigest()[:16]
        conn.execute(
            """
            INSERT INTO design_releases (project_id, version, note, meta_json, snapshot_json, digest, created_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (project_id, version, note, json.dumps(meta, ensure_ascii=False), snapshot_json, digest, released_by, now),
        )
        conn.execute("UPDATE design_changes SET status = 'closed', updated_at = ? WHERE project_id = ? AND status = 'open'", (now, project_id))
        conn.execute("UPDATE design_projects SET status = 'released', updated_at = ? WHERE id = ?", (now, project_id))
        conn.execute(
            "UPDATE design_deliverables SET status = 'done', saved_at = ?, completed_at = ? WHERE project_id = ? AND item_code = '5.7.5'",
            (now, now, project_id),
        )
        _log(conn, project_id, "发布", f"发布设计成果 {version} 并移交{handoff_to}；成果包摘要 {digest}，版本只增不覆盖")
    return get_project_payload(project_id)


# ---------------------------------------------------------------------------
# 完整报告与导出
# ---------------------------------------------------------------------------
def _md_cell(value: Any) -> str:
    text = _text(value)
    if not text:
        return "—"
    return text.replace("|", "\\|").replace("\r\n", "<br>").replace("\n", "<br>")


def _render_deliverable(item: dict[str, Any], content: dict[str, Any], status: str) -> list[str]:
    lines: list[str] = []
    status_label = {"pending": "待开始", "in_progress": "进行中", "done": "已完成"}.get(status, status)
    lines.append(f"**底稿状态**：{status_label}")
    lines.append("")
    if item.get("special") == "matrix":
        rows = content.get("scores", []) if isinstance(content, dict) else []
        matrices = _matrix_state({"4.2.4": {"content": {"nodes": []}}, "4.3": {"content": {"nodes": []}}, "5.1": {"content": {"scores": rows}}})
        lines.append("**节点标定与评分**（业务价值 × 35% ＋ 发生频率 × 25% ＋ 数据可得性 × 20% ＋ 落地可行性 × 20%）")
        lines.append("")
        lines.append("| 节点编号 | 纳入当期 | 业务价值 | 发生频率 | 数据可得性 | 落地可行性 | 排除情形 | 理由 |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
        for row in rows:
            if not isinstance(row, dict):
                continue
            lines.append("| " + " | ".join(_md_cell(row.get(key)) for key in ("node_id", "selected", "value", "frequency", "data_availability", "feasibility", "exclusion", "rationale")) + " |")
        if matrices["candidates"]:
            lines.append("")
            for candidate in matrices["candidates"]:
                if candidate["node_id"] in {r.get("node_id") for r in rows if isinstance(r, dict)}:
                    lines.append(f"- `{candidate['node_id']}` {candidate['name']}：综合得分 **{candidate['score100']}**" + ("（推荐）" if candidate["recommended"] else "（未达推荐线或被排除）"))
        return lines
    if item.get("special"):
        lines.append(f"该项由评审发布工作区办理，详见本报告“治理与评审状态”。当前状态：{status_label}。")
        return lines
    for block in item["schema"]:
        block_data = content.get(block["id"], {}) if isinstance(content, dict) else {}
        lines.append(f"### {block['title']}")
        lines.append("")
        if block["kind"] == "fields":
            for field in block["fields"]:
                value = block_data.get(field["key"], "") if isinstance(block_data, dict) else ""
                lines.append(f"- **{field['label']}**：{_text(value) or '—'}")
            lines.append("")
        elif block["kind"] == "table":
            rows = block_data if isinstance(block_data, list) else []
            headers = [col["label"] for col in block["columns"]]
            lines.append("| " + " | ".join(_md_cell(header) for header in headers) + " |")
            lines.append("| " + " | ".join("---" for _ in headers) + " |")
            if not rows:
                lines.append("| " + " | ".join("—" for _ in headers) + " |")
            for row in rows:
                if not isinstance(row, dict):
                    continue
                lines.append("| " + " | ".join(_md_cell(row.get(col["key"], "")) for col in block["columns"]) + " |")
            lines.append("")
    return lines


def build_report_markdown(project_id: str) -> dict[str, Any]:
    payload = get_project_payload(project_id)
    project = payload["project"]
    stats = payload["stats"]
    gov = payload["governance"]
    generated = _now()
    lines: list[str] = []
    lines.append(f"# {project['name']} · 设计完整报告")
    lines.append("")
    lines.append(f"> 报告版本：r1（由当前工作底稿实时汇总）　｜　生成时间：{generated}　｜　指南版本：1216")
    if project["is_sample"]:
        lines.append(">")
        lines.append("> **演示样例声明**：本项目为虚构演示，全部机构、人员、数量、制度与时效均为示例，不代表任何真实银行或真实统计。")
    lines.append("")
    lines.append("## 一、项目概要")
    lines.append("")
    lines.append(f"- **项目名称**：{project['name']}")
    lines.append(f"- **目标用户组织机构**：{project['org_name'] or '—'}")
    lines.append(f"- **最小行业**：{project['industry'] or '—'}")
    lines.append(f"- **锁定领域**：{project['domain'] or '—'}")
    lines.append(f"- **任务 / 问题 / 目标**：{project['task'] or '—'}")
    lines.append(f"- **项目负责人**：{project['owner'] or '—'}")
    lines.append(f"- **项目说明**：{project['description'] or '—'}")
    lines.append(f"- **工作底稿完成度**：{stats['completion']}%（已完成 {stats['done']}／{stats['total']}，进行中 {stats['in_progress']}，待开始 {stats['pending']}）")
    lines.append(f"- **当前状态**：{gov['status_label']}")
    lines.append("")
    lines.append("## 二、五阶段工作底稿（逐项对应交付物）")
    lines.append("")
    for phase in cat.PHASES:
        phase_items = [item for item in cat.ITEMS if item["phase"] == phase["id"]]
        lines.append(f"### {phase['id']} {phase['title']}（{phase['en']}）")
        lines.append("")
        if phase.get("foundation"):
            lines.append(f"> {phase['foundation']}")
            lines.append("")
        for item in phase_items:
            code = item["code"]
            deliverable = payload["deliverables"][code]
            lines.append(f"#### {code} {item['title']}")
            lines.append("")
            lines.append(f"**工作项定义**：{item['definition']}")
            lines.append("")
            lines.append(f"**指南要求输出**：{'；'.join(item['outputs'])}")
            lines.append("")
            lines.extend(_render_deliverable(item, deliverable["content"], deliverable["status"]))
            lines.append("")
    lines.append("## 三、治理与评审状态")
    lines.append("")
    lines.append(f"- **设计完整报告**：{'已生成' if gov['report']['done'] else '未生成'}")
    internal = gov["internal"]
    lines.append(f"- **内部评审**：{'已签出' if internal['signed'] else '未签出'}；已覆盖视角：{'、'.join(internal['covered']) or '—'}；待闭环 {internal['open']} 条")
    if internal["session"]:
        session = internal["session"]
        lines.append(f"  - 签出人：{session['reviewer']}（{session.get('department') or '—'}），{session['created_at']}")
    for phase_key, label in (("business", "目标用户业务线评审"), ("it", "目标用户 IT 线评审")):
        line = gov[phase_key]
        lines.append(f"- **{label}**：共 {line['total']} 条，采纳 {line['adopted']} 条，不采纳 {line['rejected']} 条，待处理 {line['open']} 条")
    lines.append(f"- **目标用户双线评审**：{'已完成' if gov['dual']['complete'] else '未完成'}")
    confirmation = gov["confirmation"]
    lines.append(f"- **用户设计确认书**：{confirmation['doc_no'] + '，确认人 ' + confirmation['signer'] + '，日期 ' + confirmation['signed_at'] if confirmation else '尚未登记'}")
    latest = gov["latest_release"]
    lines.append(f"- **发布与移交**：{latest['version'] + '，摘要 ' + latest['digest'] + '，发布于 ' + latest['created_at'] if latest else '尚未发布'}")
    lines.append("")
    lines.append("### 内部评审意见与闭环台账")
    lines.append("")
    if internal["comments"]:
        for comment in internal["comments"]:
            state = "已闭环" if comment["status"] == "closed" else "待闭环"
            lines.append(f"- [{state}]（{comment['perspective']}视角｜{comment['reviewer']}）：{comment['comment']}" + (f"　→ 处理：{comment['resolution']}" if comment["resolution"] else ""))
    else:
        lines.append("- 暂无内部评审意见")
    lines.append("")
    lines.append("### 目标用户业务线评审意见")
    lines.append("")
    if gov["business"]["comments"]:
        for comment in gov["business"]["comments"]:
            state = {"open": "待处理", "adopted": "已采纳", "rejected": "不采纳"}.get(comment["status"], comment["status"])
            lines.append(f"- [{state}]（{comment['reviewer']}）：{comment['comment']}" + (f"　→ {comment['resolution']}" if comment["resolution"] else ""))
    else:
        lines.append("- 暂无意见")
    lines.append("")
    lines.append("### 目标用户 IT 线评审意见")
    lines.append("")
    if gov["it"]["comments"]:
        for comment in gov["it"]["comments"]:
            state = {"open": "待处理", "adopted": "已采纳", "rejected": "不采纳"}.get(comment["status"], comment["status"])
            lines.append(f"- [{state}]（{comment['reviewer']}）：{comment['comment']}" + (f"　→ {comment['resolution']}" if comment["resolution"] else ""))
    else:
        lines.append("- 暂无意见")
    lines.append("")
    if latest:
        meta = latest["meta"]
        lines.append("## 四、发布与移交记录")
        lines.append("")
        lines.append(f"- **版本**：{latest['version']}（摘要 {latest['digest']}）")
        lines.append(f"- **发布人 / 时间**：{latest['created_by']}　{latest['created_at']}")
        lines.append(f"- **发布说明**：{latest['note'] or '—'}")
        lines.append(f"- **移交对象**：{meta.get('handoff_to', '—')}")
        lines.append(f"- **可复用资产清单与增购范围**：{meta.get('reusable_assets', '—')}")
        lines.append(f"- **变更控制规程**：{meta.get('change_control', '—')}")
        lines.append("")
    markdown = "\n".join(lines).strip() + "\n"
    return {
        "markdown": markdown,
        "digest": hashlib.sha256(markdown.encode("utf-8")).hexdigest()[:16],
        "generated_at": generated,
        "char_count": len(markdown),
        "title": f"{project['name']} · 设计完整报告",
        "project_name": project["name"],
    }


def generate_report(project_id: str) -> dict[str, Any]:
    with db.get_conn() as conn:
        _require_editable(conn, project_id)
        deliverables = _load_deliverables(conn, project_id)
        missing = [code for code in cat.REPORT_PREREQ_CODES if deliverables[code]["status"] != "done"]
        if missing:
            details = [f"{code}「{cat.ITEM_BY_CODE[code]['title']}」尚未完成" for code in missing]
            raise DesignError("前置工作底稿尚未全部完成，暂不能生成正式设计报告。", status_code=409, errors=details)
        row = conn.execute("SELECT status, saved_at FROM design_deliverables WHERE project_id = ? AND item_code = '5.7.1'", (project_id,)).fetchone()
        now = _now()
        already = row and row["status"] == "done"
        conn.execute(
            "UPDATE design_deliverables SET status = 'done', saved_at = ?, completed_at = COALESCE(NULLIF(completed_at, ''), ?) WHERE project_id = ? AND item_code = '5.7.1'",
            (now, now, project_id),
        )
        _touch(conn, project_id)
        if not already:
            _log(conn, project_id, "生成", f"汇总 {len(cat.REPORT_PREREQ_CODES)} 项前置成果，生成设计完整报告 r1")
        else:
            _log(conn, project_id, "生成", "刷新设计完整报告 r1（按当前工作底稿重新汇总）")
    report = build_report_markdown(project_id)
    return {"report": report, "payload": get_project_payload(project_id)}


def guide_summary() -> dict[str, Any]:
    phase_counts = []
    for phase in cat.PHASES:
        items = [item for item in cat.ITEMS if item["phase"] == phase["id"]]
        phase_counts.append({
            **phase,
            "count": len(items),
            "chapters": list(dict.fromkeys(item["chapter"] for item in items)),
        })
    return {
        "phase_count": len(cat.PHASES),
        "item_count": len(cat.ITEMS),
        "review_item_count": 5,
        "phases": phase_counts,
        "leadership_scenarios": len(cat.LEADER_SCENES),
        "role_types": len(cat.ROLE_TYPES),
        "behavior_types": len(cat.BEHAVIOR_TYPES),
    }
