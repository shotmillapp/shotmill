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
sys.path.insert(0, str(ROOT))

import tkinter as tk

from shotmill.core.capture import ScreenCapture
from shotmill.core.drawing_overlay import DrawingSession
from shotmill.core.strokes import StrokeStore

out = ROOT / "reports" / "testout"
out.mkdir(parents=True, exist_ok=True)

root = tk.Tk()
root.withdraw()
cap = ScreenCapture()
virtual = cap.virtual_geometry()
background = cap.grab(virtual)

session = DrawingSession(root, virtual, StrokeStore(), mode="frozen",
                         background=background)


class Ev:
    def __init__(self, x, y):
        self.x, self.y = x, y

session.on_press(Ev(420, 260))
session.on_drag(Ev(1120, 720))
session.on_release(Ev(1120, 720))
root.update()
time.sleep(0.5)
root.update()

se = {n: (cx, cy) for n, cx, cy in session._handle_points()}["se"]
session.on_press(Ev(se[0], se[1]))
session.on_drag(Ev(se[0] + 160, se[1] + 60))
session.on_release(Ev(se[0] + 160, se[1] + 60))
root.update()
time.sleep(0.4)
root.update()
print('post-stretch:', session.region)

cap.grab(virtual).save(out / "resize_handles_ui.png")
print('snapshot:', out / "resize_handles_ui.png")

session._on_motion(Ev(se[0] + 160, se[1] + 60))
print('cursor:', session.canvas.cget("cursor"))
session._on_motion(Ev(300, 300))
print('field-caster:', session.canvas.cget("cursor"))
