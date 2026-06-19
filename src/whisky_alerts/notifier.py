from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
from datetime import datetime
from typing import Callable, TextIO

from whisky_alerts.logging_utils import print_log_line
from whisky_alerts.models import Alert


_AUTO_DETECT = object()
DEFAULT_NOTIFICATION_APP_PATH = (
    Path.home()
    / "Library"
    / "Application Support"
    / "Whisky Alert"
    / "Whisky Alert Notifier.app"
)
DEFAULT_NOTIFICATION_STATE_DIR = Path("data/notification-state")


class MultiNotifier:
    def __init__(self, notifiers) -> None:
        self.notifiers = tuple(notifiers)

    def notify(self, alert: Alert) -> None:
        for notifier in self.notifiers:
            notifier.notify(alert)


class ConsoleNotifier:
    def __init__(
        self,
        stream: TextIO | None = None,
        now_fn: Callable[[], datetime] | None = None,
    ) -> None:
        self.stream = stream or sys.stdout
        self.now_fn = now_fn

    def notify(self, alert: Alert) -> None:
        title, body = format_notification(alert)
        print_log_line(
            f"[ALERT] {title}",
            stream=self.stream,
            now=self.now_fn() if self.now_fn else None,
        )
        print(body, file=self.stream)
        print(alert.url, file=self.stream)


class MacOSNotifier:
    def __init__(
        self,
        notification_app_path: str | Path | None | object = _AUTO_DETECT,
        state_dir: str | Path = DEFAULT_NOTIFICATION_STATE_DIR,
    ):
        if notification_app_path is _AUTO_DETECT:
            app_path = DEFAULT_NOTIFICATION_APP_PATH
            notification_app_path = app_path if app_path.exists() else None
        self.notification_app_path = (
            Path(notification_app_path) if notification_app_path else None
        )
        self.state_dir = Path(state_dir)

    def notify(self, alert: Alert) -> None:
        if self.notification_app_path:
            self._write_native_app_state(alert)

        command = self.build_command(alert)
        try:
            subprocess.run(command, check=True)
        except subprocess.CalledProcessError:
            if self.notification_app_path:
                subprocess.run(self._build_osascript_command(alert), check=True)
                return
            raise

    def build_command(self, alert: Alert) -> list[str]:
        if self.notification_app_path:
            return ["open", "-n", str(self.notification_app_path)]

        return self._build_osascript_command(alert)

    def _write_native_app_state(self, alert: Alert) -> None:
        title, body = format_popup_notification(alert)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        (self.state_dir / "title.txt").write_text(title, encoding="utf-8")
        (self.state_dir / "body.txt").write_text(body, encoding="utf-8")
        (self.state_dir / "url.txt").write_text(alert.url, encoding="utf-8")
        (self.state_dir / "mode.txt").write_text("notify", encoding="utf-8")

    def _build_osascript_command(self, alert: Alert) -> list[str]:
        title, body = format_popup_notification(alert)
        script = (
            "display notification "
            f"{_applescript_string(body)} "
            "with title "
            f"{_applescript_string(title)}"
        )
        return ["osascript", "-e", script]


def format_notification(alert: Alert) -> tuple[str, str]:
    product = ", ".join(alert.products) if alert.products else "Suntory"
    location = alert.locations[0] if alert.locations else "Tokyo"
    title = f"Suntory whisky found: {product}"
    body_parts = [
        f"{location} / {alert.title}",
        f"원문: {alert.summary}",
    ]
    if alert.translated_summary:
        body_parts.append(f"번역: {alert.translated_summary}")
    if alert.ai_reason:
        confidence = round(alert.ai_confidence * 100)
        body_parts.append(f"AI: 실제 위스키 가능성 {confidence}% - {alert.ai_reason}")
    body_parts.append(f"URL: {alert.url}")
    body = "\n".join(body_parts)
    return title, body


def format_popup_notification(alert: Alert) -> tuple[str, str]:
    product = ", ".join(alert.products) if alert.products else "Suntory"
    location = alert.locations[0] if alert.locations else "Tokyo"
    title = f"Suntory whisky found: {product}"
    body_parts = [
        f"{location} / {_limit(alert.title, 72)}",
        f"원문: {_limit(_popup_text(alert.summary), 72)}",
    ]
    if alert.translated_summary:
        body_parts.append(f"번역: {_limit(_popup_text(alert.translated_summary), 72)}")
    body_parts.append(f"URL: {alert.url}")
    body_parts.append("클릭하면 Chrome에서 열립니다.")
    return title, "\n".join(body_parts)


def _applescript_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _limit(value: str, max_length: int) -> str:
    text = " ".join(value.split())
    if len(text) <= max_length:
        return text
    return text[: max_length - 3].rstrip() + "..."


def _popup_text(value: str) -> str:
    text = " ".join(value.split())
    for marker in (" Thanks to ", " http://", " https://"):
        if marker in text:
            text = text.split(marker, 1)[0]
    return text
