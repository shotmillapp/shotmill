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

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

PROFILE = Path(tempfile.mkdtemp(prefix="shotmill_ui_"))
os.environ["APPDATA"] = str(PROFILE)

import tkinter as tk
from PIL import Image

from shotmill.main import ShotmillApp
from shotmill.core import capture as capture_mod
from shotmill.core.region import select_region


def fake_grab(self, region=None, dxgi_timeout_ms=250):
    virtual = self.virtual_geometry()
    return Image.new("RGB", (virtual[2], virtual[3]), (40, 40, 40))

capture_mod.ScreenCapture.grab = fake_grab

app = ShotmillApp()
root = app.root
root.update()
root.update_idletasks()

row = app.chk_region
picks = []


def counting_pick():
    picks.append(1)
    return (10, 10, 200, 150)

app.pick_region = counting_pick


def toplevels():
    return [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)]

for widget in (row.frame, row.box, row.text_label):
    script = widget.bind("<Button-1>")
    assert script, 'no binding of the Button-1>'
    assert "_on_press" in script, script
    assert widget.bind("<ButtonPress-1>") == script, 'ligatures are loose'
print('<Button-1> binding in place ✓')

row.text_label.event_generate("<Button-1>", x=5, y=5)
root.update()
assert app.chk_region_var.get() is True, "checkbox hasn't switched"
assert not picks, 'checkbox opens the field selection window'
print('signature Click: Mode on, window not opened ✓')

row.text_label.event_generate("<Button-1>", x=5, y=5)
root.update()
assert app.chk_region_var.get() is False, "checkbox didn't come off"

row.box.event_generate("<Button-1>", x=4, y=4)
root.update()
assert app.chk_region_var.get() is True, "clicking on the square didn't work"

row.frame.event_generate("<Button-1>", x=5, y=5)
root.update()
assert app.chk_region_var.get() is False, "clicking on the line didn't work"
print('click on the square and the line ✓')

calls = []


def cancelled_pick():
    calls.append(1)
    return None

app.pick_region = cancelled_pick
app.chk_region_var.set(True)
app.start_recording()
root.update()
assert calls, 'area not selected at start of recording'
assert app.recorder is None, 'recording begins without a field'
print("Recording status:", app.lbl_status.cget("text"))
assert app.lbl_status.cget("text") == "Recording canceled"
print('cancel area selection cancels recording ✓')

app.chk_region_var.set(False)
app.chk_region_var.set(True)

virtual = app.capture.virtual_geometry()
screen = Image.new("RGB", (virtual[2], virtual[3]), (60, 60, 60))


def find_picker():
    for win in root.winfo_children():
        if isinstance(win, tk.Toplevel) and win.winfo_ismapped():
            for child in win.winfo_children():
                if isinstance(child, tk.Canvas):
                    return win, child
    return None, None


def drag():
    win, canvas = find_picker()
    assert canvas is not None, 'the area selection window did not open'
    canvas.event_generate("<Button-1>", x=100, y=80)
    canvas.event_generate("<B1-Motion>", x=300, y=200)
    canvas.event_generate("<ButtonRelease-1>", x=300, y=200)

root.after(300, drag)
rect = select_region(root, screen, virtual)
assert isinstance(rect, tuple), rect
assert rect[2] >= 4 and rect[3] >= 4, rect
print('area confirmed by letting go of the mouse ✓', rect)

state = {"moved": None}


def tiny_drag():
    win, canvas = find_picker()
    assert canvas is not None, 'the area selection window did not open'
    canvas.event_generate("<Button-1>", x=100, y=80)
    canvas.event_generate("<B1-Motion>", x=101, y=81)
    canvas.event_generate("<ButtonRelease-1>", x=101, y=81)
    before = canvas.coords(canvas.find_all()[-1])
    canvas.event_generate("<Motion>", x=600, y=500)
    root.update()
    after = canvas.coords(canvas.find_all()[-1])
    state["moved"] = before != after
    root.after(100, root.destroy)

root.after(300, tiny_drag)
select_region(root, screen, virtual)
root.mainloop()
assert state["moved"] is False, 'the frame went after the mouse after the release'
print('after leaving the frame behind the mouse does not go ✓')

try:
    root.destroy()
except Exception:
    pass
print('STATUS: tick "Only the region"" ✓')
