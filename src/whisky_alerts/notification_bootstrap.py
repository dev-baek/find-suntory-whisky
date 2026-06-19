from __future__ import annotations

import argparse
import json
import plistlib
from pathlib import Path
import shutil
import subprocess
import struct
import sys
import tempfile
from typing import Callable, TextIO
import zlib

from whisky_alerts.logging_utils import print_log_line


CommandExists = Callable[[str], str | None]
RunCommand = Callable[..., subprocess.CompletedProcess]
DEFAULT_NOTIFIER_APP_PATH = (
    Path.home()
    / "Library"
    / "Application Support"
    / "Whisky Alert"
    / "Whisky Alert Notifier.app"
)
DEFAULT_STATE_DIR = Path("data/notification-state")
NOTIFIER_APP_BUNDLE_ID = "com.baekmingyu.whisky-alert-notifier"
NOTIFIER_APP_VERSION = "10"
LSREGISTER = (
    "/System/Library/Frameworks/CoreServices.framework/Frameworks/"
    "LaunchServices.framework/Support/lsregister"
)


def main(argv: list[str] | None = None) -> int:
    return ensure_notification_ready(sys.argv[1:] if argv is None else argv)


def ensure_notification_ready(
    argv: list[str],
    *,
    notifier_app_path: str | Path = DEFAULT_NOTIFIER_APP_PATH,
    state_dir: str | Path = DEFAULT_STATE_DIR,
    command_exists: CommandExists = shutil.which,
    run: RunCommand = subprocess.run,
    log_stream: TextIO | None = None,
) -> int:
    stream = log_stream or sys.stdout
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--notify", choices=("macos", "console"), default="macos")
    args, _unknown = parser.parse_known_args(argv)

    if args.notify != "macos":
        return 0

    app_path = Path(notifier_app_path)
    if _notifier_app_is_current(app_path):
        return 0

    osacompile = command_exists("osacompile")
    if not osacompile:
        print_log_line(
            "[NOTIFY] osacompile not found; using basic macOS notifications.",
            stream=stream,
        )
        return 0

    print_log_line(
        "[NOTIFY] building native macOS notifier app for Chrome clicks",
        stream=stream,
    )
    try:
        _build_notifier_app(
            app_path,
            state_dir=Path(state_dir),
            osacompile=osacompile,
            iconutil=command_exists("iconutil"),
            run=run,
        )
    except Exception as exc:
        print_log_line(
            f"[NOTIFY] native notifier app build failed: {exc}. "
            "Using basic macOS notifications.",
            stream=stream,
        )
    return 0


def _notifier_app_is_current(app_path: Path) -> bool:
    version_file = app_path / "Contents" / "Resources" / "whisky_alert_notifier.version"
    if not version_file.exists():
        return False
    return version_file.read_text(encoding="utf-8").strip() == NOTIFIER_APP_VERSION


def _build_notifier_app(
    app_path: Path,
    *,
    state_dir: Path,
    osacompile: str,
    iconutil: str | None,
    run: RunCommand,
) -> None:
    if app_path.exists():
        shutil.rmtree(app_path)
    app_path.parent.mkdir(parents=True, exist_ok=True)
    state_dir.mkdir(parents=True, exist_ok=True)

    tmp_dir = Path(tempfile.mkdtemp(prefix="whisky-alert-notifier-"))
    tmp_app = tmp_dir / app_path.name
    command = [osacompile, "-o", str(tmp_app)]
    for line in _notifier_applescript_lines(state_dir.resolve()):
        command.extend(["-e", line])
    run(command, check=True)
    _write_notifier_info_plist(tmp_app)

    resources = tmp_app / "Contents" / "Resources"
    resources.mkdir(parents=True, exist_ok=True)
    if iconutil:
        _write_notifier_icon(tmp_app, tmp_dir=tmp_dir, iconutil=iconutil, run=run)
    (resources / "whisky_alert_notifier.version").write_text(
        NOTIFIER_APP_VERSION,
        encoding="utf-8",
    )
    shutil.move(str(tmp_app), str(app_path))
    shutil.rmtree(tmp_dir, ignore_errors=True)
    run(["xattr", "-cr", str(app_path)], check=False)
    run(["codesign", "--force", "--deep", "--sign", "-", str(app_path)], check=False)
    if Path(LSREGISTER).exists():
        run([LSREGISTER, "-f", str(app_path)], check=False)
    run(["killall", "NotificationCenter"], check=False)
    run(["killall", "usernoted"], check=False)


