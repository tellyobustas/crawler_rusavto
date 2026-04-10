from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone

from site_health.config import Settings
from site_health.db import Database
from site_health.diffing import build_run_diffs, summarize_diffs
from site_health.fetcher import HttpFetcher
from site_health.metadata_sync import refresh_metadata
from site_health.models import PageCheckResult, RunStatus
from site_health.page_checker import PageChecker
from site_health.reporting import write_report
from site_health.robots import RobotsRegistry
from site_health.sitemap import SitemapLoader

logger = logging.getLogger(__name__)


class ProgressReporter:
    def __init__(self) -> None:
        self.last_percent: int | None = None

    def update(self, percent: int, message: str) -> None:
        bounded = max(0, min(percent, 100))
        if bounded == self.last_percent:
            return
        self.last_percent = bounded
        text = f"[{bounded:3d}%] {message}"
        logger.info(text)


async def run_health_check(settings: Settings) -> str:
    database = Database(settings.database_path)
    database.init_db()

    progress = ProgressReporter()
    progress.update(0, "Starting site health check")

    run_id: int | None = None
    report_path: str | None = None
    started_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()

    try:
        async with HttpFetcher(settings) as fetcher:
            progress.update(5, "Refreshing robots.txt and sitemap.xml")
            metadata = await refresh_metadata(settings, fetcher.fetch_text)

            progress.update(12, "Parsing robots.txt")
            robots_registry = RobotsRegistry.from_texts(
                {item.host: item.text for item in metadata.robots_files}
            )

            progress.update(18, "Collecting URLs from sitemap")
            sitemap_loader = SitemapLoader(
                settings=settings,
                fetch_text=fetcher.fetch_text,
                root_sitemap_texts=metadata.root_sitemap_texts(),
            )
            urls = await sitemap_loader.collect_urls()

            if settings.respect_robots:
                progress.update(30, "Filtering URLs by robots.txt")
                urls = [url for url in urls if robots_registry.can_fetch(settings.user_agent, url)]
            else:
                progress.update(30, "Skipping robots.txt filtering")

            if not urls:
                raise RuntimeError(
                    "No URLs left to check after sitemap parsing and filters. "
                    "Check BASE_DOMAIN, ALLOWED_DOMAINS, robots.txt, allowlist, and denylist."
                )

            progress.update(35, f"Preparing run for {len(urls)} URLs")
            run_id = database.create_run(started_at)

            page_checker = PageChecker(settings=settings, fetcher=fetcher)
            progress.update(40, "Checking pages")
            results = await page_checker.check_many(
                urls,
                progress_callback=lambda completed, total: progress.update(
                    40 + int((completed / total) * 55) if total else 95,
                    f"Checking pages {completed}/{total}",
                ),
            )

        progress.update(96, "Saving results and building diff")
        database.insert_page_checks(run_id, results)
        previous_run = database.get_previous_completed_run(run_id)
        previous_results = _rows_to_results(database.get_run_page_checks(previous_run.id)) if previous_run else None
        diffs = build_run_diffs(results, previous_results=previous_results)
        diff_summary = summarize_diffs(diffs)
        database.insert_run_diffs(run_id, diffs)

        pages_total = len(results)
        pages_errors = sum(1 for result in results if result.is_error)
        pages_ok = pages_total - pages_errors

        progress.update(98, "Writing report")
        generated_report = write_report(
            reports_dir=settings.reports_dir,
            domain=settings.report_domains_label(),
            started_at=started_at,
            pages_total=pages_total,
            pages_errors=pages_errors,
            results=results,
            diffs=diffs,
            diff_summary=diff_summary,
        )
        report_path = str(generated_report)

        finished_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        database.finish_run(
            run_id=run_id,
            finished_at=finished_at,
            status=RunStatus.COMPLETED,
            pages_total=pages_total,
            pages_ok=pages_ok,
            pages_errors=pages_errors,
            report_path=report_path,
        )

        progress.update(
            100,
            (
                f"Done: checked {pages_total} pages, "
                f"errors={pages_errors}, new={diff_summary.new_errors}, fixed={diff_summary.fixed}"
            ),
        )
        return report_path

    except Exception:
        logger.exception("Run failed")
        if run_id is not None:
            finished_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
            database.finish_run(
                run_id=run_id,
                finished_at=finished_at,
                status=RunStatus.FAILED,
                pages_total=0,
                pages_ok=0,
                pages_errors=0,
                report_path=report_path,
            )
        raise


def _rows_to_results(rows) -> list[PageCheckResult]:
    results: list[PageCheckResult] = []
    for row in rows:
        results.append(
            PageCheckResult(
                url=row["url"],
                final_url=row["final_url"],
                status_code=row["status_code"],
                response_time_ms=row["response_time_ms"],
                content_type=row["content_type"],
                content_length=row["content_length"],
                redirect_count=row["redirect_count"],
                redirect_chain=json.loads(row["redirect_chain_json"]),
                is_error=bool(row["is_error"]),
                is_soft_issue=bool(row["is_soft_issue"]),
                is_slow=bool(row["is_slow"]),
                error_type=row["error_type"],
                error_message=row["error_message"],
            )
        )
    return results


def run_health_check_sync(settings: Settings) -> str:
    return asyncio.run(run_health_check(settings))
