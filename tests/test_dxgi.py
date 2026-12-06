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

import numpy as np

from shotmill.core.capture import ScreenCapture, shared_dxgi

out = ROOT / "reports" / "testout"
out.mkdir(parents=True, exist_ok=True)

cap = ScreenCapture()
dxgi = shared_dxgi()
print('DXGI is available:', dxgi is not None,
      'mistake:', None if dxgi is None else dxgi.error)
if dxgi is None:
    print('Status: DXGI is not available, GDI is used')
    sys.exit(0)

print('rectangle:', dxgi.desktop_rect(), dxgi.device_name)

frame = dxgi.grab()
assert frame is not None, 'DXGI did not return the frame'
print('frame:', frame.size)
frame.save(out / "dxgi_full.png")

shot = cap.grab()
mode = cap.mode
gdi = cap._grab_gdi(None)
print('screencapture mode:', mode, 'frame:', shot.size, gdi.size)
assert mode == "dxgi", f"dxgi mode expected, received {mode}"

a = np.asarray(shot.convert("RGB")).astype(int)
b = np.asarray(gdi.convert("RGB")).astype(int)
diff = np.abs(a - b).mean()
print(f"average DXGI/GDI divergence: {diff:.2f}")
assert diff < 10, f"staff vary greatly: {diff}"

region = (100, 100, 400, 300)
part = dxgi.grab(region)
assert part is not None and part.size == (400, 300), part
print('region:', part.size)
part.save(out / "dxgi_region.png")

gdi_part = np.asarray(cap._grab_gdi(region).convert("RGB")).astype(int)
dxgi_part = np.asarray(part.convert("RGB")).astype(int)
region_diff = np.abs(dxgi_part - gdi_part).mean()
print(f"divergence: {region_diff:.2f}")
assert region_diff < 10, f"region differs: {region_diff}"

outside = dxgi.grab((dxgi.desktop_rect()[0] + dxgi.desktop_rect()[2] + 50,
                      dxgi.desktop_rect()[1] + 50, 100, 100))
print('exit:', outside.size if outside else None)
print('keep out:', dxgi.contains((dxgi.desktop_rect()[0] + 5000, 0, 10, 10)))
assert dxgi.contains((10, 10, 100, 100)), 'the area inside the exit should fit'

gdi_only = ScreenCapture(use_dxgi=False)
gdi_only.grab()
print('DXGI:', gdi_only.mode)
assert gdi_only.mode == "gdi"
gdi_only.close()

print('Status: DXGI capture works ✓')
