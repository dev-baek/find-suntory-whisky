from datetime import datetime, timezone

from whisky_alerts.models import Alert
from whisky_alerts.notifier import ConsoleNotifier, MacOSNotifier, MultiNotifier


NOW = datetime(2026, 6, 18, 12, 0, tzinfo=timezone.utc)


def make_alert() -> Alert:
    return Alert(
        source="fixture",
        url="https://example.test/post/1",
        title='白州 "special"',
        summary="新宿で白州を買えた。",
        posted_at=NOW,
        products=("白州",),
        locations=("新宿",),
    )


def test_console_notifier_prints_url_and_summary(capsys):
    notifier = ConsoleNotifier()

    notifier.notify(make_alert())

    output = capsys.readouterr().out
    assert "https://example.test/post/1" in output
    assert "新宿で白州を買えた。" in output
    assert "白州" in output


def test_macos_notifier_builds_safe_osascript_command():
    command = MacOSNotifier().build_command(make_alert())

    assert command[0] == "osascript"
    assert command[1] == "-e"
    script = command[2]
    assert "display notification" in script
    assert '\\"special\\"' in script
    assert "https://example.test/post/1" in script
    assert "Suntory whisky found: 白州" in script


def test_multi_notifier_sends_to_each_notifier():
    calls = []

    class FakeNotifier:
        def __init__(self, name):
            self.name = name

        def notify(self, alert):
            calls.append((self.name, alert.url))

    notifier = MultiNotifier((FakeNotifier("a"), FakeNotifier("b")))

    notifier.notify(make_alert())

    assert calls == [
        ("a", "https://example.test/post/1"),
        ("b", "https://example.test/post/1"),
    ]
