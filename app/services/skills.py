"""Skill 管理：可复用的方法说明、阶段指令与字段契约。

内置 Skill 的源文件位于 ``skills/<slug>/skill.json``，首次启动时写入 SQLite。
之后通过管理页修改的是数据库中的版本；源文件仍作为可移植、可审阅的初始包保留。
"""

from __future__ import annotations

import copy
import json
import re
import sqlite3
import uuid
from datetime import datetime
from typing import Any

from .. import db
from ..config import BASE_DIR

SKILLS_DIR = BASE_DIR / "skills"
BUILTIN_SKILL_ID = "builtin-product-design"
BUILTIN_SKILL_CODE = "product-design"
BUILTIN_MANIFEST = SKILLS_DIR / BUILTIN_SKILL_CODE / "skill.json"

# 平台内置 Skill。新增内置项只追加，不改变产品设计 Skill 的 ID，
# 已有数据库启动时会幂等补种缺失项，不会覆盖管理员改过的定义。
BUILTIN_SKILLS: tuple[tuple[str, str], ...] = (
    (BUILTIN_SKILL_ID, BUILTIN_SKILL_CODE),
    ("builtin-doc-review-loop", "doc-review-loop"),
)

_CODE_RE = re.compile(r"^[a-z][a-z0-9-]{1,47}$")
_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,47}$")
_ACCENTS = {"cyan", "teal", "violet", "amber", "blue", "green"}
_ICONS = {"spark", "compass", "cube", "flow", "book", "shield"}
_TYPES = {"text", "textarea", "rows"}


