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
from core.hotkeys import HotkeyManager, GlobalHotkey

user32 = ctypes.windll.user32

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
VK_CONTROL, VK_C = 0x11, 0x43


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort),
                ("dwFlags", ctypes.c_ulong), ("time", ctypes.c_ulong),
                ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]


class INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT)]
    _anonymous_ = ("u",)
    _fields_ = [("type", ctypes.c_ulong), ("u", _U)]


def send_input():
    events = []
    for vk, flags in ((VK_CONTROL, 0), (VK_C, 0), (VK_C, KEYEVENTF_KEYUP),
                      (VK_CONTROL, KEYEVENTF_KEYUP)):
        events.append(INPUT(type=INPUT_KEYBOARD,
                            ki=KEYBDINPUT(wVk=vk, wScan=0, dwFlags=flags, time=0,
                                          dwExtraInfo=None)))
    n = len(events)
    arr = (INPUT * n)(*events)
    sent = user32.SendInput(n, arr, ctypes.sizeof(INPUT))
    return sent

hits = {"register": 0, "globalhotkeys": 0, "listener": 0}

hk = GlobalHotkey(ord("C"))
hk.start(lambda: hits.__setitem__("register", hits["register"] + 1))

gh = HotkeyManager({"<ctrl>+c": lambda: hits.__setitem__("globalhotkeys", hits["globalhotkeys"] + 1)})
gh.start()

from pynput import keyboard

ctrl_down = {"v": False}


def on_press(key):
    if key == keyboard.Key.ctrl:
        ctrl_down["v"] = True
    elif key == keyboard.KeyCode.from_char("c") and ctrl_down["v"]:
        hits["listener"] += 1

listener = keyboard.Listener(on_press=on_press)
listener.start()

time.sleep(1.0)
print('registration: register=%s pynput_error=%s' % (hk.registered, gh.error))

print('--- scenario A: no window Tk, input SendInput ---')
send_input()
time.sleep(1.0)
print(hits)

hits.update({"register": 0, "globalhotkeys": 0, "listener": 0})
root = tk.Tk()
root.withdraw()
top = tk.Toplevel(root)
top.overrideredirect(True)
top.attributes("-topmost", True)
top.geometry("1920x1080+0+0")
top.update()
top.focus_force()
top.update()
print('--- scenario B: Tk window over, SendInput input ---')
send_input()
for _ in range(40):
    root.update()
    time.sleep(0.05)
print(hits)

hits.update({"register": 0, "globalhotkeys": 0, "listener": 0})
print('--- script C: window Tk, keybd_event ---')
user32.keybd_event(VK_CONTROL, 0, 0, 0)
user32.keybd_event(VK_C, 0, 0, 0)
user32.keybd_event(VK_C, 0, KEYEVENTF_KEYUP, 0)
user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
for _ in range(40):
    root.update()
    time.sleep(0.05)
print(hits)

listener.stop()
hk.stop()
gh.stop()
root.destroy()
