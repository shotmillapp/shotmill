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

import os
import subprocess
import tkinter as tk
from pathlib import Path
from typing import Optional

from PIL import ImageTk

from .drawing_overlay import exclude_from_capture, no_activate
from .icons import icon_image
from .theme import px, theme_colors, tk_font
from .window_geometry import place_window, primary_work_area

C = theme_colors("overlay")


def open_in_folder(path: Path) -> None:
    try:
        # The full path, so that no other explorer.exe is started.
        explorer = os.path.join(os.environ["SystemRoot"], "explorer.exe")
        subprocess.Popen(f'"{explorer}" /select,"{Path(path)}"')
    except Exception:
        pass


class Toast:
    LIFETIME_MS = 12000

    def __init__(self, master: tk.Misc) -> None:
        self.master = master
        self._path: Optional[Path] = None
        self._job = None
        self._images = []

        self.win = tk.Toplevel(master)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=C["overlay.edge.outer"])
        exclude_from_capture(self.win)

        outer = tk.Frame(self.win, bg=C["overlay.edge.outer"])
        inner = tk.Frame(outer, bg=C["overlay.edge.inner"])
        body = tk.Frame(inner, bg=C["surface.1"])
        body.pack(padx=1, pady=1)
        inner.pack(padx=1, pady=1)
        outer.pack()

        row = tk.Frame(body, bg=C["surface.1"])
        row.pack(padx=px(12), pady=px(10))

        icon = ImageTk.PhotoImage(icon_image("check", px(18), C["accent"]))
        self._images.append(icon)
        tk.Label(row, image=icon, bg=C["surface.1"], bd=0,
                 highlightthickness=0).pack(side=tk.LEFT, padx=(0, px(10)))

        self.text_col = tk.Frame(row, bg=C["surface.1"])
        self.text_col.pack(side=tk.LEFT)
        self.text_col.grid_columnconfigure(0, minsize=px(300))
        self.lbl_title = tk.Label(self.text_col, text="", bg=C["surface.1"],
                                  fg=C["text.primary"], font=tk_font(13),
                                  anchor="w", justify=tk.LEFT, wraplength=px(300))
        self.lbl_title.grid(row=0, column=0, sticky="w")
        self.lbl_path = tk.Label(self.text_col, text="", bg=C["surface.1"],
                                 fg=C["accent"], font=tk_font(12),
                                 anchor="w", justify=tk.LEFT, cursor="hand2",
                                 wraplength=px(300))
        self.lbl_path.grid(row=1, column=0, sticky="w")
        self.lbl_path.bind("<Button-1>", lambda _e: self._open())

        close = tk.Label(row, text="×", bg=C["surface.1"], fg=C["text.secondary"],
                         font=tk_font(13), cursor="hand2")
        close.pack(side=tk.LEFT, padx=(px(8), 0))
        close.bind("<Button-1>", lambda _e: self.hide())

        self.win.withdraw()

    def show(self, message: str, path: Optional[Path] = None) -> None:
        try:
            self.lbl_title.configure(text=message)
            if path is not None:
                self._path = Path(path)
                self.lbl_path.configure(text=str(self._path))
                self.lbl_path.grid()
            else:
                self._path = None
                self.lbl_path.grid_remove()

            self.win.update_idletasks()
            width = self.win.winfo_reqwidth()
            height = self.win.winfo_reqheight()
            x, y = self._position(width, height)
            place_window(self.win, width, height, x, y)
            self.win.deiconify()
            self.win.lift()
            no_activate(self.win)
        except Exception:
            pass
        self._restart()

    def hide(self) -> None:
        if self._job is not None:
            try:
                self.master.after_cancel(self._job)
            except Exception:
                pass
            self._job = None
        try:
            self.win.withdraw()
        except Exception:
            pass

    def close(self) -> None:
        self.hide()
        try:
            self.win.destroy()
        except Exception:
            pass

    def _open(self) -> None:
        path = self._path
        if path is not None:
            open_in_folder(path)

    def _restart(self) -> None:
        if self._job is not None:
            try:
                self.master.after_cancel(self._job)
            except Exception:
                pass
        try:
            self._job = self.master.after(self.LIFETIME_MS, self.hide)
        except Exception:
            self._job = None

    def _position(self, width: int, height: int):
        left, top, right, bottom = primary_work_area()
        gap = px(24)
        x = max(left + gap, right - width - gap)
        y = max(top + gap, bottom - height - gap)
        return int(x), int(y)
