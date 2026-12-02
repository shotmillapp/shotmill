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
import sys
from pathlib import Path
from typing import Dict, Optional, Tuple

from PIL import ImageFont

COLORS: Dict[str, Dict[str, str]] = {
    "dark": {
        "surface.0": "#121B1C",
        "surface.1": "#1B282A",
        "surface.2": "#243639",
        "surface.hover": "#304749",
        "surface.pressed": "#385355",
        "border.subtle": "#435B58",
        "border.control": "#8BA7A1",
        "text.primary": "#EDF4F2",
        "text.secondary": "#B1C4C0",
        "text.disabled": "#879D99",
        "accent": "#76E0BD",
        "accent.hover": "#9DEACF",
        "accent.pressed": "#59C8A4",
        "text.on_accent": "#092820",
        "focus": "#76E0BD",
        "selection.bg": "#214B40",
        "selection.fg": "#B9F8E1",
        "selection.mark": "#76E0BD",
        "danger.bg": "#6D2B30",
        "danger.hover": "#7C3339",
        "danger.pressed": "#592228",
        "danger.fg": "#FFB5B0",
    },
    "light": {
        "surface.0": "#EAF2EF",
        "surface.1": "#FFFFFF",
        "surface.2": "#F1F7F5",
        "surface.hover": "#E3F0EC",
        "surface.pressed": "#D5E8E2",
        "border.subtle": "#C3D5CF",
        "border.control": "#67837B",
        "text.primary": "#132724",
        "text.secondary": "#405D56",
        "text.disabled": "#5C746F",
        "accent": "#176B55",
        "accent.hover": "#135C49",
        "accent.pressed": "#104E3F",
        "text.on_accent": "#FFFFFF",
        "focus": "#176B55",
        "selection.bg": "#D1EFE2",
        "selection.fg": "#114C3D",
        "selection.mark": "#176B55",
        "danger.bg": "#FBE4E2",
        "danger.hover": "#F6D5D3",
        "danger.pressed": "#EFC3C1",
        "danger.fg": "#872D34",
    },
}

COLORS["overlay"] = {
    **COLORS["dark"],
    "overlay.edge.outer": "#000000",
    "overlay.edge.inner": "#FFFFFF",
    "overlay.handle.fill": "#FFFFFF",
    "overlay.handle.edge": "#000000",
    "overlay.dim": "#000000",
    "overlay.key": "#FF00FF",
}

DRAW_PALETTE = (
    "#FF3B30", "#FF9500", "#FFCC00", "#34C759",
    "#0A84FF", "#BF5AF2", "#FFFFFF", "#000000",
)

FONT_SANS = "DejaVu Sans"
FONT_MONO = "DejaVu Sans Mono"
FALLBACK_SANS = "Segoe UI"
FALLBACK_MONO = "Consolas"

TYPE = {
    "title": (22, True),
    "section": (16, True),
    "body": (14, False),
    "body_bold": (14, True),
    "caption": (13, False),
    "small": (12, False),
    "mono": (13, False),
}

SPACE = 4
GAP = 8
RADIUS = 4
CONTROL_H = 36
TARGET = 32
ICON_SIZE = 22

_FONT_FILES = {
    ("sans", False): "DejaVuSans.ttf",
    ("sans", True): "DejaVuSans-Bold.ttf",
    ("mono", False): "DejaVuSansMono.ttf",
    ("mono", True): "DejaVuSansMono-Bold.ttf",
}

_registered = False
_attempted = False
_sans_family: Optional[str] = None
_mono_family: Optional[str] = None
_dpi_scale: Optional[float] = None


def assets_dir() -> Path:
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        return base / "assets"
    return Path(__file__).resolve().parent.parent / "assets"


def fonts_dir() -> Path:
    return assets_dir() / "fonts"


def register_fonts() -> bool:
    global _registered, _attempted
    if _attempted:
        return _registered
    _attempted = True
    try:
        gdi32 = ctypes.windll.gdi32
        gdi32.AddFontResourceExW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p]
        gdi32.AddFontResourceExW.restype = ctypes.c_int
    except Exception:
        return False
    ok = False
    for file_name in _FONT_FILES.values():
        path = fonts_dir() / file_name
        if not path.exists():
            continue
        try:
            if gdi32.AddFontResourceExW(str(path), 0x10, None):
                ok = True
        except Exception:
            pass
    _registered = ok
    return ok


def _families() -> set:
    try:
        import tkinter.font as tkfont

        return set(tkfont.families())
    except Exception:
        return set()


def sans_family() -> str:
    global _sans_family
    if _sans_family is None:
        register_fonts()
        fams = _families()
        _sans_family = FONT_SANS if FONT_SANS in fams else FALLBACK_SANS
    return _sans_family


def mono_family() -> str:
    global _mono_family
    if _mono_family is None:
        register_fonts()
        fams = _families()
        _mono_family = FONT_MONO if FONT_MONO in fams else FALLBACK_MONO
    return _mono_family


def tk_font(size_px: int, bold: bool = False, mono: bool = False) -> Tuple[str, int, str]:
    family = mono_family() if mono else sans_family()
    return (family, -abs(int(size_px)), "bold" if bold else "normal")


def font_path(bold: bool = False, mono: bool = False) -> Optional[Path]:
    key = ("mono" if mono else "sans", bool(bold))
    name = _FONT_FILES.get(key)
    if not name:
        return None
    path = fonts_dir() / name
    return path if path.exists() else None


def pil_font(size_px: int, bold: bool = False, mono: bool = False):
    path = font_path(bold=bold, mono=mono)
    if path is not None:
        try:
            return ImageFont.truetype(str(path), int(size_px))
        except Exception:
            pass
    for name in (("segoeuib.ttf" if bold else "segoeui.ttf"),
                 ("consolab.ttf" if bold else "consola.ttf")):
        if mono:
            name = "consolab.ttf" if bold else "consola.ttf"
        try:
            return ImageFont.truetype(name, int(size_px))
        except Exception:
            continue
    return ImageFont.load_default()


def dpi_scale(window=None) -> float:
    global _dpi_scale
    if window is None and _dpi_scale is not None:
        return _dpi_scale
    scale = 1.0
    try:
        user32 = ctypes.windll.user32
        user32.GetDpiForWindow.restype = ctypes.c_uint
        hwnd = user32.GetDesktopWindow()
        if window is not None:
            try:
                hwnd = int(window.winfo_id())
            except Exception:
                pass
        dpi = user32.GetDpiForWindow(hwnd)
        if dpi:
            scale = dpi / 96.0
    except Exception:
        scale = 1.0
    if window is None:
        _dpi_scale = scale
    return scale


def px(value: float, scale: Optional[float] = None, window=None) -> int:
    factor = dpi_scale(window) if scale is None else scale
    out = int(value * factor + 0.5)
    return max(1, out)


def theme_colors(name: str = "dark") -> Dict[str, str]:
    return COLORS.get(name, COLORS["dark"])
