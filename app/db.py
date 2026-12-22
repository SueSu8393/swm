"""SQLite 数据访问层。

刻意使用标准库 sqlite3，不引入 ORM：结构简单、零额外依赖，
也方便后续替换为 SQLAlchemy / PostgreSQL。
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

from . import content
from .config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS groups (
    key         TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    en_name     TEXT NOT NULL DEFAULT '',
    accent      TEXT NOT NULL DEFAULT 'cyan',
    description TEXT NOT NULL DEFAULT '',
    sort_order  INTEGER NOT NULL DEFAULT 0,
    updated_at  TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS modules (
    code        TEXT PRIMARY KEY,
    group_key   TEXT NOT NULL,
    title       TEXT NOT NULL,
    en_title    TEXT NOT NULL DEFAULT '',
    subtitle    TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    meta_json   TEXT NOT NULL DEFAULT '{}',
    sort_order  INTEGER NOT NULL DEFAULT 0,
    updated_at  TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (group_key) REFERENCES groups(key)
);

CREATE INDEX IF NOT EXISTS idx_modules_group ON modules (group_key, sort_order);

CREATE TABLE IF NOT EXISTS page_visits (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    path       TEXT NOT NULL,
    module_code TEXT,
    referer    TEXT,
    user_agent TEXT,
    visited_at TEXT NOT NULL,
    visit_date TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_visits_date ON page_visits (visit_date);

CREATE TABLE IF NOT EXISTS app_settings (
    key        TEXT PRIMARY KEY,
    value      TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS ontologies (
    id           TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    iri          TEXT NOT NULL DEFAULT '',
    prefix       TEXT NOT NULL DEFAULT '',
    description  TEXT NOT NULL DEFAULT '',
    payload_json TEXT NOT NULL,
    builtin      INTEGER NOT NULL DEFAULT 0,
    updated_at   TEXT NOT NULL DEFAULT ''
);

-- ---------------------------------------------------------------------------
-- Skill 管理：可复用的方法、阶段指令与字段契约
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS skills (
    id              TEXT PRIMARY KEY,
    code            TEXT NOT NULL UNIQUE,
    name            TEXT NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    version         TEXT NOT NULL DEFAULT '1.0.0',
    enabled         INTEGER NOT NULL DEFAULT 1,
    is_builtin      INTEGER NOT NULL DEFAULT 0,
    icon            TEXT NOT NULL DEFAULT 'spark',
    accent          TEXT NOT NULL DEFAULT 'cyan',
    definition_json TEXT NOT NULL DEFAULT '{}',
    created_at      TEXT NOT NULL DEFAULT '',
    updated_at      TEXT NOT NULL DEFAULT ''
);

-- 运行某个 Skill 的设计项目：data_json 以阶段 key 分组存放字段与表格行。
CREATE TABLE IF NOT EXISTS skill_projects (
    id            TEXT PRIMARY KEY,
    skill_id      TEXT NOT NULL REFERENCES skills(id) ON DELETE RESTRICT,
    skill_version TEXT NOT NULL DEFAULT '',
    name          TEXT NOT NULL,
    domain        TEXT NOT NULL DEFAULT '',
    preset_id     TEXT NOT NULL DEFAULT '',
    is_sample     INTEGER NOT NULL DEFAULT 0,
    data_json     TEXT NOT NULL DEFAULT '{}',
    created_at    TEXT NOT NULL DEFAULT '',
    updated_at    TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_skill_projects_skill ON skill_projects(skill_id, updated_at DESC);

-- doc-review-loop × SWM 本体建模：每轮审阅独立快照、批注、台账与双检证据。
-- 原始本体库仅作为只读快照来源；交付时另建修订副本，绝不覆盖原库。
CREATE TABLE IF NOT EXISTS ontology_review_sessions (
    id                  TEXT PRIMARY KEY,
    ontology_id         TEXT NOT NULL,
    ontology_name       TEXT NOT NULL DEFAULT '',
    revision_no         INTEGER NOT NULL DEFAULT 1,
    status              TEXT NOT NULL DEFAULT 'draft',
    base_json           TEXT NOT NULL,
    blocks_json         TEXT NOT NULL DEFAULT '[]',
    annotations_json    TEXT NOT NULL DEFAULT '[]',
    ledger_json         TEXT NOT NULL DEFAULT '[]',
    checks_json         TEXT NOT NULL DEFAULT '{}',
    health_before_json  TEXT NOT NULL DEFAULT '{}',
    health_after_json   TEXT NOT NULL DEFAULT '{}',
    revised_json        TEXT,
    comparison_json     TEXT NOT NULL DEFAULT '[]',
    attempts_json       TEXT NOT NULL DEFAULT '[]',
    rework_count        INTEGER NOT NULL DEFAULT 0,
    engine              TEXT NOT NULL DEFAULT '',
    error               TEXT NOT NULL DEFAULT '',
    result_ontology_id  TEXT NOT NULL DEFAULT '',
    created_at          TEXT NOT NULL DEFAULT '',
    updated_at          TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_ontology_reviews_ontology
    ON ontology_review_sessions(ontology_id, updated_at DESC);

-- ---------------------------------------------------------------------------
-- 全局智能体：每个访客在每个模块各有一条独立线程；切模块隐藏而不丢失。
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS agent_threads (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    visitor_id  TEXT NOT NULL,
    module_key  TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT '',
    updated_at  TEXT NOT NULL DEFAULT '',
    UNIQUE (visitor_id, module_key)
);

CREATE TABLE IF NOT EXISTS agent_messages (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    thread_id     INTEGER NOT NULL REFERENCES agent_threads(id) ON DELETE CASCADE,
    role          TEXT NOT NULL,
    content       TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at    TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_agent_messages_thread ON agent_messages(thread_id, id);

-- ---------------------------------------------------------------------------
-- 初始化就绪（DKE）：项目、两本账、工作台运行与基线快照
-- 试验阶段统一放在 swm.db 中，业务记录只引用既有语义资产，不另造词表。
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS dke_projects (
    id                      TEXT PRIMARY KEY,
    name                    TEXT NOT NULL,
    description             TEXT NOT NULL DEFAULT '',
    industry                TEXT NOT NULL DEFAULT '',
    domain                  TEXT NOT NULL DEFAULT '',
    level                   TEXT NOT NULL DEFAULT '',
    region                  TEXT NOT NULL DEFAULT '',
    target_user             TEXT NOT NULL DEFAULT '',
    task_boundary           TEXT NOT NULL DEFAULT '',
    deliverables            TEXT NOT NULL DEFAULT '',
    required_libraries_json TEXT NOT NULL DEFAULT '[]',
    is_demo                 INTEGER NOT NULL DEFAULT 0,
    created_at              TEXT NOT NULL DEFAULT '',
    updated_at              TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS dke_resource_items (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id    TEXT NOT NULL REFERENCES dke_projects(id) ON DELETE CASCADE,
    library_code  TEXT NOT NULL,
    title         TEXT NOT NULL,
    source_url    TEXT NOT NULL DEFAULT '',
    publisher     TEXT NOT NULL DEFAULT '',
    published_at  TEXT NOT NULL DEFAULT '',
    genre         TEXT NOT NULL DEFAULT '',
    summary       TEXT NOT NULL DEFAULT '',
    metadata_json TEXT NOT NULL DEFAULT '{}',
    origin        TEXT NOT NULL DEFAULT 'open',
    status        TEXT NOT NULL DEFAULT 'pending',
    is_sample     INTEGER NOT NULL DEFAULT 0,
    created_by    TEXT NOT NULL DEFAULT 'manual',
    created_at    TEXT NOT NULL DEFAULT '',
    updated_at    TEXT NOT NULL DEFAULT '',
    verified_at   TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_dke_resources_project ON dke_resource_items (project_id, library_code, status);

CREATE TABLE IF NOT EXISTS dke_knowledge_items (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id   TEXT NOT NULL REFERENCES dke_projects(id) ON DELETE CASCADE,
    element      TEXT NOT NULL,
    label        TEXT NOT NULL,
    summary      TEXT NOT NULL DEFAULT '',
    evidence     TEXT NOT NULL DEFAULT '',
    source_stage TEXT NOT NULL DEFAULT '',
    is_sample    INTEGER NOT NULL DEFAULT 0,
    status       TEXT NOT NULL DEFAULT 'pending',
    fingerprint  TEXT NOT NULL,
    created_at   TEXT NOT NULL DEFAULT '',
    updated_at   TEXT NOT NULL DEFAULT '',
    verified_at  TEXT NOT NULL DEFAULT '',
    UNIQUE (project_id, fingerprint)
);

CREATE INDEX IF NOT EXISTS idx_dke_knowledge_project ON dke_knowledge_items (project_id, element, status);

CREATE TABLE IF NOT EXISTS dke_actors (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id        TEXT NOT NULL REFERENCES dke_projects(id) ON DELETE CASCADE,
    kind              TEXT NOT NULL,
    name              TEXT NOT NULL,
    role              TEXT NOT NULL,
    capabilities_json TEXT NOT NULL DEFAULT '[]',
    credential        TEXT NOT NULL DEFAULT '',
    status            TEXT NOT NULL DEFAULT 'pending',
    created_at        TEXT NOT NULL DEFAULT '',
    updated_at        TEXT NOT NULL DEFAULT '',
    verified_at       TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_dke_actors_project ON dke_actors (project_id, kind, status);

CREATE TABLE IF NOT EXISTS dke_runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  TEXT NOT NULL REFERENCES dke_projects(id) ON DELETE CASCADE,
    method      TEXT NOT NULL,
    stage       TEXT NOT NULL,
    source      TEXT NOT NULL DEFAULT '',
    model       TEXT NOT NULL DEFAULT '',
    title       TEXT NOT NULL DEFAULT '',
    result_json TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT '',
    UNIQUE (project_id, method, stage, fingerprint)
);

CREATE INDEX IF NOT EXISTS idx_dke_runs_project ON dke_runs (project_id, id DESC);

CREATE TABLE IF NOT EXISTS dke_snapshots (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id   TEXT NOT NULL REFERENCES dke_projects(id) ON DELETE CASCADE,
    note         TEXT NOT NULL DEFAULT '',
    created_by   TEXT NOT NULL DEFAULT '',
    summary_json TEXT NOT NULL,
    digest       TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_dke_snapshots_project ON dke_snapshots (project_id, id DESC);

-- ---------------------------------------------------------------------------
-- 产品设计工作台（design）：五阶段工作底稿、评审台账、确认、发布与变更
-- 与 DKE 初始化实验数据一样保存在 swm.db 中，独立表、独立生命周期。
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS design_projects (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    org_name    TEXT NOT NULL DEFAULT '',
    industry    TEXT NOT NULL DEFAULT '',
    domain      TEXT NOT NULL DEFAULT '',
    task        TEXT NOT NULL DEFAULT '',
    owner       TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    status      TEXT NOT NULL DEFAULT 'designing',
    is_sample   INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL DEFAULT '',
    updated_at  TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS design_deliverables (
    project_id   TEXT NOT NULL REFERENCES design_projects(id) ON DELETE CASCADE,
    item_code    TEXT NOT NULL,
    content_json TEXT NOT NULL DEFAULT '{}',
    status       TEXT NOT NULL DEFAULT 'pending',
    saved_at     TEXT NOT NULL DEFAULT '',
    completed_at TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (project_id, item_code)
);

CREATE INDEX IF NOT EXISTS idx_design_deliverables_project ON design_deliverables (project_id, status);

CREATE TABLE IF NOT EXISTS design_review_comments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  TEXT NOT NULL REFERENCES design_projects(id) ON DELETE CASCADE,
    phase       TEXT NOT NULL,
    perspective TEXT NOT NULL DEFAULT '',
    reviewer    TEXT NOT NULL,
    department  TEXT NOT NULL DEFAULT '',
    comment     TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'open',
    resolution  TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL DEFAULT '',
    updated_at  TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_design_reviews_project ON design_review_comments (project_id, phase, status);

CREATE TABLE IF NOT EXISTS design_review_sessions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  TEXT NOT NULL REFERENCES design_projects(id) ON DELETE CASCADE,
    phase       TEXT NOT NULL,
    reviewer    TEXT NOT NULL,
    department  TEXT NOT NULL DEFAULT '',
    conclusion  TEXT NOT NULL DEFAULT 'pass',
    note        TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_design_sessions_project ON design_review_sessions (project_id, phase);

CREATE TABLE IF NOT EXISTS design_confirmations (
    project_id  TEXT PRIMARY KEY REFERENCES design_projects(id) ON DELETE CASCADE,
    doc_no      TEXT NOT NULL,
    scope       TEXT NOT NULL,
    signer      TEXT NOT NULL,
    signed_at   TEXT NOT NULL,
    note        TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL DEFAULT '',
    updated_at  TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS design_releases (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id    TEXT NOT NULL REFERENCES design_projects(id) ON DELETE CASCADE,
    version       TEXT NOT NULL,
    note          TEXT NOT NULL DEFAULT '',
    meta_json     TEXT NOT NULL DEFAULT '{}',
    snapshot_json TEXT NOT NULL,
    digest        TEXT NOT NULL,
    created_by    TEXT NOT NULL DEFAULT '',
    created_at    TEXT NOT NULL DEFAULT '',
    UNIQUE (project_id, version)
);

CREATE INDEX IF NOT EXISTS idx_design_releases_project ON design_releases (project_id, id DESC);

CREATE TABLE IF NOT EXISTS design_changes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  TEXT NOT NULL REFERENCES design_projects(id) ON DELETE CASCADE,
    title       TEXT NOT NULL,
    reason      TEXT NOT NULL,
    affected    TEXT NOT NULL DEFAULT '',
    impact      TEXT NOT NULL DEFAULT '',
    status      TEXT NOT NULL DEFAULT 'open',
    created_at  TEXT NOT NULL DEFAULT '',
    updated_at  TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_design_changes_project ON design_changes (project_id, status);

CREATE TABLE IF NOT EXISTS design_activities (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  TEXT NOT NULL REFERENCES design_projects(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL,
    text        TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_design_activities_project ON design_activities (project_id, id DESC);
"""


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    """每次操作打开一个短连接，避免跨线程共享连接。"""

    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    with get_conn() as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(SCHEMA)


