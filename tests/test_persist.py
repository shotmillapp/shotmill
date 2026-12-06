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
from PIL import Image

from screen import grab
from shotmill.core.capture import ScreenCapture
from shotmill.core.drawing_overlay import DrawingSession
from shotmill.core.strokes import StrokeStore, Stroke

out = ROOT / "reports" / "testout"
out.mkdir(parents=True, exist_ok=True)

root = tk.Tk(); root.withdraw()
cap = ScreenCapture(); virtual = cap.virtual_geometry()

store = StrokeStore()
s = DrawingSession(root, virtual, store, mode="live")
print('default tool (live)):', s.tool, '-> cursor:', s.canvas.cget("cursor"))


class Ev:
    def __init__(self, x, y):
        self.x, self.y = x, y

s.on_press(Ev(300, 300)); s.on_drag(Ev(900, 620)); s.on_release(Ev(900, 620))
root.update()
print('phase:', s.phase, 'region:', s.region)
assert s.phase == "draw"

border_items = list(getattr(s, "_border_items", []))
outline_rects = [i for i in border_items if s.canvas.type(i) == "rectangle"]
dashed = [i for i in outline_rects if s.canvas.itemcget(i, "dash")]
print('frame-piece:', len(outline_rects), 'dotted:', len(dashed))
assert len(outline_rects) >= 2, 'field-frame'
assert dashed, 'frame of the area is not drawn with dotted'
assert not any(s.canvas.itemcget(i, "fill") == "#00ff66" for i in s.canvas.find_all()), \
    'the green frame is left'

s.set_tool("pen")
s.store.add(Stroke(tool="line", color="#ff0000", width=8,
                   points=[(320, 320), (880, 600)]))
s._redraw_strokes()
s.set_tool("pointer")
root.update()
time.sleep(0.8)
root.update()

img = grab(cap, virtual, s.surface)
img.save(out / "persist_ui.png")
arr = __import__("numpy").asarray(img.convert("RGB")).astype(int)
red = ((arr[:, :, 0] > 180) & (arr[:, :, 1] < 90) & (arr[:, :, 2] < 90)).sum()

rx, ry, rw, rh = s.region
top = arr[ry:ry + 2, rx:rx + rw]
white = ((top[:, :, 0] > 235) & (top[:, :, 1] > 235) & (top[:, :, 2] > 235)).sum()
black = ((top[:, :, 0] < 25) & (top[:, :, 1] < 25) & (top[:, :, 2] < 25)).sum()
print(f"pixel-white: {white}, black: {black}, red (stroke)): {red}")

assert black > 20, 'field-frame missing'
assert dashed, 'frame of the area is drawn without dotted'
assert red > 20, 'stroke is gone'

import ctypes
GWL_EXSTYLE = -20
style = ctypes.windll.user32.GetWindowLongW(s.surface.winfo_id(), GWL_EXSTYLE)
print('WS_EX_TRANSPARENT installed:', bool(style & 0x20))
assert style & 0x20, "window doesn't let clicks through"

import ctypes, time as _t
VK_CONTROL, VK_C = 0x11, 0x43
KEYEVENTF_KEYUP = 0x0002
user32 = ctypes.windll.user32
print('hotkey registered:', s._cancel_hotkey.registered)
_t.sleep(0.4)
user32.keybd_event(VK_CONTROL, 0, 0, 0)
user32.keybd_event(VK_C, 0, 0, 0)
user32.keybd_event(VK_C, 0, KEYEVENTF_KEYUP, 0)
user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
for _ in range(20):
    root.update()
    _t.sleep(0.1)
    if s._closed:
        break
print('session closed on Ctrl+C:', s._closed)
assert s._closed

print('Status: the area is held to Ctrl+C ✓')
root.destroy()
