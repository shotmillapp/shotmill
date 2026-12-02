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
from tkinter import ttk
from typing import Callable, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageTk

from core import icons
from core.theme import theme_colors
from core.window_geometry import place_window, work_area
import core.theme as theme

TOOLTIP_DELAY = 350
TOOLTIP_HIDE_DELAY = 200

_CHECK_SIZE = 16
_CHECK_SCALE = 4


class UiTheme:
    def __init__(self, root: tk.Misc, name: str = "dark") -> None:
        self.root = root
        self.style = ttk.Style(root)
        self._slots: List[Dict] = []
        self._repaints: List[Callable[[], None]] = []
        self._photos: List[tk.PhotoImage] = []
        self.name = "dark"
        self.colors: Dict[str, str] = theme_colors("dark")
        self._scale = theme.dpi_scale(root)
        self.set_theme(name)

    def set_theme(self, name: str) -> None:
        self.name = name if name in ("dark", "light") else "dark"
        self.colors = theme_colors(self.name)
        self.apply()
        self._refresh_icons()
        for repaint in list(self._repaints):
            try:
                repaint()
            except Exception:
                pass

    def apply(self) -> None:
        c = self.colors
        s = self.style
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass

        s.configure(
            ".",
            background=c["surface.0"],
            foreground=c["text.primary"],
            fieldbackground=c["surface.2"],
            bordercolor=c["border.subtle"],
            lightcolor=c["surface.2"],
            darkcolor=c["surface.2"],
            insertcolor=c["text.primary"],
            selectbackground=c["selection.bg"],
            selectforeground=c["selection.fg"],
            troughcolor=c["surface.0"],
            font=self.font("body"),
        )

        s.configure("App.TFrame", background=c["surface.0"])
        s.configure("Card.TFrame", background=c["surface.1"])
        s.configure("Title.TLabel", background=c["surface.0"],
                    foreground=c["text.primary"], font=self.font("title"))
        s.configure("Meta.TLabel", background=c["surface.0"],
                    foreground=c["text.secondary"], font=self.font("small"))
        s.configure("Status.TLabel", background=c["surface.0"],
                    foreground=c["text.secondary"], font=self.font("caption"))
        s.configure("Hotkeys.TLabel", background=c["surface.0"],
                    foreground=c["text.disabled"], font=self.font("small"))
        s.configure("CardTitle.TLabel", background=c["surface.1"],
                    foreground=c["text.primary"], font=self.font("section"))
        s.configure("CardBody.TLabel", background=c["surface.1"],
                    foreground=c["text.primary"], font=self.font("body"))
        s.configure("CardHint.TLabel", background=c["surface.1"],
                    foreground=c["text.secondary"], font=self.font("small"))
        s.configure("CardWarn.TLabel", background=c["surface.1"],
                    foreground=c["danger.fg"], font=self.font("small"))

        self._button_style("TButton", c["surface.2"], c["text.primary"],
                           c["surface.hover"], c["surface.pressed"], c["border.control"])
        self._button_style("Accent.TButton", c["accent"], c["text.on_accent"],
                           c["accent.hover"], c["accent.pressed"], c["accent"])
        self._button_style("Danger.TButton", c["danger.bg"], c["danger.fg"],
                           c["danger.hover"], c["danger.pressed"], c["danger.bg"])
        s.configure("TButton", padding=(12, 8))
        s.configure("Accent.TButton", padding=(12, 8))
        s.configure("Danger.TButton", padding=(12, 8))
        s.configure("Quiet.TButton", background=c["surface.1"],
                    foreground=c["text.primary"], bordercolor=c["border.subtle"],
                    lightcolor=c["border.subtle"], darkcolor=c["border.subtle"],
                    borderwidth=1, focuscolor=c["focus"], focusthickness=2,
                    relief="solid", padding=(12, 8), font=self.font("body"))
        s.map("Quiet.TButton",
              background=[("disabled", c["surface.1"]), ("pressed", c["surface.pressed"]),
                          ("active", c["surface.hover"])],
              foreground=[("disabled", c["text.disabled"])])

        for name in ("TEntry", "TSpinbox"):
            s.configure(name,
                        fieldbackground=c["surface.2"], background=c["surface.2"],
                        foreground=c["text.primary"], bordercolor=c["border.control"],
                        lightcolor=c["border.control"], darkcolor=c["border.control"],
                        insertcolor=c["text.primary"], borderwidth=1,
                        padding=(8, 6), font=self.font("body"))
            s.map(name,
                  fieldbackground=[("disabled", c["surface.1"]), ("focus", c["surface.2"])],
                  foreground=[("disabled", c["text.disabled"])])
        s.configure("TSpinbox", arrowsize=14, arrowcolor=c["text.secondary"])

        s.configure("TCombobox",
                    fieldbackground=c["surface.2"], background=c["surface.2"],
                    foreground=c["text.primary"], bordercolor=c["border.control"],
                    lightcolor=c["border.control"], darkcolor=c["border.control"],
                    arrowcolor=c["text.secondary"], borderwidth=1, padding=(8, 6),
                    arrowsize=14, font=self.font("body"))
        s.map("TCombobox",
              fieldbackground=[("disabled", c["surface.1"]), ("readonly", c["surface.2"])],
              foreground=[("disabled", c["text.disabled"])])

        self.root.option_add("*TCombobox*Listbox.background", c["surface.1"])
        self.root.option_add("*TCombobox*Listbox.foreground", c["text.primary"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", c["selection.bg"])
        self.root.option_add("*TCombobox*Listbox.selectForeground", c["selection.fg"])
        self.root.option_add("*TCombobox*Listbox.font", self.font("body"))

        s.configure("TRadiobutton", background=c["surface.1"],
                    foreground=c["text.primary"], font=self.font("body"),
                    focuscolor=c["focus"], padding=(4, 2))
        s.map("TRadiobutton",
              background=[("active", c["surface.1"]), ("disabled", c["surface.1"])],
              foreground=[("disabled", c["text.disabled"])],
              indicatorcolor=[("selected", c["accent"]), ("active", c["border.control"])])

        s.configure("Treeview",
                    background=c["surface.2"], fieldbackground=c["surface.2"],
                    foreground=c["text.primary"], bordercolor=c["border.control"],
                    lightcolor=c["border.control"], darkcolor=c["border.control"],
                    borderwidth=1, rowheight=self.px(36), font=self.font("body"))
        s.map("Treeview",
              background=[("selected", c["selection.bg"])],
              foreground=[("selected", c["selection.fg"])])
        s.configure("Treeview.Heading", background=c["surface.1"],
                    foreground=c["text.secondary"], relief="flat",
                    font=self.font("small"), padding=(6, 4))
        s.map("Treeview.Heading", background=[("active", c["surface.hover"])])

        s.configure("Vertical.TScrollbar",
                    background=c["border.control"], troughcolor=c["surface.0"],
                    bordercolor=c["surface.0"], lightcolor=c["border.control"],
                    darkcolor=c["border.control"], arrowcolor=c["text.secondary"],
                    borderwidth=0, arrowsize=13)

    def _button_style(self, name: str, bg: str, fg: str, hover: str,
                      pressed: str, border: str) -> None:
        s = self.style

        s.configure(name, background=bg, foreground=fg, bordercolor=border,
                    lightcolor=border, darkcolor=border, borderwidth=1,
                    focuscolor=self.colors["focus"], focusthickness=2,
                    relief="solid", font=self.font("body"))
        s.map(name,
              background=[("disabled", self.colors["surface.2"]),
                          ("pressed", pressed), ("active", hover)],
              foreground=[("disabled", self.colors["text.disabled"])])

    def font(self, role: str = "body"):
        size, bold = theme.TYPE.get(role, theme.TYPE["body"])
        return theme.tk_font(size, bold=bold)

    def px(self, value: float) -> int:
        return theme.px(value, window=self.root)

    def refresh_scale(self) -> bool:
        scale = theme.dpi_scale(self.root)
        if abs(scale - self._scale) < 0.001:
            return False
        self._scale = scale
        return True

    def photo(self, name: str, role: str = "text.primary", size: Optional[int] = None):
        size = size or self.px(theme.ICON_SIZE)
        color = self.colors.get(role, self.colors["text.primary"])
        image = icons.icon_image(name, size, color)
        photo = ImageTk.PhotoImage(image)
        self._photos.append(photo)
        return photo

    def bind_icon(self, widget, name: str, role: str = "text.primary",
                  size: Optional[int] = None) -> None:
        slot = {"widget": widget, "name": name, "role": role, "size": size}
        self._slots.append(slot)
        self._apply_icon(slot)

    def set_icon(self, widget, name: str, role: str = "text.primary",
                 size: Optional[int] = None) -> None:
        for slot in self._slots:
            if slot["widget"] is widget:
                slot["name"] = name
                slot["role"] = role
                slot["size"] = size
                self._apply_icon(slot)
                return
        self.bind_icon(widget, name, role, size)

    def _apply_icon(self, slot: Dict) -> None:
        widget = slot["widget"]
        try:
            widget.configure(image=self.photo(slot["name"], slot["role"], slot["size"]))
        except Exception:
            pass

    def _refresh_icons(self) -> None:
        for slot in self._slots:
            self._apply_icon(slot)

    def register_repaint(self, func: Callable[[], None]) -> None:
        self._repaints.append(func)

    def on_repaint(self, func: Callable[[], None]) -> Callable[[], None]:
        self.register_repaint(func)
        return func

    def button(self, parent, text: str, command, icon: Optional[str] = None,
               role: str = "text.primary", variant: str = "normal"):
        style = {"normal": "TButton", "accent": "Accent.TButton",
                 "danger": "Danger.TButton", "quiet": "Quiet.TButton"}.get(variant, "TButton")
        kwargs = {"text": text, "command": command, "style": style}
        if icon:
            kwargs["image"] = self.photo(icon, role)
            kwargs["compound"] = "left"
        button = ttk.Button(parent, **kwargs)
        if icon:
            self.bind_icon(button, icon, role)
        return button

    def label(self, parent, text: str = "", style: str = "CardBody.TLabel", **kwargs):
        return ttk.Label(parent, text=text, style=style, **kwargs)

    def entry(self, parent, textvariable=None, **kwargs):
        return ttk.Entry(parent, textvariable=textvariable, **kwargs)

    def spinbox(self, parent, textvariable=None, from_=0, to=100, **kwargs):
        return ttk.Spinbox(parent, textvariable=textvariable, from_=from_,
                           to=to, **kwargs)

    def combobox(self, parent, textvariable=None, values=(), state="readonly", **kwargs):
        return ttk.Combobox(parent, textvariable=textvariable, values=list(values),
                            state=state, **kwargs)


class Tooltip:
    def __init__(self, root: tk.Misc, ui: UiTheme) -> None:
        self.root = root
        self.ui = ui
        self.win: Optional[tk.Toplevel] = None
        self._show_job: Optional[str] = None
        self._hide_job: Optional[str] = None
        self._target = None

        self._texts: Dict[object, str] = {}

        try:
            root.bind("<Unmap>", lambda _e: self.hide_now(), add="+")
        except Exception:
            pass

    def attach(self, widget, text: str) -> None:
        self._texts[widget] = text

        widget.bind("<Enter>",
                    lambda _e: self.schedule(widget, self._texts.get(widget, text)),
                    add="+")
        widget.bind("<Leave>", lambda _e: self.schedule_hide(), add="+")

        widget.bind("<ButtonPress>", lambda _e: self.hide_now(), add="+")
        widget.bind("<Button-1>", lambda _e: self.hide_now(), add="+")
        widget.bind("<Destroy>", lambda _e: self.hide_now(), add="+")

    def set_text(self, widget, text: str) -> None:
        try:
            self._texts[widget] = text
        except Exception:
            pass

    def schedule(self, widget, text: str) -> None:
        self.cancel()
        self._target = (widget, text)
        self._show_job = self.root.after(TOOLTIP_DELAY, self.show)

    def schedule_hide(self) -> None:
        self.cancel_show()
        self._hide_job = self.root.after(TOOLTIP_HIDE_DELAY, self.hide_now)

    def cancel(self) -> None:
        self.cancel_show()
        self.cancel_hide()

    def cancel_show(self) -> None:
        if self._show_job is not None:
            try:
                self.root.after_cancel(self._show_job)
            except Exception:
                pass
            self._show_job = None

    def cancel_hide(self) -> None:
        if self._hide_job is not None:
            try:
                self.root.after_cancel(self._hide_job)
            except Exception:
                pass
            self._hide_job = None

    def show(self) -> None:
        self._show_job = None
        if not self._target:
            return
        widget, text = self._target
        try:
            if not widget.winfo_exists() or not widget.winfo_ismapped():
                return
            self.hide_now()
            c = self.ui.colors
            win = tk.Toplevel(self.root, overrideredirect=True)
            win.configure(bg=c["border.control"])
            inner = tk.Frame(win, bg=c["surface.1"])
            inner.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)
            label = tk.Label(inner, text=text, bg=c["surface.1"], fg=c["text.primary"],
                              font=self.ui.font("small"), justify=tk.LEFT)
            label.pack(padx=10, pady=6)
            x = widget.winfo_rootx() + 8
            y = widget.winfo_rooty() + widget.winfo_height() + 6
            win.update_idletasks()
            width = win.winfo_reqwidth()
            height = win.winfo_reqheight()
            wa_left, wa_top, wa_right, wa_bottom = work_area(
                x, y, (0, 0, self.root.winfo_screenwidth(),
                       self.root.winfo_screenheight()))
            if y + height > wa_bottom:
                x = widget.winfo_rootx() + widget.winfo_width() + 8
                y = widget.winfo_rooty()
            x = max(wa_left, min(x, wa_right - width))
            y = max(wa_top, min(y, wa_bottom - height))
            place_window(win, width, height, int(x), int(y))
            self.win = win
        except Exception:
            self.win = None

    def hide_now(self) -> None:
        self.cancel_hide()
        if self.win is not None:
            try:
                self.win.destroy()
            except Exception:
                pass
            self.win = None
        self._target = None


class CheckRow:
    def __init__(self, master, ui: UiTheme, text: str, variable,
                 command: Optional[Callable[[], None]] = None) -> None:
        self.ui = ui
        self.variable = variable
        self.command = command
        self._hovered = False
        self._pressed = False

        self.frame = tk.Frame(master, bg=ui.colors["surface.1"])
        self.box = tk.Label(self.frame, bd=0, bg=ui.colors["surface.2"],
                            image=self._box_image())
        self.box.pack(side=tk.LEFT, padx=(0, 8))
        self.text_label = tk.Label(self.frame, text=text, bg=ui.colors["surface.1"],
                                   fg=ui.colors["text.primary"], font=ui.font("body"),
                                   anchor="w")
        self.text_label.pack(side=tk.LEFT)

        for widget in (self.frame, self.box, self.text_label):
            widget.bind("<Button-1>", self._on_press)
            widget.bind("<Enter>", self._on_enter)
            widget.bind("<Leave>", self._on_leave)
            widget.bind("<ButtonRelease-1>", self._on_release)
        self.variable.trace_add("write", lambda *_: self._refresh())
        ui.register_repaint(self._refresh)

    def _box_image(self):
        size = _CHECK_SIZE * _CHECK_SCALE
        c = self.ui.colors
        checked = bool(self.variable.get())
        fill = c["accent"] if checked else c["surface.2"]
        edge = c["accent"] if checked else c["border.control"]
        image = Image.new("RGB", (size, size), fill)
        draw = ImageDraw.Draw(image)
        draw.rectangle([0, 0, size - 1, size - 1], outline=edge, width=_CHECK_SCALE)
        if checked:
            mark = c["text.on_accent"]
            draw.line([(3 * _CHECK_SCALE, 8 * _CHECK_SCALE),
                       (6 * _CHECK_SCALE, 11 * _CHECK_SCALE),
                       (13 * _CHECK_SCALE, 4 * _CHECK_SCALE)],
                      fill=mark, width=2 * _CHECK_SCALE, joint="curve")
        image = image.resize((_CHECK_SIZE, _CHECK_SIZE), Image.LANCZOS)
        photo = ImageTk.PhotoImage(image)
        self._photo = photo
        return photo

    def _refresh(self) -> None:
        c = self.ui.colors
        bg = c["surface.1"]
        if self._pressed:
            bg = c["surface.pressed"]
        elif self._hovered:
            bg = c["surface.hover"]
        try:
            self.frame.configure(bg=bg)
            self.text_label.configure(bg=bg, fg=c["text.primary"])
            self.box.configure(image=self._box_image(), bg=c["surface.2"])
        except Exception:
            pass

    def _on_press(self, _event=None) -> None:
        self._pressed = True
        self._refresh()
        self.variable.set(not self.variable.get())
        self._pressed = False
        self._refresh()
        if self.command:
            self.command()

    def _on_enter(self, _event=None) -> None:
        self._hovered = True
        self._refresh()

    def _on_leave(self, _event=None) -> None:
        self._hovered = False
        self._pressed = False
        self._refresh()

    def _on_release(self, _event=None) -> None:
        self._pressed = False
        self._refresh()

    def pack(self, **kwargs) -> None:
        self.frame.pack(**kwargs)
