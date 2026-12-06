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

from PIL import Image

import tkinter as tk

import shotmill.core.drawing_overlay as overlay_mod
from shotmill.core.capture import ScreenCapture
from shotmill.core.drawing_overlay import DrawingSession
from shotmill.core.strokes import StrokeStore


class Ev:
    def __init__(self, x, y):
        self.x, self.y = x, y


class Key:
    def __init__(self, keysym, char=""):
        self.keysym = keysym
        self.char = char

out = ROOT / "reports" / "testout"
out.mkdir(parents=True, exist_ok=True)

root = tk.Tk()
root.withdraw()
cap = ScreenCapture()
virtual = cap.virtual_geometry()
vx, vy, vw, vh = virtual

width, height = 620, 380
background = Image.new("RGB", (vw, vh), (247, 248, 248))
session = DrawingSession(root, virtual, StrokeStore(), mode="frozen",
                         background=background, region=(vx, vy, width, height))
root.update()


def stroke(tool, x0, y0, x1, y1, w=6):
    session.set_tool(tool)
    session.on_press(Ev(x0, y0))
    session.on_drag(Ev(x1, y1))
    session.on_release(Ev(x1, y1))
    root.update()

stroke("line", 40, 60, 300, 60, 5)
stroke("arrow", 40, 130, 300, 130, 6)
stroke("rect", 40, 180, 220, 270, 5)
stroke("ellipse", 260, 180, 420, 270, 5)
stroke("number", 470, 225, 470, 225, 4)
stroke("number", 545, 225, 545, 225, 4)

session.set_tool("text")
session.on_press(Ev(40, 300))
session.on_drag(Ev(300, 345))
session.on_release(Ev(300, 345))
root.update()
for ch in 'Hey, Shotmill':
    session._on_text_key(Key(ch, ch))

session._on_text_key(Key("Return"))
root.update()

try:
    from tests.screen import grab_widget
except Exception:
    from screen import grab_widget

grab_widget(session.surface).save(out / "tools_look.png")
print('snapshot:', out / "tools_look.png")

session.close()
root.destroy()
print('Ready')
