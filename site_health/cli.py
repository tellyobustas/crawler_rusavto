from __future__ import annotations

import argparse
import json
from pathlib import Path

from site_health.config import Settings
from site_health.db import Database
from site_health.logging_setup import configure_logging


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m site_health", description="Site health monitor")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("init-db", help="Initialize SQLite database")
    subparsers.add_parser("run", help="Run site health check")

    list_runs_parser = subparsers.add_parser("list-runs", help="List recent runs")
    list_runs_parser.add_argument("--limit", type=int, default=20, help="Number of runs to display")

    subparsers.add_parser("show-config", help="Print active configuration")
    subparsers.add_parser("print-last-report", help="Print the last generated report")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    settings = Settings.load()
    configure_logging(settings)
    database = Database(settings.database_path)

    if args.command == "init-db":
        database.init_db()
        print(f"Database initialized at {settings.database_path}")
        return 0

    if args.command == "run":
        from site_health.runner import run_health_check_sync

        report_path = run_health_check_sync(settings)
        print(f"Report written to {report_path}")
        return 0

    if args.command == "list-runs":
        database.init_db()
        rows = database.list_runs(limit=args.limit)
        if not rows:
            print("No runs found.")
            return 0
        print("id | started_at | status | total | ok | errors | report_path")
        for row in rows:
            print(
                f"{row.id} | {row.started_at} | {row.status} | "
                f"{row.pages_total} | {row.pages_ok} | {row.pages_errors} | {row.report_path or '-'}"
            )
        return 0

    if args.command == "show-config":
        print(json.dumps(settings.as_public_dict(), ensure_ascii=False, indent=2, sort_keys=True))
        return 0

    if args.command == "print-last-report":
        database.init_db()
        report_path = database.get_last_report_path()
        if report_path is None:
            print("No reports found.")
            return 0
        print(Path(report_path).read_text(encoding="utf-8"))
        return 0

    parser.error(f"Unsupported command: {args.command}")
    return 2
