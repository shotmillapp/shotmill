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

import math
import queue
import sys
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import colorchooser, filedialog, font as tkfont, messagebox
from typing import Callable, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFilter, ImageTk

from . import clipboard
from .capture import ScreenCapture
from .foreground import app_foreground, foreground_window, restore_foreground
from .hotkeys import MOD_CONTROL, GlobalHotkey, HotkeyManager, KeyWatcher
from .icons import icon_image
from .strokes import (Stroke, StrokeStore, apply_blur, arrow_outline,
                      arrow_patch, ink_center, ink_on, number_font_size,
                      number_radius, shape_mask, text_metrics)
from .theme import dpi_scale, px, theme_colors, tk_font
from .window_geometry import (place_window, point_dpi, primary_work_area,
                              work_area)

C = theme_colors("overlay")

COLOR_KEY = "#FF00FF"
DIM_ALPHA = 0.5

WDA_EXCLUDEFROMCAPTURE = 0x11


def exclude_from_capture(win) -> None:
    """Keep a window out of screenshots, videos and GIFs."""
    def apply(event=None) -> None:
        if event is not None and event.widget is not win:
            return
        try:
            import ctypes

            hwnd = int(win.wm_frame(), 16)
            ctypes.windll.user32.SetWindowDisplayAffinity(
                hwnd, WDA_EXCLUDEFROMCAPTURE)
        except Exception:
            pass

    apply()
    # Tk creates the real top-level window only when it is first shown.
    win.bind("<Map>", apply, add="+")


DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_BORDER_COLOR = 34
DWMWCP_ROUND = 2


def rounded_corners_supported() -> bool:
    try:
        return sys.platform == "win32" and sys.getwindowsversion().build >= 22000
    except Exception:
        return False


def round_corners(win, border: str) -> None:
    """Ask DWM (Windows 11) for rounded corners and a thin border."""
    try:
        import ctypes

        hwnd = int(win.wm_frame(), 16)
        dwm = ctypes.windll.dwmapi
        pref = ctypes.c_int(DWMWCP_ROUND)
        dwm.DwmSetWindowAttribute(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE,
                                  ctypes.byref(pref), ctypes.sizeof(pref))
        r, g, b = (int(border[i:i + 2], 16) for i in (1, 3, 5))
        color = ctypes.c_uint(r | (g << 8) | (b << 16))
        dwm.DwmSetWindowAttribute(hwnd, DWMWA_BORDER_COLOR,
                                  ctypes.byref(color), ctypes.sizeof(color))
    except Exception:
        pass

WS_EX_NOACTIVATE = 0x08000000
WS_EX_TRANSPARENT = 0x00000020


