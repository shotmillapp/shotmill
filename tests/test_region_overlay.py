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
sys.path.insert(0, str(Path(__file__).resolve().parent))

import tkinter as tk

from shotmill.core.region import SEL_TAG, draw_selection

root = tk.Tk()
root.withdraw()
canvas = tk.Canvas(root, width=800, height=600, bg="black")
canvas.pack()

counts = []
for step in range(200):
    draw_selection(canvas, 800, 600, 10 + step, 20, 300 + step, 400)
    counts.append(len(canvas.find_all()))

first = counts[0]
assert first > 0, "frame didn't show up at all"
assert all(c == first for c in counts), (
    f"the elements of the canvas accumulate: it was {first}, became {counts[-1]} "
    f"(meaning: {sorted(set(counts))})"
)

tagged = len(canvas.find_withtag(SEL_TAG))
assert tagged == first, f"tagged {tagged}, everything {first}"

canvas.delete(SEL_TAG)
draw_selection(canvas, 800, 600, 100, 100, 100, 100)
assert len(canvas.find_all()) == 0, 'at zero size, the elements remain'

root.destroy()
print(f"Status: old frames do not accumulate ✓ (elements on canvas): {first})")
