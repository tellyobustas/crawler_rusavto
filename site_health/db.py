from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Iterable

from site_health.models import DiffEntry, PageCheckResult, RunRecord, RunStatus


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        return connection

    def init_db(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    status TEXT NOT NULL,
                    pages_total INTEGER NOT NULL DEFAULT 0,
                    pages_ok INTEGER NOT NULL DEFAULT 0,
                    pages_errors INTEGER NOT NULL DEFAULT 0,
                    report_path TEXT
                );

                CREATE TABLE IF NOT EXISTS page_checks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id INTEGER NOT NULL,
                    url TEXT NOT NULL,
                    final_url TEXT,
                    status_code INTEGER,
                    response_time_ms INTEGER,
                    content_type TEXT,
                    content_length INTEGER,
                    redirect_count INTEGER NOT NULL DEFAULT 0,
                    redirect_chain_json TEXT NOT NULL,
                    is_error INTEGER NOT NULL DEFAULT 0,
                    is_soft_issue INTEGER NOT NULL DEFAULT 0,
                    is_slow INTEGER NOT NULL DEFAULT 0,
                    error_type TEXT,
                    error_message TEXT,
                    FOREIGN KEY (run_id) REFERENCES runs(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_page_checks_run_id ON page_checks(run_id);
                CREATE INDEX IF NOT EXISTS idx_page_checks_run_url ON page_checks(run_id, url);
                CREATE INDEX IF NOT EXISTS idx_page_checks_run_error ON page_checks(run_id, is_error);

                CREATE TABLE IF NOT EXISTS run_diffs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id INTEGER NOT NULL,
                    change_type TEXT NOT NULL,
                    url TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    FOREIGN KEY (run_id) REFERENCES runs(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_run_diffs_run_id ON run_diffs(run_id);
                CREATE INDEX IF NOT EXISTS idx_run_diffs_change_type ON run_diffs(run_id, change_type);
                """
            )

    def create_run(self, started_at: str) -> int:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO runs (started_at, status, pages_total, pages_ok, pages_errors)
                VALUES (?, ?, 0, 0, 0)
                """,
                (started_at, RunStatus.RUNNING.value),
            )
            return int(cursor.lastrowid)

    def finish_run(
        self,
        run_id: int,
        finished_at: str,
        status: RunStatus,
        pages_total: int,
        pages_ok: int,
        pages_errors: int,
        report_path: str | None,
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE runs
                SET finished_at = ?, status = ?, pages_total = ?, pages_ok = ?, pages_errors = ?, report_path = ?
                WHERE id = ?
                """,
                (
                    finished_at,
                    status.value,
                    pages_total,
                    pages_ok,
                    pages_errors,
                    report_path,
                    run_id,
                ),
            )

    def insert_page_checks(self, run_id: int, results: Iterable[PageCheckResult]) -> None:
        payload = [result.to_db_tuple(run_id) for result in results]
        if not payload:
            return

        with self._connect() as connection:
            connection.executemany(
                """
                INSERT INTO page_checks (
                    run_id,
                    url,
                    final_url,
                    status_code,
                    response_time_ms,
                    content_type,
                    content_length,
                    redirect_count,
                    redirect_chain_json,
                    is_error,
                    is_soft_issue,
                    is_slow,
                    error_type,
                    error_message
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                payload,
            )

    def get_previous_completed_run(self, current_run_id: int) -> RunRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT id, started_at, finished_at, status, pages_total, pages_ok, pages_errors, report_path
                FROM runs
                WHERE id < ? AND status = ?
                ORDER BY id DESC
                LIMIT 1
                """,
                (current_run_id, RunStatus.COMPLETED.value),
            ).fetchone()
        return self._row_to_run_record(row) if row else None

    def get_run_page_checks(self, run_id: int) -> list[sqlite3.Row]:
        with self._connect() as connection:
            return list(
                connection.execute(
                    """
                    SELECT *
                    FROM page_checks
                    WHERE run_id = ?
                    ORDER BY url ASC
                    """,
                    (run_id,),
                ).fetchall()
            )

    def insert_run_diffs(self, run_id: int, diffs: Iterable[DiffEntry]) -> None:
        payload = [diff.to_db_tuple(run_id) for diff in diffs]
        if not payload:
            return

        with self._connect() as connection:
            connection.executemany(
                """
                INSERT INTO run_diffs (run_id, change_type, url, details_json)
                VALUES (?, ?, ?, ?)
                """,
                payload,
            )

    def list_runs(self, limit: int = 20) -> list[RunRecord]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, started_at, finished_at, status, pages_total, pages_ok, pages_errors, report_path
                FROM runs
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [self._row_to_run_record(row) for row in rows]

    def get_last_report_path(self) -> str | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT report_path
                FROM runs
                WHERE report_path IS NOT NULL
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
        return str(row["report_path"]) if row and row["report_path"] else None

    @staticmethod
    def _row_to_run_record(row: sqlite3.Row) -> RunRecord:
        return RunRecord(
            id=int(row["id"]),
            started_at=str(row["started_at"]),
            finished_at=str(row["finished_at"]) if row["finished_at"] is not None else None,
            status=str(row["status"]),
            pages_total=int(row["pages_total"]),
            pages_ok=int(row["pages_ok"]),
            pages_errors=int(row["pages_errors"]),
            report_path=str(row["report_path"]) if row["report_path"] is not None else None,
        )