def _write_notifier_info_plist(app_path: Path) -> None:
    info_path = app_path / "Contents" / "Info.plist"
    with info_path.open("rb") as fh:
        info = plistlib.load(fh)
    info["CFBundleIdentifier"] = NOTIFIER_APP_BUNDLE_ID
    info["CFBundleName"] = "Whisky Alert Notifier"
    info["CFBundleIconFile"] = "WhiskyAlert"
    info.pop("CFBundleIconName", None)
    info["CFBundleShortVersionString"] = NOTIFIER_APP_VERSION
    info["CFBundleVersion"] = NOTIFIER_APP_VERSION
    info.pop("LSUIElement", None)
    with info_path.open("wb") as fh:
        plistlib.dump(info, fh)


def _write_notifier_icon(
    app_path: Path,
    *,
    tmp_dir: Path,
    iconutil: str,
    run: RunCommand,
) -> None:
    iconset = tmp_dir / "WhiskyAlert.iconset"
    iconset.mkdir(parents=True, exist_ok=True)
    icon_specs = {
        "icon_16x16.png": 16,
        "icon_16x16@2x.png": 32,
        "icon_32x32.png": 32,
        "icon_32x32@2x.png": 64,
        "icon_128x128.png": 128,
        "icon_128x128@2x.png": 256,
        "icon_256x256.png": 256,
        "icon_256x256@2x.png": 512,
        "icon_512x512.png": 512,
        "icon_512x512@2x.png": 1024,
    }
    for filename, size in icon_specs.items():
        _write_png(iconset / filename, size, _render_icon_pixels(size))

    output = app_path / "Contents" / "Resources" / "WhiskyAlert.icns"
    run([iconutil, "-c", "icns", str(iconset), "-o", str(output)], check=True)
    shutil.copyfile(output, app_path / "Contents" / "Resources" / "applet.icns")


def _render_icon_pixels(size: int) -> bytearray:
    pixels = bytearray([0, 0, 0, 0] * size * size)

    def scale(value: float) -> int:
        return round(value * size / 1024)

    _draw_rounded_rect(
        pixels,
        size,
        scale(58),
        scale(58),
        scale(908),
        scale(908),
        scale(220),
        (16, 66, 53, 255),
    )
    _draw_circle(pixels, size, scale(742), scale(238), scale(88), (232, 176, 66, 255))
    _draw_circle(pixels, size, scale(768), scale(212), scale(32), (255, 233, 159, 210))

    _draw_rounded_rect(
        pixels,
        size,
        scale(384),
        scale(126),
        scale(158),
        scale(242),
        scale(44),
        (203, 132, 42, 255),
    )
    _draw_rounded_rect(
        pixels,
        size,
        scale(362),
        scale(92),
        scale(202),
        scale(62),
        scale(28),
        (236, 184, 82, 255),
    )
    _draw_rounded_rect(
        pixels,
        size,
        scale(300),
        scale(300),
        scale(326),
        scale(496),
        scale(72),
        (198, 118, 35, 255),
    )
    _draw_rounded_rect(
        pixels,
        size,
        scale(330),
        scale(476),
        scale(266),
        scale(172),
        scale(34),
        (250, 235, 196, 255),
    )
    _draw_rounded_rect(
        pixels,
        size,
        scale(364),
        scale(526),
        scale(198),
        scale(28),
        scale(14),
        (23, 80, 62, 255),
    )
    _draw_rounded_rect(
        pixels,
        size,
        scale(382),
        scale(580),
        scale(162),
        scale(24),
        scale(12),
        (23, 80, 62, 210),
    )
    _draw_rounded_rect(
        pixels,
        size,
        scale(346),
        scale(336),
        scale(52),
        scale(416),
        scale(24),
        (255, 221, 140, 84),
    )

    _draw_glass(pixels, size)
    return pixels


