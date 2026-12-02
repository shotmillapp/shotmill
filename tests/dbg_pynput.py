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
from core.hotkeys import HotkeyManager

hits = []

m = HotkeyManager({"<ctrl>+c": lambda: hits.append("pynput")})
m.start()
time.sleep(0.8)
print('pynput:', m.error)

user32 = ctypes.windll.user32
VK_CONTROL, VK_C, KEYEVENTF_KEYUP = 0x11, 0x43, 0x0002


def press():
    user32.keybd_event(VK_CONTROL, 0, 0, 0)
    user32.keybd_event(VK_C, 0, 0, 0)
    user32.keybd_event(VK_C, 0, KEYEVENTF_KEYUP, 0)
    user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)

press()
time.sleep(1.0)
print('without window Tk - positives:', len(hits))

root = tk.Tk()
root.withdraw()
top = tk.Toplevel(root)
top.overrideredirect(True)
top.attributes("-topmost", True)
top.geometry("1920x1080+0+0")
top.update()
top.focus_force()
top.update()
hits.clear()
press()
for _ in range(30):
    root.update()
    time.sleep(0.05)
print('with window Tk - activates:', len(hits))
m.stop()
root.destroy()
