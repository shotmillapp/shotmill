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
import struct
from ctypes import wintypes
from typing import Optional, Tuple

from PIL import Image

CF_DIB = 8
GMEM_MOVEABLE = 0x0002

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32


def _prepare_api() -> None:
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.EmptyClipboard.argtypes = []
    user32.EmptyClipboard.restype = wintypes.BOOL
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.SetClipboardData.restype = wintypes.HANDLE
    user32.GetClipboardData.argtypes = [wintypes.UINT]
    user32.GetClipboardData.restype = wintypes.HANDLE
    user32.CloseClipboard.argtypes = []
    user32.CloseClipboard.restype = wintypes.BOOL
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalFree.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = wintypes.LPVOID
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.restype = wintypes.BOOL
    kernel32.GlobalSize.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalSize.restype = ctypes.c_size_t

_prepare_api()


def _dib_bytes(image: Image.Image) -> bytes:
    rgb = image.convert("RGB")
    width, height = rgb.size
    row_bytes = width * 3
    pad = (4 - row_bytes % 4) % 4

    flipped = rgb.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    r, g, b = flipped.split()
    merged = Image.merge("RGB", (b, g, r)).tobytes()

    rows = []
    for y in range(height):
        row = merged[y * row_bytes:(y + 1) * row_bytes]
        if pad:
            row = row + b"\x00" * pad
        rows.append(row)

    body = b"".join(rows)
    header = struct.pack("<IiiHHIIiiII", 40, width, height, 1, 24, 0,
                         len(body), 0, 0, 0, 0)
    return header + body


def set_image(image: Image.Image) -> bool:
    if image is None or image.width == 0 or image.height == 0:
        return False
    try:
        data = _dib_bytes(image)
    except Exception:
        return False

    for _ in range(10):
        if user32.OpenClipboard(None):
            break
        import time
        time.sleep(0.05)
    else:
        return False

    handle = None
    try:
        user32.EmptyClipboard()
        handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        if not handle:
            return False
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return False
        try:
            ctypes.memmove(ptr, data, len(data))
        finally:
            kernel32.GlobalUnlock(handle)
        if not user32.SetClipboardData(CF_DIB, handle):
            return False
        # The clipboard owns the memory now.
        handle = None
        return True
    finally:
        if handle:
            kernel32.GlobalFree(handle)
        user32.CloseClipboard()


def get_image_size() -> Optional[Tuple[int, int]]:
    if not user32.OpenClipboard(None):
        return None
    try:
        handle = user32.GetClipboardData(CF_DIB)
        if not handle:
            return None
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return None
        try:
            header = struct.unpack("<IiiHH", ctypes.string_at(ptr, 16))
        finally:
            kernel32.GlobalUnlock(handle)
        _size, width, height = header[0], header[1], header[2]
        return int(width), int(abs(height))
    except Exception:
        return None
    finally:
        user32.CloseClipboard()
