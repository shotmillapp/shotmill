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

import sys, time, ctypes, struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import tkinter as tk
from PIL import Image
import numpy as np

from screen import grab, make_pattern
from shotmill.core.capture import ScreenCapture
from shotmill.core.drawing_overlay import DrawingSession
from shotmill.core.strokes import StrokeStore, Stroke
from shotmill.core import clipboard

out = ROOT / "reports" / "testout"
out.mkdir(parents=True, exist_ok=True)

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
CF_DIB = 8


def clipboard_pixels():
    if not user32.OpenClipboard(None):
        return None
    try:
        handle = user32.GetClipboardData(CF_DIB)
        if not handle:
            return None
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return None
        try:
            size = kernel32.GlobalSize(handle)
            data = ctypes.string_at(ptr, size)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()

    hdr_size, width, height, planes, bpp = struct.unpack("<IiiHH", data[:16])
    body = data[hdr_size:]
    row_bytes = ((width * 3 + 3) // 4) * 4
    rows = []
    for y in range(abs(height)):
        start = y * row_bytes
        row = body[start:start + width * 3]
        b = np.frombuffer(row, dtype=np.uint8)[0::3]
        g = np.frombuffer(row, dtype=np.uint8)[1::3]
        r = np.frombuffer(row, dtype=np.uint8)[2::3]
        rows.append(np.stack([r, g, b], axis=1))
    arr = np.stack(rows, axis=0)[::-1]
    return arr

root = tk.Tk()
root.withdraw()
cap = ScreenCapture()
virtual = cap.virtual_geometry()
try:
    background = cap.grab(virtual)
except Exception as exc:
    print("screenless (%s) — let's take the reference pattern" % exc)
    background = make_pattern(virtual[2], virtual[3])

saved = []
store = StrokeStore()
s = DrawingSession(root, virtual, store, mode="frozen", background=background,
                   save_dir=str(out), filename_prefix="ctrlc", on_save=saved.append)


class Ev:
    def __init__(self, x, y):
        self.x, self.y = x, y

s.on_press(Ev(300, 200))
s.on_drag(Ev(700, 500))
s.on_release(Ev(700, 500))
root.update()
assert s.phase == "draw", s.phase
print('region:', s.region)

s.set_tool("arrow")
s.store.add(Stroke(tool="arrow", color="#ff0000", width=6,
                   points=[(s.region[0] + 40, s.region[1] + 40),
                           (s.region[0] + 400, s.region[1] + 260)]))
s._redraw_strokes()
root.update()

border = set(getattr(s, "_border_items", []))
lines = [i for i in s.canvas.find_all()
         if s.canvas.type(i) == "line" and i not in border]
print('stroke lines after 10 redrawings:', len(lines), '(expect 3)')
for _ in range(10):
    s._redraw_strokes()
    root.update()
lines = [i for i in s.canvas.find_all()
         if s.canvas.type(i) == "line" and i not in border]
assert len(lines) == 3, f"shooters multiply: {len(lines)}"

time.sleep(0.5)
print('hotkey registered:', s._cancel_hotkey.registered)
assert s._cancel_hotkey.registered

VK_CONTROL, VK_C, KEYEVENTF_KEYUP = 0x11, 0x43, 0x0002
user32.keybd_event(VK_CONTROL, 0, 0, 0)
user32.keybd_event(VK_C, 0, 0, 0)
user32.keybd_event(VK_C, 0, KEYEVENTF_KEYUP, 0)
user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)

for _ in range(30):
    root.update()
    time.sleep(0.1)
    if s._closed:
        break

print('session closed on Ctrl+C:', s._closed)
assert s._closed, 'Ctrl+C did not close the session'

size = clipboard.get_image_size()
print('buffer-scale:', size)
assert size == (400, 300), f"wrong-sized: {size}"

arr = clipboard_pixels()
assert arr is not None, 'clipboard is not readable'
red = ((arr[:, :, 0] > 180) & (arr[:, :, 1] < 90) & (arr[:, :, 2] < 90)).sum()
print('red pixels in the buffer:', red)
assert red > 20, 'no arrow in the clipboard'

assert saved, 'file not saved'
path = Path(saved[0])
img = Image.open(path).convert("RGB")
arr_file = np.asarray(img).astype(int)
red_file = ((arr_file[:, :, 0] > 180) & (arr_file[:, :, 1] < 90) & (arr_file[:, :, 2] < 90)).sum()
print('preserved:', path.name, img.size, 'red-pixel:', red_file)
assert img.size == (400, 300), img.size
assert red_file > 20, 'no arrow in the file'

diff = np.abs(arr.astype(int) - arr_file).mean()
print('average buffer/file discrepancy:', round(float(diff), 3))
assert diff < 3.0, f"the buffer is different from the file: {diff}"

print('Status: Ctrl+C copies to buffer, saves and closes ✓')
root.destroy()
