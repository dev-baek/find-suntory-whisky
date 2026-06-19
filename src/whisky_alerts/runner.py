from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import sys
import time
from typing import Callable, Protocol, TextIO

from whisky_alerts.classifier import (
    AllowAllWhiskyClassifier,
    ClassificationResult,
    WhiskyClassifier,
)
from whisky_alerts.logging_utils import print_log_line
from whisky_alerts.matcher import PRODUCT_TERMS, TOKYO_LOCATION_TERMS, evaluate_candidate
from whisky_alerts.models import Alert, Candidate, MatchResult
from whisky_alerts.sources import SourceConfig, fetch_source, normalize_url
from whisky_alerts.storage import Repository
from whisky_alerts.translator import NullTranslator, Translator


class Notifier(Protocol):
    def notify(self, alert: Alert) -> None:
        pass


SourceFetcher = Callable[[SourceConfig, str, datetime], list[Candidate]]


@dataclass(frozen=True)
class RunSummary:
    source_count: int
    candidate_count: int
    alert_count: int
    error_count: int


class CrawlRunner:
    def __init__(
        self,
        *,
        repository: Repository,
        sources: tuple[SourceConfig, ...],
        notifier: Notifier,
        user_agent: str,
        source_fetcher: SourceFetcher | None = None,
        now_fn: Callable[[], datetime] | None = None,
        lookback_hours: int = 48,
        log_stream: TextIO | None = None,
        translator: Translator | None = None,
        whisky_classifier: WhiskyClassifier | None = None,
        ai_min_confidence: float = 0.65,
        product_terms: tuple[str, ...] = PRODUCT_TERMS,
        location_terms: tuple[str, ...] = TOKYO_LOCATION_TERMS,
    ) -> None:
        self.repository = repository
        self.sources = sources
        self.notifier = notifier
        self.user_agent = user_agent
        self.source_fetcher = source_fetcher or _fetch_source
        self.now_fn = now_fn or (lambda: datetime.now(timezone.utc))
        self.lookback_hours = lookback_hours
        self.log_stream = log_stream
        self.translator = translator or NullTranslator()
        self.whisky_classifier = whisky_classifier or AllowAllWhiskyClassifier()
        self.ai_min_confidence = ai_min_confidence
        self.product_terms = product_terms
        self.location_terms = location_terms

    def run_once(self) -> RunSummary:
        started_at = self.now_fn()
        candidate_count = 0
        alert_count = 0
        error_count = 0

        self._log(
            f"[SCAN] checking {len(self.sources)} sources "
            f"lookback_hours={self.lookback_hours}"
        )
        for source in self.sources:
            self._log(
                f"[SCAN] source={source.name} "
                f"type={source.type} "
                f"url={_compact(source.url, max_length=120)}"
            )
            try:
                candidates = self.source_fetcher(source, self.user_agent, started_at)
            except Exception as exc:
                error_count += 1
                print_log_line(
                    f"[WARN] source failed: {source.name}: {exc}",
                    stream=sys.stderr,
                    now=self.now_fn(),
                )
                continue

            self._log(f"[SCAN] source={source.name} candidates={len(candidates)}")
            for candidate in candidates:
                candidate_count += 1
                url = normalize_url(candidate.url)
                if self.repository.has_seen_url(url):
                    self._log(f"[SKIP] source={candidate.source} reason=duplicate url={url}")
                    continue

                match = evaluate_candidate(
                    candidate,
                    now=started_at,
                    lookback_hours=self.lookback_hours,
                    product_terms=self.product_terms,
                    location_terms=self.location_terms,
                )
                if not match.is_match or candidate.posted_at is None:
                    self._log(
                        f"[SKIP] source={candidate.source} "
                        f"reason={match.reason} "
                        f"title={_compact(candidate.title)} "
                        f"url={_compact(url, max_length=120)}"
                    )
                    continue

                classification = self._classify_match(candidate, match)
                self._log(
                    f"[AI] source={candidate.source} "
                    f"verdict={'whisky' if classification.is_whisky else 'other'} "
                    f"confidence={classification.confidence:.2f} "
                    f"category={classification.category} "
                    f"reason={_compact(classification.reason)} "
                    f"url={_compact(url, max_length=120)}"
                )
                if (
                    not classification.is_whisky
                    or classification.confidence < self.ai_min_confidence
                ):
                    self.repository.mark_seen_url(
                        url,
                        source=candidate.source,
                        first_seen_at=started_at,
                    )
                    self._log(
                        f"[SKIP] source={candidate.source} "
                        f"reason=ai_not_whisky "
                        f"confidence={classification.confidence:.2f} "
                        f"ai_reason={_compact(classification.reason)} "
                        f"url={_compact(url, max_length=120)}"
                    )
                    continue

                translated_summary = self._translate_summary(match.summary, url)
                alert = Alert(
                    source=candidate.source,
                    url=url,
                    title=candidate.title,
                    summary=match.summary,
                    posted_at=candidate.posted_at,
                    products=match.products,
                    locations=match.locations,
                    translated_summary=translated_summary,
                    ai_confidence=classification.confidence,
                    ai_reason=classification.reason,
                    ai_category=classification.category,
                )
                self._log(
                    f"[MATCH] source={candidate.source} "
                    f"products={','.join(match.products)} "
                    f"locations={','.join(match.locations)} "
                    f"url={url}"
                )
                self.notifier.notify(alert)
                inserted = self.repository.mark_seen_url(
                    url,
                    source=candidate.source,
                    first_seen_at=started_at,
                )
                if inserted:
                    self.repository.record_alert(alert, sent_at=started_at)
                    alert_count += 1

        ended_at = self.now_fn()
        summary = RunSummary(
            source_count=len(self.sources),
            candidate_count=candidate_count,
            alert_count=alert_count,
            error_count=error_count,
        )
        self.repository.record_run(
            started_at=started_at,
            ended_at=ended_at,
            source_count=summary.source_count,
            candidate_count=summary.candidate_count,
            alert_count=summary.alert_count,
            error_count=summary.error_count,
        )
        return summary

    def _log(self, message: str) -> None:
        print_log_line(
            message,
            stream=self.log_stream or sys.stdout,
            now=self.now_fn(),
        )

    def _translate_summary(self, summary: str, url: str) -> str:
        try:
            translated = self.translator.translate_ja_to_ko(summary)
        except Exception as exc:
            print_log_line(
                f"[WARN] translation failed: {url}: {exc}",
                stream=sys.stderr,
                now=self.now_fn(),
            )
            return ""
        return translated.strip()

    def _classify_match(self, candidate: Candidate, match: MatchResult) -> ClassificationResult:
        try:
            return self.whisky_classifier.classify(candidate, match)
        except Exception as exc:
            print_log_line(
                f"[WARN] AI classification failed: {candidate.url}: {exc}",
                stream=sys.stderr,
                now=self.now_fn(),
            )
            return ClassificationResult(
                is_whisky=True,
                confidence=1.0,
                category="ai_error_fallback",
                reason="AI 분류 실패로 키워드 매칭만 사용했습니다.",
            )

    def run_forever(self, interval_seconds: int) -> None:
        while True:
            summary = self.run_once()
            self._log(
                "[RUN] "
                f"sources={summary.source_count} "
                f"candidates={summary.candidate_count} "
                f"alerts={summary.alert_count} "
                f"errors={summary.error_count}"
            )
            time.sleep(interval_seconds)


def _fetch_source(source: SourceConfig, user_agent: str, fetched_at: datetime) -> list[Candidate]:
    return fetch_source(source, user_agent=user_agent, fetched_at=fetched_at)


def _compact(value: str, max_length: int = 80) -> str:
    text = " ".join(value.split())
    if len(text) <= max_length:
        return text
    return text[: max_length - 3].rstrip() + "..."
