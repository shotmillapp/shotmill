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
import threading
from ctypes import wintypes
from typing import Optional, Tuple

from PIL import Image, ImageChops

Rect = Tuple[int, int, int, int]

CURSOR_SHOWING = 0x00000001
DI_NORMAL = 0x0003
DIB_RGB_COLORS = 0
BI_RGB = 0
WHITENESS = 0x00060006
TRANSPARENT = 0x00000001

MARGIN = 96
BUFFER = MARGIN * 2

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class CURSORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("hCursor", wintypes.HANDLE),
        ("ptScreenPos", POINT),
    ]


class ICONINFO(ctypes.Structure):
    _fields_ = [
        ("fIcon", wintypes.BOOL),
        ("xHotspot", wintypes.DWORD),
        ("yHotspot", wintypes.DWORD),
        ("hbmMask", wintypes.HBITMAP),
        ("hbmColor", wintypes.HBITMAP),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", ctypes.c_long),
        ("biHeight", ctypes.c_long),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]

_lock = threading.Lock()
_cached_handle = None
_cached_image: Optional[Image.Image] = None
_cached_hotspot: Tuple[int, int] = (0, 0)


def _without_alpha(on_black: Image.Image, on_white: Image.Image) -> Image.Image:
    """Build the cursor image for a cursor that has no alpha channel.

    The text cursor and the cross are like that. Pixels that look the same on
    both backgrounds are opaque; pixels that are white on black and black on
    white invert the screen, and go to info["invert"] as a mask."""
    black, white = on_black.convert("RGB"), on_white.convert("RGB")

    def largest(image: Image.Image) -> Image.Image:
        r, g, b = image.split()
        return ImageChops.lighter(ImageChops.lighter(r, g), b)

    image = black.copy()
    image.putalpha(largest(ImageChops.difference(black, white))
                   .point(lambda v: 0 if v else 255))
    image.info["invert"] = (largest(ImageChops.subtract(black, white))
                            .point(lambda v: 255 if v else 0))
    return image


def _render_cursor(hcursor) -> Tuple[Optional[Image.Image], Tuple[int, int]]:
    icon = ICONINFO()
    if not user32.GetIconInfo(hcursor, ctypes.byref(icon)):
        return None, (0, 0)
    hotspot = (int(icon.xHotspot), int(icon.yHotspot))
    # GetIconInfo creates these bitmaps; the caller must delete them.
    for handle in (icon.hbmMask, icon.hbmColor):
        if handle:
            gdi32.DeleteObject(ctypes.c_void_p(handle))
    screen_dc = user32.GetDC(None)
    mem_dc = None
    bitmap = None
    old = None
    try:
        mem_dc = gdi32.CreateCompatibleDC(screen_dc)
        if not mem_dc:
            return None, hotspot
        info = BITMAPINFO()
        info.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        info.bmiHeader.biWidth = BUFFER
        info.bmiHeader.biHeight = -BUFFER
        info.bmiHeader.biPlanes = 1
        info.bmiHeader.biBitCount = 32
        info.bmiHeader.biCompression = BI_RGB
        bits = ctypes.c_void_p()
        bitmap = gdi32.CreateDIBSection(screen_dc, ctypes.byref(info),
                                        DIB_RGB_COLORS, ctypes.byref(bits),
                                        None, 0)
        if not bitmap or not bits:
            return None, hotspot
        old = gdi32.SelectObject(mem_dc, bitmap)

        gdi32.PatBlt(mem_dc, 0, 0, BUFFER, BUFFER, WHITENESS)
        gdi32.PatBlt(mem_dc, 0, 0, BUFFER, BUFFER, TRANSPARENT)

        if not user32.DrawIconEx(mem_dc, MARGIN - hotspot[0],
                                 MARGIN - hotspot[1], hcursor,
                                 0, 0, 0, None, DI_NORMAL):
            return None, hotspot
        gdi32.GdiFlush()
        size = BUFFER * BUFFER * 4

        def read() -> Image.Image:
            return Image.frombytes("RGBA", (BUFFER, BUFFER),
                                   ctypes.string_at(bits, size),
                                   "raw", "BGRA", 0, 1)

        image = read()
        if image.getchannel("A").getextrema()[1] == 0:
            ctypes.memset(bits, 0xFF, size)
            if user32.DrawIconEx(mem_dc, MARGIN - hotspot[0],
                                 MARGIN - hotspot[1], hcursor,
                                 0, 0, 0, None, DI_NORMAL):
                gdi32.GdiFlush()
                image = _without_alpha(image, read())
        return image, hotspot
    except Exception:
        return None, hotspot
    finally:
        try:
            if old:
                gdi32.SelectObject(mem_dc, old)
        except Exception:
            pass
        try:
            if bitmap:
                gdi32.DeleteObject(bitmap)
        except Exception:
            pass
        try:
            if mem_dc:
                gdi32.DeleteDC(mem_dc)
        except Exception:
            pass
        try:
            if screen_dc:
                user32.ReleaseDC(None, screen_dc)
        except Exception:
            pass


def cursor_image() -> Tuple[Optional[Image.Image], Tuple[int, int], Tuple[int, int]]:
    global _cached_handle, _cached_image, _cached_hotspot
    try:
        info = CURSORINFO()
        info.cbSize = ctypes.sizeof(CURSORINFO)
        if not user32.GetCursorInfo(ctypes.byref(info)):
            return None, (0, 0), (0, 0)
        if not info.flags & CURSOR_SHOWING:
            return None, (0, 0), (0, 0)
        handle = info.hCursor
        position = (int(info.ptScreenPos.x), int(info.ptScreenPos.y))
        with _lock:
            if handle == _cached_handle and _cached_image is not None:
                return _cached_image, _cached_hotspot, position
            image, hotspot = _render_cursor(handle)
            if image is None:
                return None, (0, 0), position
            _cached_handle = handle
            _cached_image = image
            _cached_hotspot = hotspot
            return image, hotspot, position
    except Exception:
        return None, (0, 0), (0, 0)


def draw_cursor(image: Image.Image,
                region: Optional[Rect] = None) -> Image.Image:
    try:
        cursor, hotspot, position = cursor_image()
        if cursor is None:
            return image
        if region is None:
            left, top = 0, 0
        else:
            left, top = int(region[0]), int(region[1])

        # The cursor image has its hotspot at (MARGIN, MARGIN).
        x = position[0] - left - MARGIN
        y = position[1] - top - MARGIN
        if x < -cursor.width or y < -cursor.height:
            return image
        if x >= image.width or y >= image.height:
            return image
        # Draw on a copy: the caller may keep the image and reuse it as the
        # next frame, and the cursor must not stay in it.
        if image.mode != "RGB":
            image = image.convert("RGB")
        else:
            image = image.copy()
        invert = cursor.info.get("invert")
        if invert is not None:
            box = (x, y, x + cursor.width, y + cursor.height)
            image.paste(ImageChops.invert(image.crop(box)), (x, y), invert)
        image.paste(cursor, (x, y), cursor)
        return image
    except Exception:
        return image
