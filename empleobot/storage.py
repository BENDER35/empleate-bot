"""Persistencia SQLite de candidaturas con idempotencia por oferta."""

from __future__ import annotations

import json
import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .models import ApplicationResult, SessionSummary
from .paths import db_file, legacy_candidaturas_file

log = logging.getLogger("empleobot")

STATUS_LABELS = {
    "applied": "enviada",
    "simulated": "simulada",
    "already_applied": "ya_inscrita",
    "external": "externa",
    "failed": "error",
    "skipped": "omitida",
}


class Storage:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path).expanduser() if path else db_file()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.path.parent.chmod(0o700)
        except OSError:
            pass
        connection = sqlite3.connect(self.path, timeout=30.0)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA busy_timeout=30000")
            connection.execute("PRAGMA foreign_keys=ON")
            yield connection
            connection.commit()
        finally:
            connection.close()

    def initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS applications (
                    offer_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL DEFAULT '',
                    company TEXT NOT NULL DEFAULT '',
                    url TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'applied',
                    note TEXT NOT NULL DEFAULT '',
                    applied_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_applications_applied_at
                    ON applications(applied_at);
                CREATE INDEX IF NOT EXISTS idx_applications_status
                    ON applications(status);
                CREATE TABLE IF NOT EXISTS runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    status TEXT NOT NULL DEFAULT 'running',
                    dry_run INTEGER NOT NULL DEFAULT 0,
                    considered INTEGER NOT NULL DEFAULT 0,
                    applied INTEGER NOT NULL DEFAULT 0,
                    skipped INTEGER NOT NULL DEFAULT 0,
                    simulated INTEGER NOT NULL DEFAULT 0,
                    errors INTEGER NOT NULL DEFAULT 0,
                    message TEXT NOT NULL DEFAULT ''
                );
                """
            )
        self.migrate_legacy()

    # ── Candidaturas ────────────────────────────────────────────────────────

    def has_applied(self, offer_id: str) -> bool:
        if not offer_id:
            return False
        with self._connect() as connection:
            row = connection.execute(
                "SELECT 1 FROM applications WHERE offer_id = ? AND status = 'applied'",
                (offer_id,),
            ).fetchone()
        return row is not None

    def get(self, offer_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM applications WHERE offer_id = ?", (offer_id,)
            ).fetchone()
        return dict(row) if row else None

    def record(self, result: ApplicationResult | dict[str, Any]) -> dict[str, Any]:
        data = result.as_dict() if isinstance(result, ApplicationResult) else dict(result)
        offer_id = str(data.get("offer_id") or data.get("id") or "").strip()
        if not offer_id:
            raise ValueError("La candidatura necesita un offer_id.")
        applied_at = str(data.get("applied_at") or data.get("fecha") or "")
        if not applied_at:
            applied_at = datetime.now().isoformat(timespec="seconds")
        payload = (
            offer_id,
            str(data.get("title") or data.get("titulo") or ""),
            str(data.get("company") or data.get("empresa") or ""),
            str(data.get("url") or ""),
            str(data.get("status") or "applied"),
            str(data.get("note") or ""),
            applied_at,
        )
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO applications
                    (offer_id, title, company, url, status, note, applied_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(offer_id) DO UPDATE SET
                    title = excluded.title,
                    company = excluded.company,
                    url = excluded.url,
                    status = excluded.status,
                    note = excluded.note,
                    applied_at = excluded.applied_at
                """,
                payload,
            )
        record = self.get(offer_id) or {}
        log.debug("Candidatura registrada: %s (%s)", offer_id, record.get("status"))
        return record

    def list_applications(
        self, limit: int | None = None, *, newest_first: bool = False
    ) -> list[dict[str, Any]]:
        order = "DESC" if newest_first else "ASC"
        sql = f"SELECT * FROM applications ORDER BY applied_at {order}, rowid {order}"
        params: tuple[Any, ...] = ()
        if limit is not None:
            sql += " LIMIT ?"
            params = (int(limit),)
        with self._connect() as connection:
            rows = connection.execute(sql, params).fetchall()
        return [self._to_legacy(dict(row)) for row in rows]

    @staticmethod
    def _to_legacy(row: dict[str, Any]) -> dict[str, Any]:
        status = row.get("status", "applied")
        return {
            "id": row.get("offer_id", ""),
            "titulo": row.get("title", ""),
            "empresa": row.get("company", ""),
            "fecha": row.get("applied_at", ""),
            "url": row.get("url", ""),
            "estado": STATUS_LABELS.get(status, status),
            "status": status,
            "nota": row.get("note", ""),
        }

    def clear(self) -> None:
        with self._connect() as connection:
            connection.execute("DELETE FROM applications")

    def stats(self) -> dict[str, Any]:
        today = datetime.now().date().isoformat()
        with self._connect() as connection:
            by_status = {
                row["status"]: row["total"]
                for row in connection.execute(
                    "SELECT status, COUNT(*) AS total FROM applications GROUP BY status"
                )
            }
            today_total = connection.execute(
                "SELECT COUNT(*) FROM applications WHERE substr(applied_at, 1, 10) = ? AND status = 'applied'",
                (today,),
            ).fetchone()[0]
        return {
            "total": sum(by_status.values()),
            "applied": by_status.get("applied", 0),
            "today": today_total,
            "by_status": by_status,
        }

    # ── Ejecuciones ─────────────────────────────────────────────────────────

    def start_run(self, *, dry_run: bool = False) -> int:
        with self._connect() as connection:
            cursor = connection.execute(
                "INSERT INTO runs (started_at, status, dry_run) VALUES (?, 'running', ?)",
                (datetime.now().isoformat(timespec="seconds"), int(bool(dry_run))),
            )
            return int(cursor.lastrowid)

    def finish_run(
        self, run_id: int, summary: SessionSummary, *, status: str = "done"
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE runs SET
                    finished_at = ?, status = ?, considered = ?, applied = ?,
                    skipped = ?, simulated = ?, errors = ?, message = ?
                WHERE id = ?
                """,
                (
                    summary.finished_at or datetime.now().isoformat(timespec="seconds"),
                    status,
                    summary.considered,
                    summary.applied,
                    summary.skipped,
                    summary.simulated,
                    summary.errors,
                    summary.message,
                    run_id,
                ),
            )

    def recent_runs(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM runs ORDER BY id DESC LIMIT ?", (int(limit),)
            ).fetchall()
        return [dict(row) for row in rows]

    # ── Migración desde la versión 1 (candidaturas.json) ────────────────────

    def migrate_legacy(self) -> int:
        legacy = legacy_candidaturas_file()
        if not legacy.exists():
            return 0
        try:
            data = json.loads(legacy.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            log.warning("No se pudo migrar %s", legacy)
            return 0
        if not isinstance(data, list):
            return 0
        imported = 0
        with self._connect() as connection:
            for item in data:
                if not isinstance(item, dict):
                    continue
                offer_id = str(item.get("id") or item.get("offer_id") or "").strip()
                if not offer_id:
                    continue
                cursor = connection.execute(
                    """
                    INSERT OR IGNORE INTO applications
                        (offer_id, title, company, url, status, note, applied_at)
                    VALUES (?, ?, ?, ?, 'applied', ?, ?)
                    """,
                    (
                        offer_id,
                        str(item.get("titulo") or item.get("title") or ""),
                        str(item.get("empresa") or item.get("company") or ""),
                        str(item.get("url") or ""),
                        "migrada desde candidaturas.json",
                        str(item.get("fecha") or item.get("applied_at") or datetime.now().isoformat(timespec="seconds")),
                    ),
                )
                imported += cursor.rowcount
        if imported:
            log.info("Migradas %s candidaturas desde %s", imported, legacy.name)
        return imported


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
