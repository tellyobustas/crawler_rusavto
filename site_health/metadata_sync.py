from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

from site_health.config import Settings

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class MetadataFile:
    source_url: str
    host: str
    path: Path
    text: str


@dataclass(slots=True)
class MetadataSnapshot:
    robots_files: list[MetadataFile]
    sitemap_files: list[MetadataFile]

    def root_sitemap_texts(self) -> dict[str, str]:
        return {item.source_url: item.text for item in self.sitemap_files}


async def refresh_metadata(settings: Settings, fetch_text) -> MetadataSnapshot:
    robots_files = await _refresh_many(
        urls=settings.robots_urls,
        metadata_dir=settings.metadata_dir,
        fetch_text=fetch_text,
        suffix="robots.txt",
    )
    sitemap_files = await _refresh_many(
        urls=settings.sitemap_urls,
        metadata_dir=settings.metadata_dir,
        fetch_text=fetch_text,
        suffix="sitemap.xml",
    )
    return MetadataSnapshot(robots_files=robots_files, sitemap_files=sitemap_files)


async def _refresh_many(urls: list[str], metadata_dir: Path, fetch_text, suffix: str) -> list[MetadataFile]:
    snapshots: list[MetadataFile] = []
    for url in urls:
        logger.info("Refreshing %s snapshot from %s", suffix, url)
        text = await fetch_text(url)
        host = _host_from_url(url)
        path = metadata_dir / f"{_safe_host(host)}__{suffix}"
        _write_text_atomic(path, text)
        snapshots.append(MetadataFile(source_url=url, host=host, path=path, text=text))
    return snapshots


def _host_from_url(url: str) -> str:
    return (urlsplit(url).hostname or "unknown-host").lower()


def _safe_host(host: str) -> str:
    return host.replace(":", "_")


def _write_text_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        handle.write(text)
        tmp_path = Path(handle.name)
    tmp_path.replace(path)
