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

import tkinter as tk
from tkinter import font as tkfont
from typing import Optional, Tuple

from PIL import Image, ImageTk

from .theme import COLORS, px, tk_font
from .window_geometry import place_window

Rect = Tuple[int, int, int, int]

C = COLORS["overlay"]


def draw_win_dash_rect(canvas: tk.Canvas, x: int, y: int, w: int, h: int,
                       dash: int = 4, gap: int = 4, tags: str = "") -> None:
    if w <= 0 or h <= 0:
        return
    canvas.create_rectangle(x, y, x + w, y + h,
                            outline=C["overlay.edge.outer"], width=3, tags=tags)
    canvas.create_rectangle(x, y, x + w, y + h,
                            outline=C["overlay.edge.inner"], width=1,
                            dash=(dash, gap), tags=tags)


def _mono_font(size: int = 13) -> tkfont.Font:
    family, size_px, _ = tk_font(size, mono=True)
    return tkfont.Font(family=family, size=size_px)


def draw_plaque(canvas: tk.Canvas, x: int, y: int, width: int, height: int,
                text: str, font: tkfont.Font, tags: str = "") -> None:
    canvas.create_rectangle(x, y, x + width, y + height,
                            fill=C["overlay.edge.outer"], outline="", tags=tags)
    canvas.create_rectangle(x + 1, y + 1, x + width - 1, y + height - 1,
                            fill=C["overlay.edge.inner"], outline="", tags=tags)
    canvas.create_rectangle(x + 2, y + 2, x + width - 2, y + height - 2,
                            fill=C["surface.1"], outline="", tags=tags)
    canvas.create_text(x + width // 2, y + height // 2, fill=C["text.primary"],
                       font=font, text=text, tags=tags)


def draw_size_label(canvas: tk.Canvas, x: int, y: int, w: int, h: int,
                    tags: str = "") -> None:
    text = f"{w} × {h} px"
    font = _mono_font(13)
    tw = font.measure(text)
    width = tw + px(16)
    height = max(px(26), font.metrics("linespace") + px(4))
    lx = max(0, x + px(8))
    ly = y - height - px(8)
    if ly < 0:
        ly = y + px(8)
    draw_plaque(canvas, lx, ly, width, height, text, font, tags)

SEL_TAG = "sel"
SEL_IMG_TAG = "sel_img"
HINT_TAG = "hint"


def draw_selection(canvas: tk.Canvas, vw: int, vh: int,
                   x0: int, y0: int, x1: int, y1: int) -> None:
    canvas.delete(SEL_TAG)
    x0, x1 = sorted((x0, x1))
    y0, y1 = sorted((y0, y1))
    if x1 - x0 < 1 or y1 - y0 < 1:
        return
    draw_win_dash_rect(canvas, x0, y0, x1 - x0, y1 - y0, tags=SEL_TAG)
    draw_size_label(canvas, x0, y0, x1 - x0, y1 - y0, tags=SEL_TAG)


def select_region(
    master,
    screenshot: Image.Image,
    virtual_rect: Rect,
    hint: str = 'Drag to select a region. Release to confirm or press Esc to cancel',
) -> Optional[Rect]:
    vx, vy, vw, vh = virtual_rect
    win = tk.Toplevel(master)
    win.overrideredirect(True)
    place_window(win, vw, vh, vx, vy)
    win.attributes("-topmost", True)
    win.update()

    canvas = tk_canvas(win, vw, vh)
    hint_font = tkfont.Font(family=tk_font(13)[0], size=tk_font(13)[1])
    photo = ImageTk.PhotoImage(screenshot.point(lambda v: v // 2), master=win)
    canvas.create_image(0, 0, image=photo, anchor="nw")
    canvas.image = photo

    state = {"start": None, "rect": None, "result": None}

    def show_hint(text: str) -> None:
        canvas.delete(HINT_TAG)
        tw = hint_font.measure(text)
        width = tw + px(16)
        height = max(px(32), hint_font.metrics("linespace") + px(4))
        left = max(0, (vw - width) // 2)
        top = px(12)
        draw_plaque(canvas, left, top, width, height, text, hint_font,
                    tags=HINT_TAG)

    show_hint(hint)

    sel_photo = {"photo": None, "size": (0, 0), "item": None}

    def update_selection(x0: int, y0: int, x1: int, y1: int) -> None:
        canvas.delete(SEL_TAG)
        x0, x1 = sorted((x0, x1))
        y0, y1 = sorted((y0, y1))
        if x1 - x0 < 1 or y1 - y0 < 1:
            return
        crop = screenshot.crop((x0, y0, x1, y1))

        photo = sel_photo["photo"]
        if photo is None or sel_photo["size"] != crop.size:
            photo = ImageTk.PhotoImage(crop, master=win)
            sel_photo["photo"] = photo
            sel_photo["size"] = crop.size
            canvas.delete(SEL_IMG_TAG)
            sel_photo["item"] = canvas.create_image(x0, y0, image=photo,
                                                    anchor="nw", tags=SEL_IMG_TAG)
        else:
            photo.paste(crop)
            canvas.coords(sel_photo["item"], x0, y0)
        draw_win_dash_rect(canvas, x0, y0, x1 - x0, y1 - y0, tags=SEL_TAG)
        draw_size_label(canvas, x0, y0, x1 - x0, y1 - y0, tags=SEL_TAG)
        show_hint('Minimum 4 × 4 px' if min(x1 - x0, y1 - y0) < 4 else hint)

    def on_press(event):
        state["start"] = (event.x, event.y)
        state["rect"] = None

    def on_drag(event):
        if not state["start"]:
            return
        x0, y0 = state["start"]
        state["rect"] = (x0, y0, event.x, event.y)
        update_selection(x0, y0, event.x, event.y)

    def on_release(event):
        if state["start"]:
            x0, y0 = state["start"]
            state["rect"] = (x0, y0, event.x, event.y)
            update_selection(x0, y0, event.x, event.y)

            state["start"] = None
            confirm()

    def on_move(event):
        if not state["start"]:
            return
        on_drag(event)

    def confirm(event=None):
        if not state["rect"]:
            return
        x0, y0, x1, y1 = state["rect"]
        x0, x1 = sorted((x0, x1))
        y0, y1 = sorted((y0, y1))
        if x1 - x0 < 4 or y1 - y0 < 4:
            return
        state["result"] = (vx + x0, vy + y0, x1 - x0, y1 - y0)
        close()

    def cancel(event=None):
        state["result"] = None
        close()

    def close():
        try:
            win.destroy()
        except Exception:
            pass

    canvas.bind("<Button-1>", on_press)
    canvas.bind("<B1-Motion>", on_drag)
    canvas.bind("<ButtonRelease-1>", on_release)
    canvas.bind("<Double-Button-1>", confirm)
    canvas.bind("<Motion>", on_move)
    win.bind("<Escape>", cancel)
    win.bind("<Return>", confirm)
    win.bind("<KP_Enter>", confirm)
    win.configure(cursor="crosshair")
    win.focus_force()
    canvas.focus_set()

    win.wait_window(win)
    return state["result"]


def tk_canvas(win, width: int, height: int):
    canvas = tk.Canvas(win, width=width, height=height, highlightthickness=0, bd=0)
    canvas.pack(fill="both", expand=True)
    return canvas
