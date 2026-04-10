from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable

from site_health.config import Settings
from site_health.fetcher import HttpFetcher
from site_health.models import ErrorType, FetchResult, PageCheckResult

logger = logging.getLogger(__name__)


ProgressCallback = Callable[[int, int], None]


class PageChecker:
    def __init__(self, settings: Settings, fetcher: HttpFetcher) -> None:
        self.settings = settings
        self.fetcher = fetcher
        self.semaphore = asyncio.Semaphore(settings.max_concurrency)

    async def check_many(
        self,
        urls: list[str],
        progress_callback: ProgressCallback | None = None,
    ) -> list[PageCheckResult]:
        results: list[PageCheckResult | None] = [None] * len(urls)
        progress_lock = asyncio.Lock()
        completed = 0

        async def worker(index: int, url: str) -> None:
            nonlocal completed
            async with self.semaphore:
                results[index] = await self.check(url)
            async with progress_lock:
                completed += 1
                if progress_callback is not None:
                    progress_callback(completed, len(urls))

        await asyncio.gather(*(worker(index, url) for index, url in enumerate(urls)))
        return [result for result in results if result is not None]

    async def check(self, url: str) -> PageCheckResult:
        try:
            fetch_result = await self.fetcher.fetch_page(url)
        except Exception as exc:  # pragma: no cover - defensive fallback
            logger.exception("Unexpected failure while checking %s", url)
            return PageCheckResult(
                url=url,
                final_url=None,
                status_code=None,
                response_time_ms=None,
                content_type=None,
                content_length=None,
                redirect_count=0,
                redirect_chain=[url],
                is_error=True,
                error_type=ErrorType.NETWORK_ERROR.value,
                error_message=str(exc),
            )
        return self._classify(fetch_result)

    def _classify(self, fetch_result: FetchResult) -> PageCheckResult:
        is_error = bool(fetch_result.error_type)
        is_soft_issue = False
        is_slow = False
        error_type = fetch_result.error_type
        error_message = fetch_result.error_message

        content_type = fetch_result.content_type
        if not is_error and not self._is_html_response(content_type):
            is_soft_issue = True
            error_type = error_type or ErrorType.BAD_CONTENT_TYPE.value
            error_message = error_message or f"Unexpected content type: {content_type or 'missing'}"

        if (
            fetch_result.response_time_ms is not None
            and fetch_result.response_time_ms > self.settings.slow_response_threshold_ms
        ):
            is_soft_issue = True
            is_slow = True
            if error_message:
                error_message = (
                    f"{error_message}; response time {fetch_result.response_time_ms}ms exceeded "
                    f"{self.settings.slow_response_threshold_ms}ms"
                )
            elif not is_error:
                error_message = (
                    f"Response time {fetch_result.response_time_ms}ms exceeded "
                    f"{self.settings.slow_response_threshold_ms}ms"
                )

        return PageCheckResult(
            url=fetch_result.url,
            final_url=fetch_result.final_url,
            status_code=fetch_result.status_code,
            response_time_ms=fetch_result.response_time_ms,
            content_type=content_type,
            content_length=fetch_result.content_length,
            redirect_count=fetch_result.redirect_count,
            redirect_chain=fetch_result.redirect_chain,
            is_error=is_error,
            is_soft_issue=is_soft_issue,
            is_slow=is_slow,
            error_type=error_type,
            error_message=error_message,
        )

    @staticmethod
    def _is_html_response(content_type: str | None) -> bool:
        if not content_type:
            return False
        lowered = content_type.lower()
        return "text/html" in lowered or "application/xhtml+xml" in lowered
