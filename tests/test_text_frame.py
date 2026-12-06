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

from PIL import Image

import tkinter as tk

from shotmill.core.capture import ScreenCapture
from shotmill.core.drawing_overlay import DrawingSession
from shotmill.core.strokes import StrokeStore, number_radius, text_metrics


class Ev:
    def __init__(self, x, y):
        self.x, self.y = x, y
        self.x_root, self.y_root = x, y


class Key:
    def __init__(self, keysym, char=""):
        self.keysym = keysym
        self.char = char


def type_text(session, text):
    for ch in text:
        session._on_text_key(Key(ch, ch))

out = ROOT / "reports" / "testout"
out.mkdir(parents=True, exist_ok=True)

root = tk.Tk()
root.withdraw()
cap = ScreenCapture()
virtual = cap.virtual_geometry()
vx, vy, vw, vh = virtual

width, height = 520, 340
background = Image.new("RGB", (vw, vh), (245, 245, 245))
store = StrokeStore()
session = DrawingSession(root, virtual, store, mode="frozen",
                         background=background, region=(vx, vy, width, height))
root.update()

session.set_tool("text")
session.on_press(Ev(60, 60))
session.on_drag(Ev(260, 100))
session.on_release(Ev(260, 100))
root.update()

assert session._input is not None, "typing hasn't started"
stroke = session._text_edit
assert stroke is not None, 'lettering'
assert stroke.text == "", stroke.text
assert stroke.box is not None, 'text has no framework'
box = stroke.box
print('texture:', tuple(round(v) for v in box),
      '| pin:', stroke.size)
assert abs(box[2] - box[0] - 200) <= 2, box
assert abs(box[3] - box[1] - 40) <= 2, box

assert abs(stroke.size - round(40 * 0.72)) <= 1, stroke.size
assert session._text_frame_items, 'frame'
assert session._caret_item is not None, 'cursor not drawn'
print('cursor frame opens ✓')

type_text(session, 'Hey')
root.update()
assert stroke.text == 'Hey', stroke.text
tw, th = text_metrics('Hey', stroke.size)
assert stroke.box[2] - stroke.box[0] >= tw, (stroke.box, tw)

assert abs(stroke.box[3] - stroke.box[1] - 40) <= 3, stroke.box
print('framed ✓')

session._on_text_key(Key("Return"))
root.update()
assert session._input is None, 'set-up'
assert session._text_edit is stroke, 'lettering'
assert store.strokes == [stroke], store.strokes
assert session._text_frame_items, 'frame is missing after entering'
print('Enter accepts the inscription ✓')

