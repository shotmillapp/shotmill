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

import sys
import tkinter as tk

x = int(sys.argv[1]) if len(sys.argv) > 1 else 200
y = int(sys.argv[2]) if len(sys.argv) > 2 else 150
seconds = float(sys.argv[3]) if len(sys.argv) > 3 else 4.0

root = tk.Tk()
root.overrideredirect(True)
root.geometry(f"320x240+{x}+{y}")
root.attributes("-topmost", True)
canvas = tk.Canvas(root, bg="#202020", highlightthickness=0)
canvas.pack(fill="both", expand=True)
box = canvas.create_rectangle(10, 10, 60, 60, fill="#ff3b30")
state = {"i": 0}


def step():
    state["i"] += 1
    i = state["i"]
    canvas.coords(box, 10 + (i * 5) % 240, 10, 60 + (i * 5) % 240, 60)
    root.after(60, step)

step()
root.after(int(seconds * 1000), root.destroy)
root.mainloop()
