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
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import tkinter as tk

from shotmill.core.capture import ScreenCapture
from shotmill.core.drawing_overlay import DrawingSession
from shotmill.core.strokes import StrokeStore
from screen import grab_widget, make_pattern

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

session = DrawingSession(root, virtual, StrokeStore(), mode="frozen",
                         background=background, save_dir=str(out),
                         filename_prefix="panel")


class Ev:
    def __init__(self, x, y):
        self.x, self.y = x, y

session.on_press(Ev(400, 250))
session.on_drag(Ev(900, 600))
session.on_release(Ev(900, 600))
root.update()
assert session.phase == "draw", session.phase

session.panel.update_idletasks()
width = session.panel.winfo_reqwidth()
height = session.panel.winfo_reqheight()
print(f"panel: {width}x{height}")
assert height <= 56, f"row-panel: {height}"
assert width < 620, f"panel too wide: {width}"

tools = list(session.tool_buttons)
print('tool:', tools)
assert tools == ["pointer", "pen", "line", "arrow", "rect", "text", "number", "blur"], tools
for key, button in session.tool_buttons.items():
    image = button.cget("image")
    assert image is not None and not str(image).endswith('""'), f"no icon: {key}"

mark = session.tool_marks["pointer"]
root.update()
print('tag:', mark.winfo_width(), "x", mark.winfo_height())
assert mark.winfo_width() == 14, mark.winfo_width()
assert mark.winfo_height() == 2, mark.winfo_height()
button = session.tool_buttons["pointer"]
print('button-point:', button.winfo_reqwidth(), "x", button.winfo_reqheight())
assert button.winfo_reqwidth() == 32, button.winfo_reqwidth()
assert button.winfo_reqheight() == 32, button.winfo_reqheight()

shot = grab_widget(session.panel)
shot.save(out / "panel_ui.png")
print('snapshot:', out / "panel_ui.png")
px = shot.convert("RGB").load()
outer = px[0, 0]
inner = px[1, 1]
body = px[3, 3]
print('edge:', outer, '| inside:', inner, '| body:', body)
assert outer == (0, 0, 0), f"edge is not black: {outer}"
assert inner == (255, 255, 255), f"edge is not white: {inner}"
assert body == (27, 40, 42), f"panel substrate wrong: {body}"

assert not hasattr(session, "mpanel"), 'the vertical panel on the right'
print('vertical panel removed ✓')

print('Status: panels decorated ✓')
root.destroy()