box = stroke.box
cx = int((box[0] + box[2]) // 2 - vx)
cy = int((box[1] + box[3]) // 2 - vy)
session.on_press(Ev(cx, cy))
session.on_drag(Ev(cx + 60, cy + 25))
session.on_release(Ev(cx + 60, cy + 25))
root.update()

moved = stroke.box
print('post-transfer:', tuple(round(v) for v in moved))
assert abs((moved[0] - box[0]) - 60) <= 2, (box, moved)
assert abs((moved[1] - box[1]) - 25) <= 2, (box, moved)
assert abs((moved[2] - box[2]) - 60) <= 2, (box, moved)
assert abs((moved[3] - box[3]) - 25) <= 2, (box, moved)
print('text moved ✓')

size_before = stroke.size
box_before = stroke.box
handles = session._text_handle_points()
hx, hy = [p for p in handles if p[0] == "se"][0][1:]
session.on_press(Ev(int(hx - vx), int(hy - vy)))
session.on_drag(Ev(int(hx - vx) + 60, int(hy - vy) + 40))
session.on_release(Ev(int(hx - vx) + 60, int(hy - vy) + 40))
root.update()

grown = stroke.box
print('post-stretch:', tuple(round(v) for v in grown), '| pin:', stroke.size)
assert stroke.size > size_before, 'flatten'
assert grown[2] > box_before[2] and grown[3] > box_before[3], (box_before, grown)

tw, th = text_metrics(stroke.text, stroke.size)
assert stroke.box[2] - stroke.box[0] >= tw, (grown, tw)
assert stroke.text == 'Hey', stroke.text
print('the text is stretched, the letters become larger ✓')

session._on_double_click(Ev(int((moved[0] + moved[2]) // 2 - vx),
                             int((moved[1] + moved[3]) // 2 - vy)))
root.update()
assert session._input is not None, 'editing did not open'
assert session._input["old_text"] == 'Hey', session._input["old_text"]
type_text(session, "!")
session._on_text_key(Key("Return"))
root.update()
assert stroke.text == 'Hey!', stroke.text
assert len(store.strokes) == 1, store.strokes
print('double-click rules the inscription in place ✓')

session.on_press(Ev(40, 40))
session.on_drag(Ev(240, 80))
session.on_release(Ev(240, 80))
root.update()
type_text(session, 'rubbish')
session._on_text_key(Key("Escape"))
root.update()
assert session._input is None, "the set didn't cancel"
assert all(s.text != 'rubbish' for s in store.strokes), 'revoked text remains'
print('Esc cancels set ✓')

session.set_tool("number")
session.on_press(Ev(420, 120))
session.on_release(Ev(420, 120))
root.update()

image = session.build_result()
assert image is not None
px = image.load()
cx, cy = 420, 120
r = number_radius(4)
dark = []
for yy in range(cy - r, cy + r + 1):
    for xx in range(cx - r, cx + r + 1):
        if 0 <= xx < image.width and 0 <= yy < image.height:
            color = px[xx, yy]
            if color[0] < 90 and color[1] < 90 and color[2] < 90:
                dark.append((xx, yy))
assert dark, 'numeral'
xs = [p[0] for p in dark]
ys = [p[1] for p in dark]
mid_x = (min(xs) + max(xs)) / 2.0
mid_y = (min(ys) + max(ys)) / 2.0
print('exports: centre of numbers', round(mid_x, 1), round(mid_y, 1),
      '| circle:', cx, cy)
assert abs(mid_x - cx) <= 1.5, (mid_x, cx)
assert abs(mid_y - cy) <= 1.5, (mid_y, cy)

try:
    from tests.screen import grab_widget
except Exception:
    from screen import grab_widget

preview = grab_widget(session.surface).convert("RGB")
ppx = preview.load()
dark = []
for yy in range(cy - r, cy + r + 1):
    for xx in range(cx - r, cx + r + 1):
        if 0 <= xx < preview.width and 0 <= yy < preview.height:
            color = ppx[xx, yy]
            if color[0] < 90 and color[1] < 90 and color[2] < 90:
                dark.append((xx, yy))
assert dark, 'preview figure not drawn'
xs = [p[0] for p in dark]
ys = [p[1] for p in dark]
mid_x = (min(xs) + max(xs)) / 2.0
mid_y = (min(ys) + max(ys)) / 2.0
print('preview: center of the figure', round(mid_x, 1), round(mid_y, 1),
      '| circle:', cx, cy)
assert abs(mid_x - cx) <= 1.5, ('preview', mid_x, cx)
assert abs(mid_y - cy) <= 1.5, ('preview', mid_y, cy)
print('middle-circle ✓')

session.set_tool("rect")
session.on_press(Ev(40, 200))
session.on_drag(Ev(200, 290))
session.on_release(Ev(200, 290))
session.set_tool("ellipse")
session.on_press(Ev(240, 200))
session.on_drag(Ev(380, 290))
session.on_release(Ev(380, 290))
root.update()

image = session.build_result()
px = image.load()


def pixel(x, y):
    return image.getpixel((int(x), int(y)))


def is_accent(color):
    r, g, b = color[:3]

    return r < 190 and g > 185 and b > 150 and g - r > 40

assert is_accent(pixel(120, 200)), pixel(120, 200)

assert not is_accent(pixel(38, 198)), 'rectangle angle not rounded'
print('rectangle ✓')

blend = None
for x in range(250, 380):
    for y in range(198, 216):
        color = pixel(x, y)
        if color != (245, 245, 245) and not is_accent(color):
            blend = (x, y, color)
            break
    if blend:
        break
print('pixel:', blend)
assert blend, 'ellipse'

session.set_tool("text")
session.on_press(Ev(40, 300))
session.on_drag(Ev(300, 340))
session.on_release(Ev(300, 340))
root.update()
for ch in 'Hey, Shotmill':
    session._on_text_key(Key(ch, ch))
root.update()
try:
    from tests.screen import grab_widget
except Exception:
    from screen import grab_widget

grab_widget(session.surface).save(out / "text_frame_ui.png")
print('snapshot:', out / "text_frame_ui.png")

session.close()
root.destroy()
print('STATUS: text in frame ✓')
