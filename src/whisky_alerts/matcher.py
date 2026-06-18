from __future__ import annotations

from datetime import datetime, timezone

from whisky_alerts.models import Candidate, MatchResult


PRODUCT_TERMS = (
    "白州",
    "響",
    "山崎",
    "山﨑",
    "Hakushu",
    "Hibiki",
    "Yamazaki",
)

PURCHASE_TERMS = (
    "買えた",
    "買った",
    "購入",
    "売ってた",
    "売っている",
    "在庫",
    "入荷",
    "見つけた",
    "発見",
    "販売",
)

TOKYO_LOCATION_TERMS = (
    "東京",
    "都内",
    "新宿",
    "渋谷",
    "池袋",
    "銀座",
    "上野",
    "秋葉原",
    "品川",
    "東京駅",
    "有楽町",
    "町田",
    "吉祥寺",
    "中野",
    "立川",
    "八王子",
    "六本木",
    "赤坂",
    "日本橋",
    "浅草",
    "押上",
    "錦糸町",
)

NEGATIVE_TERMS = (
    "欲しい",
    "探してる",
    "買いたい",
    "飲んだ",
    "レビュー",
    "バー",
    "抽選",
    "応募",
    "買取",
    "転売",
    "オークション",
    "メルカリ",
)


def summarize_text(text: str, max_length: int = 160) -> str:
    summary = " ".join(text.split())
    if len(summary) <= max_length:
        return summary
    if max_length <= 3:
        return "." * max_length
    return summary[: max_length - 3].rstrip() + "..."


def evaluate_candidate(candidate: Candidate, now: datetime | None = None) -> MatchResult:
    checked_at = _coerce_datetime(now or datetime.now(timezone.utc))
    posted_at = _coerce_datetime(candidate.posted_at) if candidate.posted_at else None
    full_text = f"{candidate.title} {candidate.text}"
    summary = summarize_text(candidate.text)

    products = _find_terms(full_text, PRODUCT_TERMS)
    purchase_terms = _find_terms(full_text, PURCHASE_TERMS)
    locations = _find_terms(full_text, TOKYO_LOCATION_TERMS)
    negative_terms = _find_terms(full_text, NEGATIVE_TERMS)

    if posted_at is None:
        return MatchResult(False, summary, products, purchase_terms, locations, negative_terms, "unknown_posted_at")

    age_seconds = (checked_at - posted_at).total_seconds()
    if age_seconds > 48 * 60 * 60:
        return MatchResult(False, summary, products, purchase_terms, locations, negative_terms, "older_than_48_hours")

    if not products:
        return MatchResult(False, summary, products, purchase_terms, locations, negative_terms, "missing_product")

    if not purchase_terms:
        return MatchResult(False, summary, products, purchase_terms, locations, negative_terms, "missing_purchase_context")

    if not locations:
        return MatchResult(False, summary, products, purchase_terms, locations, negative_terms, "missing_tokyo_location")

    if negative_terms:
        return MatchResult(False, summary, products, purchase_terms, locations, negative_terms, "negative_intent")

    return MatchResult(True, summary, products, purchase_terms, locations)


def _coerce_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _find_terms(text: str, terms: tuple[str, ...]) -> tuple[str, ...]:
    lower_text = text.lower()
    matched: list[str] = []
    for term in terms:
        haystack = lower_text if term.isascii() else text
        needle = term.lower() if term.isascii() else term
        if needle in haystack:
            matched.append(term)
    return tuple(matched)
