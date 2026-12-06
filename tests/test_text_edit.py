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
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import tkinter as tk
from PIL import Image

from shotmill.core.capture import ScreenCapture
from shotmill.core.drawing_overlay import DrawingSession
from shotmill.core.strokes import StrokeStore, number_font_size, number_radius
from screen import grab_widget

out = ROOT / "reports" / "testout"
out.mkdir(parents=True, exist_ok=True)

ACCENT = (118, 224, 189)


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


def double_click(session, x, y):
    session.on_press(Ev(x, y))
    session.on_release(Ev(x, y))
    session.on_press(Ev(x, y))
    session.on_release(Ev(x, y))


def center_of(img, cx, cy, radius, match):
    px = img.load()
    xs, ys = [], []
    for yy in range(cy - radius, cy + radius + 1):
        for xx in range(cx - radius, cx + radius + 1):
            if 0 <= xx < img.width and 0 <= yy < img.height:
                if match(px[xx, yy]):
                    xs.append(xx)
                    ys.append(yy)
    if not xs:
        return None
    return (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0, \
        (max(xs) - min(xs) + 1), (max(ys) - min(ys) + 1)


def is_accent(color):
    return (abs(color[0] - ACCENT[0]) < 45 and abs(color[1] - ACCENT[1]) < 45
            and abs(color[2] - ACCENT[2]) < 45)


def is_ink(color):
    return color[0] < 90 and color[1] < 90 and color[2] < 90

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
type_text(session, 'Hey')
session._on_text_key(Key("Return"))
root.update()
stroke = session._text_edit
assert stroke is not None and stroke.text == 'Hey', stroke

box = stroke.box
cx = int((box[0] + box[2]) // 2 - vx)
cy = int((box[1] + box[3]) // 2 - vy)
assert session._input is None, 'signboard'

double_click(session, cx, cy)
root.update()
print('double-click: editing is open —', session._input is not None)
assert session._input is not None, "double-click didn't open the edit"
assert session._input["old_text"] == 'Hey', session._input
type_text(session, "!")
session._on_text_key(Key("Return"))
root.update()
assert stroke.text == 'Hey!', stroke.text
assert len(store.strokes) == 1, store.strokes
print('inscription edited on the spot ✓')

session.set_tool("pointer")
box = stroke.box
cx = int((box[0] + box[2]) // 2 - vx)
cy = int((box[1] + box[3]) // 2 - vy)
double_click(session, cx, cy)
root.update()
print('double-clicking tool "Click through"":',
      session._input is not None)
assert session._input is not None, 'editing is not opened by another instrument'
session._on_text_key(Key("Escape"))
root.update()
assert session._input is None, "Esc didn't close the edit"
assert stroke.text == 'Hey!', stroke.text
print('Esc returns the previous text ✓')

session.set_tool("text")
box = stroke.box
cx = int((box[0] + box[2]) // 2 - vx)
cy = int((box[1] + box[3]) // 2 - vy)
session.on_press(Ev(cx, cy))
session.on_release(Ev(cx, cy))
session._last_click = (time.monotonic() - 5.0, cx + vx, cy + vy)
session.on_press(Ev(cx, cy))
session.on_release(Ev(cx, cy))
root.update()
assert session._input is None, 'slow clicks opened the edit'
print("slow-clicks don't open edits ✓")

assert session._text_frame_items, 'frame of the inscription is not drawn'
hint = [item for item in session._text_frame_items
        if session.canvas.type(item) == "text"]
assert hint, '"Double Click - Edit" hint not drawn'
print('hint of editing ✓')

session.set_tool("number")
session.on_press(Ev(420, 120))
session.on_release(Ev(420, 120))
root.update()

badge_cx, badge_cy = 420, 120
r = number_radius(session.width)
print('note-circle:', r, '| numeral:',
      number_font_size(r))
assert r >= 15, 'note-circle not enlarged'

image = session.build_result()
assert image is not None
spot = center_of(image, badge_cx, badge_cy, r + 12, is_accent)
assert spot, 'notebook not drawn in export'
mid_x, mid_y, dia_x, dia_y = spot
print('export: circle', dia_x, "x", dia_y,
      '| centre', round(mid_x, 1), round(mid_y, 1))
assert dia_x >= 30, ('circleless', dia_x)
assert abs(mid_x - badge_cx) <= 1.5, (mid_x, badge_cx)
assert abs(mid_y - badge_cy) <= 1.5, (mid_y, badge_cy)

ink = center_of(image, badge_cx, badge_cy, r - 2, is_ink)
assert ink, 'numeral'
ink_x, ink_y, ink_w, ink_h = ink
print('exports: figure', round(ink_x, 1), round(ink_y, 1),
      '| size', ink_w, "x", ink_h)
assert abs(ink_x - badge_cx) <= 1.5, ('numeral',
                                      ink_x, badge_cx)
assert abs(ink_y - badge_cy) <= 1.5, ('numeral',
                                      ink_y, badge_cy)
assert ink_h >= 12, ('numeral', ink_h)

preview = grab_widget(session.surface).convert("RGB")
pspot = center_of(preview, badge_cx, badge_cy, r + 12, is_accent)
assert pspot, 'notebook not drawn on canvas'
pmid_x, pmid_y, pdia_x, pdia_y = pspot
print('preview', pdia_x, "x", pdia_y,
      '| centre', round(pmid_x, 1), round(pmid_y, 1))
assert pdia_x >= 30, ('canvas circle not enlarged', pdia_x)
assert abs(pmid_x - badge_cx) <= 1.5, (pmid_x, badge_cx)
assert abs(pmid_y - badge_cy) <= 1.5, (pmid_y, badge_cy)

pink = center_of(preview, badge_cx, badge_cy, r - 2, is_ink)
assert pink, 'numeral'
pink_x, pink_y, pink_w, pink_h = pink
print('preview: figure', round(pink_x, 1), round(pink_y, 1),
      '| size', pink_w, "x", pink_h)
assert abs(pink_x - badge_cx) <= 1.5, ('numeral',
                                       pink_x, badge_cx)
assert abs(pink_y - badge_cy) <= 1.5, ('numeral',
                                       pink_y, badge_cy)
assert pink_h >= 12, ('numeral', pink_h)
print('numeral ✓')

grab_widget(session.surface).save(out / "number_badge_ui.png")
print('snapshot:', out / "number_badge_ui.png")
session.close()

live_store = StrokeStore()
live = DrawingSession(root, virtual, live_store, mode="live", region=None)
root.update()
live.set_tool("text")
live.on_press(Ev(120, 140))
live.on_drag(Ev(320, 180))
live.on_release(Ev(320, 180))
root.update()
type_text(live, "Live")
live._on_text_key(Key("Return"))
root.update()
live_stroke = live._text_edit
assert live_stroke is not None and live_stroke.text == "Live", live_stroke
assert live._items, 'in live without the area of the strokes are not drawn'
print('live without area: the inscription is drawn ✓')

lbox = live_stroke.box
lcx = int((lbox[0] + lbox[2]) // 2 - vx)
lcy = int((lbox[1] + lbox[3]) // 2 - vy)
double_click(live, lcx, lcy)
root.update()
print('live: editing open —', live._input is not None)
assert live._input is not None, "live editing didn't open"
type_text(live, "!")
live._on_text_key(Key("Return"))
root.update()
assert live_stroke.text == "Live!", live_stroke.text
print('live caption edited ✓')
live.close()

root.destroy()
print('Status: Double-click editing and major note ✓')
