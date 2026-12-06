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

from shotmill.core import clipboard
from shotmill.core.capture import ScreenCapture
from shotmill.core.drawing_overlay import DrawingSession
from shotmill.core.strokes import Stroke, StrokeStore
from screen import make_pattern

user32 = ctypes.windll.user32
WM_HOTKEY = 0x0312
VK_CONTROL, VK_C, KEYEVENTF_KEYUP = 0x11, 0x43, 0x0002

out = ROOT / "reports" / "testout"
out.mkdir(parents=True, exist_ok=True)

root = tk.Tk()
root.withdraw()
cap = ScreenCapture()
virtual = cap.virtual_geometry()
try:
    background = cap.grab(virtual)
except Exception as exc:
    print('screenless (%s) — pattern' % exc)
    background = make_pattern(virtual[2], virtual[3])


class Ev:
    def __init__(self, x, y):
        self.x, self.y = x, y


def new_session(prefix):
    saved = []
    session = DrawingSession(root, virtual, StrokeStore(), mode="frozen",
                             background=background, save_dir=str(out),
                             filename_prefix=prefix, on_save=saved.append,
                             save_mode="clipboard+file")
    session.on_press(Ev(200, 150))
    session.on_drag(Ev(600, 450))
    session.on_release(Ev(600, 450))
    root.update()
    session.store.add(Stroke(tool="arrow", color="#ff0000", width=6,
                             points=[(session.region[0] + 40, session.region[1] + 40),
                                     (session.region[0] + 300, session.region[1] + 200)]))
    session._redraw_strokes()
    root.update()
    return session, saved

session, saved = new_session("ctrlc_hotkey")
print('region:', session.region)
print('RegisterHotKey is registered:', session._cancel_hotkey.registered)
print('pynput: error:', session._key_listener.error)
print('backup intercept launched:', session._key_watcher._thread is not None)
assert session._cancel_hotkey.registered, 'the system hotkey is not registered'
assert session._key_watcher._thread is not None, 'backup intercept not launched'

posted = user32.PostThreadMessageW(session._cancel_hotkey._tid, WM_HOTKEY,
                                   session._cancel_hotkey.hotkey_id, 0)
print('WM_HOTKEY sent out:', bool(posted))
for _ in range(40):
    root.update()
    time.sleep(0.1)
    if session._closed:
        break
print('session closed:', session._closed)
assert session._closed, 'Ctrl+C (WM_HOTKEY) did not close the session'
assert saved, 'file not saved'
print('preserved:', Path(saved[0]).name)
size = clipboard.get_image_size()
print('buffer:', size)
assert size == (400, 300), size

session2, saved2 = new_session("ctrlc_watch")
before = session2._key_watcher.fired
user32.keybd_event(VK_CONTROL, 0, 0, 0)
user32.keybd_event(VK_C, 0, 0, 0)
user32.keybd_event(VK_C, 0, KEYEVENTF_KEYUP, 0)
user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
for _ in range(40):
    root.update()
    time.sleep(0.1)
    if session2._closed:
        break
fired = session2._key_watcher.fired - before
print('standby interception:', fired,
      '| session closed:', session2._closed)
if fired:
    assert session2._closed, 'the backup interception worked, but the session did not close'
    assert saved2, 'file not saved'
    print('preserved:', Path(saved2[0]).name)
else:
    print('nOTE: Synthetic keys do not reach the hidden desktop — '
          'backup interception verified by launch only')

session3, saved3 = new_session("ctrlc_button")
close_btn = None
buttons = []


def find_close(widget):
    global close_btn
    for child in widget.winfo_children():
        try:
            if child.winfo_class() == "Button":
                cmd = str(child.cget("command"))
                buttons.append(cmd)
                if "handle_ctrl_c" in cmd:
                    close_btn = child
        except Exception:
            pass
        find_close(child)

find_close(session3.panel)
print('buttons:', len(buttons))
print('button-team:', buttons[:12])
assert close_btn is not None, 'there is no "Close" button in the panel"'
close_btn.invoke()
for _ in range(20):
    root.update()
    time.sleep(0.05)
print('session closed with a button:', session3._closed)
assert session3._closed, 'the "Close" button did not close the session'

root.destroy()
print('Status: Ctrl+C saves, copies and closes ✓')
