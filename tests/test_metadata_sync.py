from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from site_health.metadata_sync import refresh_metadata


class DummySettings:
    robots_urls = [
        "https://www.rusavtomatika.com/robots.txt",
        "https://www.rusavto.moisait.net/robots.txt",
    ]
    sitemap_urls = [
        "https://www.rusavtomatika.com/sitemap.xml",
        "https://www.rusavto.moisait.net/sitemap.xml",
    ]

    def __init__(self, metadata_dir: Path) -> None:
        self.metadata_dir = metadata_dir


class MetadataSyncTests(unittest.IsolatedAsyncioTestCase):
    async def test_refresh_metadata_writes_local_snapshots_for_all_sources(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            settings = DummySettings(Path(tmp_dir))

            async def fetch_text(url: str) -> str:
                if url == "https://www.rusavtomatika.com/robots.txt":
                    return "User-Agent: *\nDisallow: /private/"
                if url == "https://www.rusavto.moisait.net/robots.txt":
                    return "User-Agent: *\nDisallow: /staging/"
                if url == "https://www.rusavtomatika.com/sitemap.xml":
                    return "<?xml version='1.0'?><urlset></urlset>"
                if url == "https://www.rusavto.moisait.net/sitemap.xml":
                    return "<?xml version='1.0'?><sitemapindex></sitemapindex>"
                raise AssertionError(f"Unexpected URL: {url}")

            snapshot = await refresh_metadata(settings, fetch_text)

            self.assertEqual(len(snapshot.robots_files), 2)
            self.assertEqual(len(snapshot.sitemap_files), 2)

            robots_paths = {item.host: item.path for item in snapshot.robots_files}
            sitemap_paths = {item.host: item.path for item in snapshot.sitemap_files}

            self.assertEqual(
                robots_paths["www.rusavtomatika.com"].read_text(encoding="utf-8"),
                "User-Agent: *\nDisallow: /private/",
            )
            self.assertEqual(
                robots_paths["www.rusavto.moisait.net"].read_text(encoding="utf-8"),
                "User-Agent: *\nDisallow: /staging/",
            )
            self.assertEqual(
                sitemap_paths["www.rusavtomatika.com"].read_text(encoding="utf-8"),
                "<?xml version='1.0'?><urlset></urlset>",
            )
            self.assertEqual(
                sitemap_paths["www.rusavto.moisait.net"].read_text(encoding="utf-8"),
                "<?xml version='1.0'?><sitemapindex></sitemapindex>",
            )


if __name__ == "__main__":
    unittest.main()
