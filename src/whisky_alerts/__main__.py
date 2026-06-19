from __future__ import annotations

import argparse
import os
from pathlib import Path

from whisky_alerts.classifier import build_whisky_classifier
from whisky_alerts.logging_utils import print_log_line
from whisky_alerts.notifier import ConsoleNotifier, MacOSNotifier, MultiNotifier
from whisky_alerts.runner import CrawlRunner
from whisky_alerts.sources import load_config
from whisky_alerts.storage import Repository
from whisky_alerts.translator import GoogleTranslateClient, NullTranslator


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

    _load_dotenv(Path(".env"))
    config = load_config(Path(args.config))
    whisky_classifier = build_whisky_classifier(
        enabled=config.ai_classification_enabled,
        provider=config.ai_provider,
        openai_model=config.openai_model,
        ollama_model=config.ollama_model,
        ollama_base_url=config.ollama_base_url,
        timeout_seconds=config.ai_classification_timeout_seconds,
    )
    translator = (
        GoogleTranslateClient(timeout_seconds=config.translation_timeout_seconds)
        if config.translation_enabled
        else NullTranslator()
    )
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
        lookback_hours=config.lookback_hours,
        translator=translator,
        whisky_classifier=whisky_classifier,
        ai_min_confidence=config.ai_min_confidence,
        product_terms=config.product_terms,
        location_terms=config.location_terms,
    )

    if args.once:
        summary = runner.run_once()
        print_log_line(
            "[RUN] "
            f"sources={summary.source_count} "
            f"candidates={summary.candidate_count} "
            f"alerts={summary.alert_count} "
            f"errors={summary.error_count}"
        )
        return 0

    runner.run_forever(interval_seconds=config.poll_interval_minutes * 60)
    return 0

def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = _strip_env_value(value.strip())
        if not key or not value or key in os.environ:
            continue
        os.environ[key] = value


def _strip_env_value(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


if __name__ == "__main__":
    raise SystemExit(main())
