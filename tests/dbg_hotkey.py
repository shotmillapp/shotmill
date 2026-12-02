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
sys.path.insert(0, str(ROOT / "app"))

import tkinter as tk
from core.drawing_overlay import DrawingSession
from core.strokes import StrokeStore

root = tk.Tk(); root.withdraw()
s = DrawingSession(root, (0, 0, 1920, 1080), StrokeStore(), mode="frozen",
                   save_dir=str(ROOT / "reports" / "testout"), filename_prefix="dbg")

orig = s.handle_ctrl_c


def traced():
    print('>>> handle_ctrl_c is called')
    try:
        orig()
    except Exception:
        import traceback; traceback.print_exc()
s.handle_ctrl_c = traced

time.sleep(0.8)
print("registered:", s._cancel_hotkey.registered)

user32 = ctypes.windll.user32
VK_CONTROL, VK_C, KEYEVENTF_KEYUP = 0x11, 0x43, 0x0002
user32.keybd_event(VK_CONTROL, 0, 0, 0)
user32.keybd_event(VK_C, 0, 0, 0)
user32.keybd_event(VK_C, 0, KEYEVENTF_KEYUP, 0)
user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)

for i in range(40):
    root.update()
    time.sleep(0.05)
    if s._hotkey_queue.qsize():
        print('queue got an event on the move', i)
        break
else:
    print('the line is empty - WM_HOTKEY did not come')

time.sleep(0.4)
root.update()
print("closed:", s._closed)
root.destroy()
