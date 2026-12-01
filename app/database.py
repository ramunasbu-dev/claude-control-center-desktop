from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class TaskStore:
    def __init__(self, path: str) -> None:
        self.path = path
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=30.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY,
                    batch_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    worker TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    started_at TEXT,
                    completed_at TEXT,
                    result_json TEXT,
                    error_text TEXT,
                    cancel_requested INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_tasks_status_created "
                "ON tasks(status, created_at)"
            )

    def create_tasks(
        self, title: str, prompt: str, workers: Iterable[str]
    ) -> list[dict[str, Any]]:
        batch_id = str(uuid.uuid4())
        created_at = utc_now()
        rows: list[tuple[Any, ...]] = []
        for worker in workers:
            rows.append(
                (
                    str(uuid.uuid4()),
                    batch_id,
                    title,
                    prompt,
                    worker,
                    "queued",
                    created_at,
                )
            )
        with self._connect() as connection:
            connection.executemany(
                """
                INSERT INTO tasks (
                    id, batch_id, title, prompt, worker, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
        return [self.get(row[0]) for row in rows]

    def get(self, task_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
        return self._serialize(row) if row else None

    def list(
        self, status: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 200))
        with self._connect() as connection:
            if status:
                rows = connection.execute(
                    "SELECT * FROM tasks WHERE status = ? "
                    "ORDER BY created_at DESC LIMIT ?",
                    (status, limit),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT * FROM tasks ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [self._serialize(row) for row in rows]

    def counts(self) -> dict[str, int]:
        counts = {name: 0 for name in ("queued", "running", "completed", "failed", "cancelled")}
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT status, COUNT(*) AS count FROM tasks GROUP BY status"
            ).fetchall()
        for row in rows:
            counts[row["status"]] = row["count"]
        counts["total"] = sum(counts.values())
        return counts

    def claim_next(self) -> dict[str, Any] | None:
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT id FROM tasks WHERE status = 'queued' "
                "AND cancel_requested = 0 ORDER BY created_at ASC LIMIT 1"
            ).fetchone()
            if not row:
                connection.commit()
                return None
            started_at = utc_now()
            connection.execute(
                "UPDATE tasks SET status = 'running', started_at = ? WHERE id = ?",
                (started_at, row["id"]),
            )
            connection.commit()
        return self.get(row["id"])

    def complete(self, task_id: str, result: dict[str, Any]) -> None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT cancel_requested FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
            if not row:
                return
            if row["cancel_requested"]:
                connection.execute(
                    "UPDATE tasks SET status = 'cancelled', completed_at = ? WHERE id = ?",
                    (utc_now(), task_id),
                )
            else:
                connection.execute(
                    """
                    UPDATE tasks
                    SET status = 'completed', completed_at = ?, result_json = ?,
                        error_text = NULL
                    WHERE id = ?
                    """,
                    (utc_now(), json.dumps(result, ensure_ascii=False), task_id),
                )

    def fail(self, task_id: str, error: str) -> None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT cancel_requested FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
            if not row:
                return
            status = "cancelled" if row["cancel_requested"] else "failed"
            connection.execute(
                "UPDATE tasks SET status = ?, completed_at = ?, error_text = ? "
                "WHERE id = ?",
                (status, utc_now(), error[:4000], task_id),
            )

    def request_cancel(self, task_id: str) -> bool:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT status FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
            if not row:
                return False
            if row["status"] == "queued":
                connection.execute(
                    "UPDATE tasks SET status = 'cancelled', cancel_requested = 1, "
                    "completed_at = ? WHERE id = ?",
                    (utc_now(), task_id),
                )
            elif row["status"] == "running":
                connection.execute(
                    "UPDATE tasks SET cancel_requested = 1 WHERE id = ?", (task_id,)
                )
            return True

    def reset_interrupted(self) -> int:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE tasks
                SET status = 'queued', started_at = NULL,
                    error_text = 'Execution resumed after service restart'
                WHERE status = 'running' AND cancel_requested = 0
                """
            )
            connection.execute(
                "UPDATE tasks SET status = 'cancelled', completed_at = ? "
                "WHERE status = 'running' AND cancel_requested = 1",
                (utc_now(),),
            )
            return cursor.rowcount

    @staticmethod
    def _serialize(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        result_json = item.pop("result_json", None)
        item["result"] = json.loads(result_json) if result_json else None
        item["cancel_requested"] = bool(item["cancel_requested"])
        return item