def seed_db(force: bool = False) -> dict[str, int]:
    """把 content.py 的内容同步到数据库（幂等 upsert）。"""

    init_db()
    updated_at = _now()
    written_modules = 0

    with get_conn() as conn:
        for group in content.GROUPS:
            conn.execute(
                """
                INSERT INTO groups (key, name, en_name, accent, description, sort_order, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    name = excluded.name,
                    en_name = excluded.en_name,
                    accent = excluded.accent,
                    description = excluded.description,
                    sort_order = excluded.sort_order,
                    updated_at = excluded.updated_at
                """,
                (
                    group["key"],
                    group["name"],
                    group["en_name"],
                    group["accent"],
                    group["description"],
                    group["sort_order"],
                    updated_at,
                ),
            )

        counters: dict[str, int] = {}
        for module in content.MODULES:
            group_key = module["group_key"]
            counters[group_key] = counters.get(group_key, 0) + 1
            conn.execute(
                """
                INSERT INTO modules
                    (code, group_key, title, en_title, subtitle, description, meta_json, sort_order, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(code) DO UPDATE SET
                    group_key = excluded.group_key,
                    title = excluded.title,
                    en_title = excluded.en_title,
                    subtitle = excluded.subtitle,
                    description = excluded.description,
                    meta_json = excluded.meta_json,
                    sort_order = excluded.sort_order,
                    updated_at = excluded.updated_at
                """,
                (
                    module["code"],
                    group_key,
                    module["title"],
                    module["en_title"],
                    module["subtitle"],
                    module["description"],
                    json.dumps(module.get("meta", {}), ensure_ascii=False),
                    counters[group_key],
                    updated_at,
                ),
            )
            written_modules += 1

        conn.execute(
            """
            INSERT INTO app_settings (key, value, updated_at) VALUES ('seeded_at', ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            """,
            (updated_at, updated_at),
        )

    return {"groups": len(content.GROUPS), "modules": written_modules}


