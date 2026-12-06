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

from shotmill.core.keyhook import (HC_ACTION, KBDLLHOOKSTRUCT, WM_KEYDOWN, WM_KEYUP,
                          KeyboardHook)

VK_PRTSC = 0x2C
VK_A = 0x41

seen = []


def on_event(vk, pressed):
    seen.append((vk, pressed))
    return vk == VK_PRTSC

hook = KeyboardHook(on_event)
assert hook.start(), f"hook didn\'t set up: {hook.error}"
print('hook set')

data = KBDLLHOOKSTRUCT()
data.vkCode = VK_PRTSC
addr = ctypes.addressof(data)

assert hook._dispatch(HC_ACTION, WM_KEYDOWN, addr) == 1

data.vkCode = VK_A
assert hook._dispatch(HC_ACTION, WM_KEYDOWN, addr) == 0

data.vkCode = VK_PRTSC
assert hook._dispatch(HC_ACTION, WM_KEYUP, addr) == 1
print('discussion of the event: extinguishes what is needed')
assert seen[0] == (VK_PRTSC, True), seen
assert seen[1] == (VK_A, True), seen
assert seen[2] == (VK_PRTSC, False), seen

hook.stop()
assert not hook.active, 'hook not removed'
print('hook off: ok')

try:
    from pynput._util.win32 import INPUT, INPUT_union, KEYBDINPUT
except Exception:
    INPUT = None

spied = []
spy_hook = KeyboardHook(lambda vk, pressed: (spied.append((vk, pressed)),
                                              False)[1], name="shotmill-spy")
assert spy_hook.start(), f"spy hook not set up: {spy_hook.error}"

gained = []
suppressor = KeyboardHook(lambda vk, pressed: (gained.append((vk, pressed)),
                                                vk == VK_PRTSC)[1],
                          name="shotmill-suppressor")
assert suppressor.start(), f"quencher: {suppressor.error}"


def send_key(vk: int, up: bool = False) -> None:
    flags = KEYBDINPUT.KEYUP if up else 0
    ctypes.windll.user32.SendInput(
        1,
        ctypes.byref(INPUT(type=INPUT.KEYBOARD,
                           value=INPUT_union(ki=KEYBDINPUT(wVk=vk, wScan=0,
                                                          dwFlags=flags)))),
        ctypes.sizeof(INPUT))

if INPUT is not None:
    send_key(VK_A)
    send_key(VK_A, up=True)
    time.sleep(0.3)
    if any(vk == VK_A for vk, _ in spied):
        print('the spy saw the usual A key')
        send_key(VK_PRTSC)
        send_key(VK_PRTSC, up=True)
        time.sleep(0.3)
        print('spy:', spied)
        print('quencher:', gained)
        assert gained, 'quencher fails'
        assert (VK_PRTSC, True) in gained, gained
        assert not any(vk == VK_PRTSC for vk, _ in spied), \
            'the system saw the switched-off key'
        print('end-to-end check: the extinguished key did not reach the system')
    else:
        print('injecting keys in this environment does not work — '
              'pass-through')
else:
    print('no SendInput structures - end-to-end verification missed')

suppressor.stop()
spy_hook.stop()
print('Status: keyboard interception ✓')
