"""Skill 驱动的产品设计工作区：领域选择、六阶段编辑、进度与文档/OWL 导出。"""

from __future__ import annotations

import json
import re
import sqlite3
import uuid
from datetime import datetime
from typing import Any

from .. import db
from . import design_domains, design_ttl, skills

DEMO_PROJECT_ID = "ds-demo-credit"
MAX_ROWS = 200
MAX_CELL_CHARS = 4000
MAX_TEXTAREA_CHARS = 30000


class DesignStudioError(Exception):
    def __init__(self, message: str, *, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _now() -> str:
    return datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S")


def _loads(raw: Any, fallback: Any) -> Any:
    try:
        value = json.loads(raw) if isinstance(raw, str) else raw
    except (TypeError, json.JSONDecodeError):
        return fallback
    return value if value is not None else fallback


def _blank_section(section: dict[str, Any]) -> Any:
    return [] if section.get("type") == "rows" else ""


def blank_stage_values(stage: dict[str, Any]) -> dict[str, Any]:
    return {section["key"]: _blank_section(section) for section in stage.get("sections") or []}


def blank_values(skill: dict[str, Any]) -> dict[str, Any]:
    return {stage["key"]: blank_stage_values(stage) for stage in skill["definition"].get("stages") or []}


def normalize_values(stage: dict[str, Any], raw: Any) -> dict[str, Any]:
    """只保留 Skill 声明的字段，并做类型、长度与空行清理。"""

    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise DesignStudioError("阶段内容必须是对象", status_code=422)
    result: dict[str, Any] = {}
    for section in stage.get("sections") or []:
        key = section["key"]
        kind = section.get("type")
        value = raw.get(key)
        if kind == "rows":
            if value is None:
                result[key] = []
                continue
            if not isinstance(value, list):
                raise DesignStudioError(f"字段「{section['label']}」必须是表格行列表", status_code=422)
            columns = [col["key"] for col in section.get("columns") or []]
            rows: list[dict[str, str]] = []
            for item in value[:MAX_ROWS]:
                if not isinstance(item, dict):
                    continue
                row = {col: str(item.get(col) if item.get(col) is not None else "").strip()[:MAX_CELL_CHARS] for col in columns}
                if any(row.values()):
                    rows.append(row)
            result[key] = rows
        else:
            text = "" if value is None else str(value).strip()
            limit = 1000 if kind == "text" else MAX_TEXTAREA_CHARS
            if len(text) > limit:
                raise DesignStudioError(f"字段「{section['label']}」不能超过 {limit} 个字符", status_code=422)
            result[key] = text
    return result


def normalize_data(skill: dict[str, Any], raw: Any) -> dict[str, Any]:
    raw_data = raw if isinstance(raw, dict) else {}
    result: dict[str, Any] = {}
    for stage in skill["definition"].get("stages") or []:
        saved = raw_data.get(stage["key"]) or {}
        try:
            result[stage["key"]] = normalize_values(stage, saved)
        except DesignStudioError:
            # 读取历史数据时保持宽容：不合法字段回退为空，等待用户修正。
            result[stage["key"]] = blank_stage_values(stage)
    return result


def _section_filled(section: dict[str, Any], value: Any) -> bool:
    if section.get("type") == "rows":
        rows = value if isinstance(value, list) else []
        return len(rows) >= max(1, int(section.get("min_rows") or 0))
    return bool(str(value or "").strip())


def stage_state(stage: dict[str, Any], values: dict[str, Any]) -> dict[str, Any]:
    sections = stage.get("sections") or []
    filled = sum(1 for section in sections if _section_filled(section, values.get(section["key"])))
    required_ok = all(
        _section_filled(section, values.get(section["key"]))
        for section in sections
        if section.get("required")
    )
    any_required = stage.get("any_required") or []
    any_ok = True
    if any_required:
        by_key = {section["key"]: section for section in sections}
        any_ok = any(_section_filled(by_key[key], values.get(key)) for key in any_required if key in by_key)
    completed = bool(required_ok and any_ok)
    started = any(_section_filled(section, values.get(section["key"])) for section in sections)
    state = "completed" if completed else ("in_progress" if started else "not_started")
    return {
        "state": state,
        "completed": completed,
        "started": started,
        "filled_sections": filled,
        "total_sections": len(sections),
        "ratio": round(filled / len(sections), 3) if sections else 0.0,
        "missing": [
            section["key"]
            for section in sections
            if section.get("required") and not _section_filled(section, values.get(section["key"]))
        ],
        "any_required_missing": bool(any_required and not any_ok),
    }


def _decode_project(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    raw_data = _loads(data.pop("data_json", "{}"), {})
    return {
        "project": {
            "id": data["id"],
            "skill_id": data["skill_id"],
            "skill_version": data.get("skill_version", ""),
            "name": data["name"],
            "domain": data.get("domain", ""),
            "preset_id": data.get("preset_id", ""),
            "is_sample": bool(data.get("is_sample")),
            "created_at": data.get("created_at", ""),
            "updated_at": data.get("updated_at", ""),
        },
        "raw_data": raw_data if isinstance(raw_data, dict) else {},
    }


def _progress(stages: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(stages)
    completed = sum(1 for stage in stages if stage["state"]["completed"])
    started = sum(1 for stage in stages if stage["state"]["started"])
    filled_sections = sum(int(stage["state"]["filled_sections"]) for stage in stages)
    total_sections = sum(int(stage["state"]["total_sections"]) for stage in stages)
    return {
        "total_stages": total,
        "completed_stages": completed,
        "started_stages": started,
        "complete": bool(total and completed == total),
        "progress_percent": round(100 * filled_sections / total_sections) if total_sections else 0,
        "next_stage": next((stage["key"] for stage in stages if not stage["state"]["completed"]), None),
    }


def _skill_view(skill: dict[str, Any]) -> dict[str, Any]:
    definition = skill.get("definition") or {}
    return {
        "id": skill["id"],
        "code": skill["code"],
        "name": skill["name"],
        "description": skill.get("description", ""),
        "version": skill.get("version", ""),
        "icon": skill.get("icon", "spark"),
        "accent": skill.get("accent", "cyan"),
        "source": definition.get("source", ""),
        "tags": definition.get("tags") or [],
        "definition": definition,
    }


def _payload(decoded: dict[str, Any], skill: dict[str, Any]) -> dict[str, Any]:
    project = decoded["project"]
    raw_data = decoded["raw_data"]
    stages: list[dict[str, Any]] = []
    values: dict[str, Any] = {}
    for index, stage in enumerate(skill["definition"].get("stages") or []):
        stage_values = normalize_values(stage, raw_data.get(stage["key"]) or {})
        values[stage["key"]] = stage_values
        state = stage_state(stage, stage_values)
        stages.append(
            {
                "index": index,
                "key": stage["key"],
                "title": stage["title"],
                "english": stage.get("english", ""),
                "summary": stage.get("summary", ""),
                "objective": stage.get("objective", ""),
                "instructions": stage.get("instructions") or [],
                "deliverables": stage.get("deliverables") or [],
                "sections": stage.get("sections") or [],
                "any_required": stage.get("any_required") or [],
                "values": stage_values,
                "state": state,
            }
        )
    progress = _progress(stages)
    project["domain"] = values.get("domain", {}).get("domain_name") or project.get("domain", "")
    base = f"/api/skill-projects/{project['id']}"
    return {
        "project": project,
        "skill": _skill_view(skill),
        "stages": stages,
        "values": values,
        "progress": progress,
        "exports": {
            "document_preview": f"{base}/document",
            "document": f"{base}/export/document",
            "ontology_preview": f"{base}/ontology",
            "ontology": f"{base}/export/ontology.ttl",
        },
    }


def _fetch(project_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    with db.get_conn() as conn:
        row = conn.execute("SELECT * FROM skill_projects WHERE id = ?", (project_id,)).fetchone()
    if not row:
        raise DesignStudioError("设计项目不存在", status_code=404)
    decoded = _decode_project(row)
    try:
        skill = skills.get_skill(decoded["project"]["skill_id"])
    except skills.SkillError as exc:
        raise DesignStudioError("该项目引用的 Skill 已不存在", status_code=409) from exc
    return decoded, skill


def get_project_payload(project_id: str) -> dict[str, Any]:
    decoded, skill = _fetch(project_id)
    return _payload(decoded, skill)


def list_projects(skill_id: str | None = None) -> list[dict[str, Any]]:
    sql = "SELECT * FROM skill_projects"
    params: tuple[Any, ...] = ()
    if skill_id:
        sql += " WHERE skill_id = ?"
        params = (skill_id,)
    sql += " ORDER BY updated_at DESC, rowid DESC"
    with db.get_conn() as conn:
        rows = conn.execute(sql, params).fetchall()
    skill_cache = {item["id"]: item for item in skills.list_skills()}
    items: list[dict[str, Any]] = []
    for row in rows:
        decoded = _decode_project(row)
        skill = skill_cache.get(decoded["project"]["skill_id"])
        if not skill:
            continue
        payload = _payload(decoded, skill)
        items.append(
            {
                **payload["project"],
                "skill_name": skill["name"],
                "skill_icon": skill.get("icon", "spark"),
                "skill_accent": skill.get("accent", "cyan"),
                "progress": payload["progress"],
            }
        )
    return items


def create_project(data: dict[str, Any]) -> dict[str, Any]:
    skill_id = str(data.get("skill_id") or skills.BUILTIN_SKILL_ID).strip()
    try:
        skill = skills.get_skill(skill_id)
    except skills.SkillError as exc:
        raise DesignStudioError(exc.message, status_code=exc.status_code) from exc
    if not skill.get("enabled"):
        raise DesignStudioError("该 Skill 已停用，请启用后再使用", status_code=409)
    preset_id = str(data.get("preset_id") or "").strip()
    preset = design_domains.get_preset(preset_id) if preset_id else None
    if preset_id and preset is None:
        raise DesignStudioError("领域模板不存在", status_code=404)
    name = str(data.get("name") or "").strip()
    if len(name) > 120:
        raise DesignStudioError("项目名称不能超过 120 个字符", status_code=422)
    if preset is not None:
        raw_data: Any = preset["data"]
        name = name or preset["name"]
        domain = preset["data"]["domain"]["domain_name"]
        is_sample = True
    else:
        raw_data = blank_values(skill)
        domain_input = str(data.get("domain") or "").strip()[:120]
        if domain_input and "domain" in raw_data:
            raw_data.setdefault("domain", {})["domain_name"] = domain_input
            if "goal" not in raw_data.get("domain", {}):
                raw_data["domain"]["goal"] = ""
        domain = domain_input
        name = name or domain_input or "未命名设计"
        is_sample = False
    normalized = normalize_data(skill, raw_data)
    if "domain" in normalized and normalized["domain"].get("domain_name"):
        domain = normalized["domain"]["domain_name"]
    project_id = f"ds-{uuid.uuid4().hex[:12]}"
    now = _now()
    with db.get_conn() as conn:
        conn.execute(
            """
            INSERT INTO skill_projects (id, skill_id, skill_version, name, domain, preset_id, is_sample, data_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                project_id,
                skill["id"],
                skill["version"],
                name,
                domain,
                preset_id,
                1 if is_sample else 0,
                json.dumps(normalized, ensure_ascii=False),
                now,
                now,
            ),
        )
    return get_project_payload(project_id)


def seed_demo() -> bool:
    """首次启动写入一份明显标注为示例的完整设计，便于直接预览六个阶段与导出。"""

    skills.seed_builtin()
    with db.get_conn() as conn:
        seeded = conn.execute("SELECT value FROM app_settings WHERE key = 'studio_demo_seeded'").fetchone()
        if seeded:
            return False
        exists = conn.execute("SELECT id FROM skill_projects WHERE id = ?", (DEMO_PROJECT_ID,)).fetchone()
    if exists:
        db.set_settings({"studio_demo_seeded": "1"})
        return False
    skill = skills.get_builtin_skill()
    preset = design_domains.get_preset("credit-post-loan")
    if not preset:
        return False
    normalized = normalize_data(skill, preset["data"])
    now = _now()
    with db.get_conn() as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO skill_projects (id, skill_id, skill_version, name, domain, preset_id, is_sample, data_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
            """,
            (
                DEMO_PROJECT_ID,
                skill["id"],
                skill["version"],
                "对公信贷贷后风险监测（示例）",
                normalized["domain"]["domain_name"],
                preset["id"],
                json.dumps(normalized, ensure_ascii=False),
                now,
                now,
            ),
        )
    db.set_settings({"studio_demo_seeded": "1"})
    return True


def update_project(project_id: str, data: dict[str, Any]) -> dict[str, Any]:
    decoded, _skill = _fetch(project_id)
    name = str(data.get("name") if data.get("name") is not None else decoded["project"]["name"]).strip()
    if not name:
        raise DesignStudioError("项目名称不能为空", status_code=422)
    if len(name) > 120:
        raise DesignStudioError("项目名称不能超过 120 个字符", status_code=422)
    now = _now()
    with db.get_conn() as conn:
        conn.execute("UPDATE skill_projects SET name = ?, updated_at = ? WHERE id = ?", (name, now, project_id))
    return get_project_payload(project_id)


def save_stage(project_id: str, stage_key: str, raw_values: Any) -> dict[str, Any]:
    decoded, skill = _fetch(project_id)
    stage = next((item for item in skill["definition"].get("stages") or [] if item["key"] == stage_key), None)
    if not stage:
        raise DesignStudioError("阶段不存在", status_code=404)
    data = normalize_data(skill, decoded["raw_data"])
    data[stage_key] = normalize_values(stage, raw_values)
    domain = data.get("domain", {}).get("domain_name") or decoded["project"].get("domain", "")
    now = _now()
    with db.get_conn() as conn:
        conn.execute(
            "UPDATE skill_projects SET data_json = ?, domain = ?, is_sample = 0, updated_at = ? WHERE id = ?",
            (json.dumps(data, ensure_ascii=False), domain, now, project_id),
        )
    return get_project_payload(project_id)


def delete_project(project_id: str) -> dict[str, Any]:
    _fetch(project_id)
    with db.get_conn() as conn:
        conn.execute("DELETE FROM skill_projects WHERE id = ?", (project_id,))
    return {"ok": True, "id": project_id}


def _md_cell(value: Any) -> str:
    text = str(value if value is not None else "").strip()
    if not text:
        return "—"
    return text.replace("\\", "\\\\").replace("|", "\\|").replace("\r\n", "\n").replace("\n", "<br>")


def _render_rows(section: dict[str, Any], rows: list[dict[str, str]]) -> list[str]:
    columns = section.get("columns") or []
    lines = [
        "| " + " | ".join(_md_cell(col["label"]) for col in columns) + " |",
        "| " + " | ".join("---" for _ in columns) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(_md_cell(row.get(col["key"], "")) for col in columns) + " |")
    return lines


def _safe_filename(value: str, fallback: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", str(value or "")).strip(" ._")
    return (cleaned or fallback)[:70]


def build_document(project_id: str) -> dict[str, Any]:
    payload = get_project_payload(project_id)
    project = payload["project"]
    skill = payload["skill"]
    stages = payload["stages"]
    progress = payload["progress"]
    generated = _now()
    complete = progress["complete"]
    status = "完整" if complete else "草稿"
    notice = (
        "六个阶段的必填内容均已齐备，可进入内部评审、用户确认与受控发布。"
        if complete
        else f"尚有 {progress['total_stages'] - progress['completed_stages']} 个阶段未完成必填内容；本文档为当前数据的实时草稿，不构成已确认基线。"
    )
    lines: list[str] = [
        f"# {project['name']} · 产品设计文档",
        "",
        f"> **文档状态：{status}**　｜　生成方式：{skill['name']} Skill v{skill['version']} · 当前数据实时导出",
        f"> 领域：{project.get('domain') or '待补充'}　｜　生成时间：{generated}",
        f"> 方法来源：{skill.get('source') or '领域知识工程设计指南'}",
        "",
        f"> 说明：{notice}",
    ]
    if project.get("is_sample"):
        lines.append("> 示例声明：本项目含示例模板内容，机构、人员与数据均为虚构，仅用于演示，请用真实业务材料替换后再使用。")
    lines.extend(["", "## 目录", ""])
    for stage in stages:
        lines.append(f"- {stage['index']:02d} {stage['title']} · {_STATE_LABEL[stage['state']['state']]}")
    lines.extend(["", "---", ""])
    for stage in stages:
        state = _STATE_LABEL[stage["state"]["state"]]
        lines.extend(
            [
                f"## {stage['index']:02d} {stage['title']}",
                "",
                f"> {stage.get('summary') or stage.get('objective') or ''}",
                "",
                f"**阶段状态**：{state}　｜　**字段完整度**：{stage['state']['filled_sections']} / {stage['state']['total_sections']}",
                "",
            ]
        )
        if stage.get("objective"):
            lines.extend([f"**阶段目标**：{stage['objective']}", ""])
        for section in stage.get("sections") or []:
            value = stage["values"].get(section["key"])
            lines.extend([f"### {section['label']}", ""])
            if section.get("type") == "rows":
                rows = value if isinstance(value, list) else []
                if rows:
                    lines.extend(_render_rows(section, rows))
                else:
                    lines.append("_待补充_")
            else:
                text = str(value or "").strip()
                lines.append(text if text else "_待补充_")
            lines.append("")
        if stage.get("deliverables"):
            lines.extend(["**本阶段交付物**：" + "；".join(stage["deliverables"]), ""])
        lines.extend(["---", ""])

    values = payload["values"]
    macro = values.get("macro_modeling") or {}
    micro = values.get("micro_modeling") or {}
    product = values.get("universal_product_design") or {}
    delivery = values.get("delivery_product_design") or {}
    lines.extend(
        [
            "## 附录 · 模型导出摘要",
            "",
            "| 模型元素 | 数量 | 导出映射 |",
            "| --- | ---: | --- |",
            f"| 核心概念 | {len(macro.get('concepts') or [])} | owl:Class |",
            f"| 核心关系 | {len(macro.get('relations') or [])} | owl:ObjectProperty |",
            f"| 业务规则 | {len(macro.get('rules') or [])} | dke:BusinessRule |",
            f"| 角色岗位 | {len((values.get('user_setting') or {}).get('roles') or [])} | dke:RolePosition |",
            f"| 问题导向事件 | {len(micro.get('problem_events') or [])} | dke:ProblemEvent |",
            f"| 目标导向事件 | {len(micro.get('goal_events') or [])} | dke:GoalEvent |",
            f"| 候选能力节点 | {len(product.get('capabilities') or [])} | dke:ProductCapability |",
            f"| 本期交付节点 | {len(delivery.get('selected_nodes') or [])} | dke:DeliveryNode |",
            f"| 个性化适配 | {len(delivery.get('adaptations') or [])} | dke:Adaptation |",
            "",
            f"OWL/TTL 文件：`{_safe_filename(project['name'], '设计项目')}_领域模型.ttl`（与本文档来自同一份已保存数据）。",
            "",
        ]
    )
    filename = f"{_safe_filename(project['name'], '设计项目')}_产品设计文档.md"
    return {
        "filename": filename,
        "markdown": "\n".join(lines).rstrip() + "\n",
        "project_name": project["name"],
        "status": status,
        "complete": complete,
        "generated_at": generated,
    }


_STATE_LABEL = {"not_started": "未开始", "in_progress": "进行中", "completed": "已完成"}


def build_ttl_export(project_id: str) -> dict[str, Any]:
    payload = get_project_payload(project_id)
    ttl = design_ttl.build_ttl(payload)
    filename = f"{_safe_filename(payload['project']['name'], '设计项目')}_领域模型.ttl"
    return {
        "filename": filename,
        "ttl": ttl,
        "project_name": payload["project"]["name"],
        "generated_at": _now(),
        "triples_hint": ttl.count(" ;") + ttl.count(" ."),
    }
