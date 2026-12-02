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
from ctypes import wintypes

from PIL import Image

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32

try:
    user32.SetProcessDPIAware()
except Exception:
    pass

PW_RENDERFULLCONTENT = 0x00000002
DIB_RGB_COLORS = 0


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


def _hwnd(widget) -> int:
    try:
        return int(widget.wm_frame(), 16)
    except Exception:
        return int(widget.winfo_id())


def grab_widget(widget) -> Image.Image:
    hwnd = _hwnd(widget)
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    width = max(1, rect.right - rect.left)
    height = max(1, rect.bottom - rect.top)

    hdc = user32.GetWindowDC(hwnd)
    mdc = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, width, height)
    old = gdi32.SelectObject(mdc, bmp)
    try:
        user32.PrintWindow(hwnd, mdc, PW_RENDERFULLCONTENT)
        buf = ctypes.create_string_buffer(width * height * 4)
        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = width
        bmi.bmiHeader.biHeight = -height
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = 0
        gdi32.GetDIBits(mdc, bmp, 0, height, buf, ctypes.byref(bmi), DIB_RGB_COLORS)
        return Image.frombuffer("RGB", (width, height), buf, "raw", "BGRX", 0, 1)
    finally:
        gdi32.SelectObject(mdc, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mdc)
        user32.ReleaseDC(hwnd, hdc)


def grab_widget_dc(widget) -> Image.Image:
    hwnd = _hwnd(widget)
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    width = max(1, rect.right - rect.left)
    height = max(1, rect.bottom - rect.top)

    hdc = user32.GetWindowDC(hwnd)
    mdc = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, width, height)
    old = gdi32.SelectObject(mdc, bmp)
    try:
        gdi32.BitBlt(mdc, 0, 0, width, height, hdc, 0, 0, 0x00CC0020)
        buf = ctypes.create_string_buffer(width * height * 4)
        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = width
        bmi.bmiHeader.biHeight = -height
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = 0
        gdi32.GetDIBits(mdc, bmp, 0, height, buf, ctypes.byref(bmi), DIB_RGB_COLORS)
        return Image.frombuffer("RGB", (width, height), buf, "raw", "BGRX", 0, 1)
    finally:
        gdi32.SelectObject(mdc, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mdc)
        user32.ReleaseDC(hwnd, hdc)


def grab(cap, virtual, widget=None) -> Image.Image:
    try:
        return cap.grab(virtual)
    except Exception:
        if widget is None:
            raise
        return grab_widget(widget)


def grab_region(cap, region, widget=None, origin=(0, 0)) -> Image.Image:
    try:
        return cap.grab(region)
    except Exception:
        if widget is None:
            raise
        img = grab_widget(widget)
        x, y, w, h = region
        ox, oy = origin
        return img.crop((x - ox, y - oy, x - ox + w, y - oy + h))


def make_pattern(width: int, height: int, seed: int = 7) -> Image.Image:
    import numpy as np

    rng = np.random.default_rng(seed)
    bh, bw = max(1, height // 8), max(1, width // 8)
    arr = rng.integers(0, 256, (bh, bw, 3), dtype=np.uint8)
    return Image.fromarray(arr, "RGB").resize((width, height), Image.NEAREST)


def grab_background(cap, virtual, widget=None):
    return grab(cap, virtual, widget)
