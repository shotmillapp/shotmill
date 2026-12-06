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
import tkinter as tk
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from shotmill.core.window_geometry import place_window, point_dpi, work_area

FALLBACK = (0, 0, 1920, 1080)

area = work_area(10, 10, FALLBACK)
print('work-space:', area)
assert len(area) == 4, area
left, top, right, bottom = area
assert right > left and bottom > top, area

far = work_area(-5000, -5000, FALLBACK)
print('work-space:', far)
assert len(far) == 4 and far[2] > far[0] and far[3] > far[1], far

dpi = point_dpi(10, 10, 96)
print('DPI monitor:', dpi)
assert isinstance(dpi, int) and dpi > 0, dpi
assert dpi in (96, 120, 144, 168, 192, 216, 240, 264, 288), dpi

root = tk.Tk()
root.withdraw()

win = tk.Toplevel(root)
win.overrideredirect(True)
place_window(win, 120, 80, 40, 60)
root.update()
print('positive-coordinate:', win.winfo_rootx(), win.winfo_rooty())
assert win.winfo_rootx() == 40, win.winfo_rootx()
assert win.winfo_rooty() == 60, win.winfo_rooty()

neg = tk.Toplevel(root)
neg.overrideredirect(True)
place_window(neg, 120, 80, -300, -200)
root.update()
print('negative-coordinate:', neg.winfo_rootx(), neg.winfo_rooty())
assert neg.winfo_rootx() == -300, neg.winfo_rootx()
assert neg.winfo_rooty() == -200, neg.winfo_rooty()

neg.destroy()
win.destroy()
root.destroy()

print('Status: Window Geometry ✓')
