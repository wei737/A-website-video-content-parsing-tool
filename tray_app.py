import argparse
import logging
import os
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from logging.handlers import RotatingFileHandler
from pathlib import Path

from PIL import Image, ImageDraw
import pystray
import uvicorn

PROJECT_ROOT = Path(__file__).resolve().parent
DATA_DIR = PROJECT_ROOT / "data"
LOG_FILE = DATA_DIR / "server.log"
APP_URL = "http://127.0.0.1:8000"
HEALTH_URL = f"{APP_URL}/api/health"


def _suppress_child_consoles() -> None:
    """Prevent third-party libs (e.g. yt-dlp/ffmpeg) from flashing console windows under pythonw.exe."""
    if os.name != "nt":
        return
    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    new_console = getattr(subprocess, "CREATE_NEW_CONSOLE", 0x00000010)
    orig_init = subprocess.Popen.__init__
    if getattr(orig_init, "_bilinote_patched", False):
        return

    def _patched_init(self, *args, **kwargs):
        flags = kwargs.get("creationflags", 0)
        if not (flags & new_console):
            kwargs["creationflags"] = flags | no_window
        return orig_init(self, *args, **kwargs)

    _patched_init._bilinote_patched = True
    subprocess.Popen.__init__ = _patched_init


def _setup_headless_streams() -> None:
    """pythonw.exe sets sys.stdout/sys.stderr to None; redirect them to a UTF-8 log file."""
    _suppress_child_consoles()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if sys.stdout is None or sys.stderr is None:
        log_stream = LOG_FILE.open("a", encoding="utf-8", buffering=1)
        if sys.stdout is None:
            sys.stdout = log_stream
        if sys.stderr is None:
            sys.stderr = log_stream

    handler = RotatingFileHandler(LOG_FILE, maxBytes=2 * 1024 * 1024, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    if not any(isinstance(h, RotatingFileHandler) for h in root_logger.handlers):
        root_logger.addHandler(handler)


def _is_server_alive(timeout: float = 0.8) -> bool:
    try:
        with urllib.request.urlopen(HEALTH_URL, timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def _create_tray_icon() -> Image.Image:
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    # Rounded BiliNote pink badge
    draw.rounded_rectangle((4, 12, 60, 56), radius=14, fill=(251, 114, 153, 255))
    # Cute TV antennae
    draw.line((20, 4, 27, 13), fill=(251, 114, 153, 255), width=4)
    draw.line((44, 4, 37, 13), fill=(251, 114, 153, 255), width=4)
    # White play triangle
    draw.polygon([(26, 23), (26, 45), (45, 34)], fill=(255, 255, 255, 255))
    return img


def main() -> None:
    parser = argparse.ArgumentParser(description="BiliNote silent background tray runner")
    parser.add_argument("--no-browser", action="store_true", help="Do not open browser automatically on launch")
    args = parser.parse_args()

    os.chdir(PROJECT_ROOT)
    _setup_headless_streams()

    # Single-instance check: if already running, just open Web UI and exit cleanly.
    if _is_server_alive():
        if not args.no_browser:
            webbrowser.open(APP_URL)
        return

    from backend import desktop
    from backend.main import app

    uvicorn_config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=8000,
        reload=False,
        log_level="info",
        access_log=False,
        log_config=None,
    )
    server = uvicorn.Server(uvicorn_config)
    server.install_signal_handlers = lambda: None

    server_thread = threading.Thread(target=server.run, name="bilinote-uvicorn", daemon=True)
    server_thread.start()

    # Wait briefly until HTTP server responds before opening browser.
    for _ in range(40):
        if _is_server_alive(timeout=0.3):
            break
        time.sleep(0.15)

    if not args.no_browser:
        webbrowser.open(APP_URL)

    def on_open(icon, item=None):
        webbrowser.open(APP_URL)

    def on_toggle_autostart(icon, item):
        try:
            current = desktop.get_autostart_enabled()
            next_state = desktop.set_autostart_enabled(not current)
            icon.notify(
                "已开启开机自启动（下次开机静默驻留托盘）" if next_state else "已关闭开机自启动",
                "BiliNote",
            )
            icon.update_menu()
        except Exception as exc:
            logging.exception("Toggle autostart failed: %s", exc)

    def on_test_notify(icon, item):
        desktop.send_desktop_notification(
            "BiliNote · 通知测试",
            "视频总结文档完成后，系统会自动弹出类似提醒。",
        )

    def on_open_log(icon, item):
        if LOG_FILE.is_file() and os.name == "nt":
            os.startfile(str(LOG_FILE))

    def on_quit(icon, item):
        desktop.register_notifier(None)
        server.should_exit = True
        icon.stop()

    menu = pystray.Menu(
        pystray.MenuItem("打开 BiliNote 网页", on_open, default=True),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(
            "开机自启动",
            on_toggle_autostart,
            checked=lambda item: desktop.get_autostart_enabled(),
        ),
        pystray.MenuItem("测试桌面通知", on_test_notify),
        pystray.MenuItem("查看运行日志", on_open_log),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("退出 BiliNote", on_quit),
    )

    icon = pystray.Icon("BiliNote", _create_tray_icon(), "BiliNote · B站视频智能总结 (运行中)", menu)

    def _tray_notify(title: str, message: str) -> None:
        try:
            icon.notify(message, title)
        except Exception as exc:
            logging.warning("Tray notify failed: %s", exc)

    def _setup(active_icon: pystray.Icon) -> None:
        active_icon.visible = True
        desktop.register_notifier(_tray_notify)

    try:
        icon.run(setup=_setup)
    finally:
        desktop.register_notifier(None)
        server.should_exit = True
        server_thread.join(timeout=3.0)


if __name__ == "__main__":
    main()
