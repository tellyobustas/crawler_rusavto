from __future__ import annotations

import unittest

from site_health.diffing import build_run_diffs, summarize_diffs
from site_health.models import DiffChangeType, PageCheckResult


def make_result(url: str, is_error: bool, status_code: int | None = None, error_type: str | None = None) -> PageCheckResult:
    return PageCheckResult(
        url=url,
        final_url=url,
        status_code=status_code,
        response_time_ms=100,
        content_type="text/html; charset=utf-8",
        content_length=123,
        redirect_count=0,
        redirect_chain=[url],
        is_error=is_error,
        is_soft_issue=False,
        is_slow=False,
        error_type=error_type,
        error_message="boom" if is_error else None,
    )


class DiffingTests(unittest.TestCase):
    def test_build_run_diffs_detects_all_change_types(self) -> None:
        previous = [
            make_result("https://rusavto.moisait.net/a/", is_error=False, status_code=200),
            make_result("https://rusavto.moisait.net/b/", is_error=True, status_code=500, error_type="http_5xx"),
            make_result("https://rusavto.moisait.net/c/", is_error=True, status_code=404, error_type="http_4xx"),
        ]
        current = [
            make_result("https://rusavto.moisait.net/a/", is_error=True, status_code=500, error_type="http_5xx"),
            make_result("https://rusavto.moisait.net/b/", is_error=False, status_code=200),
            make_result("https://rusavto.moisait.net/c/", is_error=True, status_code=404, error_type="http_4xx"),
        ]

        diffs = build_run_diffs(current_results=current, previous_results=previous)
        diff_types = {diff.url: diff.change_type for diff in diffs}

        self.assertEqual(diff_types["https://rusavto.moisait.net/a/"], DiffChangeType.NEW_ERROR)
        self.assertEqual(diff_types["https://rusavto.moisait.net/b/"], DiffChangeType.FIXED)
        self.assertEqual(diff_types["https://rusavto.moisait.net/c/"], DiffChangeType.STILL_BROKEN)

        summary = summarize_diffs(diffs)
        self.assertEqual(summary.new_errors, 1)
        self.assertEqual(summary.fixed, 1)
        self.assertEqual(summary.still_broken, 1)

    def test_first_run_marks_existing_errors_as_new(self) -> None:
        current = [
            make_result("https://rusavto.moisait.net/a/", is_error=True, status_code=500, error_type="http_5xx")
        ]
        diffs = build_run_diffs(current_results=current, previous_results=None)
        self.assertEqual(len(diffs), 1)
        self.assertEqual(diffs[0].change_type, DiffChangeType.NEW_ERROR)


if __name__ == "__main__":
    unittest.main()
