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

"""Give the foreground back to the window that had it before an overlay.

When a focused overlay window is destroyed, Windows activates another window
of the same thread, which is the Shotmill main window. That pulls the main
window over the app the user was capturing. Handing the foreground back
before the overlay closes avoids it.
"""

from __future__ import annotations

import os
import sys
from typing import Optional


def _api():
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetForegroundWindow.argtypes = []
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND,
                                                ctypes.POINTER(wintypes.DWORD)]
    for name in ("IsWindow", "IsWindowVisible", "IsIconic",
                 "SetForegroundWindow"):
        func = getattr(user32, name)
        func.restype = wintypes.BOOL
        func.argtypes = [wintypes.HWND]

    def pid_of(hwnd) -> int:
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return pid.value

    return user32, pid_of


def foreground_window() -> Optional[int]:
    if sys.platform != "win32":
        return None
    try:
        user32, _pid_of = _api()
        return user32.GetForegroundWindow() or None
    except Exception:
        return None


def restore_foreground(previous: Optional[int], api=None) -> bool:
    """Make `previous` the foreground window again if one of our windows has
    the foreground now. Returns True when the foreground was handed back."""
    if not previous or (api is None and sys.platform != "win32"):
        return False
    try:
        user32, pid_of = api or _api()
        current = user32.GetForegroundWindow()
        if not current or current == previous:
            return False
        if pid_of(current) != os.getpid():
            return False
        if not (user32.IsWindow(previous) and user32.IsWindowVisible(previous)):
            return False
        if user32.IsIconic(previous):
            return False
        return bool(user32.SetForegroundWindow(previous))
    except Exception:
        return False
