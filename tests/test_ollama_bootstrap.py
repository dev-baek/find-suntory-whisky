from dataclasses import replace
from types import SimpleNamespace

from whisky_alerts.ollama_bootstrap import ensure_ollama_ready
from whisky_alerts.sources import AppConfig


def make_config(**overrides) -> AppConfig:
    config = AppConfig(
        poll_interval_minutes=30,
        lookback_hours=8760,
        product_terms=("白州", "響", "山崎", "山﨑"),
        location_terms=("東京", "都内", "新宿", "渋谷", "池袋"),
        ai_classification_enabled=True,
        ai_provider="ollama",
        openai_model="gpt-test",
        ollama_model="qwen-test",
        ollama_base_url="http://127.0.0.1:11434",
        ollama_auto_pull=True,
        ai_classification_timeout_seconds=20,
        ai_min_confidence=0.65,
        translation_enabled=True,
        translation_timeout_seconds=8,
        database_path="data/test.sqlite3",
        user_agent="test-agent",
        sources=(),
    )
    return replace(config, **overrides)


class FakeHTTP:
    def __init__(self, failures_before_success=0):
        self.failures_before_success = failures_before_success
        self.calls = 0

    def get(self, url, timeout):
        self.calls += 1
        if self.calls <= self.failures_before_success:
            raise RuntimeError("not ready")
        return SimpleNamespace(raise_for_status=lambda: None)


class FakeRunner:
    def __init__(self, show_returncode=1):
        self.show_returncode = show_returncode
        self.calls = []

    def run(self, command, **kwargs):
        self.calls.append((command, kwargs))
        if command[:2] == ["ollama", "show"]:
            return SimpleNamespace(returncode=self.show_returncode)
        return SimpleNamespace(returncode=0)

    def popen(self, command, **kwargs):
        self.calls.append((command, kwargs))
        return SimpleNamespace(pid=1234)


def test_ensure_ollama_ready_skips_non_ollama_provider(tmp_path):
    runner = FakeRunner()

    result = ensure_ollama_ready(
        make_config(ai_provider="openai"),
        command_exists=lambda name: None,
        run=runner.run,
        popen=runner.popen,
        http=FakeHTTP(),
        sleep=lambda seconds: None,
        log_dir=tmp_path,
    )

    assert result == 0
    assert runner.calls == []


def test_ensure_ollama_ready_installs_starts_and_pulls_model(tmp_path):
    runner = FakeRunner(show_returncode=1)
    available_commands = {"brew": "/opt/homebrew/bin/brew"}

    def command_exists(name):
        if name in available_commands:
            return available_commands[name]
        return None

    result = ensure_ollama_ready(
        make_config(),
        command_exists=command_exists,
        run=runner.run,
        popen=runner.popen,
        http=FakeHTTP(failures_before_success=1),
        sleep=lambda seconds: None,
        log_dir=tmp_path,
    )

    assert result == 0
    assert runner.calls[0][0] == ["brew", "install", "ollama"]
    assert runner.calls[1][0] == ["ollama", "serve"]
    assert runner.calls[1][1]["start_new_session"] is True
    assert runner.calls[1][1]["close_fds"] is True
    assert runner.calls[2][0] == ["ollama", "show", "qwen-test"]
    assert runner.calls[3][0] == ["ollama", "pull", "qwen-test"]


def test_ensure_ollama_ready_does_not_pull_existing_model(tmp_path):
    runner = FakeRunner(show_returncode=0)

    result = ensure_ollama_ready(
        make_config(),
        command_exists=lambda name: f"/usr/local/bin/{name}" if name == "ollama" else None,
        run=runner.run,
        popen=runner.popen,
        http=FakeHTTP(),
        sleep=lambda seconds: None,
        log_dir=tmp_path,
    )

    assert result == 0
    assert [call[0] for call in runner.calls] == [["ollama", "show", "qwen-test"]]
