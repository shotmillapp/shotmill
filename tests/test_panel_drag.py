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

import sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import tkinter as tk
from screen import grab, make_pattern
from shotmill.core.capture import ScreenCapture
from shotmill.core.drawing_overlay import DrawingSession
from shotmill.core.strokes import StrokeStore

out = ROOT / "reports" / "testout"
out.mkdir(parents=True, exist_ok=True)

root = tk.Tk()
root.withdraw()
cap = ScreenCapture()
virtual = cap.virtual_geometry()
try:
    background = cap.grab(virtual)
except Exception as exc:
    print("screenless (%s) — let's take the reference pattern" % exc)
    background = make_pattern(virtual[2], virtual[3])

session = DrawingSession(root, virtual, StrokeStore(), mode="frozen", background=background,
                         save_dir=str(out), filename_prefix="panel")


class Ev:
    def __init__(self, x, y):
        self.x, self.y = x, y
        self.x_root, self.y_root = x, y

session.on_press(Ev(300, 200))
session.on_drag(Ev(800, 550))
session.on_release(Ev(800, 550))
root.update()
assert session.phase == "draw"

before = session.panel.winfo_geometry()
print('drag-and-drop:', before)

session._panel_drag_start(Ev(0, 0))
session._panel_drag_move(Ev(120, -80))
session._panel_drag_end(Ev(120, -80))
root.update()
after = session.panel.winfo_geometry()
print('post-dragging:', after, "manual:", session._panel_manual)
assert session._panel_manual is not None, 'the position of the panel is not remembered'
assert after != before, "the panel didn't move"

session._position_panel()
root.update()
kept = session.panel.winfo_geometry()
print('post-auto panel:', kept)
assert kept == after, f"manual position lost: {kept} != {after}"

session.set_width(17)
root.update()
txt = session.width_btn.cget("text")
print('thickness:', txt)
assert str(txt) == "17", f"thickness {txt}"

session.reset_selection()
root.update()
session.on_press(Ev(200, 150))
session.on_drag(Ev(600, 450))
session.on_release(Ev(600, 450))
root.update()
assert session._panel_manual is None, 'hand-holding'
print('after "Selecting Again" panel:', session.panel.winfo_geometry())

time.sleep(0.4)
root.update()
grab(cap, virtual, session.surface).save(out / "panel_drag_ui.png")
print('interface-shot:', out / "panel_drag_ui.png")
print('STATUS: panel (dragging, thickness, auto-placement) works ✓')
root.destroy()
