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

A pip installation runs the shotmill.exe launcher that pip creates.
pip_integrate() adds its Start menu shortcut, pip_cleanup() removes it.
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


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def launcher_exe() -> Optional[Path]:
    """The shotmill.exe launcher that pip created for this Python, if any."""
    import sysconfig

    dirs = [sysconfig.get_path("scripts")]
    try:
        dirs.append(sysconfig.get_path("scripts", f"{os.name}_user"))
    except KeyError:
        pass
    for directory in dirs:
        if directory:
            candidate = Path(directory) / "shotmill.exe"
            if candidate.exists():
                return candidate
    return None


def current_exe() -> Optional[Path]:
    """The program that Start with Windows and shortcuts should run."""
    if is_frozen():
        return Path(sys.executable)
    return launcher_exe()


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


def start_menu_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs"


def start_menu_shortcut(programs_dir: Optional[Path] = None) -> Path:
    return (programs_dir or start_menu_dir()) / f"{APP_NAME}.lnk"


def make_shortcut(target: Path, link: Path, icon: Optional[Path] = None) -> bool:
    """Create a Windows shortcut with the WScript.Shell COM object."""
    from .process import hidden_run

    def quote(value: object) -> str:
        return str(value).replace("'", "''")

    lines = [
        f"$s = (New-Object -ComObject WScript.Shell).CreateShortcut('{quote(link)}')",
        f"$s.TargetPath = '{quote(target)}'",
        f"$s.WorkingDirectory = '{quote(Path.home())}'",
        f"$s.Description = '{APP_NAME}'",
    ]
    if icon is not None and icon.exists():
        lines.append(f"$s.IconLocation = '{quote(icon)}'")
    lines.append("$s.Save()")
    try:
        link.parent.mkdir(parents=True, exist_ok=True)
        result = hidden_run(["powershell", "-NoProfile", "-NonInteractive",
                             "-Command", "; ".join(lines)],
                            capture_output=True, timeout=60)
        return result.returncode == 0 and link.exists()
    except Exception:
        return False


def package_icon() -> Path:
    return Path(__file__).resolve().parent.parent / "shotmill.ico"


def pip_integrate(programs_dir: Optional[Path] = None) -> bool:
    """Add a Start menu shortcut for a pip installation.

    Does nothing for the exe, when Setup has installed Shotmill (its shortcut
    has the same name) or when the shortcut already exists. Returns True if
    a shortcut was created.
    """
    launcher = None if is_frozen() else launcher_exe()
    link = start_menu_shortcut(programs_dir)
    if launcher is None or is_installed() or link.exists():
        return False
    return make_shortcut(launcher, link, package_icon())


def pip_cleanup(programs_dir: Optional[Path] = None,
                run_key: str = RUN_KEY) -> list:
    """Undo pip_integrate() and Start with Windows before pip uninstall."""
    done = []
    launcher = launcher_exe()
    value = autostart_value(run_key)
    if launcher is not None and value == autostart_command(launcher):
        set_autostart(False, run_key=run_key)
        done.append("Start with Windows disabled")
    link = start_menu_shortcut(programs_dir)
    if link.exists() and not is_installed():
        try:
            link.unlink()
            done.append(f"Removed {link}")
        except OSError as exc:
            done.append(f"Could not remove {link}: {exc}")
    return done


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
