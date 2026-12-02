from datetime import date

from src.load import default_window


def test_window_ends_yesterday_and_spans_two_years() -> None:
    start, end = default_window(2, today=date(2026, 12, 2))
    assert end == date(2026, 12, 1)
    assert start == date(2024, 12, 2)


def test_window_handles_leap_day() -> None:
    # 29 Feb has no twin two years later or earlier; make sure it doesn't crash.
    start, end = default_window(2, today=date(2028, 3, 1))
    assert end == date(2028, 2, 29)
    assert start == date(2026, 3, 1)  # 28 Feb 2026 + 1 day
