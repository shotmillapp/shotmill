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

import tkinter as tk
from PIL import Image

from shotmill.core.capture import ScreenCapture
from shotmill.core.drawing_overlay import DrawingSession
from shotmill.core.strokes import StrokeStore

root = tk.Tk()
root.withdraw()
cap = ScreenCapture()
virtual = cap.virtual_geometry()
background = Image.new("RGB", (virtual[2], virtual[3]), (40, 60, 90))

session = DrawingSession(root, virtual, StrokeStore(), mode="frozen",
                         background=background)


class Ev:
    def __init__(self, x, y):
        self.x, self.y = x, y


def expect(x, y, w, h):
    left = max(virtual[0], x)
    top = max(virtual[1], y)
    right = min(virtual[0] + virtual[2], x + w)
    bottom = min(virtual[1] + virtual[3], y + h)
    return (left, top, right - left, bottom - top)

session.on_press(Ev(400, 250))
session.on_drag(Ev(900, 600))
session.on_release(Ev(900, 600))
root.update()
assert session.phase == "draw", session.phase
print('post-selection:', session.region)
assert session.region == expect(400, 250, 500, 350), session.region

print('defaulter:', session.tool)
assert session.tool == "pointer", session.tool

handles = session.canvas.find_withtag("handle")
print('frame-knob:', len(handles))
assert len(handles) == 4, f"expected 4 knobs (corners), found {len(handles)}"

rx, ry, rw, rh = session.region
points = {name: (cx, cy) for name, cx, cy in session._handle_points()}
print('handle-hold:', points)
assert set(points) == {"nw", "ne", "se", "sw"}, points


def handle(name):
    return {n: (cx, cy) for n, cx, cy in session._handle_points()}[name]


def canvas_xy(vx, vy):
    ox, oy = session._canvas_origin()
    return (vx - ox, vy - oy)

se_x, se_y = handle("se")
session.on_press(Ev(se_x, se_y))
assert session._resize_handle == "se", session._resize_handle
session.on_drag(Ev(se_x + 100, se_y + 40))
session.on_release(Ev(se_x + 100, se_y + 40))
root.update()
print('after stretching over se:', session.region)
assert session.region == expect(400, 250, 600, 390), session.region

nw_x, nw_y = handle("nw")
session.on_press(Ev(nw_x, nw_y))
assert session._resize_handle == "nw", session._resize_handle
session.on_drag(Ev(nw_x - 50, nw_y - 20))
session.on_release(Ev(nw_x - 50, nw_y - 20))
root.update()
print('after stretching beyond nw:', session.region)
assert session.region == expect(350, 230, 650, 410), session.region

rx, ry, rw, rh = session.region
bx, by = canvas_xy(rx + 120, ry + rh)
session.on_press(Ev(bx, by))
assert session._resize_handle == "s", session._resize_handle
session.on_drag(Ev(bx, by + 60))
session.on_release(Ev(bx, by + 60))
root.update()
print('post-stretch:', session.region)
assert session.region == expect(350, 230, 650, 470), session.region

rx, ry, rw, rh = session.region
ex, ey = canvas_xy(rx + rw, ry + 90)
session.on_press(Ev(ex, ey))
assert session._resize_handle == "e", session._resize_handle
session.on_drag(Ev(ex + 50, ey))
session.on_release(Ev(ex + 50, ey))
root.update()
print('after stretching over the right:', session.region)
assert session.region == expect(350, 230, 700, 470), session.region

rx, ry, rw, rh = session.region
lx, ly = canvas_xy(rx, ry + 200)
session.on_press(Ev(lx, ly))
assert session._resize_handle == "w", session._resize_handle
session.on_drag(Ev(lx - 30, ly))
session.on_release(Ev(lx - 30, ly))
root.update()
print('post-stretch:', session.region)
assert session.region == expect(320, 230, 730, 470), session.region

rx, ry, rw, rh = session.region
tx, ty = canvas_xy(rx + 300, ry)
session.on_press(Ev(tx, ty))
assert session._resize_handle == "n", session._resize_handle
session.on_drag(Ev(tx, ty - 25))
session.on_release(Ev(tx, ty - 25))
root.update()
print('afterstretching over the top:', session.region)
assert session.region == expect(320, 205, 730, 495), session.region

rx, ry, rw, rh = session.region
mx, my = canvas_xy(rx + 300, ry + 200)
session.on_press(Ev(mx, my))
assert session._resize_handle is None, session._resize_handle
assert session._move_from is not None, 'relocation did not begin'
session.on_drag(Ev(mx + 40, my + 40))
session.on_release(Ev(mx + 40, my + 40))
root.update()
print('post-dragging:', session.region)

want_x = min(rx + 40, virtual[0] + virtual[2] - rw)
want_y = min(ry + 40, virtual[1] + virtual[3] - rh)
assert session.region == (want_x, want_y, rw, rh), session.region

rx, ry, rw, rh = session.region
ex, ey = canvas_xy(rx + rw, ry + rh // 3)
session.on_press(Ev(ex, ey))
assert session._resize_handle == "e", session._resize_handle
session.on_drag(Ev(99999, ey))
session.on_release(Ev(99999, ey))
root.update()
print('after stretching outside the screen:', session.region)
assert session.region[0] + session.region[2] <= virtual[0] + virtual[2], session.region

se_x, se_y = handle("se")
session.on_press(Ev(se_x, se_y))
session.on_drag(Ev(-5000, -5000))
session.on_release(Ev(-5000, -5000))
root.update()
print('after trying to collapse the area:', session.region)
assert session.region[2] >= 16 and session.region[3] >= 16, session.region

print('Status: the frame can be pulled by corners and faces and moved ✓')
