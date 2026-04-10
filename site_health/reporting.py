from __future__ import annotations

from datetime import datetime
from pathlib import Path

from site_health.models import DiffChangeType, DiffEntry, DiffSummary, PageCheckResult


def write_report(
    reports_dir: Path,
    domain: str,
    started_at: str,
    pages_total: int,
    pages_errors: int,
    results: list[PageCheckResult],
    diffs: list[DiffEntry],
    diff_summary: DiffSummary,
) -> Path:
    timestamp = datetime.fromisoformat(started_at)
    report_dir = reports_dir / timestamp.strftime("%Y-%m-%d_%H-%M-%S")
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / "report.txt"
    report_path.write_text(
        build_report_text(
            domain=domain,
            started_at=started_at,
            pages_total=pages_total,
            pages_errors=pages_errors,
            results=results,
            diffs=diffs,
            diff_summary=diff_summary,
        ),
        encoding="utf-8",
    )
    return report_path


def build_report_text(
    domain: str,
    started_at: str,
    pages_total: int,
    pages_errors: int,
    results: list[PageCheckResult],
    diffs: list[DiffEntry],
    diff_summary: DiffSummary,
) -> str:
    new_errors = [diff for diff in diffs if diff.change_type is DiffChangeType.NEW_ERROR]
    still_broken = [diff for diff in diffs if diff.change_type is DiffChangeType.STILL_BROKEN]
    fixed = [diff for diff in diffs if diff.change_type is DiffChangeType.FIXED]
    slow_pages = [result for result in results if result.is_slow]
    non_html_pages = [
        result
        for result in results
        if result.is_soft_issue and result.error_type == "bad_content_type"
    ]

    lines = [
        f"Domains: {domain}",
        f"Run started at: {started_at}",
        f"Pages checked: {pages_total}",
        f"Errors: {pages_errors}",
        f"New errors: {diff_summary.new_errors}",
        f"Fixed since last run: {diff_summary.fixed}",
        f"Still broken: {diff_summary.still_broken}",
        "",
        "1) New errors",
        *_format_diff_lines(new_errors),
        "",
        "2) Still broken",
        *_format_diff_lines(still_broken),
        "",
        "3) Fixed since last run",
        *_format_diff_lines(fixed),
        "",
        "4) Slow pages",
        *_format_slow_page_lines(slow_pages),
        "",
        "5) Non-HTML responses for sitemap URLs",
        *_format_non_html_lines(non_html_pages),
        "",
    ]
    return "\n".join(lines)


def _format_diff_lines(diffs: list[DiffEntry]) -> list[str]:
    if not diffs:
        return ["- none"]

    lines: list[str] = []
    for diff in diffs:
        status_or_error = diff.details.get("current_status_code") or diff.details.get("current_error_type") or "n/a"
        description = diff.details.get("current_error_message") or "No extra details"
        lines.append(f"- URL: {diff.url}")
        lines.append(f"  Status/Error: {status_or_error}")
        lines.append(f"  Description: {description}")
    return lines


def _format_slow_page_lines(results: list[PageCheckResult]) -> list[str]:
    if not results:
        return ["- none"]

    lines: list[str] = []
    for result in results:
        lines.append(f"- URL: {result.url}")
        lines.append(f"  Response time: {result.response_time_ms} ms")
        lines.append(f"  Status code: {result.status_code or 'n/a'}")
    return lines


def _format_non_html_lines(results: list[PageCheckResult]) -> list[str]:
    if not results:
        return ["- none"]

    lines: list[str] = []
    for result in results:
        lines.append(f"- URL: {result.url}")
        lines.append(f"  Content-Type: {result.content_type or 'missing'}")
        lines.append(f"  Status code: {result.status_code or 'n/a'}")
    return lines
