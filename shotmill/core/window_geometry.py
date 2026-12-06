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
from ctypes import wintypes as wt
from typing import Tuple

MONITOR_DEFAULTTONEAREST = 2
MONITOR_DEFAULTTOPRIMARY = 1
GA_ROOT = 2
SWP_NOSIZE = 0x0001
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010


class MonitorInfo(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD),
        ("rcMonitor", wt.RECT),
        ("rcWork", wt.RECT),
        ("flags", wt.DWORD),
    ]

_user32 = ctypes.windll.user32
_user32.GetAncestor.argtypes = (wt.HWND, wt.UINT)
_user32.GetAncestor.restype = wt.HWND
_user32.MonitorFromPoint.argtypes = (wt.POINT, wt.DWORD)
_user32.MonitorFromPoint.restype = wt.HMONITOR
_user32.GetMonitorInfoW.argtypes = (wt.HMONITOR, ctypes.POINTER(MonitorInfo))
_user32.GetMonitorInfoW.restype = wt.BOOL
_user32.SetWindowPos.argtypes = (wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int,
                                 ctypes.c_int, ctypes.c_int, wt.UINT)
_user32.SetWindowPos.restype = wt.BOOL


def _monitor_at(x: int, y: int):
    return _user32.MonitorFromPoint(wt.POINT(int(x), int(y)),
                                    MONITOR_DEFAULTTONEAREST)


def work_area(x: int, y: int, fallback: Tuple[int, int, int, int]
               ) -> Tuple[int, int, int, int]:
    try:
        monitor = _monitor_at(x, y)
        info = MonitorInfo(ctypes.sizeof(MonitorInfo))
        if monitor and _user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            rect = info.rcWork
            return rect.left, rect.top, rect.right, rect.bottom
    except Exception:
        pass
    return fallback


def primary_work_area() -> Tuple[int, int, int, int]:
    try:
        monitor = _user32.MonitorFromPoint(wt.POINT(0, 0),
                                           MONITOR_DEFAULTTOPRIMARY)
        info = MonitorInfo(ctypes.sizeof(MonitorInfo))
        if monitor and _user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            rect = info.rcWork
            return rect.left, rect.top, rect.right, rect.bottom
    except Exception:
        pass
    return (0, 0, 1920, 1080)


def point_dpi(x: int, y: int, fallback: int = 96) -> int:
    try:
        monitor = _monitor_at(x, y)
        if not monitor:
            return fallback
        get_dpi = ctypes.windll.shcore.GetDpiForMonitor
    except Exception:
        return fallback
    try:
        get_dpi.argtypes = (wt.HMONITOR, ctypes.c_int, ctypes.POINTER(wt.UINT),
                            ctypes.POINTER(wt.UINT))
        get_dpi.restype = ctypes.c_long
        dx, dy = wt.UINT(), wt.UINT()
        if get_dpi(monitor, 0, ctypes.byref(dx), ctypes.byref(dy)) == 0:
            return dx.value or fallback
    except Exception:
        pass
    return fallback


def place_window(window, width: int, height: int, x: int, y: int) -> None:
    width = int(width)
    height = int(height)
    x = int(x)
    y = int(y)
    if x >= 0 and y >= 0:
        window.geometry(f"{width}x{height}+{x}+{y}")
        return

    window.geometry(f"{width}x{height}+0+0")
    try:
        window.update_idletasks()
        hwnd = _user32.GetAncestor(window.winfo_id(), GA_ROOT)
        if hwnd:
            _user32.SetWindowPos(hwnd, None, x, y, width, height,
                                 SWP_NOZORDER | SWP_NOACTIVATE)
    except Exception:
        pass
