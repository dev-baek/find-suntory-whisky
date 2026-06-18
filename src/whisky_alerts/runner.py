from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import sys
import time
from typing import Callable, Protocol

from whisky_alerts.matcher import evaluate_candidate
from whisky_alerts.models import Alert, Candidate
from whisky_alerts.sources import SourceConfig, fetch_source, normalize_url
from whisky_alerts.storage import Repository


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
    ) -> None:
        self.repository = repository
        self.sources = sources
        self.notifier = notifier
        self.user_agent = user_agent
        self.source_fetcher = source_fetcher or _fetch_source
        self.now_fn = now_fn or (lambda: datetime.now(timezone.utc))

    def run_once(self) -> RunSummary:
        started_at = self.now_fn()
        candidate_count = 0
        alert_count = 0
        error_count = 0

        for source in self.sources:
            try:
                candidates = self.source_fetcher(source, self.user_agent, started_at)
            except Exception as exc:
                error_count += 1
                print(f"[WARN] source failed: {source.name}: {exc}", file=sys.stderr)
                continue

            for candidate in candidates:
                candidate_count += 1
                url = normalize_url(candidate.url)
                if self.repository.has_seen_url(url):
                    continue

                match = evaluate_candidate(candidate, now=started_at)
                if not match.is_match or candidate.posted_at is None:
                    continue

                alert = Alert(
                    source=candidate.source,
                    url=url,
                    title=candidate.title,
                    summary=match.summary,
                    posted_at=candidate.posted_at,
                    products=match.products,
                    locations=match.locations,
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

    def run_forever(self, interval_seconds: int) -> None:
        while True:
            summary = self.run_once()
            print(
                "[RUN] "
                f"sources={summary.source_count} "
                f"candidates={summary.candidate_count} "
                f"alerts={summary.alert_count} "
                f"errors={summary.error_count}"
            )
            time.sleep(interval_seconds)


def _fetch_source(source: SourceConfig, user_agent: str, fetched_at: datetime) -> list[Candidate]:
    return fetch_source(source, user_agent=user_agent, fetched_at=fetched_at)
