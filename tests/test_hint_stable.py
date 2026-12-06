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
sys.path.insert(0, str(Path(__file__).resolve().parent))

import tkinter as tk

from shotmill.core.capture import ScreenCapture
from shotmill.core.drawing_overlay import HINT_HIDE_DELAY, TOOLTIP_DELAY, DrawingSession
from shotmill.core.strokes import StrokeStore
from screen import make_pattern

root = tk.Tk()
root.withdraw()
cap = ScreenCapture()
virtual = cap.virtual_geometry()
try:
    background = cap.grab(virtual)
except Exception as exc:
    print('screenless (%s) — pattern' % exc)
    background = make_pattern(virtual[2], virtual[3])

session = DrawingSession(root, virtual, StrokeStore(), mode="frozen",
                         background=background)
root.update()


class Ev:
    def __init__(self, x, y):
        self.x, self.y = x, y

session.on_press(Ev(300, 200))
session.on_drag(Ev(700, 500))
session.on_release(Ev(700, 500))
root.update()
assert session.panel.winfo_ismapped(), "the panel didn't show up"

calls = {"panel": 0}
real_panel_deiconify = session.panel.deiconify


def counted_panel():
    calls["panel"] += 1
    real_panel_deiconify()

session.panel.deiconify = counted_panel

for _ in range(6):
    session._keep_panels_on_top()
    root.update()
    time.sleep(0.05)

assert calls["panel"] == 0, f"deiconify() is called to the panel {calls['panel']} once"
print('watchdog timer does not cause deiconify() in visible panels ✓')

button = session.tool_buttons["pen"]
session._hint_show('Pen', button)
root.update()

assert not session.tooltip.winfo_ismapped(), 'the clue appeared instantly'
time.sleep(TOOLTIP_DELAY / 1000.0 + 0.2)
root.update()
assert session.tooltip.winfo_ismapped(), "clue didn't show up"
assert session.tooltip_label.cget("text") == 'Pen', session.tooltip_label.cget("text")

session._hint_hide()
root.update()
assert session.tooltip.winfo_ismapped(), 'prompt went out immediately'
print('the hint does not go out instantly when the cursor leaves ✓')

time.sleep(HINT_HIDE_DELAY / 1000.0 + 0.15)
root.update()
assert not session.tooltip.winfo_ismapped(), 'the clue never went out'
print('through %d ms tip goes out ✓' % HINT_HIDE_DELAY)

session.close()
root.destroy()
print('Status: the hint over the icons does not blink ✓')
