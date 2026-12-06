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

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PIL import Image

import tkinter as tk

from shotmill.core.capture import ScreenCapture
from shotmill.core.drawing_overlay import DrawingSession
from shotmill.core.strokes import Stroke, StrokeStore, arrow_outline

start = (0.0, 0.0)
tip = (200.0, 0.0)
outline = arrow_outline(start, tip, 8)
print('loop-point:', len(outline))
assert len(outline) == 9, outline

far = max(outline, key=lambda p: p[0])
print('farthest:', far)
assert abs(far[0] - tip[0]) < 1e-6 and abs(far[1] - tip[1]) < 1e-6, far

assert all(p[0] <= tip[0] + 1e-6 for p in outline), outline


def head_metrics(points, tip_point, axis):
    ux, uy = axis
    pairs = []
    for x, y in points:
        rel_x, rel_y = x - tip_point[0], y - tip_point[1]
        along = rel_x * ux + rel_y * uy
        across = abs(rel_x * (-uy) + rel_y * ux)
        pairs.append((along, across))
    wing = max(across for _, across in pairs)
    length = -min(along for along, across in pairs if across >= wing - 1e-6)
    return length, wing

axis = (1.0, 0.0)
long_head, long_wing = head_metrics(outline, tip, axis)
short = arrow_outline((0.0, 0.0), (30.0, 0.0), 8)
short_head, short_wing = head_metrics(short, (30.0, 0.0), axis)
print('tip: long', round(long_head, 1), "×", round(long_wing, 1),
      '| short', round(short_head, 1), "×", round(short_wing, 1))

assert short_head < long_head, (long_head, short_head)
assert short_head <= 30 * 0.68 + 1e-6, short_head

assert long_wing >= 10, long_wing
assert long_head >= 25, long_head
print('rodhead ✓')

mid_head, mid_wing = head_metrics(arrow_outline((0.0, 0.0), (400.0, 0.0), 4),
                                  (400.0, 0.0), axis)
print('arrow at thickness 4: tip', round(mid_head, 1),
      "×", round(mid_wing * 2, 1))
assert mid_head >= 24, mid_head
assert mid_wing * 2 >= 20, mid_wing

shaft = arrow_outline((0.0, 0.0), (400.0, 0.0), 4)
half = max(abs(p[1]) for p in shaft if p[0] < 100)
assert half * 2 > 4, ('feather', half * 2)
print('larger-line ✓')

root = tk.Tk()
root.withdraw()
cap = ScreenCapture()
virtual = cap.virtual_geometry()
vx, vy, vw, vh = virtual

width, height = 400, 300
background = Image.new("RGB", (vw, vh), (255, 255, 255))
store = StrokeStore()
session = DrawingSession(root, virtual, store, mode="frozen",
                         background=background, region=(vx, vy, width, height))
root.update()

start_pt = (vx + 60, vy + 80)
tip_pt = (vx + 280, vy + 160)
store.add(Stroke(tool="arrow", color="#FF0000", width=8,
                 points=[start_pt, tip_pt]))
root.update()

image = session.build_result()
assert image is not None
dx, dy = tip_pt[0] - start_pt[0], tip_pt[1] - start_pt[1]
length = math.hypot(dx, dy)
ux, uy = dx / length, dy / length
px, py = -uy, ux


def pixel(image, x, y):
    return image.getpixel((int(x), int(y)))


def is_red(color):
    return color[0] > 180 and color[1] < 90 and color[2] < 90

mid_x = start_pt[0] + (tip_pt[0] - start_pt[0]) * 0.5 - vx
mid_y = start_pt[1] + (tip_pt[1] - start_pt[1]) * 0.5 - vy
print('middle-hand:', pixel(image, mid_x, mid_y))
assert is_red(pixel(image, mid_x, mid_y)), 'pointer'

head_len, wing = head_metrics(arrow_outline((0.0, 0.0), (dx, dy), 8),
                                    (dx, dy), (ux, uy))
inside_x = tip_pt[0] - ux * head_len * 0.5 + px * wing * 0.25 - vx
inside_y = tip_pt[1] - uy * head_len * 0.5 + py * wing * 0.25 - vy
print('tipstone:', pixel(image, inside_x, inside_y))
assert is_red(pixel(image, inside_x, inside_y)), 'tip is not flooded'

barb_x = tip_pt[0] - ux * head_len * 0.9 + px * wing * 0.9 - vx
barb_y = tip_pt[1] - uy * head_len * 0.9 + py * wing * 0.9 - vy
print('beard-tip:', pixel(image, barb_x, barb_y))
assert is_red(pixel(image, barb_x, barb_y)), 'squirrel'

beyond_x = tip_pt[0] + ux * 4 - vx
beyond_y = tip_pt[1] + uy * 4 - vy
print('flash-point:', pixel(image, beyond_x, beyond_y))
assert not is_red(pixel(image, beyond_x, beyond_y)), 'pointer'

session._redraw_strokes()
root.update()
kinds = [session.canvas.type(item) for item in session.canvas.find_all()]
print('linen:', kinds)
assert "image" in kinds, 'canvas arrow is not painted with a picture'
assert "polygon" not in kinds, 'canvas arrow is drawn with a contour, not a mask'

from shotmill.core.theme import COLORS, DRAW_PALETTE

accent = COLORS["overlay"]["accent"]
print('focus:', accent, '| palette:', DRAW_PALETTE[0])
session.set_tool("arrow")
assert session.color.lower() == accent.lower(), session.color

for tool in ("pen", "line", "rect", "ellipse", "text", "number", "blur"):
    session.set_tool(tool)
    assert session.color.lower() == accent.lower(), (tool, session.color)
session.set_tool("pen")
assert session.color.lower() == accent.lower(), session.color

session.set_tool("arrow")
session.set_color("#123456")
assert session.color.lower() == "#123456", session.color
session.set_tool("pen")
assert session.color.lower() == accent.lower(), session.color
session.set_tool("arrow")
assert session.color.lower() == "#123456", session.color

session.set_color(accent)
session.cycle_color()
assert session.color.lower() == DRAW_PALETTE[0].lower(), session.color
session.cycle_color()
assert session.color.lower() == DRAW_PALETTE[1].lower(), session.color

session.set_tool("pen")
session.set_color(accent)
session.cycle_color()
assert session.color.lower() == DRAW_PALETTE[0].lower(), session.color
session.cycle_color()
assert session.color.lower() == DRAW_PALETTE[1].lower(), session.color

print('Status: arrow ✓')
