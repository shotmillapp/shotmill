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

PROFILE = Path(tempfile.mkdtemp(prefix="shotmill_cursor_"))
os.environ["APPDATA"] = str(PROFILE)

from PIL import Image

from shotmill.core import cursor as cursor_mod

frame = Image.new("RGB", (240, 180), (12, 18, 26))
out = cursor_mod.draw_cursor(frame, (0, 0, 240, 180))
assert out.size == frame.size, out.size

small = Image.new("RGB", (40, 40), (0, 0, 0))
out = cursor_mod.draw_cursor(small, (5000, 5000, 40, 40))
assert out.size == small.size, out.size

position = cursor_mod.cursor_position()
print('cursorship:', position)

image, hotspot, pos = cursor_mod.cursor_image()
print('cursor:', image.size if image else None, 'grip-point:', hotspot)
if image is not None:
    assert image.mode == "RGBA", image.mode
    alpha = image.getchannel("A")
    assert max(alpha.getdata()) > 0, 'cursor'

print('STATUS: cursor ✓')
