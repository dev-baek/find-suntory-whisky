from datetime import datetime, timedelta, timezone
import sqlite3

from whisky_alerts.classifier import ClassificationResult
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


class FakeTranslator:
    def __init__(self):
        self.inputs = []

    def translate_ja_to_ko(self, text):
        self.inputs.append(text)
        return "신주쿠에서 하쿠슈를 살 수 있었다."


class FakeClassifier:
    def __init__(self, result):
        self.result = result
        self.inputs = []

    def classify(self, candidate, match):
        self.inputs.append((candidate.url, match.summary))
        return self.result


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


def test_run_once_adds_korean_translation_to_alert(tmp_path):
    repo = Repository(tmp_path / "alerts.sqlite3")
    notifier = RecordingNotifier()
    translator = FakeTranslator()
    source = SourceConfig(name="fixture", type="rss", url="https://example.test/feed.xml")

    runner = CrawlRunner(
        repository=repo,
        sources=(source,),
        notifier=notifier,
        user_agent="test-agent",
        source_fetcher=lambda source, user_agent, fetched_at: [matching_candidate()],
        now_fn=lambda: NOW,
        translator=translator,
    )

    summary = runner.run_once()

    assert summary.alert_count == 1
    assert translator.inputs == ["新宿で白州を買えた。在庫少しあり。"]
    assert notifier.alerts[0].translated_summary == "신주쿠에서 하쿠슈를 살 수 있었다."


def test_run_once_skips_ai_rejected_matches(tmp_path, capsys):
    repo = Repository(tmp_path / "alerts.sqlite3")
    notifier = RecordingNotifier()
    translator = FakeTranslator()
    classifier = FakeClassifier(
        ClassificationResult(
            is_whisky=False,
            confidence=0.89,
            category="unrelated_product",
            reason="山崎実業の商品購入で、ウイスキーではありません。",
        )
    )
    source = SourceConfig(name="fixture", type="rss", url="https://example.test/feed.xml")
    unrelated = Candidate(
        source="fixture",
        url="https://example.test/post/yamazaki-shelf",
        title="東京で山崎実業の棚を購入",
        text="東京で山崎実業の棚を購入。在庫あり。",
        posted_at=NOW - timedelta(hours=1),
        fetched_at=NOW,
    )

    runner = CrawlRunner(
        repository=repo,
        sources=(source,),
        notifier=notifier,
        user_agent="test-agent",
        source_fetcher=lambda source, user_agent, fetched_at: [unrelated],
        now_fn=lambda: NOW,
        translator=translator,
        whisky_classifier=classifier,
    )

    summary = runner.run_once()

    assert summary.alert_count == 0
    assert notifier.alerts == []
    assert translator.inputs == []
    assert classifier.inputs == [
        ("https://example.test/post/yamazaki-shelf", "東京で山崎実業の棚を購入。在庫あり。")
    ]
    assert repo.has_seen_url("https://example.test/post/yamazaki-shelf") is True
    output = capsys.readouterr().out
    assert "2026-06-18 21:00:00 JST [AI] source=fixture" in output
    assert "[AI] source=fixture verdict=other confidence=0.89" in output
    assert "[SKIP] source=fixture reason=ai_not_whisky" in output


def test_run_once_adds_ai_result_to_alert(tmp_path):
    repo = Repository(tmp_path / "alerts.sqlite3")
    notifier = RecordingNotifier()
    classifier = FakeClassifier(
        ClassificationResult(
            is_whisky=True,
            confidence=0.94,
            category="whisky_purchase",
            reason="도쿄 매장에서 하쿠슈 병 구매와 재고를 말합니다.",
        )
    )
    source = SourceConfig(name="fixture", type="rss", url="https://example.test/feed.xml")

    runner = CrawlRunner(
        repository=repo,
        sources=(source,),
        notifier=notifier,
        user_agent="test-agent",
        source_fetcher=lambda source, user_agent, fetched_at: [matching_candidate()],
        now_fn=lambda: NOW,
        whisky_classifier=classifier,
    )

    summary = runner.run_once()

    assert summary.alert_count == 1
    assert notifier.alerts[0].ai_confidence == 0.94
    assert notifier.alerts[0].ai_category == "whisky_purchase"
    assert notifier.alerts[0].ai_reason == "도쿄 매장에서 하쿠슈 병 구매와 재고를 말합니다."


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


def test_run_once_uses_configured_lookback_hours(tmp_path):
    repo = Repository(tmp_path / "alerts.sqlite3")
    notifier = RecordingNotifier()
    source = SourceConfig(name="fixture", type="rss", url="https://example.test/feed.xml")

    old_candidate = Candidate(
        source="fixture",
        url="https://example.test/post/old",
        title="響を渋谷で購入",
        text="渋谷で響を購入できた。",
        posted_at=NOW - timedelta(days=300),
        fetched_at=NOW,
    )
    runner = CrawlRunner(
        repository=repo,
        sources=(source,),
        notifier=notifier,
        user_agent="test-agent",
        source_fetcher=lambda source, user_agent, fetched_at: [old_candidate],
        now_fn=lambda: NOW,
        lookback_hours=365 * 24,
    )

    summary = runner.run_once()

    assert summary.alert_count == 1
    assert notifier.alerts[0].url == "https://example.test/post/old"


def test_run_once_prints_visible_scan_progress(tmp_path, capsys):
    repo = Repository(tmp_path / "alerts.sqlite3")
    notifier = RecordingNotifier()
    source = SourceConfig(name="fixture", type="rss", url="https://example.test/feed.xml")
    non_match = Candidate(
        source="fixture",
        url="https://example.test/post/no-location",
        title="白州を購入",
        text="白州を買えた。",
        posted_at=NOW - timedelta(hours=1),
        fetched_at=NOW,
    )
    runner = CrawlRunner(
        repository=repo,
        sources=(source,),
        notifier=notifier,
        user_agent="test-agent",
        source_fetcher=lambda source, user_agent, fetched_at: [
            matching_candidate("https://example.test/post/match"),
            non_match,
        ],
        now_fn=lambda: NOW,
        lookback_hours=365 * 24,
    )

    runner.run_once()

    output = capsys.readouterr().out
    assert "2026-06-18 21:00:00 JST [SCAN] checking 1 sources" in output
    assert "[SCAN] checking 1 sources" in output
    assert "[SCAN] source=fixture type=rss" in output
    assert "[SCAN] source=fixture candidates=2" in output
    assert "[MATCH] source=fixture products=白州 locations=新宿" in output
    assert "[SKIP] source=fixture reason=missing_tokyo_location" in output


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
