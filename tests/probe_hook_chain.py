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
sys.path.insert(0, str(ROOT / "app"))

from core.keyhook import KeyboardHook
from pynput._util.win32 import INPUT, INPUT_union, KEYBDINPUT

VK_F24 = 0x87
VK_F23 = 0x86

spied = []
spy = KeyboardHook(lambda vk, pressed: (spied.append((vk, pressed)), False)[1],
                   name="probe-spy")
assert spy.start(), spy.error

gained = []
suppressor = KeyboardHook(lambda vk, pressed: (gained.append((vk, pressed)),
                                                vk == VK_F24)[1],
                          name="probe-suppressor")
assert suppressor.start(), suppressor.error


def send(vk: int, up: bool = False) -> None:
    flags = KEYBDINPUT.KEYUP if up else 0
    ctypes.windll.user32.SendInput(
        1,
        ctypes.byref(INPUT(type=INPUT.KEYBOARD,
                           value=INPUT_union(ki=KEYBDINPUT(wVk=vk, wScan=0,
                                                          dwFlags=flags)))),
        ctypes.sizeof(INPUT))

send(VK_F23)
send(VK_F23, up=True)
time.sleep(0.4)

send(VK_F24)
send(VK_F24, up=True)
time.sleep(0.4)

suppressor.stop()
spy.stop()

saw_f23 = any(vk == VK_F23 for vk, _ in spied)
saw_f24 = any(vk == VK_F24 for vk, _ in spied)
print('spy saw the F23:', saw_f23)
print('spy spy saw F24:', saw_f24)
assert saw_f23, 'injection did not reach hooks - verification is not informative'
assert not saw_f24, 'the slug still reached the system'
print('The HOOKS CHINE WORKS: The quenching works')
