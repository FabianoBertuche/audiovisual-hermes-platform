"""Persistência SQLite (banco embarcado, arquivo único).

Tabelas do documento 03: orders, projects, tasks, agents, assets, scenes,
timelines, timeline_clips, renders, approvals, publications, analytics,
financial_entries e audit_logs.

Regra de dados: toda informação operacional carrega client_id. Assets
originais nunca são sobrescritos; aprovação identifica a versão exata.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

SCHEMA_VERSION = "1.0"

_SCHEMA = """
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY,
    client_id TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    client_id TEXT NOT NULL,
    name TEXT NOT NULL,
    project_type TEXT NOT NULL,
    objective TEXT NOT NULL DEFAULT '',
    data_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS agents (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    mission TEXT NOT NULL DEFAULT '',
    can_publish INTEGER NOT NULL DEFAULT 0,
    tools_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    client_id TEXT NOT NULL,
    assigned_to TEXT NOT NULL,
    task_type TEXT NOT NULL,
    status TEXT NOT NULL,
    data_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS assets (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    client_id TEXT NOT NULL,
    category TEXT NOT NULL,
    file_path TEXT NOT NULL,
    original_path TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    mime TEXT,
    meta_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS scenes (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    scene_id TEXT NOT NULL,
    data_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    UNIQUE (project_id, scene_id)
);

CREATE TABLE IF NOT EXISTS timelines (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    data_json TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (project_id, version),
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS timeline_clips (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timeline_id TEXT NOT NULL,
    track_id TEXT NOT NULL,
    scene_id TEXT NOT NULL,
    asset TEXT NOT NULL,
    start REAL NOT NULL,
    duration REAL NOT NULL,
    data_json TEXT NOT NULL DEFAULT '{}',
    FOREIGN KEY (timeline_id) REFERENCES timelines(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS renders (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    timeline_id TEXT,
    output_path TEXT NOT NULL,
    preset TEXT NOT NULL,
    plan_hash TEXT NOT NULL,
    sha256 TEXT,
    cached INTEGER NOT NULL DEFAULT 0,
    duration REAL,
    size INTEGER,
    created_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS approvals (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    gate TEXT NOT NULL,
    artifact_sha256 TEXT,
    platform TEXT,
    account TEXT,
    requested_by TEXT NOT NULL,
    reviewer TEXT,
    status TEXT NOT NULL CHECK (status IN ('pending','approved','rejected','expired')),
    note TEXT,
    requested_at TEXT NOT NULL,
    decided_at TEXT,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS publications (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    artifact_sha256 TEXT NOT NULL,
    platform TEXT NOT NULL,
    account TEXT NOT NULL,
    approval_id TEXT NOT NULL,
    status TEXT NOT NULL,
    external_id TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
    FOREIGN KEY (approval_id) REFERENCES approvals(id)
);

CREATE TABLE IF NOT EXISTS analytics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id TEXT NOT NULL,
    metric TEXT NOT NULL,
    value REAL NOT NULL,
    recorded_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS financial_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id TEXT NOT NULL,
    category TEXT NOT NULL,
    amount_brl REAL NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id TEXT,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    tool TEXT,
    files_json TEXT NOT NULL DEFAULT '[]',
    approval_id TEXT,
    details_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_assets_project ON assets(project_id);
CREATE INDEX IF NOT EXISTS idx_tasks_project ON tasks(project_id);
CREATE INDEX IF NOT EXISTS idx_approvals_project ON approvals(project_id);
CREATE INDEX IF NOT EXISTS idx_audit_project ON audit_logs(project_id);
CREATE INDEX IF NOT EXISTS idx_audit_time ON audit_logs(created_at);
"""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12].upper()}"


def connect(path: str | Path) -> sqlite3.Connection:
    db_path = Path(path)
    if db_path.parent and not db_path.parent.exists():
        db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(path: str | Path) -> Path:
    db_path = Path(path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = connect(db_path)
    try:
        conn.executescript(_SCHEMA)
        conn.execute(
            "INSERT OR IGNORE INTO agents(id, name, can_publish) VALUES (?, ?, 0)",
            ("executive_director", "Diretor Executivo"),
        )
        conn.commit()
    finally:
        conn.close()
    return db_path


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


# ------------------------------------------------------------------ projects
def save_project(conn: sqlite3.Connection, project: Mapping[str, Any]) -> None:
    now = utc_now()
    conn.execute(
        """
        INSERT INTO projects(id, client_id, name, project_type, objective, data_json, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            client_id=excluded.client_id,
            name=excluded.name,
            project_type=excluded.project_type,
            objective=excluded.objective,
            data_json=excluded.data_json,
            updated_at=excluded.updated_at
        """,
        (
            project["project_id"],
            project.get("client_id") or project.get("client") or "",
            project.get("name") or project.get("client") or "",
            project["project_type"],
            project.get("objective") or "",
            _json(project),
            now,
            now,
        ),
    )


def get_project(conn: sqlite3.Connection, project_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if row is None:
        return None
    data = json.loads(row["data_json"])
    data["_created_at"] = row["created_at"]
    data["_updated_at"] = row["updated_at"]
    return data


# --------------------------------------------------------------------- tasks
def save_task(conn: sqlite3.Connection, task: Mapping[str, Any]) -> None:
    from .contracts import validate_task

    validate_task(task)
    conn.execute(
        """
        INSERT INTO tasks(id, project_id, client_id, assigned_to, task_type, status, data_json, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            status=excluded.status,
            data_json=excluded.data_json,
            updated_at=excluded.updated_at
        """,
        (
            task["task_id"],
            task["project_id"],
            task.get("client_id", ""),
            task["assigned_to"],
            task["task_type"],
            task["status"],
            _json(task),
            utc_now(),
            utc_now(),
        ),
    )


def update_task(
    conn: sqlite3.Connection,
    task_id: str,
    status: str,
    *,
    patch: Mapping[str, Any] | None = None,
) -> dict[str, Any] | None:
    row = conn.execute("SELECT data_json FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if row is None:
        return None
    task = json.loads(row["data_json"])
    task["status"] = status
    if patch:
        task.update(patch)
    conn.execute(
        "UPDATE tasks SET status = ?, data_json = ?, updated_at = ? WHERE id = ?",
        (status, _json(task), utc_now(), task_id),
    )
    return task


# --------------------------------------------------------------------- assets
def save_asset(conn: sqlite3.Connection, asset: Mapping[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO assets(id, project_id, client_id, category, file_path, original_path,
                          sha256, mime, meta_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            file_path=excluded.file_path,
            sha256=excluded.sha256,
            meta_json=excluded.meta_json
        """,
        (
            asset["id"],
            asset["project_id"],
            asset.get("client_id", ""),
            asset["category"],
            asset["file_path"],
            asset.get("original_path", asset["file_path"]),
            asset["sha256"],
            asset.get("mime"),
            _json(asset.get("meta") or {}),
            asset.get("created_at") or utc_now(),
        ),
    )


def list_assets(conn: sqlite3.Connection, project_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM assets WHERE project_id = ? ORDER BY created_at, id", (project_id,)
    ).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["meta"] = json.loads(item.pop("meta_json"))
        result.append(item)
    return result


# ------------------------------------------------------------------ timelines
def save_timeline(conn: sqlite3.Connection, timeline: Mapping[str, Any]) -> str:
    from .contracts import validate_timeline_semantics
    from .versioning import sha256_text

    timeline_id = f"TLN-{uuid.uuid4().hex[:12].upper()}"
    payload = json.dumps(timeline, ensure_ascii=False, sort_keys=True)
    version = int(timeline.get("version") or 1)
    conn.execute(
        "INSERT INTO timelines(id, project_id, version, data_json, sha256, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (timeline_id, timeline["project_id"], version, payload, sha256_text(payload), utc_now()),
    )
    for track in timeline.get("tracks") or []:
        for clip in track.get("clips") or []:
            conn.execute(
                "INSERT INTO timeline_clips(timeline_id, track_id, scene_id, asset, start, duration, data_json) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    timeline_id,
                    track["id"],
                    clip["scene_id"],
                    clip["asset"],
                    float(clip["start"]),
                    float(clip["duration"]),
                    _json(clip),
                ),
            )
    return timeline_id


# -------------------------------------------------------------------- renders
def save_render(conn: sqlite3.Connection, render: Mapping[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO renders(id, project_id, timeline_id, output_path, preset, plan_hash,
                           sha256, cached, duration, size, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            render["id"],
            render["project_id"],
            render.get("timeline_id"),
            render["output_path"],
            render["preset"],
            render["plan_hash"],
            render.get("sha256"),
            1 if render.get("cached") else 0,
            render.get("duration"),
            render.get("size"),
            render.get("created_at") or utc_now(),
        ),
    )


# ----------------------------------------------------------------- approvals
def save_approval(conn: sqlite3.Connection, approval: Mapping[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO approvals(id, project_id, gate, artifact_sha256, platform, account,
                             requested_by, reviewer, status, note, requested_at, decided_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            status=excluded.status,
            reviewer=excluded.reviewer,
            note=excluded.note,
            decided_at=excluded.decided_at
        """,
        (
            approval["id"],
            approval["project_id"],
            approval["gate"],
            approval.get("artifact_sha256"),
            approval.get("platform"),
            approval.get("account"),
            approval["requested_by"],
            approval.get("reviewer"),
            approval["status"],
            approval.get("note"),
            approval["requested_at"],
            approval.get("decided_at"),
        ),
    )


def get_approval(conn: sqlite3.Connection, approval_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM approvals WHERE id = ?", (approval_id,)).fetchone()
    return dict(row) if row else None


def list_approvals(conn: sqlite3.Connection, project_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM approvals WHERE project_id = ? ORDER BY requested_at", (project_id,)
    ).fetchall()
    return [dict(row) for row in rows]


# ---------------------------------------------------------------- publications
def save_publication(conn: sqlite3.Connection, publication: Mapping[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO publications(id, project_id, artifact_sha256, platform, account,
                                approval_id, status, external_id, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            publication["id"],
            publication["project_id"],
            publication["artifact_sha256"],
            publication["platform"],
            publication["account"],
            publication["approval_id"],
            publication["status"],
            publication.get("external_id"),
            publication.get("created_at") or utc_now(),
        ),
    )


# ---------------------------------------------------------------------- audit
def add_audit(
    conn: sqlite3.Connection,
    *,
    actor: str,
    action: str,
    project_id: str | None = None,
    tool: str | None = None,
    files: Iterable[str] | None = None,
    approval_id: str | None = None,
    details: Mapping[str, Any] | None = None,
) -> None:
    conn.execute(
        """
        INSERT INTO audit_logs(project_id, actor, action, tool, files_json, approval_id, details_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            project_id,
            actor,
            action,
            tool,
            _json(list(files or [])),
            approval_id,
            _json(details or {}),
            utc_now(),
        ),
    )


# --------------------------------------------------------------- misc tables
def save_scene(conn: sqlite3.Connection, project_id: str, scene_id: str, data: Mapping[str, Any]) -> None:
    conn.execute(
        "INSERT INTO scenes(id, project_id, scene_id, data_json, created_at) VALUES (?, ?, ?, ?, ?) "
        "ON CONFLICT(project_id, scene_id) DO UPDATE SET data_json=excluded.data_json",
        (f"SCN-{uuid.uuid4().hex[:12].upper()}", project_id, scene_id, _json(data), utc_now()),
    )


def add_analytics(conn: sqlite3.Connection, project_id: str, metric: str, value: float) -> None:
    conn.execute(
        "INSERT INTO analytics(project_id, metric, value, recorded_at) VALUES (?, ?, ?, ?)",
        (project_id, metric, float(value), utc_now()),
    )


def add_financial(
    conn: sqlite3.Connection,
    project_id: str,
    category: str,
    amount_brl: float,
    description: str = "",
) -> None:
    conn.execute(
        "INSERT INTO financial_entries(project_id, category, amount_brl, description, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (project_id, category, float(amount_brl), description, utc_now()),
    )


def add_order(conn: sqlite3.Connection, client_id: str, payload: Mapping[str, Any]) -> str:
    order_id = new_id("ORD")
    conn.execute(
        "INSERT INTO orders(id, client_id, payload_json, status, created_at) VALUES (?, ?, ?, 'open', ?)",
        (order_id, client_id, _json(payload), utc_now()),
    )
    return order_id


def add_agent(conn: sqlite3.Connection, agent: Mapping[str, Any]) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO agents(id, name, mission, can_publish, tools_json, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (
            agent["id"],
            agent.get("name", agent["id"]),
            agent.get("mission", ""),
            1 if agent.get("can_publish") else 0,
            _json(agent.get("tools") or []),
            utc_now(),
        ),
    )