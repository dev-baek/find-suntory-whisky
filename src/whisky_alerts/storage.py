from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import sqlite3
from typing import Any

from whisky_alerts.models import Alert


class Repository:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def has_seen_url(self, url: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "select 1 from seen_items where url = ? limit 1",
                (url,),
            ).fetchone()
        return row is not None

    def mark_seen_url(self, url: str, source: str, first_seen_at: datetime) -> bool:
        try:
            with self._connect() as conn:
                conn.execute(
                    """
                    insert into seen_items (url, source, first_seen_at)
                    values (?, ?, ?)
                    """,
                    (url, source, _dt(first_seen_at)),
                )
        except sqlite3.IntegrityError:
            return False
        return True

    def record_alert(self, alert: Alert, sent_at: datetime) -> int:
        with self._connect() as conn:
            cursor = conn.execute(
                """
                insert into alerts (
                    source,
                    url,
                    title,
                    summary,
                    posted_at,
                    sent_at,
                    products_json,
                    locations_json
                )
                values (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    alert.source,
                    alert.url,
                    alert.title,
                    alert.summary,
                    _dt(alert.posted_at),
                    _dt(sent_at),
                    json.dumps(list(alert.products), ensure_ascii=False),
                    json.dumps(list(alert.locations), ensure_ascii=False),
                ),
            )
        return int(cursor.lastrowid)

    def record_run(
        self,
        *,
        started_at: datetime,
        ended_at: datetime,
        source_count: int,
        candidate_count: int,
        alert_count: int,
        error_count: int,
    ) -> int:
        with self._connect() as conn:
            cursor = conn.execute(
                """
                insert into runs (
                    started_at,
                    ended_at,
                    source_count,
                    candidate_count,
                    alert_count,
                    error_count
                )
                values (?, ?, ?, ?, ?, ?)
                """,
                (
                    _dt(started_at),
                    _dt(ended_at),
                    source_count,
                    candidate_count,
                    alert_count,
                    error_count,
                ),
            )
        return int(cursor.lastrowid)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.execute("pragma foreign_keys = on")
        return conn

    def _ensure_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                create table if not exists seen_items (
                    url text primary key,
                    source text not null,
                    first_seen_at text not null
                );

                create table if not exists alerts (
                    id integer primary key autoincrement,
                    source text not null,
                    url text not null,
                    title text not null,
                    summary text not null,
                    posted_at text not null,
                    sent_at text not null,
                    products_json text not null,
                    locations_json text not null
                );

                create table if not exists runs (
                    id integer primary key autoincrement,
                    started_at text not null,
                    ended_at text not null,
                    source_count integer not null,
                    candidate_count integer not null,
                    alert_count integer not null,
                    error_count integer not null
                );
                """
            )


def _dt(value: datetime) -> str:
    return value.isoformat()


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)
