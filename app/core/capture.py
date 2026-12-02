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
import ctypes.wintypes as wt
import threading
from typing import Optional, Tuple

from PIL import Image

try:
    import mss

    _MSS_FACTORY = getattr(mss, "MSS", None) or mss.mss
except Exception:
    mss = None
    _MSS_FACTORY = None

Rect = Tuple[int, int, int, int]

_DXGI_SHARED = None
_DXGI_LOCK = threading.Lock()


def shared_dxgi():
    global _DXGI_SHARED
    with _DXGI_LOCK:
        if _DXGI_SHARED is None:
            try:
                from .dxgi_capture import DxgiCapture
                capture = DxgiCapture()
            except Exception:
                return None
            _DXGI_SHARED = capture if capture.available else None
        return _DXGI_SHARED


class ScreenCapture:
    def __init__(self, use_dxgi: bool = True) -> None:
        self._sct = None
        self._lock = threading.Lock()
        self._dxgi = None
        self._dxgi_failed = False
        self.mode = "gdi"
        self.dxgi_error: Optional[str] = None
        if use_dxgi:
            self._init_dxgi()

    def _init_dxgi(self) -> None:
        capture = shared_dxgi()
        if capture is not None:
            self._dxgi = capture
            self.mode = "dxgi"
        else:
            self.dxgi_error = 'DXGI unavailable'

    def _session(self):
        if self._sct is None:
            self._sct = _MSS_FACTORY()
        return self._sct

    def virtual_geometry(self) -> Rect:
        with self._lock:
            mon = self._session().monitors[0]
        return int(mon["left"]), int(mon["top"]), int(mon["width"]), int(mon["height"])

    def primary_geometry(self) -> Rect:
        with self._lock:
            mon = self._session().monitors[1]
        return int(mon["left"]), int(mon["top"]), int(mon["width"]), int(mon["height"])

    def grab(self, region: Optional[Rect] = None,
             dxgi_timeout_ms: int = 250,
             with_cursor: bool = False) -> Image.Image:
        if self._dxgi is not None and not self._dxgi_failed:
            image = self._grab_dxgi(region, dxgi_timeout_ms)
            if image is not None:
                self.mode = "dxgi"
                return self._with_cursor(image, region, with_cursor)
        return self._with_cursor(self._grab_gdi(region), region, with_cursor)

    @staticmethod
    def _with_cursor(image: Image.Image, region: Optional[Rect],
                     with_cursor: bool) -> Image.Image:
        if not with_cursor:
            return image
        try:
            from .cursor import draw_cursor
            return draw_cursor(image, region)
        except Exception:
            return image

    def _grab_dxgi(self, region: Optional[Rect],
                   timeout_ms: int = 250) -> Optional[Image.Image]:
        capture = self._dxgi
        if capture is None:
            return None
        try:
            if region is not None and not capture.contains(region):
                return None
            image = capture.grab(region, timeout_ms=timeout_ms)
        except Exception as exc:
            self.dxgi_error = str(exc)
            image = None
        if image is None:
            self.dxgi_error = capture.error or 'DXGI did not return the frame'

            if capture.error and capture.error == getattr(capture, "BLACK_FRAME_ERROR", None):
                self._dxgi_failed = True
        return image

    def _grab_gdi(self, region: Optional[Rect]) -> Image.Image:
        self.mode = "gdi"
        with self._lock:
            sct = self._session()
            if region is None:
                mon = sct.monitors[0]
            else:
                left, top, width, height = region
                mon = {"left": left, "top": top, "width": width, "height": height}
            raw = sct.grab(mon)
            return Image.frombytes("RGB", raw.size, raw.rgb)

    def close(self) -> None:
        with self._lock:
            if self._sct is not None:
                try:
                    self._sct.close()
                except Exception:
                    pass
                self._sct = None

user32 = ctypes.windll.user32


def _set_dpi_awareness() -> None:
    try:
        if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass

_set_dpi_awareness()


def active_window_rect() -> Optional[Rect]:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    rect = wt.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    left, top = rect.left, rect.top
    right, bottom = rect.right, rect.bottom
    width, height = right - left, bottom - top
    if width <= 0 or height <= 0:
        return None
    return int(left), int(top), int(width), int(height)


def active_window_title() -> str:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ""
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def window_title_for_rect(rect: Rect) -> str:
    hwnd = user32.GetForegroundWindow()
    if hwnd:
        r = wt.RECT()
        if user32.GetWindowRect(hwnd, ctypes.byref(r)):
            if abs(r.left - rect[0]) < 8 and abs(r.top - rect[1]) < 8:
                return active_window_title()
    return ""
