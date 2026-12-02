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
sys.path.insert(0, str(ROOT / "app"))

from PIL import Image

from core.capture import ScreenCapture

cap = ScreenCapture()
virtual = cap.virtual_geometry()
region = (virtual[0], virtual[1], 1312, 692)
print('virtual-screen:', virtual, '| capture:', cap.mode)


def bench(name, fn, count=15):
    t = time.perf_counter()
    for _ in range(count):
        fn()
    ms = (time.perf_counter() - t) / count * 1000
    print(f"{name:<40} {ms:6.1f} ms")
    return ms

img = cap.grab(region)
print('region:', img.size)

bench('grab', lambda: cap.grab(region))
bench('palette: FASTOCTREE 128', lambda: img.quantize(colors=128, method=Image.FASTOCTREE))
bench('palette: ADAPTIVE 128', lambda: img.convert("P", palette=Image.ADAPTIVE, colors=128))

t = time.perf_counter()
count = 0
while time.perf_counter() - t < 2.0:
    frame = cap.grab(region)
    frame.quantize(colors=128, method=Image.FASTOCTREE)
    count += 1
print(f"palette: {count / 2.0:.1f} frame/s")

cap.close()
