from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import time
from typing import Callable, TextIO

import requests

from whisky_alerts.logging_utils import print_log_line
from whisky_alerts.sources import AppConfig, load_config


CommandExists = Callable[[str], str | None]
RunCommand = Callable[..., subprocess.CompletedProcess]
PopenCommand = Callable[..., subprocess.Popen]
Sleep = Callable[[float], None]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ollama_bootstrap",
        description="Install/start Ollama and pull the configured local model.",
        add_help=False,
    )
    parser.add_argument("--config", default="config/sources.yml")
    args, _unknown = parser.parse_known_args(argv)

    config = load_config(args.config)
    return ensure_ollama_ready(config)


def ensure_ollama_ready(
    config: AppConfig,
    *,
    command_exists: CommandExists = shutil.which,
    run: RunCommand = subprocess.run,
    popen: PopenCommand = subprocess.Popen,
    http=requests,
    sleep: Sleep = time.sleep,
    log_stream: TextIO | None = None,
    log_dir: str | Path = "data",
) -> int:
    stream = log_stream or sys.stdout
    if (
        not config.ai_classification_enabled
        or config.ai_provider != "ollama"
        or not config.ollama_auto_pull
    ):
        return 0

    if not command_exists("ollama"):
        if not command_exists("brew"):
            print_log_line(
                "[OLLAMA] ollama command not found and Homebrew is unavailable.",
                stream=stream,
            )
            return 1
        print_log_line("[OLLAMA] installing Ollama with Homebrew", stream=stream)
        run(["brew", "install", "ollama"], check=True)

    if not _ollama_api_ready(config.ollama_base_url, http=http):
        print_log_line("[OLLAMA] starting local Ollama server", stream=stream)
        _start_ollama_server(popen=popen, log_dir=log_dir)
        if not _wait_for_ollama(config.ollama_base_url, http=http, sleep=sleep):
            print_log_line(
                "[OLLAMA] local Ollama server did not become ready.",
                stream=stream,
            )
            return 1

    show_result = run(
        ["ollama", "show", config.ollama_model],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    if show_result.returncode != 0:
        print_log_line(
            f"[OLLAMA] pulling local model {config.ollama_model}",
            stream=stream,
        )
        run(["ollama", "pull", config.ollama_model], check=True)

    return 0


def _ollama_api_ready(base_url: str, *, http=requests) -> bool:
    try:
        response = http.get(f"{base_url.rstrip('/')}/api/tags", timeout=2)
        response.raise_for_status()
    except Exception:
        return False
    return True


def _wait_for_ollama(
    base_url: str,
    *,
    http=requests,
    sleep: Sleep = time.sleep,
    attempts: int = 30,
) -> bool:
    for _attempt in range(attempts):
        if _ollama_api_ready(base_url, http=http):
            return True
        sleep(1)
    return False


def _start_ollama_server(
    *,
    popen: PopenCommand = subprocess.Popen,
    log_dir: str | Path = "data",
) -> None:
    path = Path(log_dir)
    path.mkdir(parents=True, exist_ok=True)
    log_path = path / "ollama.log"
    with log_path.open("ab") as fh:
        popen(
            ["ollama", "serve"],
            stdout=fh,
            stderr=fh,
            start_new_session=True,
            close_fds=True,
        )


if __name__ == "__main__":
    raise SystemExit(main())