def free_path(folder: Path, prefix: str) -> Path:
    """A screenshot file name in folder that is not taken yet."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = folder / f"{prefix}_{stamp}.png"
    number = 2
    while path.exists():
        path = folder / f"{prefix}_{stamp}-{number}.png"
        number += 1
    return path


def no_activate(win) -> None:
    try:
        import ctypes

        user32 = ctypes.windll.user32
        GWL_EXSTYLE = -20
        for hwnd in (win.winfo_id(), int(win.wm_frame(), 16)):
            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            if not style & WS_EX_NOACTIVATE:
                user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE)
    except Exception:
        pass


def click_through(win) -> None:
    """Let mouse clicks pass through the window."""
    try:
        import ctypes

        user32 = ctypes.windll.user32
        GWL_EXSTYLE = -20
        for hwnd in (win.winfo_id(), int(win.wm_frame(), 16)):
            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            wanted = style | WS_EX_TRANSPARENT
            if style != wanted:
                user32.SetWindowLongW(hwnd, GWL_EXSTYLE, wanted)
    except Exception:
        pass


GW_HWNDNEXT = 2
DWMWA_CLOAKED = 14


def _window_api():
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetTopWindow.restype = wintypes.HWND
    user32.GetTopWindow.argtypes = [wintypes.HWND]
    user32.GetWindow.restype = wintypes.HWND
    user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    return ctypes, wintypes, user32


def covered_or_misordered(base, above, own) -> bool:
    """True if a visible window of another program overlaps ``base`` from
    above, or if a window in ``above`` is not stacked over ``base``.

    ``base`` is an HWND; ``above`` and ``own`` are sets of HWNDs. Raising windows that are
    already in order makes them flicker, so callers raise only when this
    returns True.
    """
    ctypes, wintypes, user32 = _window_api()
    dwm = ctypes.windll.dwmapi
    rect = wintypes.RECT()
    user32.GetWindowRect(base, ctypes.byref(rect))
    missing = set(above)
    hwnd = user32.GetTopWindow(None)
    steps = 0
    while hwnd and steps < 5000:
        steps += 1
        if hwnd == base:
            return bool(missing)
        if hwnd in missing:
            missing.discard(hwnd)
        elif hwnd not in own and user32.IsWindowVisible(hwnd):
            cloaked = ctypes.c_int(0)
            dwm.DwmGetWindowAttribute(wintypes.HWND(hwnd), DWMWA_CLOAKED,
                                      ctypes.byref(cloaked),
                                      ctypes.sizeof(cloaked))
            other = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(other))
            if (not cloaked.value and other.right > rect.left
                    and other.left < rect.right and other.bottom > rect.top
                    and other.top < rect.bottom
                    and other.right > other.left and other.bottom > other.top):
                return True
        hwnd = user32.GetWindow(hwnd, GW_HWNDNEXT)
    return True

TOOLS = [
    ("pointer", 'Move region'),
    ("pen", 'Pen'),
    ("line", 'Line'),
    ("arrow", 'Arrow'),
    ("rect", 'Rectangle'),
    ("text", 'Text'),
    ("number", 'Numbered markers'),
    ("blur", 'Blur'),
]

EDITOR_ONLY_TOOLS = ("number", "blur")

WIDTHS = [1, 2, 3, 4, 6, 8, 12, 16, 24]

BLUR_RADIUS = 9.0

HINT_HIDE_DELAY = 350

TOOLTIP_DELAY = 350

PALETTE = ["#ff3b30", "#ff9500", "#ffcc00", "#34c759",
           "#0a84ff", "#bf5af2", "#ffffff", "#000000"]

HOTKEY_CTRL_C = 1
HOTKEY_ESC = 2
# The global listener is polled every 120 ms, so its copy of an Esc press
# can arrive that much after the Tk one.
ESC_REPEAT_SECONDS = 0.35

HANDLE_SIZE = 9
HANDLE_INSET = 6
HANDLE_GRAB = 10
EDGE_GRAB = 6
MIN_REGION = 16

TEXT_PAD = 6
TEXT_HANDLE_SIZE = 9
TEXT_HANDLE_GRAB = 11

DOUBLE_CLICK_TIME = 0.45
DOUBLE_CLICK_SLOP = 6
HANDLE_CURSORS = {
    "nw": "size_nw_se", "se": "size_nw_se",
    "ne": "size_ne_sw", "sw": "size_ne_sw",
    "n": "size_ns", "s": "size_ns",
    "e": "size_we", "w": "size_we",
}


def make_icon(name: str, size: int = 22, color: str = None) -> ImageTk.PhotoImage:
    return ImageTk.PhotoImage(
        icon_image(name, size, color or C["text.primary"]))


def _luminance(color: str) -> float:
    try:
        r, g, b = (int(color[i:i + 2], 16) / 255.0 for i in (1, 3, 5))
    except Exception:
        return 1.0
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def dot_image(fill: str, diameter: float, size: int = 22,
              ring: Optional[str] = None,
              outline: Optional[str] = None) -> ImageTk.PhotoImage:
    """A filled circle centered in a size x size square (drawn at 4x)."""
    scale = 4
    big = Image.new("RGBA", (size * scale, size * scale), (0, 0, 0, 0))
    draw = ImageDraw.Draw(big)
    center = size * scale / 2
    if ring:
        r = (size - 1) * scale / 2
        draw.ellipse((center - r, center - r, center + r, center + r),
                     outline=ring, width=2 * scale)
    r = max(1.0, diameter) * scale / 2
    draw.ellipse((center - r, center - r, center + r, center + r), fill=fill,
                 outline=outline, width=scale if outline else 0)
    return ImageTk.PhotoImage(big.resize((size, size), Image.LANCZOS))


class DrawingSession:
    def __init__(
        self,
        master,
        virtual_rect: Tuple[int, int, int, int],
        store: StrokeStore,
        mode: str = "live",
        background: Optional[Image.Image] = None,
        region: Optional[Tuple[int, int, int, int]] = None,
        on_save: Optional[Callable[[str], None]] = None,
        save_dir: Optional[str] = None,
        filename_prefix: str = "shot",
        on_region: Optional[Callable[[Tuple[int, int, int, int]], None]] = None,
        on_ctrl_c: Optional[Callable[[], None]] = None,
        on_escape: Optional[Callable[[], None]] = None,
        on_copy: Optional[Callable[[], None]] = None,
        save_mode: str = "clipboard+file",
        show_panel: bool = True,
        armed: bool = False,
    ) -> None:
        self._previous_foreground = foreground_window()
        self.master = master
        self.vx, self.vy, self.vw, self.vh = virtual_rect
        self.store = store
        self.mode = mode
        self.background = background
        self.on_save = on_save
        self.save_dir = save_dir
        self.filename_prefix = filename_prefix
        self.on_region = on_region
        self.on_ctrl_c = on_ctrl_c
        self.on_escape = on_escape
        self.on_copy = on_copy
        self.save_mode = save_mode

        self.show_panel = show_panel

        self.armed = armed

        self.tool = "pointer"
        self._hover_tool_key: Optional[str] = None

        self._drawing_color = C["accent"]
        self._arrow_color = C["accent"]
        self.width = 4
        self.region: Optional[Tuple[int, int, int, int]] = region

        self.phase = "draw" if (region is not None or self.mode == "live") else "select"
        self._marquee: Optional[Tuple[int, int, int, int]] = None
        self._stroke: Optional[Stroke] = None
        self._start: Optional[Tuple[int, int]] = None
        self._items: List[int] = []
        self._arrow_images = {}
        self._visible_arrows = set()
        self._shape_images = {}
        self._visible_shapes = set()
        self._hint_job = None
        self._hint_owner = None
        self._hint_text = ""
        self._hint_widget = None
        self.tooltip = None
        self.tooltip_label = None
        self._closed = False
        self._ctrl_c_done = False
        self._drag_stroke = None
        self._text_edit: Optional[Stroke] = None
        self._text_drag = None
        self._text_frame_items: List[int] = []

        self._input: Optional[dict] = None
        self._caret_item: Optional[int] = None
        self._caret_job = None

        self._text_region = None
        self._text_region_items: List[int] = []

        self._last_click: Optional[Tuple[float, int, int]] = None

        self._esc_guard_until = 0.0
        self._last_esc = 0.0
        self._move_from: Optional[Tuple[int, int]] = None
        self._move_origin: Optional[Tuple[int, int, int, int]] = None
        self._blur_rect: Optional[Tuple[int, int, int, int]] = None
        self._blur_items: List[int] = []
        self._blur_photos: List[ImageTk.PhotoImage] = []
        self._panel_drag: Optional[Tuple[int, int, int, int]] = None
        self._panel_manual: Optional[Tuple[int, int]] = None
        self._resize_handle: Optional[str] = None
        self._resize_origin: Optional[Tuple[int, int, int, int]] = None
        self._resize_start: Optional[Tuple[int, int]] = None

        self._dim_photo = None
        self._sel_photo = None
        self._bg_item = None
        self._sel_item = None

        try:
            anchor = region[:2] if region else self.master.winfo_pointerxy()
        except Exception:
            anchor = (self.vx, self.vy)
        fallback_dpi = int(round(dpi_scale() * 96))
        self._scale = point_dpi(int(anchor[0]), int(anchor[1]),
                                 fallback_dpi) / 96.0

        self._build_dim()
        self._build_surface()
        self._build_panel()
        self._bind_master()
        self._apply_phase()

        self._hotkey_queue: "queue.Queue[int]" = queue.Queue()

        self._hotkey_errors = 0
        self._key_listener = HotkeyManager({
            "<ctrl>+c": lambda: self._hotkey_queue.put(HOTKEY_CTRL_C),
            "<esc>": lambda: self._hotkey_queue.put(HOTKEY_ESC),
        })
        self._key_listener.start()
        self._cancel_hotkey = GlobalHotkey(ord("C"), MOD_CONTROL)
        self._cancel_hotkey.start(lambda: self._hotkey_queue.put(1))

        self._key_watcher = KeyWatcher()
        self._key_watcher.start(lambda: self._hotkey_queue.put(1))
        self.master.after(120, self._poll_hotkey)

        self.master.after(400, self._keep_panels_on_top)

    def _px(self, value: int) -> int:
        return max(1, int(value * self._scale + 0.5))

    def _work_area(self, x: int, y: int) -> Tuple[int, int, int, int]:
        return work_area(x, y, (self.vx, self.vy,
                                self.vx + self.vw, self.vy + self.vh))

    def _bind_master(self) -> None:
        # close() removes these again; until then they keep this session
        # and its full-desktop images alive.
        self._master_bindings: List[Tuple[str, str]] = []
        for sequence, handler in (("<Unmap>", lambda _e: self.hide_tooltip()),
                                  ("<Escape>", lambda _e: self.handle_escape())):
            try:
                funcid = self.master.bind(sequence, handler, add="+")
                self._master_bindings.append((sequence, funcid))
            except Exception:
                pass

    def _unbind_master(self) -> None:
        # Misc.unbind(sequence, funcid) before Python 3.13 removes every
        # binding of the sequence, including the app's own, so only this
        # session's line is taken out of the script.
        for sequence, funcid in getattr(self, "_master_bindings", []):
            try:
                script = self.master.bind(sequence) or ""
                kept = [line for line in script.split("\n")
                        if line.strip() and funcid not in line]
                self.master.bind(sequence, "\n".join(kept))
            except Exception:
                pass
            try:
                self.master.deletecommand(funcid)
            except Exception:
                pass
        self._master_bindings = []

    def _build_dim(self) -> None:
        """Live mode: a dim layer with a hole over the region, and a frame
        drawn just outside it. Both let clicks through and stay out of the
        recording."""
        self.dim = None
        self.dim_canvas = None
        self.dim_photo = None
        self.frame = None
        self.frame_canvas = None
        if self.mode == "frozen":
            return
        self.dim, self.dim_canvas = self._layer_window()
        place_window(self.dim, self.vw, self.vh, self.vx, self.vy)
        try:
            self.dim.attributes("-alpha", DIM_ALPHA)
        except Exception:
            pass
        self.frame, self.frame_canvas = self._layer_window()

    def _layer_window(self):
        win = tk.Toplevel(self.master)
        win.withdraw()
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        canvas = tk.Canvas(win, bg=COLOR_KEY, highlightthickness=0, bd=0)
        canvas.pack(fill="both", expand=True)
        try:
            win.attributes("-transparentcolor", COLOR_KEY)
        except Exception:
            pass
        return win, canvas

    def _show_layer(self, win) -> None:
        if not win.winfo_ismapped():
            win.deiconify()
        win.update_idletasks()
        exclude_from_capture(win)
        no_activate(win)
        click_through(win)
        try:
            win.lower(self.surface)
        except Exception:
            pass

    def _frame_width(self) -> int:
        return max(3, self._px(3))

    def _update_dim(self) -> None:
        if self.mode != "frozen":
            if self.dim is None or self.frame is None:
                return
            self.dim_canvas.delete("dim")
            self.frame_canvas.delete("frame")
            if not self.region:
                self.dim.withdraw()
                self.frame.withdraw()
                return
            rx, ry, rw, rh = self.region
            x0 = rx - self.vx
            y0 = ry - self.vy
            self.dim_canvas.create_rectangle(0, 0, self.vw, self.vh, fill=C["overlay.dim"],
                                             outline="", tags="dim")
            self.dim_canvas.create_rectangle(x0, y0, x0 + rw, y0 + rh, fill=COLOR_KEY,
                                             outline="", tags="dim")
            self._show_layer(self.dim)

            t = self._frame_width()
            b = max(1, round(t / 3))
            fw, fh = rw + 2 * t, rh + 2 * t
            place_window(self.frame, fw, fh, rx - t, ry - t)
            self.frame_canvas.configure(width=fw, height=fh)
            c = self.frame_canvas
            c.create_rectangle(0, 0, fw, fh, fill=C["overlay.edge.outer"],
                               outline="", tags="frame")
            c.create_rectangle(b, b, fw - b, fh - b, fill=C["overlay.edge.inner"],
                               outline="", tags="frame")
            c.create_rectangle(t - b, t - b, fw - t + b, fh - t + b,
                               fill=C["overlay.edge.outer"], outline="", tags="frame")
            c.create_rectangle(t, t, t + rw, t + rh, fill=COLOR_KEY,
                               outline="", tags="frame")
            self._show_layer(self.frame)
            return

        canvas = self.canvas
        if self.background is None or self._bg_item is None:
            return

        if self._dim_photo is None:
            self._dim_photo = ImageTk.PhotoImage(
                self.background.point(lambda v: int(v * 0.5)))

            canvas.itemconfigure(self._bg_item, image=self._dim_photo)

        if not self.region:
            if self._sel_item is not None:
                canvas.itemconfigure(self._sel_item, image="")
            return

        ox, oy = self._canvas_origin()
        x, y, w, h = self.region
        box = (int(x - ox), int(y - oy), int(x - ox + w), int(y - oy + h))
        self._sel_photo = ImageTk.PhotoImage(self.background.crop(box))
        if self._sel_item is None:
            self._sel_item = canvas.create_image(0, 0, anchor="nw",
                                                image=self._sel_photo, tags="sel")
        else:
            canvas.itemconfigure(self._sel_item, image=self._sel_photo)
        canvas.coords(self._sel_item, box[0], box[1])

    def _build_surface(self) -> None:
        self.surface = tk.Toplevel(self.master)
        self.surface.overrideredirect(True)
        self.surface.attributes("-topmost", True)
        if self.mode == "frozen":
            place_window(self.surface, self.vw, self.vh, self.vx, self.vy)
            bg = "#000000"
        else:
            bg = COLOR_KEY
        self.canvas = tk.Canvas(self.surface, bg=bg, highlightthickness=0, bd=0)
        if self.mode == "frozen":
            self.canvas.configure(width=self.vw, height=self.vh)
        self.canvas.pack(fill="both", expand=True)
        self.surface.bind("<Escape>", self.handle_escape)
        self.surface.bind("<Control-c>", lambda e: self.handle_ctrl_c())
        self.surface.bind("<Control-z>", lambda e: self.undo())
        self.surface.bind("<Control-s>", lambda e: self.save())
        self.canvas.bind("<Button-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Double-Button-1>", self._on_double_click)

        self.canvas.bind("<KeyPress>", self._on_text_key)
        self.surface.bind("<KeyPress>", self._on_text_key)
        self._photo = None
        if self.mode == "live":
            try:
                self.surface.attributes("-transparentcolor", COLOR_KEY)
            except Exception:
                pass
        else:
            self.surface.withdraw()
        self._build_cursor_hint()

    def _build_cursor_hint(self) -> None:
        self.cursor_hint = tk.Toplevel(self.master)
        self.cursor_hint.overrideredirect(True)
        self.cursor_hint.attributes("-topmost", True)
        exclude_from_capture(self.cursor_hint)
        no_activate(self.cursor_hint)
        body = self._surface(self.cursor_hint)
        inner = tk.Frame(body, bg=C["surface.1"])
        inner.pack(padx=self._px(10), pady=self._px(6))
        tk.Label(inner, text='Select a region', bg=C["surface.1"],
                 fg=C["text.primary"], font=tk_font(13)).pack(anchor="w")
        tk.Label(inner, text='Esc to cancel', bg=C["surface.1"],
                 fg=C["text.secondary"], font=tk_font(12)).pack(anchor="w")
        self.cursor_hint.withdraw()

    def _show_cursor_hint(self, x: int, y: int) -> None:
        if self.cursor_hint is None or self.phase != "select":
            return
        try:
            self.cursor_hint.update_idletasks()
            place_window(self.cursor_hint, self.cursor_hint.winfo_reqwidth(),
                         self.cursor_hint.winfo_reqheight(),
                         int(x) + 18, int(y) + 18)
            self.cursor_hint.deiconify()
            self.cursor_hint.lift()
        except Exception:
            pass

    def _hide_cursor_hint(self) -> None:
        if self.cursor_hint is None:
            return
        try:
            self.cursor_hint.withdraw()
        except Exception:
            pass

    def _show_hint_at_pointer(self) -> None:
        try:
            x, y = self.master.winfo_pointerxy()
        except Exception:
            return
        self._show_cursor_hint(x, y)

    def _surface(self, parent, bg: Optional[str] = None):
        if rounded_corners_supported():
            # DWM draws the rounded edge, border and shadow on Windows 11.
            parent.configure(bg=bg or C["surface.1"])
            body = tk.Frame(parent, bg=bg or C["surface.1"])
            body.pack(padx=self._px(2), pady=self._px(2))
            # A Toplevel binding also sees <Map> from every child widget.
            parent.bind("<Map>", lambda e, w=parent: round_corners(
                w, C["border.control"]) if e.widget is w else None, add="+")
            return body
        outer = tk.Frame(parent, bg=C["overlay.edge.outer"])
        inner = tk.Frame(outer, bg=C["overlay.edge.inner"])
        body = tk.Frame(inner, bg=bg or C["surface.1"])
        body.pack(padx=1, pady=1)
        inner.pack(padx=1, pady=1)
        outer.pack()
        return body

    def _icon_button(self, parent, name: str, command=None,
                     size: int = 22, tooltip: str = "", hover: bool = True,
                     on_enter=None, on_leave=None, primary: bool = False):
        if primary:
            fg, base, hover_bg, pressed = (C["text.on_accent"], C["accent"],
                                           C["accent.hover"], C["accent.pressed"])
        else:
            fg, base, hover_bg, pressed = (C["text.primary"], C["surface.2"],
                                           C["surface.hover"], C["surface.pressed"])
        icon = make_icon(name, size, fg)
        self._keep(icon)
        btn = tk.Button(parent, image=icon, command=command,
                        bg=base, activebackground=pressed,
                        bd=self._px(5), relief=tk.FLAT, highlightthickness=0,
                        cursor="hand2")
        btn.image = icon
        btn.icon_name = name
        btn.base_bg = base
        btn.hover_bg = hover_bg

        def enter(_event, w=btn):
            if tooltip:
                self._hint_show(tooltip, w)
            if hover:
                self._hover_on(w)
            if on_enter:
                on_enter(w)

        def leave(_event, w=btn):
            if tooltip:
                self._hint_hide()
            if hover:
                self._hover_off(w)
            if on_leave:
                on_leave(w)

        if tooltip or hover or on_enter or on_leave:
            btn.bind("<Enter>", enter)
            btn.bind("<Leave>", leave)
        if tooltip:
            btn.bind("<ButtonPress-1>", lambda e: self._hint_hide())
        return btn

    def _hover_on(self, btn) -> None:
        try:
            btn.configure(bg=getattr(btn, "hover_bg", C["surface.hover"]))
        except Exception:
            pass

    def _hover_off(self, btn) -> None:
        try:
            btn.configure(bg=getattr(btn, "base_bg", C["surface.2"]))
        except Exception:
            pass

    def _hover_tool(self, key: str) -> None:
        self._hover_tool_key = key
        self._apply_tool_state()

    def _unhover_tool(self, key: str) -> None:
        if getattr(self, "_hover_tool_key", None) == key:
            self._hover_tool_key = None
        self._apply_tool_state()

    def _build_panel(self) -> None:
        self.panel = tk.Toplevel(self.master)
        self.panel.overrideredirect(True)
        self.panel.attributes("-topmost", True)
        self.panel.configure(bg=C["overlay.edge.outer"])
        exclude_from_capture(self.panel)
        no_activate(self.panel)
        if not self.show_panel:
            self.panel.withdraw()

        body = self._surface(self.panel)
        row = tk.Frame(body, bg=C["surface.1"])
        row.pack(padx=self._px(6), pady=self._px(6))

        grip_icon = make_icon("grip", color=C["text.secondary"])
        self._keep(grip_icon)
        grip = tk.Label(row, image=grip_icon, bg=C["surface.1"], cursor="fleur",
                        bd=0, highlightthickness=0)
        grip.pack(side=tk.LEFT, padx=(0, self._px(4)))
        grip.bind("<Button-1>", self._panel_drag_start)
        grip.bind("<B1-Motion>", self._panel_drag_move)
        grip.bind("<ButtonRelease-1>", self._panel_drag_end)

        self.tool_buttons = {}
        self._tool_icons = {}
        for key, label in TOOLS:
            if key in EDITOR_ONLY_TOOLS and self.mode != "frozen":
                continue
            if key == "pointer":
                label = ('Move region' if self.mode == "frozen"
                         else 'Click-through')
            # The holder is a 1 px ring around the button; it turns accent
            # for the active tool. Outer size matches the other buttons.
            holder = tk.Frame(row, bg=C["surface.2"])
            holder.pack(side=tk.LEFT, padx=self._px(1))
            btn = self._icon_button(holder, key,
                                    command=lambda k=key: self.set_tool(k),
                                    tooltip=label, hover=False,
                                    on_enter=lambda w, k=key: self._hover_tool(k),
                                    on_leave=lambda w, k=key: self._unhover_tool(k))
            btn.configure(bd=self._px(5) - self._px(1))
            btn.pack(padx=self._px(1), pady=self._px(1))
            btn.holder = holder
            active_icon = make_icon(key, color=C["selection.mark"])
            self._keep(active_icon)
            self.tool_buttons[key] = btn
            self._tool_icons[key] = (btn.image, active_icon)

        self._sep(row)

        self.style_btn = self._icon_button(
            row, "palette", command=self.toggle_style_popover,
            tooltip=('Color and width\nScroll to change width'))
        self.style_btn.pack(side=tk.LEFT, padx=self._px(1))
        self.style_btn.bind("<MouseWheel>", self._on_style_wheel)
        self.style_btn.bind("<Button-3>", lambda e: self.pick_color())
        self.style_pop = None
        self._refresh_swatch()

        self._sep(row)

        for icon_name, label, command in (
                ("undo", 'Undo stroke (Ctrl+Z)', self.undo),
                ("trash", 'Clear annotations', self.clear_strokes)):
            btn = self._icon_button(row, icon_name, command=command, tooltip=label)
            btn.pack(side=tk.LEFT, padx=self._px(1))

        self._sep(row)

        finish = []
        if self.mode == "frozen":
            finish.append(("region", 'Select again', self.reset_selection, False))
        finish.append(("check", 'Done: copy and save (Ctrl+C)', self.handle_ctrl_c, True))
        finish.append(("close", 'Cancel screenshot (Esc)', self.cancel_session, False))
        for icon_name, label, command, primary in finish:
            btn = self._icon_button(row, icon_name, command=command, tooltip=label,
                                    primary=primary)
            btn.pack(side=tk.LEFT, padx=self._px(1))

        self.panel.bind("<Control-c>", lambda e: self.handle_ctrl_c())
        self.panel.bind("<Control-s>", lambda e: self.save())
        self.panel.bind("<Escape>", lambda e: self.handle_escape())
        self._apply_tool_state()

    def _bottom_center(self, pw: int, ph: int) -> Tuple[int, int]:
        wa_left, wa_top, wa_right, wa_bottom = primary_work_area()
        left = wa_left + max(0, (wa_right - wa_left - pw) // 2)
        top = wa_bottom - ph - self._px(24)
        return int(left), int(top)

    def _sep(self, row) -> None:
        tk.Frame(row, bg=C["border.subtle"], width=self._px(1),
                 height=self._px(20)).pack(side=tk.LEFT, padx=self._px(4),
                                          fill=tk.Y)

    def _keep(self, image) -> None:
        if not hasattr(self, "_images"):
            self._images = []
        self._images.append(image)

    def _build_tooltip(self) -> None:
        if getattr(self, "tooltip", None) is not None:
            return
        self.tooltip = tk.Toplevel(self.master)
        self.tooltip.overrideredirect(True)
        self.tooltip.attributes("-topmost", True)
        exclude_from_capture(self.tooltip)
        no_activate(self.tooltip)
        body = self._surface(self.tooltip)
        self.tooltip_label = tk.Label(body, text="", justify=tk.LEFT,
                                      bg=C["surface.1"], fg=C["text.primary"],
                                      font=tk_font(13), padx=self._px(10), pady=self._px(6))
        self.tooltip_label.pack()
        self.tooltip.withdraw()

    def _hint_show(self, text: str, widget=None) -> None:
        try:
            self._build_tooltip()
            self._hint_hide_job_cancel()
            self._hint_owner = widget
            self._hint_text = text
            self._hint_widget = widget
            self._hint_job = self.master.after(TOOLTIP_DELAY, self._tooltip_show)
        except Exception:
            pass

    def _hint_hide(self) -> None:
        try:
            self._hint_owner = None
            if self._hint_job is not None:
                self.master.after_cancel(self._hint_job)
                self._hint_job = None
            self._hint_job = self.master.after(HINT_HIDE_DELAY, self._tooltip_hide_now)
        except Exception:
            pass

    def _hint_hide_job_cancel(self) -> None:
        if self._hint_job is not None:
            try:
                self.master.after_cancel(self._hint_job)
            except Exception:
                pass
            self._hint_job = None

    def hide_tooltip(self) -> None:
        try:
            self._hint_owner = None
            self._hint_hide_job_cancel()
            if getattr(self, "tooltip", None) is not None:
                self.tooltip.withdraw()
        except Exception:
            pass

    def _tooltip_show(self) -> None:
        self._hint_job = None
        widget = self._hint_widget
        if widget is None or not self._hint_text or self._closed:
            return
        if self._hint_owner is not widget:
            return
        try:
            self.tooltip_label.configure(text=self._hint_text)
            self.tooltip.update_idletasks()
            tw = self.tooltip.winfo_reqwidth()
            th = self.tooltip.winfo_reqheight()
            wx = widget.winfo_rootx()
            wy = widget.winfo_rooty()
            wh = widget.winfo_height()

            dx, dy = self._px(16), self._px(20)
            wa_left, wa_top, wa_right, wa_bottom = self._work_area(wx, wy)
            left = wx + dx if wx + dx + tw <= wa_right else wx - dx - tw
            top = wy + dy + wh if wy + dy + wh + th <= wa_bottom else wy - dy - th
            left = max(wa_left, min(left, wa_right - tw))
            top = max(wa_top, min(top, wa_bottom - th))
            place_window(self.tooltip, tw, th, int(left), int(top))
            self.tooltip.deiconify()
            self.tooltip.lift()
        except Exception:
            pass

    def _tooltip_hide_now(self) -> None:
        self._hint_job = None
        try:
            if getattr(self, "tooltip", None) is not None:
                self.tooltip.withdraw()
        except Exception:
            pass

    def _apply_tool_state(self) -> None:
        for key, btn in getattr(self, "tool_buttons", {}).items():
            active = key == self.tool
            hovered = getattr(self, "_hover_tool_key", None) == key
            if active:
                bg, pressed = C["selection.bg"], C["surface.pressed"]
            elif hovered:
                bg, pressed = C["surface.hover"], C["surface.pressed"]
            else:
                bg, pressed = C["surface.2"], C["surface.pressed"]
            ring = C["selection.mark"] if active else bg
            normal_icon, active_icon = self._tool_icons[key]
            image = active_icon if active else normal_icon
            try:
                if str(btn.cget("bg")) != bg:
                    btn.configure(bg=bg, activebackground=pressed)
                if str(btn.holder.cget("bg")) != ring:
                    btn.holder.configure(bg=ring)
                if btn.image is not image:
                    btn.configure(image=image)
                    btn.image = image
            except Exception:
                pass

    def _canvas_origin(self) -> Tuple[int, int]:
        if self.mode == "frozen" or self.phase == "select" or not self.region:
            return (self.vx, self.vy)
        return (self.region[0], self.region[1])

    def _to_canvas(self, x: int, y: int) -> Tuple[int, int]:
        ox, oy = self._canvas_origin()
        return (int(x - ox), int(y - oy))

    def _apply_phase(self) -> None:
        if self.phase == "select":
            place_window(self.surface, self.vw, self.vh, self.vx, self.vy)
            self.canvas.configure(width=self.vw, height=self.vh)
            self._draw_background(None)
            self._update_dim()
            self._redraw_marquee()
            self.surface.deiconify()
            self.surface.lift()
            if self.mode == "frozen":
                try:
                    self.surface.focus_force()
                except Exception:
                    pass
            self.panel.withdraw()
            self.hide_style_popover()

            try:
                self.master.after(40, self._show_hint_at_pointer)
            except Exception:
                pass
        else:
            if self.mode == "frozen":
                self._draw_background(None)
            self._apply_region()
            self.surface.deiconify()
            self.surface.lift()
            self._hide_cursor_hint()
        self._raise_panel()
        if self.mode == "live":
            try:
                self.master.after_idle(self._position_live_panels)
            except Exception:
                pass

    def _apply_region(self) -> None:
        if not self.region:
            if self.mode == "live":
                self._apply_live_fullscreen()
            return
        self._clear_marquee()
        x, y, w, h = self.region
        if self.mode == "frozen":
            self._update_dim()
            self._redraw_strokes()
            self._redraw_border()
            self._update_blur_layers()
            self._position_panel()
            return
        place_window(self.surface, w, h, x, y)
        self.canvas.configure(width=w, height=h)
        self._draw_background((x, y, w, h))
        self._redraw_strokes()
        self._redraw_border()
        self._update_dim()

        self.surface.deiconify()
        self.surface.lift()
        if self.mode == "frozen":
            try:
                self.surface.focus_force()
            except Exception:
                pass
        self.surface.attributes("-topmost", True)

        self._set_click_through(self.tool == "pointer" and self.mode == "live"
                                and not self.armed)
        self._position_panel()

    def _apply_live_fullscreen(self) -> None:
        place_window(self.surface, self.vw, self.vh, self.vx, self.vy)
        self.canvas.configure(width=self.vw, height=self.vh)
        self._redraw_strokes()
        self.surface.deiconify()
        self.surface.lift()
        self.surface.attributes("-topmost", True)
        self._set_click_through(self.tool == "pointer")
        self._position_panel()

        try:
            self.master.after_idle(self._position_live_panels)
        except Exception:
            pass

    def _position_live_panels(self) -> None:
        self._position_panel()

    def set_armed(self, armed: bool) -> None:
        self.armed = armed
        if self.mode == "live" and not armed:
            # Recording has started and the user works in other apps:
            # Esc and Ctrl+C belong to them again. Stop is on the indicator
            # and the record shortcut.
            self._release_keys()
        try:
            self._apply_region()
        except Exception:
            pass

    def _redraw_border(self) -> None:
        for item in getattr(self, "_border_items", []):
            self.canvas.delete(item)
        self._border_items = []
        if not self.region:
            return
        w = self.region[2]
        h = self.region[3]
        cx, cy = self._to_canvas(self.region[0], self.region[1])
        if self.mode == "frozen":
            self._draw_win_dash_rect(cx, cy, w, h, self._border_items)
            self._draw_size_label(cx, cy, w, h, self._border_items)
        # In live mode the frame layer draws the border outside the region,
        # so it never ends up in the recording.
        self._draw_handles(self._border_items)

    def _handle_points(self) -> List[Tuple[str, int, int]]:
        if not self.region:
            return []
        w, h = self.region[2], self.region[3]
        i = HANDLE_INSET
        ox, oy = self._canvas_origin()
        x, y = self.region[0] - ox, self.region[1] - oy
        return [
            ("nw", x + i, y + i),
            ("ne", x + w - i, y + i),
            ("se", x + w - i, y + h - i),
            ("sw", x + i, y + h - i),
        ]

    def _draw_handles(self, items: List[int]) -> None:
        if self.mode != "frozen" and not self.armed:
            return
        half = HANDLE_SIZE // 2
        for _name, cx, cy in self._handle_points():
            items.append(self.canvas.create_rectangle(
                cx - half, cy - half, cx + half, cy + half,
                fill=C["overlay.handle.fill"],
                outline=C["overlay.handle.edge"], width=1, tags="handle"))

    def _handle_at(self, event) -> Optional[str]:
        if self.phase != "draw" or not self.region:
            return None
        if self.mode != "frozen" and not self.armed:
            return None
        # Handles and edges resize the region with any tool, as in live mode.
        px, py = int(event.x), int(event.y)

        for name, cx, cy in self._handle_points():
            if abs(px - cx) <= HANDLE_GRAB and abs(py - cy) <= HANDLE_GRAB:
                return name

        ox, oy = self._canvas_origin()
        x0, y0 = self.region[0] - ox, self.region[1] - oy
        x1, y1 = x0 + self.region[2], y0 + self.region[3]
        near_left = abs(px - x0) <= EDGE_GRAB
        near_right = abs(px - x1) <= EDGE_GRAB
        near_top = abs(py - y0) <= EDGE_GRAB
        near_bottom = abs(py - y1) <= EDGE_GRAB
        if (near_left or near_right) and (near_top or near_bottom):
            return None
        if near_left and y0 <= py <= y1:
            return "w"
        if near_right and y0 <= py <= y1:
            return "e"
        if near_top and x0 <= px <= x1:
            return "n"
        if near_bottom and x0 <= px <= x1:
            return "s"
        return None

    def _start_resize(self, event, handle: str) -> None:
        self._resize_handle = handle
        self._resize_origin = self.region
        self._resize_start = self._vpoint(event)

    def _apply_resize(self, event) -> None:
        if not self._resize_handle or not self._resize_origin or not self._resize_start:
            return
        ox, oy, ow, oh = self._resize_origin
        sx, sy = self._resize_start
        cx, cy = self._vpoint(event)
        dx, dy = cx - sx, cy - sy
        handle = self._resize_handle
        left, top = ox, oy
        right, bottom = ox + ow, oy + oh
        if "w" in handle:
            left = min(max(ox + dx, self.vx), right - MIN_REGION)
        if "e" in handle:
            right = max(min(ox + ow + dx, self.vx + self.vw), left + MIN_REGION)
        if "n" in handle:
            top = min(max(oy + dy, self.vy), bottom - MIN_REGION)
        if "s" in handle:
            bottom = max(min(oy + oh + dy, self.vy + self.vh), top + MIN_REGION)
        new_region = (int(left), int(top), int(right - left), int(bottom - top))
        if new_region == self.region:
            return
        self.region = new_region
        if self.on_region:
            try:
                self.on_region(self.region)
            except Exception:
                pass
        self._apply_region()

    def _on_motion(self, event) -> None:
        if self.phase == "select":
            self._show_cursor_hint(event.x_root, event.y_root)
            return
        self._hide_cursor_hint()
        if self.phase != "draw":
            return

        if getattr(self, "_text_edit", None) is not None:
            px, py = self._vpoint(event)
            handle = self._text_handle_at(px, py)
            cursor = HANDLE_CURSORS.get(handle or "", "")
            if not cursor:
                x0, y0, x1, y1 = self._text_edit.box
                if x0 <= px <= x1 and y0 <= py <= y1:
                    cursor = "fleur"
            try:
                self.canvas.configure(cursor=cursor)
            except Exception:
                pass
            return
        if self.mode != "frozen" and not self.armed:
            return
        handle = self._handle_at(event)
        cursor = HANDLE_CURSORS.get(handle or "", "")
        if not cursor and self.tool == "pointer":
            cursor = "fleur"
        try:
            self.canvas.configure(cursor=cursor)
        except Exception:
            pass

    def _draw_win_dash_rect(self, x, y, w, h, items: List[int],
                            dash: int = 4, gap: int = 4,
                            dashed: Optional[bool] = None) -> None:
        if w <= 0 or h <= 0:
            return
        if dashed is None:
            dashed = self.phase != "draw"

        items.append(self.canvas.create_rectangle(
            x, y, x + w, y + h, outline=C["overlay.edge.outer"], width=3))
        items.append(self.canvas.create_rectangle(
            x, y, x + w, y + h, outline=C["overlay.edge.inner"], width=1,
            dash=(dash, gap) if dashed else ()))

    def _draw_size_label(self, x, y, w, h, items: List[int]) -> None:
        if self.mode != "frozen":
            return
        label = f"{w} x {h}"
        font = getattr(self, "_size_font", None)
        if font is None:
            font = tkfont.Font(family=tk_font(13, mono=True)[0], size=-13)
            self._size_font = font
        tw = font.measure(label)
        pad = 8
        height = 26
        lx, ly = x + self._px(8), y - height - self._px(8)
        if ly < 0:
            ly = y + self._px(8)

        items.append(self.canvas.create_rectangle(
            lx - 2, ly - 2, lx + tw + pad * 2 + 2, ly + height + 2,
            fill=C["overlay.edge.outer"], outline=""))
        items.append(self.canvas.create_rectangle(
            lx - 1, ly - 1, lx + tw + pad * 2 + 1, ly + height + 1,
            fill=C["overlay.edge.inner"], outline=""))
        items.append(self.canvas.create_rectangle(
            lx, ly, lx + tw + pad * 2, ly + height,
            fill=C["surface.1"], outline=""))
        items.append(self.canvas.create_text(
            lx + pad, ly + (height - font.metrics("linespace")) / 2 - 1,
            anchor="w", fill=C["text.primary"], font=font, text=label))

    def _set_click_through(self, enabled: bool) -> None:
        try:
            import ctypes

            GWL_EXSTYLE = -20
            WS_EX_TRANSPARENT = 0x00000020
            user32 = ctypes.windll.user32
            for widget in (self.surface,):
                for hwnd in (widget.winfo_id(), int(widget.wm_frame(), 16)):
                    style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
                    if enabled:
                        style |= WS_EX_TRANSPARENT
                    else:
                        style &= ~WS_EX_TRANSPARENT
                    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
        except Exception:
            pass

    def _panel_size(self) -> Tuple[int, int]:
        size = getattr(self, "_panel_size_cache", None)
        if size is None:
            self.panel.update_idletasks()
            size = (self.panel.winfo_reqwidth(), self.panel.winfo_reqheight())
            self._panel_size_cache = size
        return size

    def _position_panel(self) -> None:
        pw, ph = self._panel_size()
        if self.mode == "live":
            if self._panel_manual is not None:
                left, top = self._panel_manual
            else:
                left, top = self._bottom_center(pw, ph)
            wa_left, wa_top, wa_right, wa_bottom = self._work_area(
                left + pw // 2, top + ph // 2)
            left = max(wa_left, min(left, wa_right - pw))
            top = max(wa_top, min(top, wa_bottom - ph))
            place_window(self.panel, pw, ph, int(left), int(top))
            return
        if not self.region:
            left, top = self._bottom_center(pw, ph)
            wa_left, wa_top, wa_right, wa_bottom = self._work_area(
                left + pw // 2, top + ph // 2)
            left = max(wa_left, min(left, wa_right - pw))
            top = max(wa_top, min(top, wa_bottom - ph))
            place_window(self.panel, pw, ph, int(left), int(top))
            return
        x, y, w, h = self.region
        gap = 10

        wa_left, wa_top, wa_right, wa_bottom = self._work_area(
            x + w // 2, y + h // 2)

        if self._panel_manual is not None:
            left, top = self._panel_manual
            left = max(wa_left, min(left, wa_right - pw))
            top = max(wa_top, min(top, wa_bottom - ph))
            place_window(self.panel, pw, ph, int(left), int(top))
            return

        below = y + h + gap
        if below + ph <= wa_bottom:
            left = x + max(0, (w - pw) // 2)
            top = below
        elif y - gap - ph >= wa_top:
            left = x + max(0, (w - pw) // 2)
            top = y - gap - ph
        elif x + w + gap + pw <= wa_right:
            left = x + w + gap
            top = y + max(0, (h - ph) // 2)
        elif x - gap - pw >= wa_left:
            left = x - gap - pw
            top = y + max(0, (h - ph) // 2)
        else:
            left = x + max(0, (w - pw) // 2)
            top = y + max(0, (h - ph) // 2)
        left = max(wa_left, min(left, wa_right - pw))
        top = max(wa_top, min(top, wa_bottom - ph))
        place_window(self.panel, pw, ph, int(left), int(top))

    def _panel_drag_start(self, event) -> None:
        self.hide_style_popover()
        geo = self.panel.winfo_geometry()
        try:
            parts = geo.replace("-", "+-").split("+")
            px = int(parts[1])
            py = int(parts[2])
        except Exception:
            px, py = self.panel.winfo_x(), self.panel.winfo_y()
        self._panel_drag = (int(event.x_root), int(event.y_root), px, py)

    def _panel_drag_move(self, event) -> None:
        if not self._panel_drag:
            return
        rx, ry, px, py = self._panel_drag
        nx = px + (int(event.x_root) - rx)
        ny = py + (int(event.y_root) - ry)
        pw, ph = self._panel_size()
        wa_left, wa_top, wa_right, wa_bottom = self._work_area(nx, ny)
        nx = max(wa_left, min(nx, wa_right - pw))
        ny = max(wa_top, min(ny, wa_bottom - ph))
        self._panel_manual = (nx, ny)
        place_window(self.panel, pw, ph, int(nx), int(ny))

    def _panel_drag_end(self, _event) -> None:
        self._panel_drag = None

    def _raise_panel(self) -> None:
        show = self.phase == "draw" and self.show_panel
        try:
            for layer in (self.dim, self.frame):
                if layer is not None and layer.winfo_ismapped():
                    layer.lower(self.surface)
        except Exception:
            pass
        try:
            self.surface.lift()
        except Exception:
            pass
        try:
            if show and not self.panel.winfo_ismapped():
                self.panel.deiconify()

                no_activate(self.panel)
            self.panel.lift()
        except Exception:
            pass
        try:
            if self.cursor_hint is not None and self.phase == "select":
                self.cursor_hint.lift()
        except Exception:
            pass
        try:
            if self.style_popover_open():
                self.style_pop.lift()
            tooltip = getattr(self, "tooltip", None)
            if tooltip is not None and tooltip.winfo_ismapped():
                tooltip.lift()
        except Exception:
            pass

    def _needs_restack(self) -> bool:
        if sys.platform != "win32":
            return True
        try:
            own = set()
            for win in (self.surface, self.panel, self.dim, self.frame,
                        self.cursor_hint,
                        getattr(self, "style_pop", None),
                        getattr(self, "tooltip", None)):
                if win is not None:
                    own.add(int(win.wm_frame(), 16))
            above = set()
            if self.phase == "draw" and self.show_panel:
                if not self.panel.winfo_ismapped():
                    return True
                above.add(int(self.panel.wm_frame(), 16))
            for win in (getattr(self, "style_pop", None),
                        getattr(self, "tooltip", None),
                        self.cursor_hint if self.phase == "select" else None):
                if win is not None and win.winfo_ismapped():
                    above.add(int(win.wm_frame(), 16))
            return covered_or_misordered(int(self.surface.wm_frame(), 16),
                                         above, own)
        except Exception:
            return True

    def _keep_panels_on_top(self) -> None:
        if self._closed:
            return
        if self.mode == "live" and not self.show_panel:
            try:
                self.master.after(400, self._keep_panels_on_top)
            except Exception:
                pass
            return
        try:
            no_activate(self.panel)
            if getattr(self, "style_pop", None) is not None:
                no_activate(self.style_pop)
            tooltip = getattr(self, "tooltip", None)
            if tooltip is not None:
                no_activate(tooltip)
        except Exception:
            pass
        try:
            if self._needs_restack():
                self._raise_panel()
        except Exception:
            pass
        try:
            self.master.after(400, self._keep_panels_on_top)
        except Exception:
            pass

    def _draw_background(self, crop: Optional[Tuple[int, int, int, int]]) -> None:
        if self.mode != "frozen" or self.background is None:
            self._photo = None
            self.canvas.delete("bg")
            return
        if self._photo is None:
            self._photo = ImageTk.PhotoImage(self.background)
            self._bg_item = self.canvas.create_image(0, 0, image=self._photo,
                                                    anchor="nw", tags="bg")
            self.canvas.tag_lower("bg")
        self.canvas.image = self._photo

    def set_tool(self, tool: str) -> None:
        self.tool = tool
        self.hide_style_popover()

        if self._input is not None:
            self._commit_text()
        if getattr(self, "_text_edit", None) is not None:
            self._deselect_text()
        self._apply_tool_state()
        if self.mode == "live":
            self.canvas.configure(cursor="crosshair" if tool != "pointer" else "")
        if self.phase == "draw":
            self._set_click_through(self.mode == "live" and tool == "pointer")
        self._refresh_swatch()
        self._hint_hide()

    @property
    def color(self) -> str:
        return self._arrow_color if self.tool == "arrow" else self._drawing_color

    def set_color(self, color: str) -> None:
        if self.tool == "arrow":
            self._arrow_color = color
        else:
            self._drawing_color = color
        self._refresh_swatch()

    def _refresh_swatch(self) -> None:
        btn = getattr(self, "style_btn", None)
        if btn is None:
            return
        color = self.color
        outline = C["border.control"] if _luminance(color) < 0.25 else None
        image = dot_image(color, min(20, 4 + self.width), outline=outline)
        try:
            btn.configure(image=image)
            btn.image = image
        except Exception:
            pass
        self._refresh_style_popover()

    def pick_color(self) -> None:
        self.hide_style_popover()
        chosen = colorchooser.askcolor(color=self.color, parent=self.panel)
        if chosen and chosen[1]:
            self.set_color(chosen[1])

    def set_width(self, value: int) -> None:
        self.width = max(1, int(value))
        self._refresh_swatch()

    def step_width(self, step: int) -> None:
        try:
            index = WIDTHS.index(self.width)
        except ValueError:
            index = min(range(len(WIDTHS)), key=lambda i: abs(WIDTHS[i] - self.width))
        index = max(0, min(len(WIDTHS) - 1, index + step))
        self.set_width(WIDTHS[index])

    def _on_style_wheel(self, event) -> None:
        self.step_width(1 if event.delta > 0 else -1)

    def _build_style_popover(self) -> None:
        pop = tk.Toplevel(self.master)
        pop.overrideredirect(True)
        pop.attributes("-topmost", True)
        exclude_from_capture(pop)
        no_activate(pop)
        pop.withdraw()
        body = self._surface(pop)
        self.style_pop = pop
        self._color_chips = []
        self._width_chips = []

        colors = tk.Frame(body, bg=C["surface.1"])
        colors.pack(padx=self._px(6), pady=(self._px(6), self._px(2)), anchor="w")
        for color in (C["accent"], *PALETTE):
            chip = tk.Button(colors, command=lambda c=color: self.set_color(c),
                             bg=C["surface.1"], activebackground=C["surface.pressed"],
                             bd=self._px(5), relief=tk.FLAT, highlightthickness=0,
                             cursor="hand2")
            chip.pack(side=tk.LEFT, padx=self._px(1))
            chip.bind("<Enter>", lambda e, w=chip: self._hover_on(w))
            chip.bind("<Leave>", lambda e, w=chip: self._hover_off(w))
            chip.base_bg = C["surface.1"]
            self._color_chips.append((color, chip))
        custom = self._icon_button(colors, "palette", command=self.pick_color,
                                   tooltip='Other color')
        custom.pack(side=tk.LEFT, padx=(self._px(4), self._px(1)))

        widths = tk.Frame(body, bg=C["surface.1"])
        widths.pack(padx=self._px(6), pady=(self._px(2), self._px(6)), anchor="w")
        for value in WIDTHS:
            chip = tk.Button(widths, command=lambda v=value: self.set_width(v),
                             bg=C["surface.1"], activebackground=C["surface.pressed"],
                             bd=self._px(5), relief=tk.FLAT, highlightthickness=0,
                             cursor="hand2")
            chip.pack(side=tk.LEFT, padx=self._px(1))
            chip.bind("<Enter>", lambda e, w=chip, v=value: (
                self._hover_on(w), self._hint_show(f"{v} px", w)))
            chip.bind("<Leave>", lambda e, w=chip: (
                self._hover_off(w), self._hint_hide()))
            chip.bind("<MouseWheel>", self._on_style_wheel)
            self._width_chips.append((value, chip))

        for widget in (pop, body):
            widget.bind("<Escape>", lambda e: self.handle_escape())

    def _refresh_style_popover(self) -> None:
        if getattr(self, "style_pop", None) is None:
            return
        current = self.color.lower()
        for color, chip in self._color_chips:
            selected = color.lower() == current
            outline = C["border.control"] if _luminance(color) < 0.25 else None
            image = dot_image(color, 14, ring=C["text.primary"] if selected else None,
                              outline=outline)
            chip.configure(image=image)
            chip.image = image
        for value, chip in self._width_chips:
            selected = value == self.width
            base = C["selection.bg"] if selected else C["surface.1"]
            hover = C["surface.hover"]
            dot = C["selection.mark"] if selected else C["text.primary"]
            image = dot_image(dot, min(20, 2 + value))
            chip.configure(image=image, bg=base)
            chip.image = image
            chip.base_bg = base
            chip.hover_bg = hover

    def toggle_style_popover(self) -> None:
        pop = getattr(self, "style_pop", None)
        if pop is not None and pop.winfo_ismapped():
            self.hide_style_popover()
            return
        self._hint_hide()
        if pop is None:
            self._build_style_popover()
            pop = self.style_pop
        self._refresh_style_popover()
        self._position_style_popover()
        pop.deiconify()
        no_activate(pop)
        pop.lift()

    def _position_style_popover(self) -> None:
        pop = self.style_pop
        pop.update_idletasks()
        w, h = pop.winfo_reqwidth(), pop.winfo_reqheight()
        bx = self.style_btn.winfo_rootx()
        px_, py_ = self.panel.winfo_rootx(), self.panel.winfo_rooty()
        ph = self.panel.winfo_height()
        gap = self._px(6)
        wa_left, wa_top, wa_right, wa_bottom = self._work_area(px_, py_)
        left = bx - self._px(8)
        top = py_ + ph + gap
        if top + h > wa_bottom:
            top = py_ - gap - h
        left = max(wa_left, min(left, wa_right - w))
        top = max(wa_top, min(top, wa_bottom - h))
        place_window(pop, w, h, int(left), int(top))

    def style_popover_open(self) -> bool:
        pop = getattr(self, "style_pop", None)
        try:
            return pop is not None and bool(pop.winfo_ismapped())
        except Exception:
            return False

    def hide_style_popover(self) -> None:
        pop = getattr(self, "style_pop", None)
        if pop is None:
            return
        try:
            pop.withdraw()
        except Exception:
            pass

    def undo(self) -> None:
        if self._input is not None:
            self._cancel_text()
            return
        self.store.undo()
        self._redraw_strokes()
        self._update_blur_layers()

    def clear_strokes(self) -> None:
        self._end_text_input()
        self.store.clear()
        self._text_edit = None
        self._redraw_strokes()
        self._update_blur_layers()

    def _end_text_input(self) -> None:
        if self._input is not None:
            self._cancel_text()

    def reset_selection(self) -> None:
        self.phase = "select"
        self._marquee = None
        self._panel_manual = None
        self._apply_phase()

    def _in_region(self, x: int, y: int) -> bool:
        if not self.region:
            return True
        rx, ry, rw, rh = self.region
        return rx <= x < rx + rw and ry <= y < ry + rh

    def _clamp_to_region(self, x: int, y: int) -> Tuple[int, int]:
        if not self.region:
            return (x, y)
        rx, ry, rw, rh = self.region
        return (max(rx, min(x, rx + rw - 1)), max(ry, min(y, ry + rh - 1)))

    def on_press(self, event) -> None:
        self.hide_style_popover()
        try:
            self._press(event)
        finally:
            self._raise_panel()

    def _press(self, event) -> None:
        self._start = self._vpoint(event)

        if self._double_click(event):
            stroke = self._text_at(event)
            if self._input is not None:
                self._commit_text()
            if stroke is not None:
                self._start_text_input(None, stroke)
            else:
                self._start = None
            return

        if self._input is not None:
            self._commit_text()
            return

        if self._text_edit is not None and self._text_press(event):
            return

        handle = self._handle_at(event)
        if handle:
            self._stroke = None
            self._drag_stroke = None
            self._move_from = None
            self._move_origin = None
            self._start_resize(event, handle)
            return
        if (self.phase == "draw" and self.tool == "pointer"
                and (self.mode == "frozen" or self.armed) and self.region):
            if not self._in_region(*self._start):
                self._start = None
                return
            self._move_from = self._vpoint(event)
            self._move_origin = self.region
            self._stroke = None
            self._drag_stroke = self._stroke_at(event)
            return
        if self.phase == "select":
            self._stroke = None
            return
        if self.mode == "frozen" and not self._in_region(*self._start):
            self._start = None
            self._stroke = None
            return
        if self.tool == "text":
            self._stroke = None
            existing = self._text_at(event)
            if existing is not None:
                self._text_edit = existing
                self._redraw_strokes()
                x, y = self._vpoint(event)
                self._text_drag = ("move", x, y, existing.box, existing.size)
                self._start = None
            else:
                point = self._vpoint(event)
                self._text_region = (point, point)
                self._draw_text_region()
            return
        if self.tool == "number":
            self._stroke = None
            self._add_number(event)
            return
        if self.tool == "blur":
            self._stroke = None
            self._blur_rect = None
            self._clear_blur_preview()
            return
        self._stroke = Stroke(tool=self.tool, color=self.color, width=self.width,
                              points=[self._vpoint(event)])

    def _stroke_at(self, event) -> Optional[Stroke]:
        if not self.region:
            return None
        px, py = self._vpoint(event)
        best = None
        best_dist = 24
        for stroke in self.store.strokes:
            if stroke.tool not in ("text", "number") or not stroke.points:
                continue
            sx, sy = stroke.points[0]
            dist = ((sx - px) ** 2 + (sy - py) ** 2) ** 0.5
            if dist < best_dist:
                best_dist = dist
                best = stroke
        return best

    def on_drag(self, event) -> None:
        if self._text_region is not None:
            self._text_region = (self._text_region[0], self._vpoint(event))
            self._draw_text_region()
            return
        if self._text_drag is not None:
            self._text_drag_to(event)
            return
        if self._resize_handle:
            self._apply_resize(event)
            return
        if self._drag_stroke is not None:
            px, py = self._vpoint(event)
            ox, oy = self._move_from if self._move_from else (px, py)
            dx = px - ox
            dy = py - oy
            for i, (sx, sy) in enumerate(self._drag_stroke.points):
                self._drag_stroke.points[i] = (sx + dx, sy + dy)

            box = getattr(self._drag_stroke, "box", None)
            if box:
                self._drag_stroke.box = (box[0] + dx, box[1] + dy,
                                         box[2] + dx, box[3] + dy)
            if self._move_from:
                self._move_from = (px, py)
            self._redraw_strokes()
            return
        if self._move_from and self._move_origin:
            x, y = self._vpoint(event)
            ox, oy, ow, oh = self._move_origin
            nx = max(self.vx, min(ox + (x - self._move_from[0]),
                                   self.vx + self.vw - ow))
            ny = max(self.vy, min(oy + (y - self._move_from[1]),
                                   self.vy + self.vh - oh))
            self.region = (nx, ny, ow, oh)
            if self.on_region:
                try:
                    self.on_region(self.region)
                except Exception:
                    pass
            self._apply_region()
            return
        if self.phase == "select":
            if self._start:
                x0, y0 = self._start
                x1, y1 = self._vpoint(event)
                self._marquee = (min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0))
                self._redraw_marquee()
            return
        if self.tool == "blur" and self._start:
            x0, y0 = self._start
            x1, y1 = self._vpoint(event)
            if self.mode == "frozen":
                x1, y1 = self._clamp_to_region(x1, y1)
            self._blur_rect = (min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0))
            self._draw_blur_preview()
            return
        if self._stroke is None:
            return
        if self.mode == "frozen":
            x, y = self._clamp_to_region(*self._vpoint(event))
        else:
            x, y = self._vpoint(event)
        if self._stroke.tool == "pen":
            self._stroke.points.append((x, y))
        else:
            self._stroke.points = [self._stroke.points[0], (x, y)]
        self._redraw_strokes()

    def on_release(self, event) -> None:
        try:
            self._release(event)
        finally:
            self._raise_panel()

    def _release(self, event) -> None:
        if self._start is not None:
            x, y = self._vpoint(event)
            if (abs(x - self._start[0]) > DOUBLE_CLICK_SLOP
                    or abs(y - self._start[1]) > DOUBLE_CLICK_SLOP):
                self._last_click = None
        if self._text_region is not None:
            self._finish_text_region(event)
            return
        if self._text_drag is not None:
            self._text_drag = None
            self._start = None
            return
        if self._resize_handle:
            self._resize_handle = None
            self._resize_origin = None
            self._resize_start = None
            self._start = None
            return
        if self._move_from:
            self._move_from = None
            self._move_origin = None
            self._drag_stroke = None
            self._start = None
            return
        if self.tool == "blur" and self._blur_rect:
            x, y, w, h = self._blur_rect
            if w >= 4 and h >= 4:
                self.store.add(Stroke(tool="blur", color=self.color, width=self.width,
                                      points=[(x, y), (x + w, y + h)]))
            self._blur_rect = None
            self._start = None
            self._redraw_strokes()
            self._update_blur_layers()
            return
        if self.phase == "select":
            self._start = None
            self._finish_selection()
            return
        if self._stroke is not None:
            if len(self._stroke.points) < 2 and self._stroke.tool != "pen":
                self._stroke.points.append(self._vpoint(event))
            self.store.add(self._stroke)
            self._stroke = None
        self._start = None
        self._redraw_strokes()

    def _finish_selection(self) -> None:
        if self.phase != "select":
            return
        if not self._marquee:
            return
        x, y, w, h = self._marquee
        if w < 8 or h < 8:
            return
        self.region = (x, y, w, h)
        self.phase = "draw"
        if self.on_region:
            try:
                self.on_region(self.region)
            except Exception:
                pass
        self._apply_phase()

    def _vpoint(self, event) -> Tuple[int, int]:
        ox, oy = self._canvas_origin()
        return int(ox + event.x), int(oy + event.y)

    def _text_at(self, event) -> Optional[Stroke]:
        x, y = self._vpoint(event)
        for stroke in reversed(self.store.strokes):
            if stroke.tool != "text" or not stroke.box:
                continue
            x0, y0, x1, y1 = stroke.box
            if x0 <= x <= x1 and y0 <= y <= y1:
                return stroke
        return None

    def _double_click(self, event) -> bool:
        now = time.monotonic()
        x, y = self._vpoint(event)
        last = self._last_click
        self._last_click = (now, x, y)
        if last is None:
            return False
        dt = now - last[0]
        if dt < 0 or dt > DOUBLE_CLICK_TIME:
            return False
        if abs(x - last[1]) > DOUBLE_CLICK_SLOP:
            return False
        if abs(y - last[2]) > DOUBLE_CLICK_SLOP:
            return False
        return True

    def _draw_text_region(self) -> None:
        for item in getattr(self, "_text_region_items", []):
            self.canvas.delete(item)
        self._text_region_items = []
        if not self._text_region:
            return
        (ax, ay), (bx, by) = self._text_region
        x0, x1 = sorted((ax, bx))
        y0, y1 = sorted((ay, by))
        ox, oy = self._canvas_origin()
        self._draw_win_dash_rect(x0 - ox, y0 - oy, x1 - x0, y1 - y0,
                                 self._text_region_items, dashed=True)

    def _finish_text_region(self, event) -> None:
        (ax, ay), (bx, by) = self._text_region or ((0, 0), (0, 0))
        self._text_region = None
        for item in getattr(self, "_text_region_items", []):
            self.canvas.delete(item)
        self._text_region_items = []
        x0, x1 = sorted((ax, bx))
        y0, y1 = sorted((ay, by))
        if x1 - x0 < 8 or y1 - y0 < 8:
            size = max(12, self.width * 5)
            box = (x0, y0, x0 + 180, y0 + size + 2 * TEXT_PAD)
        else:
            box = (x0, y0, x1, y1)
        self._start_text_input(box=box)

    def _start_text_input(self, event=None, stroke: Optional[Stroke] = None,
                          box=None) -> None:
        if stroke is None:
            if box is None:
                x, y = self._vpoint(event)
                size = max(12, self.width * 5)
                box = (x, y, x + 180, y + size + 2 * TEXT_PAD)
            else:
                box = self._clamp_text_box(box)
                height = max(1.0, box[3] - box[1])
                size = max(8, min(200, int(round(height * 0.72))))
            stroke = Stroke(tool="text", color=self.color, width=self.width,
                            points=[(box[0] + TEXT_PAD, box[1] + TEXT_PAD)],
                            text="", size=size, box=box)
            self.store.add(stroke)
            caret = 0
            old_text = ""
            fresh = True
        else:
            caret = len(stroke.text)
            old_text = stroke.text
            fresh = False
        self._text_edit = stroke
        self._input = {"caret": caret, "old_text": old_text, "fresh": fresh,
                       "visible": True}
        self._refit_text(stroke)
        self._redraw_strokes()
        self._draw_caret()
        try:
            self._caret_job = self.master.after(530, self._caret_tick)
        except Exception:
            pass
        self._focus_text_input()

    def _focus_text_input(self) -> None:
        try:
            self.canvas.focus_force()
            if self.canvas.focus_get() is self.canvas:
                return
        except Exception:
            pass
        try:
            self.surface.focus_force()
        except Exception:
            pass

    def _on_text_key(self, event):
        state = self._input
        if state is None:
            return ""
        stroke = self._text_edit
        if stroke is None:
            return "break"
        key = event.keysym
        if key in ("Return", "KP_Enter"):
            self._commit_text()
            return "break"
        if key == "Escape":
            self._esc_guard_until = time.monotonic() + 0.6
            self._cancel_text()
            return "break"
        if key == "BackSpace":
            i = state["caret"]
            if i > 0:
                stroke.text = stroke.text[:i - 1] + stroke.text[i:]
                state["caret"] = i - 1
                self._refit_text(stroke)
                self._redraw_strokes()
            return "break"
        if key == "Delete":
            i = state["caret"]
            if i < len(stroke.text):
                stroke.text = stroke.text[:i] + stroke.text[i + 1:]
                self._refit_text(stroke)
                self._redraw_strokes()
            return "break"
        if key in ("Left", "Right", "Home", "End"):
            if key == "Left":
                state["caret"] = max(0, state["caret"] - 1)
            elif key == "Right":
                state["caret"] = min(len(stroke.text), state["caret"] + 1)
            elif key == "Home":
                state["caret"] = 0
            else:
                state["caret"] = len(stroke.text)
            self._draw_caret()
            return "break"
        char = getattr(event, "char", "") or ""
        if char and char.isprintable():
            i = state["caret"]
            stroke.text = stroke.text[:i] + char + stroke.text[i:]
            state["caret"] = i + 1
            self._refit_text(stroke)
            self._redraw_strokes()
        return "break"

    def _commit_text(self) -> None:
        state = self._input
        self._input = None
        self._clear_caret()
        stroke = self._text_edit
        if stroke is None:
            return
        if not stroke.text.strip():
            self.store.remove(stroke)
            self._text_edit = None
        else:
            self._refit_text(stroke)
        self._redraw_strokes()

    def _cancel_text(self) -> None:
        state = self._input
        self._input = None
        self._clear_caret()
        stroke = self._text_edit
        if stroke is None:
            return
        if state and state.get("fresh"):
            self.store.remove(stroke)
            self._text_edit = None
        else:
            stroke.text = state.get("old_text", "") if state else ""
            self._refit_text(stroke)
        self._redraw_strokes()

    def _refit_text(self, stroke: Stroke) -> None:
        if stroke.box is None:
            return
        tw, th = text_metrics(stroke.text, stroke.size)
        x0, y0, x1, y1 = stroke.box
        new_x1 = max(x1, x0 + tw + 2 * TEXT_PAD)
        new_y1 = max(y1, y0 + th + 2 * TEXT_PAD)
        box = self._clamp_text_box((x0, y0, new_x1, new_y1))
        stroke.box = box
        stroke.points = [(box[0] + TEXT_PAD, box[1] + TEXT_PAD)]

    def _clear_caret(self) -> None:
        if self._caret_item is not None:
            try:
                self.canvas.delete(self._caret_item)
            except Exception:
                pass
            self._caret_item = None
        if self._caret_job is not None:
            try:
                self.master.after_cancel(self._caret_job)
            except Exception:
                pass
            self._caret_job = None

    def _draw_caret(self) -> None:
        self._clear_caret()
        state = self._input
        stroke = self._text_edit
        if state is None or stroke is None or not stroke.box:
            return
        if not state.get("visible", True):
            return
        ox, oy = self._canvas_origin()
        x0, y0, x1, y1 = stroke.box
        try:
            font = tkfont.Font(family="Segoe UI", size=-max(1, stroke.size),
                               weight="bold")
            prefix = stroke.text[:state["caret"]]
            width = font.measure(prefix)
        except Exception:
            width = 0
        cx = x0 + TEXT_PAD + width
        cy = y0 + TEXT_PAD
        height = max(10, stroke.size)
        self._caret_item = self.canvas.create_line(
            cx - ox, cy - oy, cx - ox, cy - oy + height,
            fill=C["text.primary"], width=2)

    def _caret_tick(self) -> None:
        if self._input is None:
            return
        self._input["visible"] = not self._input.get("visible", True)
        self._draw_caret()
        try:
            self._caret_job = self.master.after(530, self._caret_tick)
        except Exception:
            pass

    def _on_double_click(self, event) -> None:
        if self.phase == "select":
            self._finish_selection()
            return
        if self._input is not None:
            return
        stroke = self._text_at(event)
        if stroke is not None:
            self._start_text_input(event, stroke)
            return
        self._finish_selection()

    def _clamp_text_box(self, box):
        if not self.region:
            return box
        rx, ry, rw, rh = self.region
        x0 = min(max(box[0], rx), rx + max(1, rw - 1))
        y0 = min(max(box[1], ry), ry + max(1, rh - 1))
        x1 = min(max(box[2], x0 + 1), rx + rw)
        y1 = min(max(box[3], y0 + 1), ry + rh)
        return (x0, y0, x1, y1)

    def _text_handle_points(self):
        stroke = getattr(self, "_text_edit", None)
        if stroke is None or not stroke.box:
            return []
        x0, y0, x1, y1 = stroke.box
        return [("nw", x0, y0), ("ne", x1, y0), ("se", x1, y1), ("sw", x0, y1)]

    def _text_handle_at(self, x: int, y: int) -> Optional[str]:
        for name, hx, hy in self._text_handle_points():
            if abs(x - hx) <= TEXT_HANDLE_GRAB and abs(y - hy) <= TEXT_HANDLE_GRAB:
                return name
        return None

    def _text_press(self, event) -> bool:
        stroke = getattr(self, "_text_edit", None)
        if stroke is None or not stroke.box:
            return False
        x, y = self._vpoint(event)
        handle = self._text_handle_at(x, y)
        if handle:
            self._text_drag = ("scale", handle, x, y, stroke.box, stroke.size)
            return True
        x0, y0, x1, y1 = stroke.box
        if x0 <= x <= x1 and y0 <= y <= y1:
            self._text_drag = ("move", x, y, stroke.box, stroke.size)
            return True
        self._deselect_text()
        return False

    def _text_drag_to(self, event) -> None:
        if not self._text_drag:
            return
        stroke = getattr(self, "_text_edit", None)
        if stroke is None:
            self._text_drag = None
            return
        kind = self._text_drag[0]
        x, y = self._vpoint(event)
        if kind == "move":
            _, sx, sy, box, size = self._text_drag
            dx = x - sx
            dy = y - sy
            new_box = (box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy)
            self._set_text_box(stroke, new_box, size)
        else:
            _, handle, _sx, _sy, _box, _size = self._text_drag
            new_box, new_size = self._scaled_text_box(stroke, handle, x, y)
            self._set_text_box(stroke, new_box, new_size)
        self._redraw_strokes()

    def _scaled_text_box(self, stroke: Stroke, handle: str, x: int, y: int):
        x0, y0, x1, y1 = stroke.box
        anchor_x = x1 if handle in ("nw", "sw") else x0
        anchor_y = y1 if handle in ("nw", "ne") else y0
        old_w = max(1.0, x1 - x0)
        old_h = max(1.0, y1 - y0)
        old_dist = math.hypot(old_w, old_h)
        dist = math.hypot(x - anchor_x, y - anchor_y)
        scale = max(0.15, min(6.0, dist / old_dist))
        size = stroke.size or max(12, stroke.width * 5)
        new_size = max(8, min(400, int(round(size * scale))))
        new_w = old_w * scale
        new_h = old_h * scale
        nx0 = anchor_x - new_w if handle in ("nw", "sw") else anchor_x
        ny0 = anchor_y - new_h if handle in ("nw", "ne") else anchor_y
        return (nx0, ny0, nx0 + new_w, ny0 + new_h), new_size

    def _set_text_box(self, stroke: Stroke, box, size: int) -> None:
        box = self._clamp_text_box(box)
        stroke.box = box
        stroke.size = size
        stroke.points = [(box[0] + TEXT_PAD, box[1] + TEXT_PAD)]

    def _redraw_text_frame(self) -> None:
        for item in getattr(self, "_text_frame_items", []):
            self.canvas.delete(item)
        self._text_frame_items = []
        stroke = getattr(self, "_text_edit", None)
        if stroke is None or not stroke.box:
            return
        ox, oy = self._canvas_origin()
        x0, y0, x1, y1 = stroke.box
        self._draw_win_dash_rect(x0 - ox, y0 - oy, x1 - x0, y1 - y0,
                                 self._text_frame_items, dashed=True)
        half = TEXT_HANDLE_SIZE // 2
        for _name, hx, hy in self._text_handle_points():
            self._text_frame_items.append(self.canvas.create_rectangle(
                hx - ox - half, hy - oy - half, hx - ox + half, hy - oy + half,
                fill=C["overlay.handle.fill"], outline=C["overlay.handle.edge"],
                width=1))
        self._draw_text_hint(x0 - ox, y1 - oy)

    def _draw_text_hint(self, x: int, y: int) -> None:
        hint = 'Double-click to edit'
        try:
            font = tkfont.Font(family="Segoe UI", size=-11)
            tw = font.measure(hint)
        except Exception:
            return
        self._text_frame_items.append(self.canvas.create_rectangle(
            x - 3, y + 5, x + tw + 3, y + 21,
            fill=C["surface.1"], outline=C["border.subtle"], width=1))
        self._text_frame_items.append(self.canvas.create_text(
            x, y + 7, anchor="nw", fill=C["text.secondary"],
            font=("Segoe UI", -11), text=hint))

    def _redraw_strokes(self) -> None:
        for item in self._items:
            self.canvas.delete(item)
        self._items.clear()
        self._visible_arrows = set()
        self._visible_shapes = set()
        if self.phase == "draw" and (self.region or self.mode == "live"):
            number = 0
            for stroke in self.store.strokes:
                if stroke.tool == "number":
                    number += 1
                    self._items.extend(self._draw_stroke(stroke, number))
                else:
                    self._items.extend(self._draw_stroke(stroke))
            if self._stroke is not None:
                self._items.extend(self._draw_stroke(self._stroke))

        self._arrow_images = {key: self._arrow_images[key]
                              for key in self._visible_arrows
                              if key in self._arrow_images}
        self._shape_images = {key: self._shape_images[key]
                              for key in self._visible_shapes
                              if key in self._shape_images}

        self._redraw_text_frame()

    def _draw_stroke(self, stroke: Stroke, number: int = 0) -> List[int]:
        import math

        ox, oy = self._canvas_origin()
        pts = [(x - ox, y - oy) for x, y in stroke.points]
        if not pts:
            return []
        width = max(1, stroke.width)
        color = stroke.color
        if stroke.tool == "pen":
            if len(pts) >= 2:
                return [self.canvas.create_line(pts, fill=color, width=width, capstyle=tk.ROUND,
                                               smooth=True, splinesteps=12)]
            x, y = pts[0]
            return [self.canvas.create_oval(x - width, y - width, x + width, y + width,
                                            fill=color, outline=color)]
        if stroke.tool == "line":
            return self._draw_shape(stroke, "line", pts[0], pts[-1], width, color)
        if stroke.tool == "arrow":
            return self._draw_arrow(stroke, pts[0], pts[-1], width, color)
        if stroke.tool == "rect":
            return self._draw_shape(stroke, "rect", pts[0], pts[-1], width, color)
        if stroke.tool == "ellipse":
            return self._draw_shape(stroke, "ellipse", pts[0], pts[-1], width, color)
        if stroke.tool == "fill":
            return [self.canvas.create_rectangle(pts[0], pts[-1], fill=color, outline=color)]
        if stroke.tool == "text":
            size = stroke.size or max(12, width * 5)

            return [self.canvas.create_text(pts[0], text=stroke.text, fill=color,
                                            anchor="nw",
                                            font=("Segoe UI", -max(1, size), "bold"))]
        if stroke.tool == "number":
            r = number_radius(width)
            x, y = pts[0]
            items = self._draw_shape(stroke, "fill", (x - r, y - r), (x + r, y + r),
                                     1, color)
            label = str(number or self._number_count())
            size = number_font_size(r)
            items.append(self.canvas.create_text(x, y + self._ink_shift(label, size),
                                                 text=label, fill=ink_on(color),
                                                 font=("Segoe UI", -size, "bold"),
                                                 anchor="center"))
            return items
        return []

    def _ink_shift(self, text: str, size: int) -> float:
        try:
            font = tkfont.Font(family="Segoe UI", size=-max(1, int(size)),
                               weight="bold")
            ascent = font.metrics("ascent")
            descent = font.metrics("descent")
            _dx, dy = ink_center(text, size)
            return -((ascent - descent) / 2.0 + dy)
        except Exception:
            return 0.0

    def _draw_shape(self, stroke, kind: str, p0, p1, width: int, color: str):
        if self.mode == "frozen" and stroke is not self._stroke:
            key = (kind, int(p0[0]), int(p0[1]), int(p1[0]), int(p1[1]),
                   width, color)
            if key not in self._shape_images:
                patch = shape_mask(kind, p0, p1, width)
                sprite = None
                if patch is not None:
                    mask, left, top = patch
                    image = Image.new("RGBA", mask.size, color)
                    image.putalpha(mask)
                    sprite = (ImageTk.PhotoImage(image, master=self.master),
                              left, top)
                self._shape_images[key] = sprite
            self._visible_shapes.add(key)
            sprite = self._shape_images[key]
            if sprite is not None:
                photo, left, top = sprite
                return [self.canvas.create_image(left, top, anchor="nw",
                                                image=photo)]
        if kind == "line":
            return [self.canvas.create_line(p0, p1, fill=color, width=width,
                                            capstyle=tk.ROUND)]
        if kind == "rect":
            return [self.canvas.create_rectangle(p0, p1, outline=color,
                                                 width=width)]
        if kind == "fill":
            return [self.canvas.create_oval(p0, p1, fill=color, outline=color)]
        return [self.canvas.create_oval(p0, p1, outline=color, width=width)]

    def _draw_arrow(self, stroke, start, tip, width, color):
        dx, dy = tip[0] - start[0], tip[1] - start[1]
        if dx == dy == 0:
            return []
        if self.mode == "frozen" and stroke is not self._stroke:
            key = (dx, dy, width, color)
            if key not in self._arrow_images:
                patch = arrow_patch(arrow_outline((0, 0), (dx, dy), width))
                sprite = None
                if patch is not None:
                    mask, left, top = patch
                    image = Image.new("RGBA", mask.size, color)
                    image.putalpha(mask)
                    sprite = (ImageTk.PhotoImage(image, master=self.master),
                              left, top)
                self._arrow_images[key] = sprite
            self._visible_arrows.add(key)
            sprite = self._arrow_images[key]
            if sprite is not None:
                photo, left, top = sprite
                return [self.canvas.create_image(start[0] + left, start[1] + top,
                                                anchor="nw", image=photo)]
        return [self.canvas.create_polygon(arrow_outline(start, tip, width),
                                           fill=color)]

    def _number_count(self) -> int:
        return sum(1 for s in self.store.strokes if s.tool == "number") + 1

    def _clear_blur_preview(self) -> None:
        for item in getattr(self, "_blur_items", []):
            self.canvas.delete(item)
        self._blur_items = []
        self._blur_photos = []

    def _update_blur_layers(self) -> None:
        self._clear_blur_preview()
        if self.mode != "frozen" or self.background is None:
            return
        rects = []
        if self._blur_rect:
            rects.append(self._blur_rect)
        else:
            for stroke in self.store.strokes:
                if stroke.tool != "blur" or len(stroke.points) < 2:
                    continue
                (x0, y0), (x1, y1) = stroke.points[0], stroke.points[-1]
                rects.append((min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0)))
        if not rects:
            return
        ox, oy = self._canvas_origin()
        for (x, y, w, h) in rects:
            if w < 2 or h < 2:
                continue
            box = (int(x - ox), int(y - oy), int(x - ox + w), int(y - oy + h))
            try:
                patch = self.background.crop(box).filter(
                    ImageFilter.GaussianBlur(BLUR_RADIUS))
            except Exception:
                continue
            photo = ImageTk.PhotoImage(patch)
            self._blur_photos.append(photo)
            self._blur_items.append(self.canvas.create_image(
                box[0], box[1], anchor="nw", image=photo, tags="blurimg"))

        try:
            self.canvas.tag_raise("blurimg", "sel")
        except Exception:
            pass

        if self._blur_rect:
            x, y, w, h = self._blur_rect
            self._blur_items.append(self.canvas.create_rectangle(
                x - ox, y - oy, x - ox + w, y - oy + h, outline="#ffffff", width=2,
                dash=(5, 3)))
            self._blur_items.append(self.canvas.create_rectangle(
                x - ox, y - oy, x - ox + w, y - oy + h, outline="#000000", width=1,
                dash=(5, 3)))

    def _draw_blur_preview(self) -> None:
        self._update_blur_layers()

    def _add_number(self, event) -> None:
        self.store.add(Stroke(tool="number", color=self.color, width=self.width,
                              points=[self._vpoint(event)]))
        self._redraw_strokes()

    def _clear_marquee(self) -> None:
        for item in getattr(self, "_marquee_items", []):
            self.canvas.delete(item)
        self._marquee_items = []

    def _redraw_marquee(self) -> None:
        self._clear_marquee()
        if not self._marquee:
            return
        x, y, w, h = self._marquee
        x -= self.vx
        y -= self.vy

        self._draw_win_dash_rect(x, y, w, h, self._marquee_items)
        self._draw_size_label(x, y, w, h, self._marquee_items)
        font = tkfont.Font(family=tk_font(13)[0], size=-13)
        hint = 'Drag to select a region. Press Esc to cancel.'
        tw = font.measure(hint)
        lx = self.vw // 2 - tw // 2 - self._px(12)

        self._marquee_items.append(self.canvas.create_rectangle(
            lx - 2, 10, lx + tw + self._px(24) + 2, 42,
            fill=C["overlay.edge.outer"], outline=""))
        self._marquee_items.append(self.canvas.create_rectangle(
            lx - 1, 11, lx + tw + self._px(24) + 1, 41,
            fill=C["overlay.edge.inner"], outline=""))
        self._marquee_items.append(self.canvas.create_rectangle(
            lx, 12, lx + tw + self._px(24), 40,
            fill=C["surface.1"], outline=""))
        self._marquee_items.append(self.canvas.create_text(
            lx + self._px(12), 18, anchor="nw", fill=C["text.primary"], font=font, text=hint))

    def build_result(self) -> Optional[Image.Image]:
        if self.background is None:
            return None
        image = self.background.copy()

        offset = (self.vx, self.vy)
        if self.region:
            x, y, w, h = self.region
            image = image.crop((x - self.vx, y - self.vy,
                                x - self.vx + w, y - self.vy + h))
            offset = (x, y)

        regions = self.store.blur_regions(offset=offset)
        if regions:
            image = apply_blur(image, regions)
        draw = ImageDraw.Draw(image)
        self.store.render(draw, offset=offset)
        return image

    def save(self) -> None:
        if self.mode != "frozen":
            return
        image = self.build_result()
        if image is None:
            return
        try:
            if self.save_dir:
                folder = Path(self.save_dir)
                folder.mkdir(parents=True, exist_ok=True)
                path = str(free_path(folder, self.filename_prefix))
            else:
                path = filedialog.asksaveasfilename(
                    parent=self.panel, title='Save', defaultextension=".png",
                    filetypes=[("PNG", "*.png"), ("JPEG", "*.jpg"), ('All files', "*.*")],
                )
            if not path:
                self._ctrl_c_done = False
                return
            image.save(path)
        except Exception as exc:
            # Keep the editor open so the user can try again.
            self._ctrl_c_done = False
            messagebox.showerror('Error', f"Could not save: {exc}", parent=self.panel)
            return
        if self.on_save:
            try:
                self.on_save(path)
            except Exception:
                pass
        self.close()

    def _poll_hotkey(self) -> None:
        current = app_foreground()
        if current:
            self._previous_foreground = current
        try:
            while True:
                code = self._hotkey_queue.get_nowait()
                if code == HOTKEY_ESC:
                    self.handle_escape()
                else:
                    self.handle_ctrl_c()
        except queue.Empty:
            pass
        except Exception:
            self._hotkey_errors += 1
        if not self._closed:
            try:
                self.master.after(120, self._poll_hotkey)
            except Exception:
                pass

    def copy_to_clipboard(self) -> bool:
        image = self.build_result()
        if image is None:
            return False
        try:
            ok = clipboard.set_image(image)
        except Exception:
            ok = False
        if ok and self.on_copy:
            try:
                self.on_copy()
            except Exception:
                pass
        return ok

    def _recording(self) -> bool:
        return self.mode == "live" and not self.armed

    def handle_ctrl_c(self) -> None:
        if self._closed or self._ctrl_c_done or self._recording():
            return
        self._ctrl_c_done = True
        try:
            if self.mode == "frozen":
                self._ctrl_c_frozen()
            else:
                self._ctrl_c_live()
        except Exception as exc:
            try:
                self.close()
            except Exception:
                pass

            try:
                messagebox.showerror('Error', f"Could not save screenshot: {exc}")
            except Exception:
                pass

    def _ctrl_c_frozen(self) -> None:
        want_clip = self.save_mode in ("clipboard", "clipboard+file")
        want_file = self.save_mode in ("file", "clipboard+file")
        if want_clip:
            self.copy_to_clipboard()
        if want_file and self.region is not None:
            self.save()
        else:
            self.close()

    def _ctrl_c_live(self) -> None:
        if self.region:
            try:
                shot = ScreenCapture().grab(self.region)
                clipboard.set_image(shot)
                if self.on_copy:
                    self.on_copy()
            except Exception:
                pass
        self.close()
        if self.on_ctrl_c:
            try:
                self.on_ctrl_c()
            except Exception:
                pass

    def handle_escape(self, _event=None) -> None:
        if self._closed or self._recording():
            return

        now = time.monotonic()
        if now < self._esc_guard_until:
            return
        # One key press can arrive here twice: through a Tk binding and
        # through the global Esc listener. Handle it once, or closing the
        # colour popover would also cancel the screenshot.
        if now - self._last_esc < ESC_REPEAT_SECONDS:
            return
        self._last_esc = now
        if self.style_popover_open():
            self.hide_style_popover()
            return
        if self._input is not None:
            self._cancel_text()
            return
        self.cancel_session()

    def cancel_session(self) -> None:
        if self._closed:
            return
        if self.mode == "live" and self.on_escape is not None:
            try:
                self.on_escape()
            except Exception:
                pass
            return
        self.close()

    def _release_keys(self) -> None:
        """Stop the system-wide Ctrl+C and Esc listeners."""
        for name in ("_cancel_hotkey", "_key_listener", "_key_watcher"):
            listener = getattr(self, name, None)
            if listener is None:
                continue
            setattr(self, name, None)
            try:
                listener.stop()
            except Exception:
                pass

    def _deselect_text(self) -> bool:
        if getattr(self, "_text_edit", None) is None:
            return False
        self._text_edit = None
        self._redraw_text_frame()
        self._redraw_strokes()
        return True

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self.hide_tooltip()
        self._clear_caret()
        if self._hint_job is not None:
            try:
                self.master.after_cancel(self._hint_job)
            except Exception:
                pass
            self._hint_job = None
        self._release_keys()
        restore_foreground(self._previous_foreground)
        for widget in (self.surface, self.panel, getattr(self, "style_pop", None),
                       getattr(self, "dim", None),
                       getattr(self, "frame", None),
                       getattr(self, "cursor_hint", None),
                       getattr(self, "tooltip", None)):
            if widget is None:
                continue
            try:
                widget.destroy()
            except Exception:
                pass
        self._unbind_master()
        # Drop the desktop images now; the app may keep a reference to the
        # session for a while.
        self.background = None
        self._photo = None
        self._dim_photo = None
        self._sel_photo = None
        self._blur_photos = []
