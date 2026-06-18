from datetime import datetime, timezone
import json
import sqlite3

from whisky_alerts.models import Alert
from whisky_alerts.storage import Repository


NOW = datetime(2026, 6, 18, 12, 0, tzinfo=timezone.utc)


def test_repository_creates_schema(tmp_path):
    db_path = tmp_path / "alerts.sqlite3"

    Repository(db_path)

    with sqlite3.connect(db_path) as conn:
        table_names = {
            row[0]
            for row in conn.execute(
                "select name from sqlite_master where type = 'table'"
            ).fetchall()
        }

    assert {"seen_items", "alerts", "runs"}.issubset(table_names)


def test_seen_url_returns_false_after_first_insert(tmp_path):
    repo = Repository(tmp_path / "alerts.sqlite3")

    first_insert = repo.mark_seen_url(
        "https://example.test/post/1",
        source="fixture",
        first_seen_at=NOW,
    )
    second_insert = repo.mark_seen_url(
        "https://example.test/post/1",
        source="fixture",
        first_seen_at=NOW,
    )

    assert first_insert is True
    assert second_insert is False
    assert repo.has_seen_url("https://example.test/post/1") is True


def test_record_alert_persists_summary_and_match_terms(tmp_path):
    repo = Repository(tmp_path / "alerts.sqlite3")
    alert = Alert(
        source="fixture",
        url="https://example.test/post/2",
        title="白州",
        summary="新宿で白州を買えた。",
        posted_at=NOW,
        products=("白州",),
        locations=("新宿",),
    )

    repo.record_alert(alert, sent_at=NOW)

    with sqlite3.connect(tmp_path / "alerts.sqlite3") as conn:
        row = conn.execute(
            "select source, url, summary, products_json, locations_json from alerts"
        ).fetchone()

    assert row[0] == "fixture"
    assert row[1] == "https://example.test/post/2"
    assert row[2] == "新宿で白州を買えた。"
    assert json.loads(row[3]) == ["白州"]
    assert json.loads(row[4]) == ["新宿"]


def test_record_run_persists_counts(tmp_path):
    repo = Repository(tmp_path / "alerts.sqlite3")

    run_id = repo.record_run(
        started_at=NOW,
        ended_at=NOW,
        source_count=3,
        candidate_count=7,
        alert_count=2,
        error_count=1,
    )

    with sqlite3.connect(tmp_path / "alerts.sqlite3") as conn:
        row = conn.execute(
            "select id, source_count, candidate_count, alert_count, error_count from runs"
        ).fetchone()

    assert row == (run_id, 3, 7, 2, 1)
