from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class RunStatus(str, Enum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class ErrorType(str, Enum):
    TIMEOUT = "timeout"
    NETWORK_ERROR = "network_error"
    SSL_ERROR = "ssl_error"
    HTTP_4XX = "http_4xx"
    HTTP_5XX = "http_5xx"
    BAD_CONTENT_TYPE = "bad_content_type"
    REDIRECT_CHAIN_TOO_LONG = "redirect_chain_too_long"
    PARSE_ERROR = "parse_error"


class DiffChangeType(str, Enum):
    NEW_ERROR = "new_error"
    FIXED = "fixed"
    STILL_BROKEN = "still_broken"


@dataclass(slots=True)
class FetchResult:
    url: str
    final_url: str | None
    status_code: int | None
    response_time_ms: int | None
    content_type: str | None
    content_length: int | None
    redirect_count: int
    redirect_chain: list[str] = field(default_factory=list)
    error_type: str | None = None
    error_message: str | None = None


@dataclass(slots=True)
class PageCheckResult:
    url: str
    final_url: str | None
    status_code: int | None
    response_time_ms: int | None
    content_type: str | None
    content_length: int | None
    redirect_count: int
    redirect_chain: list[str] = field(default_factory=list)
    is_error: bool = False
    is_soft_issue: bool = False
    is_slow: bool = False
    error_type: str | None = None
    error_message: str | None = None

    def to_db_tuple(self, run_id: int) -> tuple[Any, ...]:
        import json

        return (
            run_id,
            self.url,
            self.final_url,
            self.status_code,
            self.response_time_ms,
            self.content_type,
            self.content_length,
            self.redirect_count,
            json.dumps(self.redirect_chain, ensure_ascii=False),
            int(self.is_error),
            int(self.is_soft_issue),
            int(self.is_slow),
            self.error_type,
            self.error_message,
        )


@dataclass(slots=True)
class DiffEntry:
    change_type: DiffChangeType
    url: str
    details: dict[str, Any]

    def to_db_tuple(self, run_id: int) -> tuple[Any, ...]:
        import json

        return (
            run_id,
            self.change_type.value,
            self.url,
            json.dumps(self.details, ensure_ascii=False, sort_keys=True),
        )


@dataclass(slots=True)
class DiffSummary:
    new_errors: int = 0
    fixed: int = 0
    still_broken: int = 0


@dataclass(slots=True)
class RunRecord:
    id: int
    started_at: str
    finished_at: str | None
    status: str
    pages_total: int
    pages_ok: int
    pages_errors: int
    report_path: str | None = None
