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
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import tkinter as tk
from PIL import Image, ImageTk

from screen import make_pattern

root = tk.Tk()
root.withdraw()
canvas = tk.Canvas(root, width=1920, height=1080)
canvas.pack()

bg = make_pattern(1920, 1080)
dimmed = bg.point(lambda v: int(v * 0.5))
print('ready', flush=True)

t0 = time.perf_counter()
bg_photo = ImageTk.PhotoImage(dimmed)
item = canvas.create_image(0, 0, anchor="nw", image=bg_photo)
t1 = time.perf_counter()
print('black-out: %.1f ms' % ((t1 - t0) * 1000), flush=True)

box = (200, 150, 760, 560)
crop = bg.crop(box)
t0 = time.perf_counter()
sel_photo = ImageTk.PhotoImage(crop)
t1 = time.perf_counter()
print('cutout + PhotoImage: %.2f ms' % ((t1 - t0) * 1000), flush=True)

times = []
for i in range(24):
    b = (200 + i * 6, 150 + i * 2, 760 + i * 6, 560 + i * 2)
    t0 = time.perf_counter()
    crop = bg.crop(b)
    sel_photo = ImageTk.PhotoImage(crop)
    canvas.itemconfig(item, image=sel_photo)
    canvas.coords(item, b[0], b[1])
    root.update()
    times.append((time.perf_counter() - t0) * 1000)
print('frame (cut-out + redraw): min %.2f medium %.2f max %.2f'
      % (min(times), sum(times) / len(times), max(times)), flush=True)

root.destroy()
