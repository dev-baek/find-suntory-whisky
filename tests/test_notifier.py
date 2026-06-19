from dataclasses import replace
from datetime import datetime, timezone
import subprocess

from whisky_alerts.models import Alert

from whisky_alerts.notifier import ConsoleNotifier, MacOSNotifier, MultiNotifier, format_notification


NOW = datetime(2026, 6, 18, 12, 0, tzinfo=timezone.utc)


def make_alert() -> Alert:
    return Alert(
        source="fixture",
        url="https://example.test/post/1",
        title='白州 "special"',
        summary="新宿で白州を買えた。",
        translated_summary="신주쿠에서 하쿠슈를 살 수 있었다.",
        ai_confidence=0.91,
        ai_reason="도쿄 매장에서 하쿠슈 병 구매를 말합니다.",
        ai_category="whisky_purchase",
        posted_at=NOW,
        products=("白州",),
        locations=("新宿",),
    )


def make_long_alert() -> Alert:
    return Alert(
        source="fixture",
        url="https://x.com/tateomif/status/2067014116963934214",
        title="Tateomi Fujino (@tateomif)",
        summary=(
            "池袋 西武の外商部さんのご手配により、 山崎 12年が定価で 購入 できました。 "
            "Thanks to a kind arrangement by Ikebukuro Seibu, I could purchase "
            "Yamazaki 12 Year Old at the catalog price. #白州 #ウィスキー #山崎"
        ),
        translated_summary=(
            "이케부쿠로 세이부의 외상부씨의 수배에 의해, 야마자키 12년이 "
            "정가로 구입할 수 있었습니다. Thanks to a kind arrangement by "
            "Ikebukuro Seibu, I could purchase Yamazaki 12 Year Old at the catalog price."
        ),
        ai_confidence=0.95,
        ai_reason="池袋西武外商部で山崎12年が定価で購入。東京の実際の購入記録",
        ai_category="whisky_purchase",
        posted_at=NOW,
        products=("白州", "山崎", "Yamazaki"),
        locations=("池袋",),
    )


def test_console_notifier_prints_url_and_summary(capsys):
    notifier = ConsoleNotifier(now_fn=lambda: NOW)

    notifier.notify(make_alert())

    output = capsys.readouterr().out
    assert output.startswith("2026-06-18 21:00:00 JST [ALERT] Suntory whisky found: 白州")
    assert "https://example.test/post/1" in output
    assert "원문: 新宿で白州を買えた。" in output
    assert "번역: 신주쿠에서 하쿠슈를 살 수 있었다." in output
    assert "AI: 실제 위스키 가능성 91% - 도쿄 매장에서 하쿠슈 병 구매를 말합니다." in output
    assert "新宿で白州を買えた。" in output
    assert "白州" in output


def test_macos_notifier_builds_safe_osascript_command():
    command = MacOSNotifier(notification_app_path=None).build_command(make_alert())

    assert command[0] == "osascript"
    assert command[1] == "-e"
    script = command[2]
    assert "display notification" in script
    assert '\\"special\\"' in script
    assert "https://example.test/post/1" in script
    assert "원문: 新宿で白州を買えた。" in script
    assert "번역: 신주쿠에서 하쿠슈를 살 수 있었다." in script
    assert "AI: 실제 위스키 가능성 91% - 도쿄 매장에서 하쿠슈 병 구매를 말합니다." not in script
    assert "Suntory whisky found: 白州" in script


def test_macos_notifier_uses_native_notifier_app_command(tmp_path):
    app_path = tmp_path / "Whisky Alert Notifier.app"
    command = MacOSNotifier(notification_app_path=app_path).build_command(make_alert())

    assert command == ["open", "-n", str(app_path)]


def test_macos_notifier_uses_compact_popup_message_for_long_alerts():
    command = MacOSNotifier(notification_app_path=None).build_command(make_long_alert())

    message = command[2]

    assert len(message) <= 420
    assert "URL: https://x.com/tateomif/status/2067014116963934214" in message
    assert "클릭하면 Chrome에서 열립니다." in message
    assert "Thanks to" not in message


def test_macos_notifier_writes_native_app_state_before_opening(tmp_path, monkeypatch):
    calls = []

    def fake_run(command, check):
        calls.append(command)
        return None

    monkeypatch.setattr(subprocess, "run", fake_run)

    app_path = tmp_path / "Whisky Alert Notifier.app"
    state_dir = tmp_path / "notification-state"

    MacOSNotifier(notification_app_path=app_path, state_dir=state_dir).notify(make_alert())

    assert calls == [["open", "-n", str(app_path)]]
    assert (state_dir / "mode.txt").read_text(encoding="utf-8") == "notify"
    assert (state_dir / "url.txt").read_text(encoding="utf-8") == "https://example.test/post/1"
    assert (state_dir / "title.txt").read_text(encoding="utf-8") == "Suntory whisky found: 白州"
    body = (state_dir / "body.txt").read_text(encoding="utf-8")
    assert "원문: 新宿で白州を買えた。" in body
    assert "번역: 신주쿠에서 하쿠슈를 살 수 있었다." in body


def test_macos_notifier_falls_back_when_native_app_open_fails(tmp_path, monkeypatch):
    calls = []

    def fake_run(command, check):
        calls.append(command)
        if command[0] == "open":
            raise subprocess.CalledProcessError(1, command)
        return None

    monkeypatch.setattr(subprocess, "run", fake_run)

    MacOSNotifier(
        notification_app_path=tmp_path / "Whisky Alert Notifier.app",
        state_dir=tmp_path / "notification-state",
    ).notify(make_alert())

    assert calls[0][:2] == ["open", "-n"]
    assert calls[1][:2] == ["osascript", "-e"]


def test_notification_title_lists_all_matched_products():
    title, _body = format_notification(replace(make_alert(), products=("白州", "山崎", "Yamazaki")))

    assert title == "Suntory whisky found: 白州, 山崎, Yamazaki"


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
