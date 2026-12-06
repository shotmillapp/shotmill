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
from typing import Optional

SPECIAL_NAMES = {
    "print": "<print_screen>", "prtsc": "<print_screen>",
    "print_screen": "<print_screen>",
    "escape": "<esc>", "esc": "<esc>",
    "return": "<enter>", "enter": "<enter>",
    "space": "<space>", "tab": "<tab>", "backspace": "<backspace>",
    "delete": "<delete>", "insert": "<insert>",
    "home": "<home>", "end": "<end>",
    "prior": "<page_up>", "page_up": "<page_up>",
    "next": "<page_down>", "page_down": "<page_down>",
    "up": "<up>", "down": "<down>", "left": "<left>", "right": "<right>",
    "caps_lock": "<caps_lock>", "num_lock": "<num_lock>",
    "scroll_lock": "<scroll_lock>",
}


def describe_event(event) -> Optional[str]:
    keysym = str(getattr(event, "keysym", "") or "").lower()
    state = int(getattr(event, "state", 0) or 0)
    if not keysym:
        return None
    if keysym in SPECIAL_NAMES:
        key = SPECIAL_NAMES[keysym]
    elif len(keysym) == 1 and keysym.isprintable():
        key = keysym
    elif (keysym.startswith("f") and keysym[1:].isdigit()
          and 1 <= int(keysym[1:]) <= 12):
        key = f"<{keysym}>"
    else:
        return None
    parts = []
    if state & 0x0004:
        parts.append("<ctrl>")
    if state & 0x0001:
        parts.append("<shift>")
    if state & 0x20000 or state & 0x0008:
        parts.append("<alt>")
    parts.append(key)
    return "+".join(parts)


class HotkeyPicker:
    def __init__(self, master, title: str = 'Set keyboard shortcut',
                 hint: str = 'Press the keys for the shortcut. Press Esc to cancel.') -> None:
        self.master = master
        self.result: Optional[str] = None
        self.win = tk.Toplevel(master)
        self.win.title(title)
        self.win.resizable(False, False)
        self.win.transient(master)
        self.win.configure(bg=master.cget("bg"))
        self.win.bind("<KeyPress>", self._on_key)
        self.win.bind("<Escape>", lambda _event: self._close(None))
        self.win.protocol("WM_DELETE_WINDOW", lambda: self._close(None))

        frame = ttk.Frame(self.win, style="App.TFrame", padding=20)
        frame.pack(fill=tk.BOTH, expand=True)
        ttk.Label(frame, text=title, style="Title.TLabel").pack(anchor=tk.W)
        ttk.Label(frame, text=hint, style="Meta.TLabel",
                  wraplength=320, justify=tk.LEFT).pack(anchor=tk.W, pady=(8, 14))
        ttk.Button(frame, text='Cancel', command=lambda: self._close(None),
                   style="TButton").pack(anchor=tk.E)

        self.win.update_idletasks()
        self._center()
        self.win.grab_set()
        self.win.focus_force()

    def _center(self) -> None:
        try:
            parent = self.master.winfo_rootx(), self.master.winfo_rooty()
            width = self.master.winfo_width(), self.master.winfo_height()
            w, h = self.win.winfo_width(), self.win.winfo_height()
            x = parent[0] + max(0, (width[0] - w) // 2)
            y = parent[1] + max(0, (height[1] - h) // 3)
            self.win.geometry(f"+{x}+{y}")
        except Exception:
            pass

    def _on_key(self, event) -> None:
        description = describe_event(event)
        if description:
            self._close(description)

    def _close(self, result: Optional[str]) -> None:
        self.result = result
        try:
            self.win.grab_release()
        except Exception:
            pass
        try:
            self.win.destroy()
        except Exception:
            pass

    def pick(self) -> Optional[str]:
        self.win.wait_window(self.win)
        return self.result
