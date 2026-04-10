from __future__ import annotations

from site_health.models import DiffChangeType, DiffEntry, DiffSummary, PageCheckResult


def build_run_diffs(
    current_results: list[PageCheckResult],
    previous_results: list[PageCheckResult] | None = None,
) -> list[DiffEntry]:
    previous_by_url = {result.url: result for result in previous_results or []}
    diffs: list[DiffEntry] = []

    for current in current_results:
        previous = previous_by_url.get(current.url)

        if previous is None:
            if current.is_error:
                diffs.append(
                    DiffEntry(
                        change_type=DiffChangeType.NEW_ERROR,
                        url=current.url,
                        details=_diff_details(previous, current),
                    )
                )
            continue

        if not previous.is_error and current.is_error:
            diffs.append(
                DiffEntry(
                    change_type=DiffChangeType.NEW_ERROR,
                    url=current.url,
                    details=_diff_details(previous, current),
                )
            )
        elif previous.is_error and not current.is_error:
            diffs.append(
                DiffEntry(
                    change_type=DiffChangeType.FIXED,
                    url=current.url,
                    details=_diff_details(previous, current),
                )
            )
        elif previous.is_error and current.is_error:
            diffs.append(
                DiffEntry(
                    change_type=DiffChangeType.STILL_BROKEN,
                    url=current.url,
                    details=_diff_details(previous, current),
                )
            )

    return diffs


def summarize_diffs(diffs: list[DiffEntry]) -> DiffSummary:
    summary = DiffSummary()
    for diff in diffs:
        if diff.change_type is DiffChangeType.NEW_ERROR:
            summary.new_errors += 1
        elif diff.change_type is DiffChangeType.FIXED:
            summary.fixed += 1
        elif diff.change_type is DiffChangeType.STILL_BROKEN:
            summary.still_broken += 1
    return summary


def _diff_details(previous: PageCheckResult | None, current: PageCheckResult) -> dict[str, object]:
    details: dict[str, object] = {
        "current_status_code": current.status_code,
        "current_error_type": current.error_type,
        "current_error_message": current.error_message,
        "current_final_url": current.final_url,
    }
    if previous is not None:
        details.update(
            {
                "previous_status_code": previous.status_code,
                "previous_error_type": previous.error_type,
                "previous_error_message": previous.error_message,
                "previous_final_url": previous.final_url,
            }
        )
    return details
