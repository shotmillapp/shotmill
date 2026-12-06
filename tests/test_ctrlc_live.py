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

import sys, time, ctypes
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import tkinter as tk
from screen import make_pattern
from shotmill.core.capture import ScreenCapture
from shotmill.core.drawing_overlay import DrawingSession
from shotmill.core.strokes import StrokeStore, Stroke

out = ROOT / "reports" / "testout"
out.mkdir(parents=True, exist_ok=True)

root = tk.Tk()
root.withdraw()
cap = ScreenCapture()
virtual = cap.virtual_geometry()

stopped = []
store = StrokeStore()
s = DrawingSession(root, virtual, store, mode="live",
                   on_ctrl_c=lambda: stopped.append(time.time()))


class Ev:
    def __init__(self, x, y):
        self.x, self.y = x, y

s.on_press(Ev(200, 200))
s.on_drag(Ev(700, 500))
s.on_release(Ev(700, 500))
root.update()
assert s.phase == "draw"
s.store.add(Stroke(tool="line", color="#ff0000", width=6,
                   points=[(220, 220), (680, 480)]))
s._redraw_strokes()
root.update()
time.sleep(0.8)

user32 = ctypes.windll.user32
VK_CONTROL, VK_C, KEYEVENTF_KEYUP = 0x11, 0x43, 0x0002
user32.keybd_event(VK_CONTROL, 0, 0, 0)
user32.keybd_event(VK_C, 0, 0, 0)
user32.keybd_event(VK_C, 0, KEYEVENTF_KEYUP, 0)
user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)

for _ in range(40):
    root.update()
    time.sleep(0.05)
    if s._closed and stopped:
        break

print('session closed:', s._closed)
print('stop-record:', bool(stopped))
assert s._closed, 'Ctrl+C did not close the painting'
assert stopped, 'recording stoppage not caused'

from shotmill.core import clipboard
size = clipboard.get_image_size()
print('buffer-scale:', size, 'region:', s.region)
assert size == (s.region[2], s.region[3]), f"buffer-less: {size}"

print('STATUS: Ctrl+C in recording mode copies the frame, closes the drawing and stops the recording ✓')
root.destroy()