# ---------------------------------------------------------------------------
# 查询
# ---------------------------------------------------------------------------
def _decode_module(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    raw_meta = data.pop("meta_json", "{}") or "{}"
    try:
        data["meta"] = json.loads(raw_meta)
    except json.JSONDecodeError:
        data["meta"] = {}
    data["href"] = f"/module/{data['code']}"
    return data


def list_groups() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM groups ORDER BY sort_order, key").fetchall()
    return [dict(row) for row in rows]


def list_modules(group_key: str | None = None) -> list[dict[str, Any]]:
    sql = """
        SELECT m.*, g.name AS group_name, g.en_name AS group_en_name,
               g.accent AS accent, g.description AS group_description
        FROM modules m
        JOIN groups g ON g.key = m.group_key
    """
    params: tuple[Any, ...] = ()
    if group_key:
        sql += " WHERE m.group_key = ?"
        params = (group_key,)
    sql += " ORDER BY g.sort_order, m.sort_order, m.code"
    with get_conn() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_decode_module(row) for row in rows]


def group_map() -> dict[str, dict[str, Any]]:
    return {group["key"]: group for group in list_groups()}


def get_module(code: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT m.*, g.name AS group_name, g.en_name AS group_en_name,
                   g.accent AS accent, g.description AS group_description
            FROM modules m
            JOIN groups g ON g.key = m.group_key
            WHERE m.code = ?
            """,
            (code,),
        ).fetchone()
    return _decode_module(row) if row else None


def sibling_modules(code: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    module = get_module(code)
    if not module:
        return None, None
    siblings = list_modules(module["group_key"])
    index = next((i for i, item in enumerate(siblings) if item["code"] == code), 0)
    prev_module = siblings[index - 1] if index > 0 else None
    next_module = siblings[index + 1] if index < len(siblings) - 1 else None
    return prev_module, next_module


def log_visit(path: str, module_code: str | None, referer: str | None, user_agent: str | None) -> None:
    """写入访问记录；失败时静默，绝不影响页面渲染。"""

    now = datetime.now()
    try:
        with get_conn() as conn:
            conn.execute(
                """
                INSERT INTO page_visits (path, module_code, referer, user_agent, visited_at, visit_date)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    path,
                    module_code,
                    (referer or "")[:500],
                    (user_agent or "")[:500],
                    now.strftime("%Y-%m-%d %H:%M:%S"),
                    now.strftime("%Y-%m-%d"),
                ),
            )
    except sqlite3.Error:
        pass


