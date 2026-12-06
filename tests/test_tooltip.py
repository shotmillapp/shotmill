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
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import tkinter as tk

from shotmill.core.capture import ScreenCapture
from shotmill.core.drawing_overlay import DrawingSession
from shotmill.core.strokes import StrokeStore

root = tk.Tk()
root.withdraw()
cap = ScreenCapture()
virtual = cap.virtual_geometry()

session = DrawingSession(root, virtual, StrokeStore(), mode="live",
                         region=None, save_dir=str(ROOT / "reports" / "testout"))
root.update()


def pump(seconds: float) -> None:
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        time.sleep(0.02)

target = None
for name, btn in getattr(session, "tool_buttons", {}).items():
    if name in ("clear", "trash"):
        target = btn
        break
if target is None:
    for name, btn in getattr(session, "tool_buttons", {}).items():
        target = btn
        break
assert target is not None, 'no buttons in the panel'
print('button:', target)

session._hint_show('Clear annotations', target)
pump(1.0)
assert session.tooltip is not None, 'clue not created'
shown = session.tooltip.winfo_ismapped()
print('clue shown:', shown)
assert shown, 'the clue did not appear when pointing'

pump(0.7)
still = session.tooltip.winfo_ismapped()
print('tip in 0.7s:', still)
assert still, 'the tip goes out on its own, without leaving the cursor'

target.event_generate("<Leave>")
pump(0.6)
hidden = not session.tooltip.winfo_ismapped()
print('hint after cursor leaves is hidden:', hidden)
assert hidden, "the clue didn't hide after the cursor left"

root.deiconify()
pump(0.3)
session._hint_show('Clear annotations', target)
pump(0.8)
assert session.tooltip.winfo_ismapped(), 'no clue'
root.iconify()
pump(0.4)
gone = not session.tooltip.winfo_ismapped()
print('the hint after the window is folded is hidden:', gone)
assert gone, 'the hint remained on the screen after the window was folded'
root.deiconify()
pump(0.3)

user32 = ctypes.windll.user32
EnumProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)


def z_order():
    order = []

    def callback(hwnd, _lparam):
        order.append(int(hwnd))
        return True

    user32.EnumWindows(EnumProc(callback), 0)
    return order


def position(widget, order):
    ids = {int(widget.winfo_id())}
    try:
        frame = widget.wm_frame()
        if frame:
            ids.add(int(frame, 16))
    except Exception:
        pass
    for index, hwnd in enumerate(order):
        if hwnd in ids:
            return index
    return -1

session._hint_show('Clear annotations', target)
pump(1.4)
assert session.tooltip.winfo_ismapped(), 'clue gone'
order = z_order()
tip_at = position(session.tooltip, order)
surf_at = position(session.surface, order)
panel_at = position(session.panel, order)
print('z-order: clue', tip_at, '| panel', panel_at, '| overlaid', surf_at)
assert tip_at >= 0 and surf_at >= 0, 'windows not found in z-order'
assert tip_at < surf_at, 'the clue went under a full-screen overlay'

session._hint_show('Clear annotations', target)
pump(0.8)
assert session.tooltip.winfo_ismapped(), 'no clue'
tip = session.tooltip
session.close()
root.update()
alive = False
try:
    alive = bool(tip.winfo_exists())
except Exception:
    alive = False
print('the prompt window after the session closes live:', alive)
assert not alive, 'the tip hung on the screen after the session closed'

print('STATUS: Hint ✓')
