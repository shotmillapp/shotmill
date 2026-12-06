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

import sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import tkinter as tk
import numpy as np
from PIL import Image

from screen import grab, make_pattern
from shotmill.core.capture import ScreenCapture
from shotmill.core.drawing_overlay import DrawingSession
from shotmill.core.strokes import StrokeStore, Stroke
from shotmill.core import clipboard

out = ROOT / "reports" / "testout"
out.mkdir(parents=True, exist_ok=True)


class Ev:
    def __init__(self, x, y):
        self.x, self.y = x, y


def make_session(root, cap, virtual, bg, **kw):
    return DrawingSession(root, virtual, StrokeStore(), mode="frozen", background=bg,
                          save_dir=str(out), filename_prefix="fid", **kw)

root = tk.Tk()
root.withdraw()
cap = ScreenCapture()
virtual = cap.virtual_geometry()
try:
    bg = cap.grab(virtual)
except Exception as exc:
    print("screenless (%s) — let's take the reference pattern" % exc)
    bg = make_pattern(virtual[2], virtual[3])

s = make_session(root, cap, virtual, bg)
s.on_press(Ev(300, 200)); s.on_drag(Ev(700, 500)); s.on_release(Ev(700, 500))
root.update()
assert not hasattr(s, "mpanel"), 'the vertical panel on the right'
s.panel.update_idletasks()
pw, ph = s.panel.winfo_reqwidth(), s.panel.winfo_reqheight()
print(f"toolbar: {pw}x{ph}")
assert pw > ph, 'the toolbar should be horizontal'
rx, ry, rw, rh = s.region
print('field panel:', s.panel.winfo_x(), s.panel.winfo_y(), 'region:', s.region)


def all_icon_names(widget):
    names = []
    for child in widget.winfo_children():
        name = getattr(child, "icon_name", None)
        if name:
            names.append(name)
        names.extend(all_icon_names(child))
    return names

icons = all_icon_names(s.panel)
print('buttons:', icons)
assert "save" not in icons, 'the “Save” button remains in the panel'

before = set(out.glob("fid_*.png"))
s2 = make_session(root, cap, virtual, bg, save_mode="clipboard")
s2.on_press(Ev(300, 200)); s2.on_drag(Ev(700, 500)); s2.on_release(Ev(700, 500))
root.update()
s2.handle_ctrl_c()
root.update()
after = set(out.glob("fid_*.png"))
print('clipboard mode: Files created', len(after - before))
assert after == before, 'in "buffer only" mode, a file is created'
size = clipboard.get_image_size()
print('buffered:', size)
assert size == (400, 300), size

s3 = make_session(root, cap, virtual, bg, save_mode="file")
s3.on_press(Ev(300, 200)); s3.on_drag(Ev(700, 500)); s3.on_release(Ev(700, 500))
root.update()

clipboard.set_image(Image.new("RGB", (10, 10), (255, 0, 0)))
s3.handle_ctrl_c()
root.update()
print('postfile buffer:', clipboard.get_image_size())
assert clipboard.get_image_size() == (10, 10), 'the buffer is affected in file only mode"'
assert len(set(out.glob("fid_*.png")) - before) == 1, 'in file only mode there is no file'

s4 = make_session(root, cap, virtual, bg)
s4.on_press(Ev(300, 200)); s4.on_drag(Ev(700, 500)); s4.on_release(Ev(700, 500))
root.update()
tx, ty = s4.region[0] + 100, s4.region[1] + 100
s4.store.add(Stroke(tool="text", color="#ffffff", width=4, points=[(tx, ty)], text='test'))
s4._redraw_strokes()
s4.set_tool("pointer")
s4.on_press(Ev(tx, ty))
s4.on_drag(Ev(tx + 60, ty + 40))
s4.on_release(Ev(tx + 60, ty + 40))
root.update()
moved = s4.store.strokes[0].points[0]
print('text:', (tx, ty), 'became:', moved)
assert moved == (tx + 60, ty + 40), moved

for sess in (s, s2, s3, s4):
    sess.close()
root.update()
time.sleep(0.3)
root.update()

import subprocess

from shotmill.core.gifexport import record_gif

anim = subprocess.Popen([sys.executable, str(Path(__file__).resolve().parent / "anim_window.py"),
                         "200", "150", "4"])
time.sleep(1.2)

path = record_gif((virtual[0] + 200, virtual[1] + 150, 320, 240), str(out),
                   prefix="testgif", seconds=1.5, fps=8)
anim.terminate()
print("GIF:", path)
assert path is not None and path.exists()
img = Image.open(path)
n_frames = getattr(img, "n_frames", 1)
print('gIF personnel:', n_frames, 'size:', img.size)
assert n_frames >= 6, n_frames
assert img.size == (320, 240), img.size

print('Status: vertical panel, save modes, drag and drop text, GIF ✓')
root.destroy()
