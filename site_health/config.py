from __future__ import annotations

import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - graceful fallback when deps are absent
    def load_dotenv(*_args: Any, **_kwargs: Any) -> bool:
        return False


TRUE_VALUES = {"1", "true", "yes", "on"}
FALSE_VALUES = {"0", "false", "no", "off"}


def _parse_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    value = raw.strip().lower()
    if value in TRUE_VALUES:
        return True
    if value in FALSE_VALUES:
        return False
    raise ValueError(f"Invalid boolean value for {name}: {raw!r}")


def _parse_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    return int(raw) if raw is not None else default


def _parse_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    return float(raw) if raw is not None else default


def _parse_path(name: str, default: str) -> Path:
    raw = os.getenv(name, default)
    return Path(raw).expanduser()


def _parse_csv(name: str) -> list[str]:
    raw = os.getenv(name, "")
    if not raw.strip():
        return []
    return [item.strip().lower() for item in raw.split(",") if item.strip()]


def _parse_csv_urls(name: str) -> list[str]:
    raw = os.getenv(name, "")
    if not raw.strip():
        return []
    return [item.strip() for item in raw.split(",") if item.strip()]


@dataclass(slots=True)
class Settings:
    base_domain: str
    allowed_domains: list[str]
    start_sitemap_url: str
    robots_url: str
    sitemap_urls: list[str]
    robots_urls: list[str]
    metadata_dir: Path
    database_path: Path
    reports_dir: Path
    user_agent: str
    request_timeout_seconds: float
    max_retries: int
    max_redirects: int
    respect_robots: bool
    max_concurrency: int
    slow_response_threshold_ms: int
    allowlist_path: Path
    denylist_path: Path
    logs_dir: Path
    verify_ssl: bool = True

    @classmethod
    def load(cls, env_file: str | Path | None = None) -> "Settings":
        if env_file is not None:
            load_dotenv(dotenv_path=env_file, override=False)
        else:
            load_dotenv(override=False)

        default_base_domain = "rusavtomatika.com"
        default_allowed_domains = ["rusavto.moisait.net"]
        default_sitemap_urls = [
            "https://www.rusavtomatika.com/sitemap.xml",
            "https://www.rusavto.moisait.net/sitemap.xml",
        ]
        default_robots_urls = [
            "https://www.rusavtomatika.com/robots.txt",
            "https://www.rusavto.moisait.net/robots.txt",
        ]

        explicit_sitemap_urls = _parse_csv_urls("SITEMAP_URLS")
        explicit_robots_urls = _parse_csv_urls("ROBOTS_URLS")

        settings = cls(
            base_domain=os.getenv("BASE_DOMAIN", default_base_domain).strip().lower(),
            allowed_domains=_parse_csv("ALLOWED_DOMAINS") or default_allowed_domains,
            start_sitemap_url=(explicit_sitemap_urls or [os.getenv("START_SITEMAP_URL", default_sitemap_urls[0]).strip()])[0],
            robots_url=(explicit_robots_urls or [os.getenv("ROBOTS_URL", default_robots_urls[0]).strip()])[0],
            sitemap_urls=explicit_sitemap_urls or default_sitemap_urls,
            robots_urls=explicit_robots_urls or default_robots_urls,
            metadata_dir=_parse_path("METADATA_DIR", "./data/metadata"),
            database_path=_parse_path("DATABASE_PATH", "./data/site_health.db"),
            reports_dir=_parse_path("REPORTS_DIR", "./reports"),
            user_agent=os.getenv("USER_AGENT", "SiteHealthBot/1.0").strip(),
            request_timeout_seconds=_parse_float("REQUEST_TIMEOUT_SECONDS", 10.0),
            max_retries=_parse_int("MAX_RETRIES", 2),
            max_redirects=_parse_int("MAX_REDIRECTS", 5),
            respect_robots=_parse_bool("RESPECT_ROBOTS", True),
            max_concurrency=_parse_int("MAX_CONCURRENCY", 10),
            slow_response_threshold_ms=_parse_int("SLOW_RESPONSE_THRESHOLD_MS", 3000),
            allowlist_path=_parse_path("ALLOWLIST_PATH", "./config/allowlist.txt"),
            denylist_path=_parse_path("DENYLIST_PATH", "./config/denylist.txt"),
            logs_dir=_parse_path("LOGS_DIR", "./logs"),
            verify_ssl=_parse_bool("VERIFY_SSL", True),
        )
        settings.ensure_directories()
        return settings

    def scope_domains(self) -> list[str]:
        domains: list[str] = []
        for domain in [self.base_domain, *self.allowed_domains]:
            normalized = domain.strip().lower()
            if normalized and normalized not in domains:
                domains.append(normalized)
        return domains

    def report_domains_label(self) -> str:
        return ", ".join(self.scope_domains())

    def ensure_directories(self) -> None:
        self.metadata_dir.mkdir(parents=True, exist_ok=True)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self.allowlist_path.parent.mkdir(parents=True, exist_ok=True)
        self.denylist_path.parent.mkdir(parents=True, exist_ok=True)

    def as_public_dict(self) -> dict[str, Any]:
        data = asdict(self)
        for key in (
            "metadata_dir",
            "database_path",
            "reports_dir",
            "allowlist_path",
            "denylist_path",
            "logs_dir",
        ):
            data[key] = str(data[key])
        return data
