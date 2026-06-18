from datetime import datetime, timedelta, timezone
import sqlite3

from whisky_alerts.models import Candidate
from whisky_alerts.runner import CrawlRunner
from whisky_alerts.sources import SourceConfig
from whisky_alerts.storage import Repository


NOW = datetime(2026, 6, 18, 12, 0, tzinfo=timezone.utc)


class RecordingNotifier:
    def __init__(self):
        self.alerts = []

    def notify(self, alert):
        self.alerts.append(alert)


def matching_candidate(url: str = "https://example.test/post/1") -> Candidate:
    return Candidate(
        source="fixture",
        url=url,
        title="白州を新宿で購入",
        text="新宿で白州を買えた。在庫少しあり。",
        posted_at=NOW - timedelta(hours=1),
        fetched_at=NOW,
    )


def test_run_once_notifies_and_records_matching_candidates(tmp_path):
    repo = Repository(tmp_path / "alerts.sqlite3")
    notifier = RecordingNotifier()
    source = SourceConfig(name="fixture", type="rss", url="https://example.test/feed.xml")

    runner = CrawlRunner(
        repository=repo,
        sources=(source,),
        notifier=notifier,
        user_agent="test-agent",
        source_fetcher=lambda source, user_agent, fetched_at: [matching_candidate()],
        now_fn=lambda: NOW,
    )

    summary = runner.run_once()

    assert summary.source_count == 1
    assert summary.candidate_count == 1
    assert summary.alert_count == 1
    assert summary.error_count == 0
    assert len(notifier.alerts) == 1
    assert notifier.alerts[0].url == "https://example.test/post/1"
    assert repo.has_seen_url("https://example.test/post/1") is True

    with sqlite3.connect(tmp_path / "alerts.sqlite3") as conn:
        alert_count = conn.execute("select count(*) from alerts").fetchone()[0]
        run_count = conn.execute("select count(*) from runs").fetchone()[0]

    assert alert_count == 1
    assert run_count == 1


def test_run_once_skips_duplicate_urls(tmp_path):
    repo = Repository(tmp_path / "alerts.sqlite3")
    repo.mark_seen_url("https://example.test/post/1", source="fixture", first_seen_at=NOW)
    notifier = RecordingNotifier()
    source = SourceConfig(name="fixture", type="rss", url="https://example.test/feed.xml")

    runner = CrawlRunner(
        repository=repo,
        sources=(source,),
        notifier=notifier,
        user_agent="test-agent",
        source_fetcher=lambda source, user_agent, fetched_at: [matching_candidate()],
        now_fn=lambda: NOW,
    )

    summary = runner.run_once()

    assert summary.candidate_count == 1
    assert summary.alert_count == 0
    assert notifier.alerts == []


def test_run_once_records_source_errors_and_continues(tmp_path):
    repo = Repository(tmp_path / "alerts.sqlite3")
    notifier = RecordingNotifier()
    broken = SourceConfig(name="broken", type="rss", url="https://example.test/broken.xml")
    working = SourceConfig(name="working", type="rss", url="https://example.test/feed.xml")

    def fetcher(source, user_agent, fetched_at):
        if source.name == "broken":
            raise RuntimeError("boom")
        return [matching_candidate("https://example.test/post/2")]

    runner = CrawlRunner(
        repository=repo,
        sources=(broken, working),
        notifier=notifier,
        user_agent="test-agent",
        source_fetcher=fetcher,
        now_fn=lambda: NOW,
    )

    summary = runner.run_once()

    assert summary.source_count == 2
    assert summary.candidate_count == 1
    assert summary.alert_count == 1
    assert summary.error_count == 1
    assert len(notifier.alerts) == 1