class SkillError(Exception):
    def __init__(self, message: str, *, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _now() -> str:
    return datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S")


def _text(value: Any, limit: int, field: str, *, allow_empty: bool = False) -> str:
    text = str(value or "").strip()
    if not text and not allow_empty:
        raise SkillError(f"{field}不能为空")
    if len(text) > limit:
        raise SkillError(f"{field}不能超过 {limit} 个字符")
    return text


def _string_list(value: Any, limit: int = 20, item_limit: int = 500) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise SkillError("instructions / deliverables 必须是字符串列表")
    result: list[str] = []
    for item in value[:limit]:
        text = str(item or "").strip()
        if text:
            result.append(text[:item_limit])
    return result


def _normalize_section(raw: Any, stage_key: str, index: int) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise SkillError(f"阶段 {stage_key} 的第 {index + 1} 个字段定义不是对象")
    key = str(raw.get("key") or "").strip()
    if not _KEY_RE.match(key):
        raise SkillError(f"字段标识不合法：{key or '（空）'}；仅允许小写字母、数字、下划线，且以字母开头")
    kind = str(raw.get("type") or "textarea").strip()
    if kind not in _TYPES:
        raise SkillError(f"字段 {key} 的 type 只能是 text / textarea / rows")
    label = _text(raw.get("label"), 80, f"字段 {key} 的名称")
    section: dict[str, Any] = {
        "key": key,
        "label": label,
        "type": kind,
        "required": bool(raw.get("required", False)),
        "placeholder": str(raw.get("placeholder") or "").strip()[:300],
        "help": str(raw.get("help") or "").strip()[:500],
    }
    if kind == "rows":
        columns = raw.get("columns")
        if not isinstance(columns, list) or not columns:
            raise SkillError(f"表格字段 {key} 至少需要一列")
        normalized_columns: list[dict[str, str]] = []
        seen_columns: set[str] = set()
        for col in columns[:24]:
            if not isinstance(col, dict):
                raise SkillError(f"表格字段 {key} 的列定义必须是对象")
            col_key = str(col.get("key") or "").strip()
            if not _KEY_RE.match(col_key) or col_key in seen_columns:
                raise SkillError(f"表格字段 {key} 的列标识不合法或重复：{col_key or '（空）'}")
            seen_columns.add(col_key)
            normalized_columns.append(
                {
                    "key": col_key,
                    "label": _text(col.get("label"), 48, f"列 {col_key} 的名称"),
                    "placeholder": str(col.get("placeholder") or "").strip()[:160],
                }
            )
        section["columns"] = normalized_columns
        try:
            section["min_rows"] = max(0, min(20, int(raw.get("min_rows") or 0)))
        except (TypeError, ValueError):
            section["min_rows"] = 0
    return section


def normalize_stages(raw_stages: Any) -> list[dict[str, Any]]:
    """校验并归一阶段定义；管理页提交的 JSON 不合法时返回可读错误。"""

    if not isinstance(raw_stages, list) or not raw_stages:
        raise SkillError("Skill 至少需要一个阶段")
    if len(raw_stages) > 30:
        raise SkillError("一个 Skill 最多包含 30 个阶段")
    stages: list[dict[str, Any]] = []
    seen_stages: set[str] = set()
    for index, raw in enumerate(raw_stages):
        if not isinstance(raw, dict):
            raise SkillError(f"第 {index + 1} 个阶段定义不是对象")
        key = str(raw.get("key") or "").strip()
        if not _KEY_RE.match(key) or key in seen_stages:
            raise SkillError(f"阶段标识不合法或重复：{key or '（空）'}；仅允许小写字母、数字、下划线")
        seen_stages.add(key)
        title = _text(raw.get("title"), 60, f"阶段 {key} 的标题")
        raw_sections = raw.get("sections")
        if not isinstance(raw_sections, list) or not raw_sections:
            raise SkillError(f"阶段 {title} 至少需要一个字段")
        sections: list[dict[str, Any]] = []
        seen_sections: set[str] = set()
        for section_index, raw_section in enumerate(raw_sections[:40]):
            section = _normalize_section(raw_section, key, section_index)
            if section["key"] in seen_sections:
                raise SkillError(f"阶段 {title} 的字段标识重复：{section['key']}")
            seen_sections.add(section["key"])
            sections.append(section)
        stage: dict[str, Any] = {
            "key": key,
            "title": title,
            "english": str(raw.get("english") or key.upper()).strip()[:60],
            "summary": str(raw.get("summary") or "").strip()[:500],
            "objective": str(raw.get("objective") or "").strip()[:1500],
            "instructions": _string_list(raw.get("instructions")),
            "deliverables": _string_list(raw.get("deliverables")),
            "sections": sections,
        }
        any_required = raw.get("any_required")
        if any_required:
            if not isinstance(any_required, list):
                raise SkillError(f"阶段 {title} 的 any_required 必须是字段标识列表")
            checked = [str(item) for item in any_required if str(item) in seen_sections]
            if checked:
                stage["any_required"] = checked
        stages.append(stage)
    return stages


def normalize_definition(
    definition: dict[str, Any] | None,
    *,
    code: str,
    name: str,
    description: str,
    version: str,
    stages: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    raw = copy.deepcopy(definition) if isinstance(definition, dict) else {}
    raw_stages = stages if stages is not None else raw.get("stages")
    if raw_stages is None:
        raw_stages = [
            {
                "key": "start",
                "title": "开始",
                "english": "START",
                "summary": "定义这个 Skill 的输入与产出。",
                "objective": "把任务背景、输入材料和期望产出写清楚。",
                "instructions": ["可直接编辑本阶段字段定义，保存后即可在本阶段记录内容。"],
                "deliverables": ["任务说明"],
                "sections": [
                    {
                        "key": "brief",
                        "label": "任务说明",
                        "type": "textarea",
                        "required": True,
                        "placeholder": "描述要完成的任务、输入依据与期望结果。",
                        "help": "这是新建 Skill 的示例字段，可在“流程定义”中修改。",
                    }
                ],
            }
        ]
    normalized_stages = normalize_stages(raw_stages)
    definition_out: dict[str, Any] = {
        "schema": 1,
        "slug": code,
        "name": name,
        "description": description,
        "version": version,
        "source": str(raw.get("source") or "自定义 Skill").strip()[:300],
        "tags": _string_list(raw.get("tags"), limit=12, item_limit=40),
        "stages": normalized_stages,
    }
    return definition_out


def _decode(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    try:
        definition = json.loads(data.pop("definition_json", "{}") or "{}")
    except json.JSONDecodeError:
        definition = {}
    data["enabled"] = bool(data.get("enabled"))
    data["is_builtin"] = bool(data.get("is_builtin"))
    data["definition"] = definition if isinstance(definition, dict) else {}
    stages = data["definition"].get("stages") or []
    data["stage_count"] = len(stages)
    data["section_count"] = sum(len(stage.get("sections") or []) for stage in stages)
    data["stage_keys"] = [stage.get("key") for stage in stages]
    data["tags"] = data["definition"].get("tags") or []
    data["source"] = data["definition"].get("source") or ""
    return data


def seed_builtin() -> int:
    """把 ``skills/<code>/skill.json`` 作为内置 Skill 幂等写入。

    已存在的行不覆盖，避免升级时吞掉管理员在管理页做的调整。返回本次新增条数。
    """

    inserted = 0
    now = _now()
    for skill_id, code in BUILTIN_SKILLS:
        manifest_path = SKILLS_DIR / code / "skill.json"
        if not manifest_path.is_file():
            continue
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest_code = str(manifest.get("slug") or code)
        name = str(manifest.get("name") or code).strip()
        description = str(manifest.get("description") or "").strip()
        version = str(manifest.get("version") or "1.0.0").strip()
        definition = normalize_definition(
            manifest, code=manifest_code, name=name, description=description, version=version
        )
        icon = str(manifest.get("icon") or ("compass" if code == BUILTIN_SKILL_CODE else "spark"))
        if icon not in _ICONS:
            icon = "spark"
        accent = str(manifest.get("accent") or ("cyan" if code == BUILTIN_SKILL_CODE else "violet"))
        if accent not in _ACCENTS:
            accent = "cyan"
        with db.get_conn() as conn:
            existing = conn.execute("SELECT id FROM skills WHERE code = ?", (manifest_code,)).fetchone()
            if existing:
                continue
            conn.execute(
                """
                INSERT INTO skills (id, code, name, description, version, enabled, is_builtin, icon, accent, definition_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 1, 1, ?, ?, ?, ?, ?)
                """,
                (
                    skill_id,
                    manifest_code,
                    name,
                    description,
                    version,
                    icon,
                    accent,
                    json.dumps(definition, ensure_ascii=False),
                    now,
                    now,
                ),
            )
            inserted += 1
    return inserted


def get_skill_by_code(code: str) -> dict[str, Any] | None:
    """按稳定 code 取 Skill；内置 Skill 缺失时先幂等补种一次。"""

    with db.get_conn() as conn:
        row = conn.execute("SELECT * FROM skills WHERE code = ?", (code,)).fetchone()
    if row is None and code in {item[1] for item in BUILTIN_SKILLS}:
        seed_builtin()
        with db.get_conn() as conn:
            row = conn.execute("SELECT * FROM skills WHERE code = ?", (code,)).fetchone()
    return _decode(row) if row else None


def list_skills(*, include_disabled: bool = True) -> list[dict[str, Any]]:
    sql = """
        SELECT s.*, (SELECT COUNT(*) FROM skill_projects p WHERE p.skill_id = s.id) AS usage_count
        FROM skills s
    """
    if not include_disabled:
        sql += " WHERE s.enabled = 1"
    sql += " ORDER BY s.is_builtin DESC, s.updated_at DESC, s.name"
    with db.get_conn() as conn:
        rows = conn.execute(sql).fetchall()
    return [_decode(row) for row in rows]


def get_skill(skill_id: str) -> dict[str, Any]:
    with db.get_conn() as conn:
        row = conn.execute(
            """
            SELECT s.*, (SELECT COUNT(*) FROM skill_projects p WHERE p.skill_id = s.id) AS usage_count
            FROM skills s WHERE s.id = ?
            """,
            (skill_id,),
        ).fetchone()
    if not row:
        raise SkillError("Skill 不存在", status_code=404)
    return _decode(row)


def get_builtin_skill() -> dict[str, Any]:
    with db.get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM skills WHERE id = ? OR code = ? ORDER BY is_builtin DESC LIMIT 1",
            (BUILTIN_SKILL_ID, BUILTIN_SKILL_CODE),
        ).fetchone()
    if row:
        return _decode(row)
    # 数据文件存在但尚未 seed（例如测试直接调用服务）时补种一次。
    seed_builtin()
    with db.get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM skills WHERE id = ? OR code = ? ORDER BY is_builtin DESC LIMIT 1",
            (BUILTIN_SKILL_ID, BUILTIN_SKILL_CODE),
        ).fetchone()
    if not row:
        raise SkillError("内置产品设计 Skill 尚未初始化", status_code=500)
    return _decode(row)


def _slug_code(name: str) -> str:
    ascii_part = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return (ascii_part or f"skill-{uuid.uuid4().hex[:6]}")[:40]


def create_skill(data: dict[str, Any]) -> dict[str, Any]:
    name = _text(data.get("name"), 80, "Skill 名称")
    code = str(data.get("code") or "").strip().lower() or _slug_code(name)
    if not _CODE_RE.match(code):
        raise SkillError("Skill 标识仅允许小写字母、数字和连字符，长度 2–48，且以字母开头")
    description = _text(data.get("description", ""), 1000, "Skill 描述", allow_empty=True)
    version = _text(data.get("version") or "1.0.0", 30, "版本")
    accent = str(data.get("accent") or "cyan")
    icon = str(data.get("icon") or "spark")
    if accent not in _ACCENTS:
        accent = "cyan"
    if icon not in _ICONS:
        icon = "spark"
    enabled = bool(data.get("enabled", True))
    definition = normalize_definition(
        data.get("definition"),
        code=code,
        name=name,
        description=description,
        version=version,
        stages=data.get("stages"),
    )
    skill_id = f"skill-{uuid.uuid4().hex[:12]}"
    now = _now()
    try:
        with db.get_conn() as conn:
            conn.execute(
                """
                INSERT INTO skills (id, code, name, description, version, enabled, is_builtin, icon, accent, definition_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?)
                """,
                (
                    skill_id,
                    code,
                    name,
                    description,
                    version,
                    1 if enabled else 0,
                    icon,
                    accent,
                    json.dumps(definition, ensure_ascii=False),
                    now,
                    now,
                ),
            )
    except sqlite3.IntegrityError as exc:
        raise SkillError(f"Skill 标识 {code} 已存在", status_code=409) from exc
    return get_skill(skill_id)


def update_skill(skill_id: str, data: dict[str, Any]) -> dict[str, Any]:
    current = get_skill(skill_id)
    builtin = current["is_builtin"]
    name = _text(data["name"], 80, "Skill 名称") if "name" in data and data["name"] is not None else current["name"]
    code = current["code"]
    if not builtin and data.get("code") is not None:
        candidate = str(data["code"]).strip().lower()
        if not _CODE_RE.match(candidate):
            raise SkillError("Skill 标识仅允许小写字母、数字和连字符，长度 2–48，且以字母开头")
        code = candidate
    description = (
        _text(data["description"], 1000, "Skill 描述", allow_empty=True)
        if "description" in data and data["description"] is not None
        else current["description"]
    )
    version = (
        _text(data["version"], 30, "版本")
        if "version" in data and data["version"] is not None
        else current["version"]
    )
    enabled = bool(data["enabled"]) if "enabled" in data and data["enabled"] is not None else current["enabled"]
    if builtin and not enabled:
        raise SkillError("内置 Skill 不可停用；可复制为自定义 Skill 后再调整", status_code=409)
    icon = data.get("icon") if data.get("icon") in _ICONS else current.get("icon", "spark")
    accent = data.get("accent") if data.get("accent") in _ACCENTS else current.get("accent", "cyan")
    rebuilt = any(key in data and data[key] is not None for key in ("definition", "stages"))
    if rebuilt:
        raw_definition = data.get("definition") if data.get("definition") is not None else current["definition"]
        definition = normalize_definition(
            raw_definition,
            code=code,
            name=name,
            description=description,
            version=version,
            stages=data.get("stages"),
        )
    else:
        definition = copy.deepcopy(current["definition"])
        definition.update({"slug": code, "name": name, "description": description, "version": version})
    now = _now()
    try:
        with db.get_conn() as conn:
            conn.execute(
                """
                UPDATE skills SET code = ?, name = ?, description = ?, version = ?, enabled = ?, icon = ?, accent = ?, definition_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    code,
                    name,
                    description,
                    version,
                    1 if enabled else 0,
                    icon,
                    accent,
                    json.dumps(definition, ensure_ascii=False),
                    now,
                    skill_id,
                ),
            )
    except sqlite3.IntegrityError as exc:
        raise SkillError(f"Skill 标识 {code} 已存在", status_code=409) from exc
    return get_skill(skill_id)


def set_enabled(skill_id: str, enabled: bool) -> dict[str, Any]:
    return update_skill(skill_id, {"enabled": enabled})


def duplicate_skill(skill_id: str) -> dict[str, Any]:
    source = get_skill(skill_id)
    base_code = f"{source['code']}-copy"
    existing_codes = {item["code"] for item in list_skills()}
    code = base_code
    counter = 2
    while code in existing_codes:
        code = f"{base_code}-{counter}"
        counter += 1
    definition = copy.deepcopy(source["definition"])
    return create_skill(
        {
            "code": code[:48],
            "name": f"{source['name']}（副本）"[:80],
            "description": source["description"],
            "version": source["version"],
            "enabled": True,
            "icon": source.get("icon", "spark"),
            "accent": source.get("accent", "cyan"),
            "definition": definition,
        }
    )


def delete_skill(skill_id: str) -> dict[str, Any]:
    current = get_skill(skill_id)
    if current["is_builtin"]:
        raise SkillError("内置 Skill 不可删除；如不再使用可复制后修改自定义 Skill", status_code=409)
    if current.get("usage_count", 0):
        raise SkillError(f"已有 {current['usage_count']} 个设计项目在使用该 Skill，请先删除相关项目", status_code=409)
    with db.get_conn() as conn:
        conn.execute("DELETE FROM skills WHERE id = ?", (skill_id,))
    return {"ok": True, "id": skill_id}


def export_skill(skill_id: str) -> dict[str, Any]:
    skill = get_skill(skill_id)
    payload = {
        "schema": 1,
        "exported_at": _now(),
        "skill": {
            "code": skill["code"],
            "name": skill["name"],
            "description": skill["description"],
            "version": skill["version"],
            "enabled": skill["enabled"],
            "icon": skill["icon"],
            "accent": skill["accent"],
            "definition": skill["definition"],
        },
    }
    return {
        "filename": f"skill-{skill['code']}-{skill['version']}.json",
        "content": json.dumps(payload, ensure_ascii=False, indent=2),
        "media_type": "application/json; charset=utf-8",
    }


def skill_public_view(skill: dict[str, Any], *, include_definition: bool = True) -> dict[str, Any]:
    data = {key: value for key, value in skill.items() if key != "definition_json"}
    if include_definition:
        data["definition"] = skill.get("definition") or {}
    else:
        data["definition"] = {"stages": [
            {key: stage.get(key) for key in ("key", "title", "english", "summary", "objective")}
            for stage in (skill.get("definition") or {}).get("stages") or []
        ]}
    return data
