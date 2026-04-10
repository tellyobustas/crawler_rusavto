from __future__ import annotations

import unittest

from site_health.sitemap import SitemapLoader, normalize_url, parse_sitemap_xml


URLSET_XML = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://www.rusavtomatika.com/catalog/item-1/#fragment</loc></url>
  <url><loc>https://www.rusavtomatika.com/catalog/item-2/?b=2&amp;a=1</loc></url>
  <url><loc>https://external.example.com/ignore-me/</loc></url>
</urlset>
"""


SITEMAP_INDEX_XML = """<?xml version="1.0" encoding="UTF-8"?>
<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <sitemap><loc>https://www.rusavtomatika.com/sitemap-pages.xml</loc></sitemap>
</sitemapindex>
"""


class DummySettings:
    base_domain = "rusavtomatika.com"
    allowed_domains = ["rusavto.moisait.net"]
    start_sitemap_url = "https://www.rusavtomatika.com/sitemap.xml"
    sitemap_urls = [
        "https://www.rusavtomatika.com/sitemap.xml",
        "https://www.rusavto.moisait.net/sitemap.xml",
    ]
    allowlist_path = "./tests/missing-allowlist.txt"
    denylist_path = "./tests/missing-denylist.txt"

    def scope_domains(self) -> list[str]:
        return [self.base_domain, *self.allowed_domains]


class SitemapTests(unittest.IsolatedAsyncioTestCase):
    def test_normalize_url_removes_fragment_and_sorts_query(self) -> None:
        normalized = normalize_url("HTTPS://Rusavto.Moisait.net/path/#section?a=2&b=1")
        self.assertEqual(normalized, "https://rusavto.moisait.net/path/")

        normalized_with_query = normalize_url(
            "https://rusavto.moisait.net/catalog/?b=2&a=1&name=\u0442\u0435\u0441\u0442"
        )
        self.assertEqual(
            normalized_with_query,
            "https://rusavto.moisait.net/catalog/?a=1&b=2&name=%D1%82%D0%B5%D1%81%D1%82",
        )

    def test_parse_sitemap_xml_supports_urlset_and_index(self) -> None:
        parsed_urlset = parse_sitemap_xml(URLSET_XML)
        self.assertEqual(len(parsed_urlset.urls), 3)
        self.assertEqual(parsed_urlset.child_sitemaps, [])

        parsed_index = parse_sitemap_xml(SITEMAP_INDEX_XML)
        self.assertEqual(parsed_index.urls, [])
        self.assertEqual(parsed_index.child_sitemaps, ["https://www.rusavtomatika.com/sitemap-pages.xml"])

    async def test_loader_collects_urls_and_filters_by_domain(self) -> None:
        payloads = {
            "https://www.rusavtomatika.com/sitemap.xml": SITEMAP_INDEX_XML,
            "https://www.rusavtomatika.com/sitemap-pages.xml": URLSET_XML,
            "https://www.rusavto.moisait.net/sitemap.xml": """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://www.rusavto.moisait.net/catalog/item-3/</loc></url>
</urlset>
""",
        }

        async def fetch_text(url: str) -> str:
            return payloads[url]

        loader = SitemapLoader(settings=DummySettings(), fetch_text=fetch_text)
        urls = await loader.collect_urls()
        self.assertEqual(
            urls,
            [
                "https://www.rusavto.moisait.net/catalog/item-3/",
                "https://www.rusavtomatika.com/catalog/item-1/",
                "https://www.rusavtomatika.com/catalog/item-2/?a=1&b=2",
            ],
        )

    async def test_loader_falls_back_to_single_canonical_host(self) -> None:
        class SingleRootSettings(DummySettings):
            sitemap_urls = ["https://www.rusavtomatika.com/sitemap.xml"]

        payloads = {
            "https://www.rusavtomatika.com/sitemap.xml": """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://www.rusavtomatika.com/about/</loc></url>
  <url><loc>https://www.rusavtomatika.com/contacts/</loc></url>
</urlset>
""",
        }

        async def fetch_text(url: str) -> str:
            return payloads[url]

        loader = SitemapLoader(settings=SingleRootSettings(), fetch_text=fetch_text)
        urls = await loader.collect_urls()
        self.assertEqual(
            urls,
            [
                "https://www.rusavtomatika.com/about/",
                "https://www.rusavtomatika.com/contacts/",
            ],
        )


if __name__ == "__main__":
    unittest.main()
