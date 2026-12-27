import base64
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Callable

PROJECT_ROOT = Path(__file__).resolve().parent.parent
APP_REG_NAME = "BiliNote"
RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"

_NOTIFIER_LOCK = threading.Lock()
_TRAY_NOTIFIER: Callable[[str, str], None] | None = None


def register_notifier(fn: Callable[[str, str], None] | None) -> None:
    """Register an active system-tray notification callback (called by tray_app.py)."""
    with _NOTIFIER_LOCK:
        global _TRAY_NOTIFIER
        _TRAY_NOTIFIER = fn


def is_tray_mode() -> bool:
    with _NOTIFIER_LOCK:
        return _TRAY_NOTIFIER is not None


def _autostart_command() -> str:
    pythonw = PROJECT_ROOT / ".venv" / "Scripts" / "pythonw.exe"
    exe = pythonw if pythonw.is_file() else Path(sys.executable)
    script = PROJECT_ROOT / "tray_app.py"
    return f'"{exe}" "{script}" --no-browser'


def get_autostart_enabled() -> bool:
    if os.name != "nt":
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, APP_REG_NAME)
            return bool(val and "tray_app.py" in str(val))
    except OSError:
        return False


def set_autostart_enabled(enabled: bool) -> bool:
    if os.name != "nt":
        return False
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, APP_REG_NAME, 0, winreg.REG_SZ, _autostart_command())
        else:
            try:
                winreg.DeleteValue(key, APP_REG_NAME)
            except FileNotFoundError:
                pass
    return get_autostart_enabled()


def _ps_balloon_notify(title: str, message: str) -> None:
    if os.name != "nt":
        return
    title_b64 = base64.b64encode(title[:63].encode("utf-8")).decode("ascii")
    msg_b64 = base64.b64encode(message[:240].encode("utf-8")).decode("ascii")
    script = (
        "Add-Type -AssemblyName System.Windows.Forms;"
        "Add-Type -AssemblyName System.Drawing;"
        f"$t=[System.Text.Encoding]::UTF8.GetString([System.Convert]::FromBase64String('{title_b64}'));"
        f"$m=[System.Text.Encoding]::UTF8.GetString([System.Convert]::FromBase64String('{msg_b64}'));"
        "$n=New-Object System.Windows.Forms.NotifyIcon;"
        "$n.Icon=[System.Drawing.SystemIcons]::Information;"
        "$n.BalloonTipTitle=$t;$n.BalloonTipText=$m;$n.Visible=$true;"
        "$n.ShowBalloonTip(6000);Start-Sleep -Milliseconds 6500;$n.Dispose();"
    )
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    try:
        subprocess.Popen(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", script],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
        )
    except OSError:
        pass


def send_desktop_notification(title: str, message: str) -> bool:
    """Trigger a native Windows desktop notification without blocking the event loop."""
    clean_title = (title or "BiliNote").strip()[:64]
    clean_msg = (message or "").strip()[:240]
    if not clean_msg:
        return False

    with _NOTIFIER_LOCK:
        notifier = _TRAY_NOTIFIER

    if notifier is not None:
        try:
            notifier(clean_title, clean_msg)
            return True
        except Exception:
            pass

    if os.name == "nt":
        threading.Thread(
            target=_ps_balloon_notify,
            args=(clean_title, clean_msg),
            daemon=True,
        ).start()
        return True
    return False


def notify_task_finished(video_title: str, success: bool, detail: str = "") -> None:
    short_title = (video_title or "B 站视频").strip()
    if len(short_title) > 36:
        short_title = short_title[:36] + "…"
    if success:
        body = f"《{short_title}》总结文档已生成"
        if detail:
            body += f"\n{detail[:100]}"
        send_desktop_notification("BiliNote · 解析完成", body)
    else:
        body = f"《{short_title}》处理未完成"
        if detail:
            body += f"\n{detail[:100]}"
        send_desktop_notification("BiliNote · 任务异常", body)
