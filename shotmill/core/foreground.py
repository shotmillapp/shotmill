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

GW_HWNDNEXT = 2
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TOPMOST = 0x00000008
DWMWA_CLOAKED = 14


class _Win32:
    def __init__(self) -> None:
        import ctypes
        from ctypes import wintypes

        self._ctypes = ctypes
        self._wintypes = wintypes
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.GetForegroundWindow.restype = wintypes.HWND
        user32.GetForegroundWindow.argtypes = []
        user32.GetTopWindow.restype = wintypes.HWND
        user32.GetTopWindow.argtypes = [wintypes.HWND]
        user32.GetWindow.restype = wintypes.HWND
        user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
        user32.GetWindowLongW.restype = wintypes.LONG
        user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.GetWindowRect.restype = wintypes.BOOL
        user32.GetWindowRect.argtypes = [wintypes.HWND,
                                         ctypes.POINTER(wintypes.RECT)]
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD
        user32.GetWindowThreadProcessId.argtypes = [
            wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        for name in ("IsWindow", "IsWindowVisible", "IsIconic",
                     "SetForegroundWindow"):
            func = getattr(user32, name)
            func.restype = wintypes.BOOL
            func.argtypes = [wintypes.HWND]
        self.user32 = user32
        try:
            self.dwmapi = ctypes.WinDLL("dwmapi")
        except Exception:
            self.dwmapi = None

    def foreground(self):
        return self.user32.GetForegroundWindow()

    def pid(self, hwnd) -> int:
        pid = self._wintypes.DWORD()
        self.user32.GetWindowThreadProcessId(hwnd, self._ctypes.byref(pid))
        return pid.value

    def usable(self, hwnd) -> bool:
        user32 = self.user32
        return bool(user32.IsWindow(hwnd) and user32.IsWindowVisible(hwnd)
                    and not user32.IsIconic(hwnd))

    def windows(self):
        hwnd = self.user32.GetTopWindow(None)
        while hwnd:
            yield hwnd
            hwnd = self.user32.GetWindow(hwnd, GW_HWNDNEXT)

    def is_app_window(self, hwnd) -> bool:
        """A normal, visible app window a user could have been working in."""
        ctypes, wintypes = self._ctypes, self._wintypes
        if not self.usable(hwnd):
            return False
        ex = self.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        if ex & (WS_EX_TOOLWINDOW | WS_EX_TOPMOST):
            return False
        rect = wintypes.RECT()
        if not self.user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return False
        if rect.right - rect.left <= 1 or rect.bottom - rect.top <= 1:
            return False
        if self.dwmapi is not None:
            cloaked = wintypes.DWORD()
            if self.dwmapi.DwmGetWindowAttribute(
                    hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked),
                    ctypes.sizeof(cloaked)) == 0 and cloaked.value:
                return False
        return True

    def activate(self, hwnd) -> bool:
        return bool(self.user32.SetForegroundWindow(hwnd))


def foreground_window() -> Optional[int]:
    if sys.platform != "win32":
        return None
    try:
        return _Win32().foreground() or None
    except Exception:
        return None


_API = None


def _shared_api():
    global _API
    if _API is None:
        _API = _Win32()
    return _API


def app_foreground(api=None) -> Optional[int]:
    """The foreground window if it is an app window of another process.

    Overlays poll this while they are open, so that closing them hands the
    foreground back to the app the user used last, not to the one that was
    active when the overlay opened."""
    if api is None and sys.platform != "win32":
        return None
    try:
        api = api or _shared_api()
        hwnd = api.foreground()
        if hwnd and api.pid(hwnd) != os.getpid() and api.is_app_window(hwnd):
            return hwnd
    except Exception:
        pass
    return None


def owns_foreground(hwnd: Optional[int], api=None) -> bool:
    """True when `hwnd` is the foreground window."""
    if not hwnd or (api is None and sys.platform != "win32"):
        return False
    try:
        api = api or _shared_api()
        return int(api.foreground() or 0) == int(hwnd)
    except Exception:
        return False


def restore_foreground(previous: Optional[int], api=None) -> bool:
    """If one of our windows has the foreground, hand it to `previous`.

    When `previous` is gone, hidden or minimized (for example the hidden tray
    window when the capture was started from the tray menu), hand it to the
    topmost app window of another process instead. Returns True when the
    foreground was handed over."""
    if api is None and sys.platform != "win32":
        return False
    try:
        api = api or _Win32()
        own = os.getpid()
        current = api.foreground()
        if not current or current == previous or api.pid(current) != own:
            return False
        target = None
        if previous and api.usable(previous):
            target = previous
        else:
            for hwnd in api.windows():
                if api.pid(hwnd) != own and api.is_app_window(hwnd):
                    target = hwnd
                    break
        if not target:
            return False
        return api.activate(target)
    except Exception:
        return False
