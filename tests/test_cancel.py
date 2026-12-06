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

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import tkinter as tk

from shotmill.core.capture import ScreenCapture
from shotmill.core.drawing_overlay import HOTKEY_ESC, DrawingSession
from shotmill.core.strokes import Stroke, StrokeStore
from screen import make_pattern

out = ROOT / "reports" / "testout"
out.mkdir(parents=True, exist_ok=True)
for old in out.glob("cancel_*.png"):
    old.unlink()

root = tk.Tk()
root.withdraw()
cap = ScreenCapture()
virtual = cap.virtual_geometry()
try:
    background = cap.grab(virtual)
except Exception:
    background = make_pattern(virtual[2], virtual[3])

saved = []


def make_session():
    store = StrokeStore()
    session = DrawingSession(root, virtual, store, mode="frozen",
                             background=background, region=(120, 90, 260, 180),
                             save_dir=str(out), filename_prefix="cancel",
                             on_save=lambda path: saved.append(path))
    session.set_tool("pen")
    store.add(Stroke(tool="pen", color="#ff0000", width=6,
                     points=[(140, 110), (360, 250)]))
    session._redraw_strokes()
    root.update()
    return session


def find_button(widget, icon_name):
    if getattr(widget, "icon_name", None) == icon_name:
        return widget
    for child in widget.winfo_children():
        found = find_button(child, icon_name)
        if found is not None:
            return found
    return None


def files_now():
    return sorted(out.glob("cancel_*.png"))

session = make_session()
assert session.tool == "pen", session.tool
before = files_now()

session._hotkey_queue.put(HOTKEY_ESC)
session._poll_hotkey()
root.update()

assert session._hotkey_errors == 0, 'esc processing fell with an error'
assert session._closed, "Esc didn't close the painting layer"
assert not saved, f"Esc saved the photo: {saved}"
assert files_now() == before, 'Esc created the file'
print('Esc cancels the photo ✓')

session = make_session()
cancel_button = find_button(session.panel, "close")
assert cancel_button is not None, "there's no cross button in the panel"
before = files_now()

cancel_button.invoke()
root.update()

assert session._closed, "cross didn't cover the layer"
assert not saved, f"cross-plate: {saved}"
assert files_now() == before, 'the cross created the file'
print('the cross in the panel cancels ✓')

session = make_session()
save_button = find_button(session.panel, "check")
assert save_button is not None, "there's no tick button in the panel"

save_button.invoke()
root.update()

assert session._closed, "tick didn't close the layer"
assert saved, "the box didn't save the picture"
assert files_now(), "photo file didn't show up"
print('check-box ✓')

print('Status: the cancellation of the photo works ✓')
root.destroy()
