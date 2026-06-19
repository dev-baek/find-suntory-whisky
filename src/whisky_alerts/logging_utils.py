from __future__ import annotations

from datetime import datetime
import sys
from typing import TextIO
from zoneinfo import ZoneInfo


JST = ZoneInfo("Asia/Tokyo")


def format_log_line(message: str, *, now: datetime | None = None) -> str:
    current = now or datetime.now(JST)
    if current.tzinfo is None:
        current = current.replace(tzinfo=JST)
    current = current.astimezone(JST)
    return f"{current.strftime('%Y-%m-%d %H:%M:%S')} JST {message}"


def print_log_line(
    message: str,
    *,
    stream: TextIO | None = None,
    now: datetime | None = None,
) -> None:
    print(format_log_line(message, now=now), file=stream or sys.stdout, flush=True)
