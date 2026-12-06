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

from shotmill.core.icons import icon_image

NAMES = ("undo", "region", "pointer")


def ink(image):
    alpha = image.getchannel("A")
    return [(x, y) for y in range(image.height) for x in range(image.width)
            if alpha.getpixel((x, y)) > 40]

for name in NAMES:
    image = icon_image(name, 22, "#EDF4F2")
    points = ink(image)
    assert points, f"icon {name} idle"
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    box = (min(xs), min(ys), max(xs), max(ys))
    print(f"{name}: pixel {len(points)}, frame {box}")
    assert box[0] >= 1 and box[1] >= 1, (name, box)
    assert box[2] <= 20 and box[3] <= 20, (name, box)

    assert len(points) < 22 * 22 * 0.5, (name, len(points))

points = ink(icon_image("pointer", 22, "#EDF4F2"))
occupied = set(points)
missing = 0
for x, y in points:
    rx, ry = 21 - y, x
    if not any((rx + dx, ry + dy) in occupied
               for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
        missing += 1
print('clover', len(points), '| unpaired:', missing)
assert missing <= len(points) * 0.08, missing
print('clover is symmetrical when rotated by 90° ✓')

undo = ink(icon_image("undo", 22, "#EDF4F2"))
region = ink(icon_image("region", 22, "#EDF4F2"))
print('cancel out:', len(undo), '| zone:', len(region))
assert len(undo) > 40, len(undo)

print('Status: pictograms ✓')
