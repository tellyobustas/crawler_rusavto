from __future__ import annotations

import unittest

import httpx

from site_health.fetcher import HttpFetcher


class DummySettings:
    request_timeout_seconds = 5
    max_concurrency = 2
    user_agent = "SiteHealthBot/1.0"
    verify_ssl = True
    max_retries = 1
    max_redirects = 5


class FetcherTests(unittest.IsolatedAsyncioTestCase):
    async def test_fetch_text_follows_redirects_for_metadata(self) -> None:
        async def handler(request: httpx.Request) -> httpx.Response:
            if str(request.url) == "https://rusavto.moisait.net/sitemap.xml":
                return httpx.Response(
                    301,
                    headers={"Location": "https://www.rusavto.moisait.net/sitemap.xml"},
                    request=request,
                )

            if str(request.url) == "https://www.rusavto.moisait.net/sitemap.xml":
                return httpx.Response(
                    200,
                    text="<?xml version='1.0'?><urlset></urlset>",
                    request=request,
                )

            return httpx.Response(404, request=request)

        fetcher = HttpFetcher(DummySettings())
        fetcher._client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler),
            follow_redirects=False,
            max_redirects=DummySettings.max_redirects,
        )

        try:
            content = await fetcher.fetch_text("https://rusavto.moisait.net/sitemap.xml")
        finally:
            await fetcher._client.aclose()

        self.assertEqual(content, "<?xml version='1.0'?><urlset></urlset>")


if __name__ == "__main__":
    unittest.main()
