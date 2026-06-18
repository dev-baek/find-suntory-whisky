from __future__ import annotations

import argparse
from pathlib import Path

from whisky_alerts.notifier import ConsoleNotifier, MacOSNotifier, MultiNotifier
from whisky_alerts.runner import CrawlRunner
from whisky_alerts.sources import load_config
from whisky_alerts.storage import Repository


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="whisky_alerts",
        description="Find recent Tokyo Suntory whisky purchase reports.",
    )
    parser.add_argument("--config", default="config/sources.yml")
    parser.add_argument("--once", action="store_true", help="Run one crawl and exit.")
    parser.add_argument(
        "--notify",
        choices=("macos", "console"),
        default="macos",
        help="Notification backend.",
    )
    args = parser.parse_args()

    config = load_config(Path(args.config))
    notifier = (
        ConsoleNotifier()
        if args.notify == "console"
        else MultiNotifier((MacOSNotifier(), ConsoleNotifier()))
    )
    runner = CrawlRunner(
        repository=Repository(config.database_path),
        sources=config.sources,
        notifier=notifier,
        user_agent=config.user_agent,
    )

    if args.once:
        summary = runner.run_once()
        print(
            "[RUN] "
            f"sources={summary.source_count} "
            f"candidates={summary.candidate_count} "
            f"alerts={summary.alert_count} "
            f"errors={summary.error_count}"
        )
        return 0

    runner.run_forever(interval_seconds=config.poll_interval_minutes * 60)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
