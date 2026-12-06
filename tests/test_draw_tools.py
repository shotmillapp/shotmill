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
import numpy as np
from PIL import Image

from shotmill.core.capture import ScreenCapture
from shotmill.core.drawing_overlay import DrawingSession
from shotmill.core.strokes import StrokeStore
from screen import grab_widget, make_pattern

root = tk.Tk()
root.withdraw()
cap = ScreenCapture()
virtual = cap.virtual_geometry()
try:
    background = cap.grab(virtual)
    print('screenshot:', background.size)
except Exception as exc:
    print('screenless (%s) — pattern' % exc)
    background = make_pattern(virtual[2], virtual[3])

session = DrawingSession(root, virtual, StrokeStore(), mode="frozen",
                         background=background)
root.update()


class Ev:
    def __init__(self, x, y):
        self.x, self.y = x, y

print('phase:', session.phase)
assert session.phase == "select", session.phase
bg_image = session.canvas.itemcget(session._bg_item, "image")
print('substrate:', bg_image, '| substrate:', str(session._dim_photo))
assert bg_image == str(session._dim_photo), 'when selecting the area, the screen is not darkened'

time.sleep(0.15)
root.update()
hint = session.cursor_hint


def hint_texts(widget):
    out = []
    for child in widget.winfo_children():
        if child.winfo_class() == "Label":
            out.append(child.cget("text"))
        out.extend(hint_texts(child))
    return out

texts = hint_texts(hint)
print('clue visible:', bool(hint.winfo_ismapped()), '| text:', texts)
assert hint.winfo_ismapped(), 'the "Select Area" prompt is not shown'
assert any('Select a region' in t for t in texts), texts
grab_widget(session.surface).save(ROOT / "reports" / "testout" / "select_phase_ui.png")
print('selection phase shot: reports/testout/select_phase_ui.png')

session.on_press(Ev(300, 200))
session.on_drag(Ev(900, 600))
session.on_release(Ev(900, 600))
root.update()
print('region:', session.region)
assert session.phase == "draw", session.phase
assert not hint.winfo_ismapped(), 'the hint is not removed after selecting the area'

rx, ry, rw, rh = session.region

session.set_tool("number")
session.on_press(Ev(rx + 60, ry + 60))
session.on_release(Ev(rx + 60, ry + 60))
session.on_press(Ev(rx + 160, ry + 60))
session.on_release(Ev(rx + 160, ry + 60))
root.update()
texts = []
for item in session.canvas.find_all():
    if session.canvas.type(item) == "text":
        text = session.canvas.itemcget(item, "text")
        if text.isdigit():
            texts.append(text)
print('canvas:', texts)
assert texts == ["1", "2"], texts

session.set_tool("blur")
session.on_press(Ev(rx + 200, ry + 150))
session.on_drag(Ev(rx + 320, ry + 250))
session.on_release(Ev(rx + 320, ry + 250))
root.update()
blur_items = session.canvas.find_withtag("blurimg")
print('flattening:', len(blur_items))
assert len(blur_items) == 1, 'blurring is not shown on screen'
assert any(s.tool == "blur" for s in session.store.strokes), 'blur stroke not saved'

result = session.build_result()
assert result is not None
arr = np.asarray(result.convert("RGB")).astype(float)
x0, y0 = rx + 200 - rx, ry + 150 - ry
patch = arr[y0:y0 + 100, x0:x0 + 120]
orig = np.asarray(background.crop((rx + 200, ry + 150, rx + 320, ry + 250))
                  .convert("RGB")).astype(float)
sharp = float(np.abs(np.diff(orig, axis=0)).mean())
smooth = float(np.abs(np.diff(patch, axis=0)).mean())
print('sharpness: %.1f, afterward: %.1f' % (sharp, smooth))
assert smooth < sharp / 3, f"blurring didn\'t apply ({sharp:.1f} -> {smooth:.1f})"

grab_widget(session.surface).save(ROOT / "reports" / "testout" / "draw_tools_ui.png")
print('interface shot: reports/testout/draw_tools_ui.png')

session.close()
root.destroy()
print('Status: blur works, notes from a unit, a hint when selecting an area ✓')
