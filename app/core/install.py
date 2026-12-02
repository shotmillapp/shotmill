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

from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

from .process import hidden_run

APP_NAME = "Shotmill"

APP_VERSION = "1.0.0"
PUBLISHER = "Shotmill"

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Shotmill"

FOLDERID_Desktop = "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}"
FOLDERID_Programs = "{A77F5D77-2E2B-44C3-A6A2-ABA601054A51}"
FOLDERID_LocalAppData = "{F1B32785-6FBA-4FCF-9D55-7B8E7F157091}"

_exe_name = f"{APP_NAME}.exe"


def known_folder(folder_id: str) -> Path:
    try:
        shell = ctypes.windll.shell32
        shell.SHGetKnownFolderPath.restype = ctypes.c_void_p
        buffer = ctypes.c_void_p()
        if shell.SHGetKnownFolderPath(ctypes.c_void_p(folder_id), 0, None,
                                      ctypes.byref(buffer)) == 0:
            address = ctypes.wstring_at(buffer)
            ctypes.windll.ole32.CoTaskMemFree(buffer)
            return Path(address)
    except Exception:
        pass
    home = Path.home()
    if folder_id == FOLDERID_Desktop:
        return home / "Desktop"
    if folder_id == FOLDERID_Programs:
        base = os.environ.get("APPDATA") or str(home / "AppData" / "Roaming")
        return Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    base = os.environ.get("LOCALAPPDATA") or str(home / "AppData" / "Local")
    return Path(base)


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
            command = f'"{target}" --minimized'
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, command)
        return True
    except Exception:
        return False


def write_uninstall_entry(target_dir: Optional[Path] = None,
                          uninstall_key: str = UNINSTALL_KEY) -> bool:
    winreg = _winreg()
    target = installed_exe(target_dir)
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, uninstall_key) as key:
            winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
            winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, APP_VERSION)
            winreg.SetValueEx(key, "Publisher", 0, winreg.REG_SZ, PUBLISHER)
            winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, str(target.parent))
            winreg.SetValueEx(key, "DisplayIcon", 0, winreg.REG_SZ, str(target))
            winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ,
                              f'"{target}" --uninstall')
            winreg.SetValueEx(key, "NoModify", 0, winreg.REG_DWORD, 1)
            winreg.SetValueEx(key, "NoRepair", 0, winreg.REG_DWORD, 1)
        return True
    except Exception:
        return False


def remove_uninstall_entry(uninstall_key: str = UNINSTALL_KEY) -> bool:
    winreg = _winreg()
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, uninstall_key, 0,
                            winreg.KEY_ALL_ACCESS) as key:
            while True:
                try:
                    name = winreg.EnumValue(key, 0)[0]
                except OSError:
                    break
                winreg.DeleteValue(key, name)
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, uninstall_key)
        return True
    except Exception:
        return False


def make_shortcut(target: Path, link: Path, arguments: str = "",
                  working_dir: Optional[Path] = None,
                  description: str = "", icon: Optional[Path] = None) -> bool:
    link.parent.mkdir(parents=True, exist_ok=True)

    def quote(value: str) -> str:
        return value.replace("'", "''")

    parts = [
        f"$s = (New-Object -ComObject WScript.Shell).CreateShortcut('{quote(str(link))}')",
        f"$s.TargetPath = '{quote(str(target))}'",
        f"$s.Arguments = '{quote(arguments)}'",
        f"$s.WorkingDirectory = '{quote(str(working_dir or target.parent))}'",
        f"$s.Description = '{quote(description or APP_NAME)}'",
    ]
    if icon is not None and icon.exists():
        parts.append(f"$s.IconLocation = '{quote(str(icon))}'")
    parts.append("$s.Save()")
    script = "; ".join(parts)
    try:
        result = hidden_run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, timeout=30)
        return result.returncode == 0 and link.exists()
    except Exception:
        return False


def shortcut_paths(desktop_dir: Optional[Path] = None,
                   programs_dir: Optional[Path] = None) -> List[Path]:
    links = []
    programs = programs_dir if programs_dir is not None else known_folder(FOLDERID_Programs)
    links.append(Path(programs) / f"{APP_NAME}.lnk")
    desktop = desktop_dir if desktop_dir is not None else known_folder(FOLDERID_Desktop)
    links.append(Path(desktop) / f"{APP_NAME}.lnk")
    return links


