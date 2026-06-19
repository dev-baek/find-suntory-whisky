from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class Candidate:
    source: str
    url: str
    title: str
    text: str
    posted_at: datetime | None
    fetched_at: datetime


@dataclass(frozen=True)
class MatchResult:
    is_match: bool
    summary: str
    products: tuple[str, ...] = field(default_factory=tuple)
    purchase_terms: tuple[str, ...] = field(default_factory=tuple)
    locations: tuple[str, ...] = field(default_factory=tuple)
    negative_terms: tuple[str, ...] = field(default_factory=tuple)
    reason: str = ""


@dataclass(frozen=True)
class Alert:
    source: str
    url: str
    title: str
    summary: str
    posted_at: datetime
    products: tuple[str, ...]
    locations: tuple[str, ...]
    translated_summary: str = ""
    ai_confidence: float = 0.0
    ai_reason: str = ""
    ai_category: str = ""