def _draw_glass(pixels: bytearray, size: int) -> None:
    def scale(value: float) -> int:
        return round(value * size / 1024)

    x0 = scale(628)
    y0 = scale(532)
    x1 = scale(822)
    y1 = scale(790)
    top_inset = scale(20)
    bottom_inset = scale(48)
    liquid_top = scale(676)
    outline = (242, 232, 204, 238)
    liquid = (219, 139, 44, 230)
    ice = (255, 244, 217, 150)

    for y in range(y0, y1):
        t = (y - y0) / max(1, y1 - y0)
        left = round(x0 + top_inset * (1 - t) + bottom_inset * t)
        right = round(x1 - top_inset * (1 - t) - bottom_inset * t)
        for x in range(left, right):
            edge = x - left < max(1, scale(10)) or right - x <= max(1, scale(10))
            bottom = y1 - y <= max(1, scale(12))
            if y >= liquid_top:
                _blend_pixel(pixels, size, x, y, liquid)
            if edge or bottom:
                _blend_pixel(pixels, size, x, y, outline)

    _draw_rounded_rect(
        pixels,
        size,
        scale(690),
        scale(612),
        scale(62),
        scale(62),
        scale(12),
        ice,
    )


def _draw_rounded_rect(
    pixels: bytearray,
    size: int,
    x: int,
    y: int,
    width: int,
    height: int,
    radius: int,
    color: tuple[int, int, int, int],
) -> None:
    x2 = x + width
    y2 = y + height
    for py in range(max(0, y), min(size, y2)):
        for px in range(max(0, x), min(size, x2)):
            dx = max(x + radius - px, 0, px - (x2 - radius - 1))
            dy = max(y + radius - py, 0, py - (y2 - radius - 1))
            if dx * dx + dy * dy <= radius * radius:
                _blend_pixel(pixels, size, px, py, color)


def _draw_circle(
    pixels: bytearray,
    size: int,
    cx: int,
    cy: int,
    radius: int,
    color: tuple[int, int, int, int],
) -> None:
    r2 = radius * radius
    for y in range(max(0, cy - radius), min(size, cy + radius + 1)):
        for x in range(max(0, cx - radius), min(size, cx + radius + 1)):
            dx = x - cx
            dy = y - cy
            if dx * dx + dy * dy <= r2:
                _blend_pixel(pixels, size, x, y, color)


def _blend_pixel(
    pixels: bytearray,
    size: int,
    x: int,
    y: int,
    color: tuple[int, int, int, int],
) -> None:
    if not (0 <= x < size and 0 <= y < size):
        return
    index = (y * size + x) * 4
    sr, sg, sb, sa = color
    if sa == 255:
        pixels[index : index + 4] = bytes(color)
        return

    da = pixels[index + 3]
    out_a = sa + da * (255 - sa) // 255
    if out_a == 0:
        return
    for offset, source in enumerate((sr, sg, sb)):
        dest = pixels[index + offset]
        pixels[index + offset] = (
            source * sa + dest * da * (255 - sa) // 255
        ) // out_a
    pixels[index + 3] = out_a


def _write_png(path: Path, size: int, pixels: bytearray) -> None:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    raw_rows = []
    row_bytes = size * 4
    for y in range(size):
        start = y * row_bytes
        raw_rows.append(b"\x00" + bytes(pixels[start : start + row_bytes]))
    data = b"".join(
        [
            b"\x89PNG\r\n\x1a\n",
            chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)),
            chunk(b"IDAT", zlib.compress(b"".join(raw_rows), 9)),
            chunk(b"IEND", b""),
        ]
    )
    path.write_bytes(data)


def _notifier_applescript_lines(state_dir: Path) -> list[str]:
    mode_file = str(state_dir / "mode.txt")
    title_file = str(state_dir / "title.txt")
    body_file = str(state_dir / "body.txt")
    url_file = str(state_dir / "url.txt")
    return [
        "on run",
        f"set modeFile to {json.dumps(mode_file)}",
        f"set titleFile to {json.dumps(title_file)}",
        f"set bodyFile to {json.dumps(body_file)}",
        f"set urlFile to {json.dumps(url_file)}",
        'set currentMode to do shell script "cat " & quoted form of modeFile',
        'set alertURL to do shell script "cat " & quoted form of urlFile',
        'if currentMode starts with "notify" then',
        'set alertTitle to do shell script "cat " & quoted form of titleFile',
        'set alertBody to do shell script "cat " & quoted form of bodyFile',
        'do shell script "printf %s " & quoted form of "open" & " > " & quoted form of modeFile',
        'display notification alertBody with title alertTitle sound name "default"',
        "else",
        'do shell script "open -a " & quoted form of "Google Chrome" & " " & quoted form of alertURL',
        "end if",
        "end run",
    ]


if __name__ == "__main__":
    raise SystemExit(main())
