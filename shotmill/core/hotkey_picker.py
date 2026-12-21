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
    code = int(getattr(event, "keycode", 0) or 0)
    if not keysym:
        return None
    if keysym in SPECIAL_NAMES:
        key = SPECIAL_NAMES[keysym]
    elif 0x30 <= code <= 0x39 or 0x41 <= code <= 0x5A:
        # The virtual key code: the same in every layout, while keysym is
        # Cyrillic_ka, exclam and so on.
        key = chr(code).lower()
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
    # On Windows Tk, Alt is 0x20000; 0x0008 (Mod1) means NumLock is on.
    if state & 0x20000:
        parts.append("<alt>")
    parts.append(key)
    return "+".join(parts)


# Without Ctrl, Shift or Alt these keys still type or edit text, and a
# system-wide shortcut would take them from every app.
_NEEDS_MODIFIER = {
    "<space>", "<enter>", "<tab>", "<backspace>", "<delete>", "<esc>",
    "<home>", "<end>", "<page_up>", "<page_down>",
    "<up>", "<down>", "<left>", "<right>",
}
_MODIFIERS = ("<ctrl>", "<shift>", "<alt>")


def hotkey_problem(description: str) -> Optional[str]:
    """Why a shortcut can't be used, or None when it is fine."""
    parts = description.split("+")
    key = parts[-1]
    modifiers = [p for p in parts[:-1] if p in _MODIFIERS]
    if not modifiers or modifiers == ["<shift>"]:
        if len(key) == 1 or key in _NEEDS_MODIFIER:
            return 'This key types text. Add Ctrl or Alt.'
    if description == "<ctrl>+c":
        return 'Ctrl+C is used to copy. Choose another shortcut.'
    return None


class HotkeyPicker:
    def __init__(self, master, title: str = 'Set keyboard shortcut',
                 hint: str = 'Press the keys for the shortcut. Press Esc to cancel.',
                 taken: Optional[dict] = None) -> None:
        self.master = master
        # Shortcuts already used by other actions: {description: action name}.
        self.taken = dict(taken or {})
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
                  wraplength=320, justify=tk.LEFT).pack(anchor=tk.W, pady=(8, 0))
        self.problem = tk.StringVar(value="")
        ttk.Label(frame, textvariable=self.problem, style="Meta.TLabel",
                  wraplength=320, justify=tk.LEFT).pack(anchor=tk.W, pady=(4, 10))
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
            y = parent[1] + max(0, (width[1] - h) // 3)
            self.win.geometry(f"+{x}+{y}")
        except Exception:
            pass

    def _on_key(self, event) -> None:
        description = describe_event(event)
        if not description:
            return
        problem = hotkey_problem(description)
        if problem is None and description in self.taken:
            problem = f"Already used for {self.taken[description]}."
        if problem:
            self.problem.set(problem)
            return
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
