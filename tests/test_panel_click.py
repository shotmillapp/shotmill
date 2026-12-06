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

import ctypes
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import tkinter as tk

from shotmill.core.capture import ScreenCapture
from shotmill.core.drawing_overlay import WS_EX_NOACTIVATE, DrawingSession
from shotmill.core.strokes import StrokeStore
from shotmill.core.theme import theme_colors
from screen import make_pattern

C = theme_colors("overlay")

root = tk.Tk()
root.withdraw()
cap = ScreenCapture()
virtual = cap.virtual_geometry()
try:
    background = cap.grab(virtual)
except Exception:
    background = make_pattern(virtual[2], virtual[3])

session = DrawingSession(root, virtual, StrokeStore(), mode="frozen",
                         background=background, save_dir=str(ROOT / "reports"),
                         filename_prefix="click")


class Ev:
    def __init__(self, x, y):
        self.x, self.y = x, y

session.on_press(Ev(400, 250))
session.on_drag(Ev(900, 600))
session.on_release(Ev(900, 600))
root.update()
assert session.phase == "draw", session.phase

button = session.tool_buttons["pointer"]
pen = session.tool_buttons["pen"]

print("activebackground:", button.cget("activebackground"))
assert str(button.cget("activebackground")) == C["surface.pressed"], \
    button.cget("activebackground")
assert str(button.cget("activebackground")) != C["accent"], 'accentuation'

assert str(button.cget("bg")) == C["selection.bg"], button.cget("bg")
assert session.tool_marks["pointer"].winfo_ismapped(), 'no mark of the chosen'

session._hover_tool("pen")
root.update()
print('guide:', pen.cget("bg"))
assert str(pen.cget("bg")) == C["surface.hover"], pen.cget("bg")
assert str(button.cget("bg")) == C["selection.bg"], 'lightener'

session._unhover_tool("pen")
root.update()
assert str(pen.cget("bg")) == C["surface.2"], pen.cget("bg")

session.set_tool("pen")
root.update()
print('pick-up:', pen.cget("bg"), "|", button.cget("bg"))
assert str(pen.cget("bg")) == C["selection.bg"], pen.cget("bg")
assert str(button.cget("bg")) == C["surface.2"], button.cget("bg")
assert session.tool_marks["pen"].winfo_ismapped()
assert not session.tool_marks["pointer"].winfo_ismapped(), 'marker stayed on the old'

session.set_tool("line")
root.update()
arrow = session.tool_buttons["arrow"]
arrow.invoke()
root.update()
print('pressed:', session.tool)
assert session.tool == "arrow", session.tool

user32 = ctypes.windll.user32
GWL_EXSTYLE = -20
for hwnd in (session.panel.winfo_id(), int(session.panel.wm_frame(), 16)):
    style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    print('panelling:', hex(style))
    assert style & WS_EX_NOACTIVATE, 'the panel takes focus when clicking'

root.destroy()
print('STATUS: Panel buttons ✓')
