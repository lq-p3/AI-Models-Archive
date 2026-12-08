"""Central SQLite registry of archived models, with CSV / Excel / JSON export.

Why SQLite: a single file, no server, works on Google Drive and locally, and
is readable by pandas, DB Browser for SQLite and the dashboard.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from .integrity_checker import FileCheck

SCHEMA = """
CREATE TABLE IF NOT EXISTS models (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    repo_id       TEXT NOT NULL,
    revision      TEXT NOT NULL,
    category      TEXT NOT NULL,
    family        TEXT NOT NULL,
    path          TEXT NOT NULL,
    license       TEXT,
    pipeline_tag  TEXT,
    library_name  TEXT,
    base_model    TEXT,
    parameters    INTEGER,
    size_bytes    INTEGER DEFAULT 0,
    file_count    INTEGER DEFAULT 0,
    status        TEXT NOT NULL DEFAULT 'planned',
    integrity     TEXT,
    priority      TEXT,
    gated         TEXT,
    source_url    TEXT,
    archived_at   TEXT,
    last_checked  TEXT,
    notes         TEXT,
    UNIQUE(repo_id, revision)
);
CREATE TABLE IF NOT EXISTS files (
    model_id        INTEGER NOT NULL REFERENCES models(id) ON DELETE CASCADE,
    path            TEXT NOT NULL,
    size_bytes      INTEGER,
    sha256          TEXT,
    expected_sha256 TEXT,
    status          TEXT,
    PRIMARY KEY (model_id, path)
);
CREATE TABLE IF NOT EXISTS events (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    ts        TEXT NOT NULL,
    repo_id   TEXT,
    kind      TEXT NOT NULL,
    message   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS model_links (
    variant_repo  TEXT PRIMARY KEY,
    original_repo TEXT,
    group_id      TEXT NOT NULL,
    role          TEXT NOT NULL,
    family        TEXT,
    linked_at     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_models_repo ON models(repo_id);
CREATE INDEX IF NOT EXISTS idx_models_category ON models(category);
"""

# planned     : in the catalog, not downloaded
# registered  : files present, registered without a fresh SHA256 pass (run `verify`)
# downloading : transfer in progress (or interrupted — re-run archive to resume)
# complete    : all files verified
STATUSES = ("planned", "registered", "downloading", "complete", "failed", "corrupted", "unavailable")
SORTABLE = {"repo_id", "category", "size_bytes", "archived_at", "status", "priority", "family"}


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass
class ModelRecord:
    repo_id: str
    revision: str
    category: str
    family: str
    path: str
    license: str | None = None
    pipeline_tag: str | None = None
    library_name: str | None = None
    base_model: str | None = None
    parameters: int | None = None
    size_bytes: int = 0
    file_count: int = 0
    status: str = "planned"
    integrity: str | None = None
    priority: str | None = None
    gated: str | None = None
    source_url: str | None = None
    archived_at: str | None = None
    last_checked: str | None = None
    notes: str | None = None
    id: int | None = field(default=None)


class ModelRegistry:
    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    # ----------------------------------------------------------------- write
    def upsert(self, record: ModelRecord) -> int:
        """Insert or update a model identified by (repo_id, revision)."""
        if record.status not in STATUSES:
            raise ValueError(f"Invalid status {record.status!r}")
        data = asdict(record)
        data.pop("id")
        cols = ", ".join(data)
        params = ", ".join(f":{k}" for k in data)
        updates = ", ".join(f"{k}=excluded.{k}" for k in data if k not in {"repo_id", "revision"})
        with self._connect() as conn:
            conn.execute(
                f"INSERT INTO models ({cols}) VALUES ({params}) ON CONFLICT(repo_id, revision) DO UPDATE SET {updates}",
                data,
            )
            row = conn.execute(
                "SELECT id FROM models WHERE repo_id=? AND revision=?", (record.repo_id, record.revision)
            ).fetchone()
        return int(row["id"])

    def set_files(self, model_id: int, checks: Sequence[FileCheck]) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM files WHERE model_id=?", (model_id,))
            conn.executemany(
                "INSERT INTO files VALUES (?, ?, ?, ?, ?, ?)",
                [(model_id, c.path, c.size, c.sha256, c.expected_sha256, c.status.value) for c in checks],
            )

    def update_status(self, model_id: int, status: str, integrity: str | None = None) -> None:
        if status not in STATUSES:
            raise ValueError(f"Invalid status {status!r}")
        with self._connect() as conn:
            conn.execute(
                "UPDATE models SET status=?, integrity=COALESCE(?, integrity), last_checked=? WHERE id=?",
                (status, integrity, now_iso(), model_id),
            )

    def update_fields(self, model_id: int, **fields: Any) -> None:
        allowed = set(ModelRecord.__dataclass_fields__) - {"id", "repo_id", "revision"}
        unknown = set(fields) - allowed
        if unknown:
            raise ValueError(f"Unknown fields: {sorted(unknown)}")
        if not fields:
            return
        assignments = ", ".join(f"{k}=?" for k in fields)
        with self._connect() as conn:
            conn.execute(f"UPDATE models SET {assignments} WHERE id=?", (*fields.values(), model_id))

    def log_event(self, kind: str, message: str, repo_id: str | None = None) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO events (ts, repo_id, kind, message) VALUES (?, ?, ?, ?)",
                (now_iso(), repo_id, kind, message),
            )

    def link_variant(self, variant_repo: str, original_repo: str | None, group_id: str, role: str, family: str) -> None:
        """Record that ``variant_repo`` (abliterated / quantized) derives from ``original_repo``."""
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO model_links VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(variant_repo) DO UPDATE SET "
                "original_repo=excluded.original_repo, group_id=excluded.group_id, role=excluded.role, "
                "family=excluded.family",
                (variant_repo, original_repo, group_id, role, family, now_iso()),
            )

    # ------------------------------------------------------------------ read
    def links(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM model_links ORDER BY group_id, role").fetchall()
        return [dict(r) for r in rows]

    def get(self, model_id: int) -> ModelRecord | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM models WHERE id=?", (model_id,)).fetchone()
        return ModelRecord(**dict(row)) if row else None

    def find(self, repo_id: str, revision: str | None = None) -> list[ModelRecord]:
        sql, args = "SELECT * FROM models WHERE repo_id=?", [repo_id]
        if revision:
            sql += " AND revision=?"
            args.append(revision)
        with self._connect() as conn:
            rows = conn.execute(sql + " ORDER BY archived_at DESC", args).fetchall()
        return [ModelRecord(**dict(r)) for r in rows]

    def files(self, model_id: int) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM files WHERE model_id=? ORDER BY path", (model_id,)).fetchall()
        return [dict(r) for r in rows]

    def search(
        self,
        text: str = "",
        category: str | None = None,
        status: str | None = None,
        sort_by: str = "archived_at",
        descending: bool = True,
    ) -> list[ModelRecord]:
        if sort_by not in SORTABLE:
            raise ValueError(f"Cannot sort by {sort_by!r}")
        clauses, args = [], []
        if text:
            clauses.append("(repo_id LIKE ? OR family LIKE ? OR notes LIKE ? OR license LIKE ?)")
            args += [f"%{text}%"] * 4
        if category:
            clauses.append("category=?")
            args.append(category)
        if status:
            clauses.append("status=?")
            args.append(status)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        order = "DESC" if descending else "ASC"
        with self._connect() as conn:
            rows = conn.execute(f"SELECT * FROM models {where} ORDER BY {sort_by} {order}", args).fetchall()
        return [ModelRecord(**dict(r)) for r in rows]

    def events(self, limit: int = 200) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def stats(self) -> dict[str, Any]:
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) n, COALESCE(SUM(size_bytes),0) s FROM models").fetchone()
            by_cat = conn.execute(
                "SELECT category, COUNT(*) n, COALESCE(SUM(size_bytes),0) s FROM models GROUP BY category"
            ).fetchall()
            by_status = conn.execute("SELECT status, COUNT(*) n FROM models GROUP BY status").fetchall()
        return {
            "count": total["n"],
            "total_bytes": total["s"],
            "by_category": {r["category"]: {"count": r["n"], "bytes": r["s"]} for r in by_cat},
            "by_status": {r["status"]: r["n"] for r in by_status},
        }

    # ---------------------------------------------------------------- export
    def dataframe(self) -> pd.DataFrame:
        with self._connect() as conn:
            return pd.read_sql_query("SELECT * FROM models ORDER BY category, repo_id", conn)

    def files_dataframe(self) -> pd.DataFrame:
        with self._connect() as conn:
            return pd.read_sql_query(
                "SELECT m.repo_id, m.revision, f.* FROM files f JOIN models m ON m.id=f.model_id", conn
            )

    def export(self, out_dir: Path, stem: str = "registry") -> dict[str, Path]:
        """Export to CSV, Excel (models + files sheets) and JSON."""
        out_dir.mkdir(parents=True, exist_ok=True)
        models, files = self.dataframe(), self.files_dataframe()
        paths = {
            "csv": out_dir / f"{stem}.csv",
            "xlsx": out_dir / f"{stem}.xlsx",
            "json": out_dir / f"{stem}.json",
        }
        models.to_csv(paths["csv"], index=False)
        with pd.ExcelWriter(paths["xlsx"], engine="openpyxl") as writer:
            models.to_excel(writer, sheet_name="models", index=False)
            files.to_excel(writer, sheet_name="files", index=False)
        payload = {"exported_at": now_iso(), "models": models.to_dict(orient="records")}
        paths["json"].write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
        return paths
