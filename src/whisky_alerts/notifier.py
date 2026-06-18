from __future__ import annotations

import json
import subprocess
import sys
from typing import TextIO

from whisky_alerts.models import Alert


class MultiNotifier:
    def __init__(self, notifiers) -> None:
        self.notifiers = tuple(notifiers)

    def notify(self, alert: Alert) -> None:
        for notifier in self.notifiers:
            notifier.notify(alert)


class ConsoleNotifier:
    def __init__(self, stream: TextIO | None = None) -> None:
        self.stream = stream or sys.stdout

    def notify(self, alert: Alert) -> None:
        title, body = format_notification(alert)
        print(f"[ALERT] {title}", file=self.stream)
        print(body, file=self.stream)
        print(alert.url, file=self.stream)


class MacOSNotifier:
    def notify(self, alert: Alert) -> None:
        subprocess.run(self.build_command(alert), check=True)

    def build_command(self, alert: Alert) -> list[str]:
        title, body = format_notification(alert)
        script = (
            "display notification "
            f"{_applescript_string(body)} "
            "with title "
            f"{_applescript_string(title)}"
        )
        return ["osascript", "-e", script]


def format_notification(alert: Alert) -> tuple[str, str]:
    product = alert.products[0] if alert.products else "Suntory"
    location = alert.locations[0] if alert.locations else "Tokyo"
    title = f"Suntory whisky found: {product}"
    body = f"{location} / {alert.title} / {alert.summary} / {alert.url}"
    return title, body


def _applescript_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)