def schedule_folder_removal(directory: Path, attempts: int = 20) -> bool:
    directory = Path(directory)
    if not directory.exists():
        return False
    quoted = str(directory)
    body = (
        "ping -n 2 127.0.0.1 >nul & "
        f'rmdir /s /q "{quoted}" & '
        f'if not exist "{quoted}" exit /b 0'
    )
    command = f"cmd /d /c for /L %i in (1,1,{attempts}) do @({body})"
    flags = 0
    for name in ("DETACHED_PROCESS", "CREATE_NEW_PROCESS_GROUP"):
        flags |= getattr(subprocess, name, 0)
    try:
        subprocess.Popen(command, creationflags=flags,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, close_fds=True)
        return True
    except Exception:
        return False


def install(exe: Optional[Path] = None, target_dir: Optional[Path] = None,
            autostart: bool = True, shortcuts: bool = True,
            desktop_dir: Optional[Path] = None,
            programs_dir: Optional[Path] = None,
            run_key: str = RUN_KEY,
            uninstall_key: str = UNINSTALL_KEY) -> List[str]:
    log: List[str] = []
    source = exe or current_exe()
    if source is None or not Path(source).exists():
        log.append('Shotmill.exe was not found.')
        return log
    source = Path(source)
    directory = Path(target_dir) if target_dir is not None else install_dir()
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / _exe_name

    if source.resolve() != target.resolve():
        shutil.copy2(str(source), str(target))
    log.append(f"Program: {target}")

    uninstaller = directory / f"Uninstall {APP_NAME}.exe"
    try:
        if source.resolve() != uninstaller.resolve():
            shutil.copy2(str(source), str(uninstaller))
        log.append(f"Removal: {uninstaller}")
    except Exception as exc:
        log.append(f"Could not create the uninstaller: {exc}")

    if shortcuts:
        for link in shortcut_paths(desktop_dir, programs_dir):
            ok = make_shortcut(target, link, arguments="",
                               working_dir=directory,
                               description=f"{APP_NAME} — screenshot and video recording",
                               icon=target)
            log.append(f"Shortcut: {link} ({'created' if ok else 'failed'})")

    if write_uninstall_entry(directory, uninstall_key):
        log.append('Uninstall entry added to Installed apps.')

    if autostart:
        ok = set_autostart(True, target, run_key)
        log.append(f"Start with Windows: {'enabled' if ok else 'could not enable'}")

    return log


def uninstall(target_dir: Optional[Path] = None,
              remove_shortcuts: bool = True,
              desktop_dir: Optional[Path] = None,
              programs_dir: Optional[Path] = None,
              run_key: str = RUN_KEY,
              uninstall_key: str = UNINSTALL_KEY) -> List[str]:
    log: List[str] = []
    directory = Path(target_dir) if target_dir is not None else install_dir()

    set_autostart(False, None, run_key)
    log.append('Start with Windows is disabled.')

    if remove_shortcuts:
        for link in shortcut_paths(desktop_dir, programs_dir):
            try:
                if link.exists():
                    link.unlink()
                    log.append(f"Shortcut removed: {link}")
            except Exception as exc:
                log.append(f"Could not remove the shortcut {link}: {exc}")

    remove_uninstall_entry(uninstall_key)
    log.append('Uninstall entry removed from Installed apps.')

    try:
        if directory.exists():
            busy = []
            for item in directory.iterdir():
                try:
                    item.unlink()
                except Exception:
                    busy.append(item.name)
            if not busy:
                directory.rmdir()
                log.append(f"Folder deleted: {directory}")
            else:
                if schedule_folder_removal(directory):
                    log.append('The folder will be removed after Shotmill closes: '
                               f"{directory}")
                else:
                    log.append(f"Failed to delete the folder {directory} "
                               f"(busy: {', '.join(busy)})")
        else:
            log.append(f"No folder: {directory}")
    except Exception as exc:
        log.append(f"Failed to delete the folder {directory}: {exc}")
    return log
