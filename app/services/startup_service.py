"""Per-user Windows startup registration."""

from __future__ import annotations

import subprocess
import sys


def configure_startup(enabled: bool) -> None:
    import winreg

    key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            if getattr(sys, "frozen", False):
                command = subprocess.list2cmdline([sys.executable])
            else:
                command = subprocess.list2cmdline([sys.executable, "-m", "app.main"])
            winreg.SetValueEx(key, "SurenaDownloadManager", 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, "SurenaDownloadManager")
            except FileNotFoundError:
                return