def get_stats() -> dict[str, Any]:
    today = datetime.now().strftime("%Y-%m-%d")
    with get_conn() as conn:
        group_counts = {
            row["group_key"]: row["total"]
            for row in conn.execute(
                "SELECT group_key, COUNT(*) AS total FROM modules GROUP BY group_key"
            ).fetchall()
        }
        total_modules = conn.execute("SELECT COUNT(*) FROM modules").fetchone()[0]
        visits_total = conn.execute("SELECT COUNT(*) FROM page_visits").fetchone()[0]
        visits_today = conn.execute(
            "SELECT COUNT(*) FROM page_visits WHERE visit_date = ?", (today,)
        ).fetchone()[0]
        seeded_at_row = conn.execute(
            "SELECT value FROM app_settings WHERE key = 'seeded_at'"
        ).fetchone()

    return {
        "modules": total_modules,
        "groups": len(group_counts),
        "methods": group_counts.get("methods", 0),
        "production": group_counts.get("production", 0),
        "commerce": group_counts.get("commerce", 0),
        "visits": visits_total,
        "visits_today": visits_today,
        "seeded_at": seeded_at_row["value"] if seeded_at_row else None,
    }


def get_settings() -> dict[str, str]:
    """读取全部运行期设置（大模型配置等）。"""

    try:
        with get_conn() as conn:
            rows = conn.execute("SELECT key, value FROM app_settings").fetchall()
    except sqlite3.Error:
        return {}
    return {row["key"]: row["value"] for row in rows}


def set_settings(values: dict[str, str]) -> None:
    """写入运行期设置；空值表示删除该键。"""

    updated_at = _now()
    with get_conn() as conn:
        for key, value in values.items():
            if value is None or value == "":
                conn.execute("DELETE FROM app_settings WHERE key = ?", (key,))
                continue
            conn.execute(
                """
                INSERT INTO app_settings (key, value, updated_at) VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (key, str(value), updated_at),
            )


def reset_db() -> None:
    """删除数据库文件并重新初始化（仅开发环境使用）。"""

    path = Path(settings.db_path)
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(str(path) + suffix)
        if candidate.exists():
            candidate.unlink()
    init_db()
