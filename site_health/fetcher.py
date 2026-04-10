from __future__ import annotations

import asyncio
import logging
import ssl
import time
from typing import Any
from urllib.parse import urljoin

import httpx

from site_health.config import Settings
from site_health.models import ErrorType, FetchResult
from site_health.sitemap import normalize_url

logger = logging.getLogger(__name__)


class HttpFetcher:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> "HttpFetcher":
        timeout = httpx.Timeout(self.settings.request_timeout_seconds)
        limits = httpx.Limits(max_connections=self.settings.max_concurrency * 2, max_keepalive_connections=20)
        self._client = httpx.AsyncClient(
            headers={"User-Agent": self.settings.user_agent},
            timeout=timeout,
            follow_redirects=False,
            max_redirects=self.settings.max_redirects,
            verify=self.settings.verify_ssl,
            limits=limits,
        )
        return self

    async def __aexit__(self, *_args: Any) -> None:
        if self._client is not None:
            await self._client.aclose()

    async def fetch_text(self, url: str) -> str:
        response = await self._request_with_retries("GET", url, follow_redirects=True)
        response.raise_for_status()
        return response.text

    async def fetch_page(self, url: str) -> FetchResult:
        current_url = normalize_url(url)
        redirect_chain = [current_url]
        redirect_count = 0
        total_elapsed_ms = 0

        while True:
            started = time.perf_counter()
            try:
                response = await self._request_with_retries("GET", current_url)
            except httpx.HTTPError as exc:
                elapsed_ms = int((time.perf_counter() - started) * 1000)
                total_elapsed_ms += elapsed_ms
                error_type = self._classify_exception(exc)
                return FetchResult(
                    url=url,
                    final_url=current_url,
                    status_code=None,
                    response_time_ms=total_elapsed_ms or None,
                    content_type=None,
                    content_length=None,
                    redirect_count=redirect_count,
                    redirect_chain=redirect_chain,
                    error_type=error_type.value,
                    error_message=str(exc),
                )

            total_elapsed_ms += int((time.perf_counter() - started) * 1000)

            if self._is_redirect(response):
                location = response.headers.get("Location")
                if not location:
                    break

                next_url = normalize_url(urljoin(str(response.request.url), location))
                redirect_chain.append(next_url)
                redirect_count += 1
                if redirect_count > self.settings.max_redirects:
                    return FetchResult(
                        url=url,
                        final_url=next_url,
                        status_code=response.status_code,
                        response_time_ms=total_elapsed_ms or None,
                        content_type=response.headers.get("Content-Type"),
                        content_length=self._content_length(response),
                        redirect_count=redirect_count,
                        redirect_chain=redirect_chain,
                        error_type=ErrorType.REDIRECT_CHAIN_TOO_LONG.value,
                        error_message=(
                            f"Redirect chain exceeded max redirects ({self.settings.max_redirects})"
                        ),
                    )

                current_url = next_url
                continue

            return FetchResult(
                url=url,
                final_url=str(response.url),
                status_code=response.status_code,
                response_time_ms=total_elapsed_ms or None,
                content_type=response.headers.get("Content-Type"),
                content_length=self._content_length(response),
                redirect_count=redirect_count,
                redirect_chain=redirect_chain,
                error_type=self._status_error_type(response.status_code),
                error_message=(
                    f"HTTP {response.status_code} response"
                    if response.status_code >= 400
                    else None
                ),
            )

        return FetchResult(
            url=url,
            final_url=current_url,
            status_code=None,
            response_time_ms=total_elapsed_ms or None,
            content_type=None,
            content_length=None,
            redirect_count=redirect_count,
            redirect_chain=redirect_chain,
            error_type=ErrorType.NETWORK_ERROR.value,
            error_message="Unexpected redirect handling state",
        )

    async def _request_with_retries(
        self,
        method: str,
        url: str,
        *,
        follow_redirects: bool = False,
    ) -> httpx.Response:
        last_exception: httpx.HTTPError | None = None

        for attempt in range(self.settings.max_retries + 1):
            try:
                response = await self._request(method, url, follow_redirects=follow_redirects)
            except httpx.HTTPError as exc:
                last_exception = exc
                if attempt >= self.settings.max_retries or not self._should_retry_exception(exc):
                    raise
                await asyncio.sleep(self._backoff_seconds(attempt))
                continue

            if response.status_code >= 500 and attempt < self.settings.max_retries:
                await asyncio.sleep(self._backoff_seconds(attempt))
                continue
            return response

        if last_exception is not None:  # pragma: no cover - defensive branch
            raise last_exception
        raise RuntimeError("Retry loop exited without a response or exception")

    async def _request(self, method: str, url: str, *, follow_redirects: bool = False) -> httpx.Response:
        if self._client is None:
            raise RuntimeError("HttpFetcher must be used inside an async context manager")
        return await self._client.request(method, url, follow_redirects=follow_redirects)

    @staticmethod
    def _is_redirect(response: httpx.Response) -> bool:
        return response.status_code in {301, 302, 303, 307, 308}

    @staticmethod
    def _content_length(response: httpx.Response) -> int | None:
        header_value = response.headers.get("Content-Length")
        if header_value and header_value.isdigit():
            return int(header_value)
        if response.content:
            return len(response.content)
        return None

    @staticmethod
    def _status_error_type(status_code: int | None) -> str | None:
        if status_code is None:
            return None
        if 400 <= status_code <= 499:
            return ErrorType.HTTP_4XX.value
        if status_code >= 500:
            return ErrorType.HTTP_5XX.value
        return None

    def _should_retry_exception(self, exc: httpx.HTTPError) -> bool:
        error_type = self._classify_exception(exc)
        return error_type in {ErrorType.TIMEOUT, ErrorType.NETWORK_ERROR}

    @staticmethod
    def _classify_exception(exc: httpx.HTTPError) -> ErrorType:
        if isinstance(exc, httpx.TimeoutException):
            return ErrorType.TIMEOUT
        if HttpFetcher._has_ssl_cause(exc):
            return ErrorType.SSL_ERROR
        if isinstance(exc, httpx.NetworkError):
            return ErrorType.NETWORK_ERROR
        return ErrorType.NETWORK_ERROR

    @staticmethod
    def _has_ssl_cause(exc: BaseException) -> bool:
        current: BaseException | None = exc
        while current is not None:
            if isinstance(current, ssl.SSLError):
                return True
            current = current.__cause__ or current.__context__
        return False

    @staticmethod
    def _backoff_seconds(attempt: int) -> float:
        return 0.5 * (attempt + 1)
