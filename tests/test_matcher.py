from datetime import datetime, timedelta, timezone

from whisky_alerts.models import Candidate
from whisky_alerts.matcher import evaluate_candidate, summarize_text


NOW = datetime(2026, 6, 18, 12, 0, tzinfo=timezone.utc)


def make_candidate(text: str, posted_at: datetime | None = None) -> Candidate:
    return Candidate(
        source="fixture",
        url="https://example.test/post/1",
        title="fixture title",
        text=text,
        posted_at=posted_at if posted_at is not None else NOW - timedelta(hours=2),
        fetched_at=NOW,
    )


def test_matches_recent_tokyo_purchase_report():
    candidate = make_candidate("新宿のビックカメラで白州を買えた。在庫まだ少しあり。")

    result = evaluate_candidate(candidate, now=NOW)

    assert result.is_match is True
    assert result.products == ("白州",)
    assert "買えた" in result.purchase_terms
    assert result.locations == ("新宿",)
    assert "新宿のビックカメラで白州を買えた" in result.summary


def test_rejects_posts_older_than_48_hours():
    candidate = make_candidate(
        "渋谷で響を購入できた。",
        posted_at=NOW - timedelta(hours=49),
    )

    result = evaluate_candidate(candidate, now=NOW)

    assert result.is_match is False
    assert result.reason == "older_than_48_hours"


def test_allows_old_posts_when_lookback_is_extended_for_testing():
    candidate = make_candidate(
        "渋谷で響を購入できた。",
        posted_at=NOW - timedelta(days=300),
    )

    result = evaluate_candidate(candidate, now=NOW, lookback_hours=365 * 24)

    assert result.is_match is True
    assert result.products == ("響",)
    assert result.locations == ("渋谷",)


def test_rejects_hibiki_music_purchase_context():
    candidate = make_candidate(
        "タワレコ渋谷の中古品コーナーでバイエルン放送響の"
        "ハイドン99番とモーツァルト25番を購入。"
    )

    result = evaluate_candidate(candidate, now=NOW)

    assert result.is_match is False
    assert result.reason == "non_whisky_context"


def test_rejects_purchase_without_tokyo_context():
    candidate = make_candidate("白州を買った。在庫もあった。")

    result = evaluate_candidate(candidate, now=NOW)

    assert result.is_match is False
    assert result.reason == "missing_tokyo_location"


def test_rejects_negative_intent_even_with_product_and_location():
    candidate = make_candidate("東京で山崎を買いたい。どこか在庫ないかな。")

    result = evaluate_candidate(candidate, now=NOW)

    assert result.is_match is False
    assert result.reason == "negative_intent"
    assert "買いたい" in result.negative_terms


def test_matches_rare_yamazaki_variant():
    candidate = make_candidate("都内で山﨑を発見して購入。")

    result = evaluate_candidate(candidate, now=NOW)

    assert result.is_match is True
    assert result.products == ("山﨑",)
    assert result.locations == ("都内",)


def test_uses_configured_product_and_location_terms():
    candidate = make_candidate("恵比寿で碧Aoを購入できた。")

    result = evaluate_candidate(
        candidate,
        now=NOW,
        product_terms=("碧Ao",),
        location_terms=("恵比寿",),
    )

    assert result.is_match is True
    assert result.products == ("碧Ao",)
    assert result.locations == ("恵比寿",)


def test_summary_collapses_whitespace_and_truncates():
    text = "  東京駅で   Hibiki を購入しました。\n" + ("まだ在庫あり。" * 20)

    summary = summarize_text(text, max_length=42)

    assert "\n" not in summary
    assert "  " not in summary
    assert summary.endswith("...")
    assert len(summary) == 42
