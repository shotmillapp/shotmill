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
import time
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import tkinter as tk

from shotmill.core.capture import ScreenCapture
from shotmill.core.drawing_overlay import DrawingSession
from shotmill.core.strokes import StrokeStore
from screen import make_pattern

user32 = ctypes.windll.user32
user32.GetWindow.restype = wintypes.HWND
GW_HWNDPREV = 3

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


def hwnd(widget) -> int:
    try:
        return int(widget.wm_frame(), 16)
    except Exception:
        return int(widget.winfo_id())


def is_above(upper, lower) -> bool:
    h = upper
    for _ in range(64):
        if h == lower:
            return True
        h = user32.GetWindow(h, GW_HWNDPREV)
        if not h:
            break
    return False

surface_hwnd = hwnd(session.surface)
panel_hwnd = hwnd(session.panel)

root.update()
print('before selecting the area: the panel is visible:', bool(session.panel.winfo_ismapped()))
assert not session.panel.winfo_ismapped(), 'the toolbar is visible before selecting the area'

session.on_press(Ev(300, 200))
session.on_drag(Ev(700, 500))
session.on_release(Ev(700, 500))
root.update()
print('region:', session.region)
assert session.panel.winfo_ismapped(), 'the toolbar did not appear after selecting the area'
assert is_above(surface_hwnd, panel_hwnd), 'the panel should be above the overlay'
print('after selecting the area: the panel above the overlay ✓')

session.surface.lift()
root.update()
print('after lifting overlay: panel above overlay —',
      is_above(surface_hwnd, panel_hwnd))

session.set_tool("pen")
session.on_press(Ev(400, 300))
session.on_drag(Ev(500, 350))
session.on_release(Ev(500, 350))
root.update()
assert is_above(surface_hwnd, panel_hwnd), 'the panel disappeared behind the overlay after the stroke'
print('after the stroke: the panel is again above the overlay ✓')

session.surface.lift()
root.update()
time.sleep(0.6)
root.update()
assert is_above(surface_hwnd, panel_hwnd), "the panel didn't come back on the timer"
print('600 ms without action: the panel above the overlay ✓')

session.close()
root.destroy()
print('Status: Drawing panel does not disappear behind overlay ✓')
