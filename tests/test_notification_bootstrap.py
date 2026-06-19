from pathlib import Path
import plistlib
from types import SimpleNamespace

from whisky_alerts.notification_bootstrap import (
    NOTIFIER_APP_BUNDLE_ID,
    NOTIFIER_APP_VERSION,
    ensure_notification_ready,
)


class FakeRunner:
    def __init__(self):
        self.calls = []

    def run(self, command, **kwargs):
        self.calls.append((command, kwargs))
        if Path(command[0]).name == "osacompile":
            app_path = Path(command[command.index("-o") + 1])
            contents = app_path / "Contents"
            contents.mkdir(parents=True, exist_ok=True)
            with (contents / "Info.plist").open("wb") as fh:
                plistlib.dump({"CFBundleName": "Whisky Alert Notifier"}, fh)
        if Path(command[0]).name == "iconutil":
            Path(command[command.index("-o") + 1]).write_bytes(b"icns")
        return SimpleNamespace(returncode=0)


def test_notification_bootstrap_skips_console_notifications():
    runner = FakeRunner()

    result = ensure_notification_ready(
        ["--notify", "console"],
        command_exists=lambda name: None,
        run=runner.run,
    )

    assert result == 0
    assert runner.calls == []


def test_notification_bootstrap_builds_native_notifier_app(tmp_path):
    runner = FakeRunner()
    app_path = tmp_path / "Whisky Alert Notifier.app"
    state_dir = tmp_path / "notification-state"

    result = ensure_notification_ready(
        [],
        notifier_app_path=app_path,
        state_dir=state_dir,
        command_exists=lambda name: f"/usr/bin/{name}" if name in {"iconutil", "osacompile"} else None,
        run=runner.run,
    )

    assert result == 0
    assert runner.calls[0][0][:2] == ["/usr/bin/osacompile", "-o"]
    compiled_script = " ".join(runner.calls[0][0])
    assert "display notification alertBody with title alertTitle" in compiled_script
    assert 'open -a " & quoted form of "Google Chrome"' in compiled_script
    with (app_path / "Contents" / "Info.plist").open("rb") as fh:
        info = plistlib.load(fh)
    assert info["CFBundleIdentifier"] == NOTIFIER_APP_BUNDLE_ID
    assert info["CFBundleName"] == "Whisky Alert Notifier"
    assert info["CFBundleIconFile"] == "WhiskyAlert"
    assert "CFBundleIconName" not in info
    assert info["CFBundleShortVersionString"] == NOTIFIER_APP_VERSION
    assert info["CFBundleVersion"] == NOTIFIER_APP_VERSION
    assert "LSUIElement" not in info
    assert (app_path / "Contents" / "Resources" / "WhiskyAlert.icns").read_bytes() == b"icns"
    assert (app_path / "Contents" / "Resources" / "applet.icns").read_bytes() == b"icns"
    assert any(call[0][:3] == ["/usr/bin/iconutil", "-c", "icns"] for call in runner.calls)
    assert any(call[0][:4] == ["codesign", "--force", "--deep", "--sign"] for call in runner.calls)
    assert (app_path / "Contents" / "Resources" / "whisky_alert_notifier.version").read_text(
        encoding="utf-8"
    ) == NOTIFIER_APP_VERSION


def test_notification_bootstrap_continues_without_osacompile():
    runner = FakeRunner()

    result = ensure_notification_ready(
        [],
        command_exists=lambda name: None,
        run=runner.run,
    )

    assert result == 0
    assert runner.calls == []
