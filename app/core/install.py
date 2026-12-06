# Copyright (C) 2026 Shotmill contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Install location and Start with Windows.

Shotmill-Setup.exe (installer/shotmill.iss) installs into install_dir(),
writes the same Run value as set_autostart() and checks APP_MUTEX to find
a running Shotmill before it replaces or removes files.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional

APP_NAME = "Shotmill"

APP_VERSION = "1.0.0"

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

# Keep in sync with AppMutex in installer/shotmill.iss.
APP_MUTEX = "ShotmillRunning"

_exe_name = f"{APP_NAME}.exe"
_mutex_handle = None


def install_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "Programs" / APP_NAME


def installed_exe(target_dir: Optional[Path] = None) -> Path:
    return (target_dir or install_dir()) / _exe_name


def is_installed(target_dir: Optional[Path] = None) -> bool:
    return installed_exe(target_dir).exists()


def current_exe() -> Optional[Path]:
    if getattr(sys, "frozen", False):
        return Path(sys.executable)
    return None


def autostart_command(exe: Path) -> str:
    return f'"{exe}" --minimized'


def _winreg():
    import winreg

    return winreg


def autostart_value(run_key: str = RUN_KEY) -> Optional[str]:
    try:
        winreg = _winreg()
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, run_key) as key:
            value, _ = winreg.QueryValueEx(key, APP_NAME)
            return str(value)
    except Exception:
        return None


def autostart_enabled(run_key: str = RUN_KEY) -> bool:
    return autostart_value(run_key) is not None


def set_autostart(enabled: bool, exe: Optional[Path] = None,
                  run_key: str = RUN_KEY) -> bool:
    winreg = _winreg()
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, run_key) as key:
            if not enabled:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
                return True
            target = exe or installed_exe()
            if not target.exists():
                return False
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, autostart_command(target))
        return True
    except Exception:
        return False


def hold_app_mutex(name: str = APP_MUTEX) -> bool:
    """Mark Shotmill as running for the installer until the process exits."""
    global _mutex_handle
    if _mutex_handle:
        return True
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        _mutex_handle = kernel32.CreateMutexW(None, False, name)
        return bool(_mutex_handle)
    except Exception:
        return False
