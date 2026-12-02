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

import tkinter as tk
from PIL import Image

from core.capture import ScreenCapture
from core.drawing_overlay import DrawingSession
from core.strokes import StrokeStore

root = tk.Tk()
root.withdraw()
cap = ScreenCapture()
virtual = cap.virtual_geometry()
background = cap.grab(virtual)
session = DrawingSession(root, virtual, StrokeStore(), mode="frozen",
                         background=background)
root.update()


class Ev:
    def __init__(self, x, y):
        self.x, self.y = x, y

session.on_press(Ev(200, 150))
session.on_drag(Ev(900, 700))
session.on_release(Ev(900, 700))
root.update()
rx, ry, rw, rh = session.region
print('region:', session.region, 'snapshot:', background.size)


def bench(label, fn, n=8):
    t0 = time.perf_counter()
    for i in range(n):
        fn(i)
        root.update()
    dt = (time.perf_counter() - t0) * 1000 / n
    print(f"{label:38s} {dt:7.2f} ms")
    return dt

total = 0.0
total += bench("surface.geometry", lambda i: session.surface.geometry(
    f"{rw}x{rh}{rx + i * 3:+d}{ry:+d}"))
total += bench("canvas.configure(width,height)", lambda i: session.canvas.configure(
    width=rw + i, height=rh))
total += bench('_draw_background (Crop+PhotoImage))', lambda i: session._draw_background(
    (rx + i, ry, rw, rh)))
total += bench("_redraw_strokes", lambda i: session._redraw_strokes())
total += bench('_redraw_border (dashed + pens))', lambda i: session._redraw_border())
total += bench('_update_dim (full screen photo + style))',
              lambda i: session._update_dim())
total += bench("_position_mpanel", lambda i: session._position_mpanel())
total += bench("_position_panel", lambda i: session._position_panel())
total += bench("deiconify+lift+focus_force+topmost", lambda i: (
    session.surface.deiconify(), session.surface.lift(),
    session.surface.focus_force(),
    session.surface.attributes("-topmost", True)))
print(f"{'ITOGUE (sum))':38s} {total:7.2f} ms")
print('framework:', len(getattr(session, "_border_items", [])))
session.close()
root.destroy()
