from datetime import datetime, timezone

from whisky_alerts.logging_utils import format_log_line


def test_format_log_line_prefixes_jst_timestamp():
    now = datetime(2026, 6, 18, 12, 0, tzinfo=timezone.utc)

    assert format_log_line("[SCAN] checking 1 sources", now=now) == (
        "2026-06-18 21:00:00 JST [SCAN] checking 1 sources"
    )
