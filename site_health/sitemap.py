from __future__ import annotations

import fnmatch
import logging
from collections import Counter
from dataclasses import dataclass
from typing import Iterable
from urllib.parse import parse_qsl, quote, unquote, urlencode, urljoin, urlsplit, urlunsplit

try:
    from bs4 import BeautifulSoup
except ImportError:  # pragma: no cover - fallback path for environments without deps installed
    BeautifulSoup = None

logger = logging.getLogger(__name__)


SAFE_PATH_CHARS = "/%:@+~!$,;=-._"


def normalize_url(url: str) -> str:
    raw = url.strip()
    if not raw:
        return raw

    parsed = urlsplit(raw)
    hostname = (parsed.hostname or "").lower()
    scheme = (parsed.scheme or "https").lower()

    netloc = hostname
    if parsed.port and not ((scheme == "http" and parsed.port == 80) or (scheme == "https" and parsed.port == 443)):
        netloc = f"{hostname}:{parsed.port}"

    normalized_path = quote(unquote(parsed.path or "/"), safe=SAFE_PATH_CHARS)
    query_pairs = parse_qsl(parsed.query, keep_blank_values=True)
    normalized_query = urlencode(sorted(query_pairs), doseq=True, quote_via=quote)
    return urlunsplit((scheme, netloc, normalized_path or "/", normalized_query, ""))


def same_domain(url: str, base_domain: str) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    needle = base_domain.lower().lstrip(".")
    return host == needle or host.endswith(f".{needle}")


def url_host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def load_patterns(path: str) -> list[str]:
    patterns: list[str] = []
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            patterns.append(stripped)
    return patterns


def matches_patterns(url: str, patterns: Iterable[str]) -> bool:
    parsed = urlsplit(url)
    values = [
        url,
        parsed.path or "/",
        f"{parsed.path}?{parsed.query}" if parsed.query else parsed.path or "/",
    ]
    for pattern in patterns:
        for value in values:
            if fnmatch.fnmatch(value, pattern):
                return True
    return False


def filter_urls(urls: Iterable[str], allow_patterns: list[str], deny_patterns: list[str]) -> list[str]:
    filtered: list[str] = []
    for url in urls:
        if allow_patterns and not matches_patterns(url, allow_patterns):
            continue
        if deny_patterns and matches_patterns(url, deny_patterns):
            continue
        filtered.append(url)
    return filtered


@dataclass(slots=True)
class ParsedSitemap:
    urls: list[str]
    child_sitemaps: list[str]


def parse_sitemap_xml(xml_text: str) -> ParsedSitemap:
    if BeautifulSoup is not None:
        soup = BeautifulSoup(xml_text, "lxml-xml")
        url_locs = [loc.get_text(strip=True) for loc in soup.select("url > loc")]
        sitemap_locs = [loc.get_text(strip=True) for loc in soup.select("sitemap > loc")]
    else:
        import xml.etree.ElementTree as ET

        root = ET.fromstring(xml_text)
        namespace = ""
        if root.tag.startswith("{"):
            namespace = root.tag.split("}", 1)[0] + "}"
        url_locs = [element.text.strip() for element in root.findall(f".//{namespace}url/{namespace}loc") if element.text]
        sitemap_locs = [
            element.text.strip()
            for element in root.findall(f".//{namespace}sitemap/{namespace}loc")
            if element.text
        ]

    if not url_locs and not sitemap_locs:
        raise ValueError("Unable to parse sitemap XML")
    return ParsedSitemap(urls=url_locs, child_sitemaps=sitemap_locs)


class SitemapLoader:
    def __init__(self, settings: object, fetch_text, root_sitemap_texts: dict[str, str] | None = None) -> None:
        self.settings = settings
        self.fetch_text = fetch_text
        self.root_sitemap_texts = {
            normalize_url(url): text for url, text in (root_sitemap_texts or {}).items()
        }

    async def collect_urls(self) -> list[str]:
        visited_sitemaps: set[str] = set()
        all_page_urls: set[str] = set()
        pending: list[str] = self._root_sitemap_urls()

        allow_patterns = self._load_patterns_safe(str(self.settings.allowlist_path))
        deny_patterns = self._load_patterns_safe(str(self.settings.denylist_path))

        while pending:
            sitemap_url = pending.pop()
            if sitemap_url in visited_sitemaps:
                continue

            visited_sitemaps.add(sitemap_url)
            logger.info("Loading sitemap: %s", sitemap_url)
            if sitemap_url in self.root_sitemap_texts:
                xml_text = self.root_sitemap_texts[sitemap_url]
            else:
                xml_text = await self.fetch_text(sitemap_url)
            parsed = parse_sitemap_xml(xml_text)

            for child in parsed.child_sitemaps:
                normalized_child = normalize_url(urljoin(sitemap_url, child))
                if normalized_child not in visited_sitemaps:
                    pending.append(normalized_child)

            for url in parsed.urls:
                normalized = normalize_url(urljoin(sitemap_url, url))
                all_page_urls.add(normalized)

        scope_domains = self._scope_domains()
        collected_urls = {
            url
            for url in all_page_urls
            if any(same_domain(url, domain) for domain in scope_domains)
        }

        if not collected_urls and all_page_urls:
            hosts = Counter(url_host(url) for url in all_page_urls if url_host(url))
            if len(hosts) == 1:
                fallback_host = next(iter(hosts))
                logger.warning(
                    "No sitemap URLs matched configured domains %s. "
                    "Using sole sitemap host %s for this run. "
                    "Set ALLOWED_DOMAINS=%s to make this explicit.",
                    ", ".join(scope_domains),
                    fallback_host,
                    fallback_host,
                )
                collected_urls = {
                    url
                    for url in all_page_urls
                    if same_domain(url, fallback_host)
                }
            else:
                host_summary = ", ".join(f"{host} ({count})" for host, count in hosts.most_common(5))
                raise RuntimeError(
                    "No sitemap URLs matched configured scope domains "
                    f"{scope_domains}. Top sitemap hosts: {host_summary}. "
                    "Update BASE_DOMAIN or ALLOWED_DOMAINS."
                )

        filtered = filter_urls(sorted(collected_urls), allow_patterns, deny_patterns)
        logger.info(
            "Collected %s unique URLs from sitemap, %s after filters",
            len(collected_urls),
            len(filtered),
        )
        return filtered

    @staticmethod
    def _load_patterns_safe(path: str) -> list[str]:
        try:
            return load_patterns(path)
        except FileNotFoundError:
            logger.info("Pattern file not found, skipping: %s", path)
            return []

    def _scope_domains(self) -> list[str]:
        if hasattr(self.settings, "scope_domains"):
            return list(self.settings.scope_domains())

        extra_domains = list(getattr(self.settings, "allowed_domains", []))
        domains: list[str] = []
        for domain in [self.settings.base_domain, *extra_domains]:
            normalized = domain.strip().lower()
            if normalized and normalized not in domains:
                domains.append(normalized)
        return domains

    def _root_sitemap_urls(self) -> list[str]:
        if hasattr(self.settings, "sitemap_urls"):
            urls = list(getattr(self.settings, "sitemap_urls"))
        else:
            urls = [self.settings.start_sitemap_url]

        unique_urls: list[str] = []
        for url in urls:
            normalized = normalize_url(url)
            if normalized not in unique_urls:
                unique_urls.append(normalized)
        return unique_urls
