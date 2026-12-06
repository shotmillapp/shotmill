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

import subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import tkinter as tk
import numpy as np
from PIL import Image

from shotmill.core.capture import ScreenCapture
from shotmill.core.recorder import Recorder, FFMPEG
from shotmill.core.drawing_overlay import DrawingOverlay
from shotmill.core.strokes import StrokeStore, Stroke

out = ROOT / "reports" / "testout"
out.mkdir(parents=True, exist_ok=True)

root = tk.Tk()
root.withdraw()

virtual = ScreenCapture().virtual_geometry()
print("virtual:", virtual)

rec = Recorder(region=None, fps=10, quality=26, max_width=960,
               audio_mode="none", output_dir=out, prefix="overlay")
rec.start()

store = StrokeStore()
ov = DrawingOverlay(root, virtual, store, mode="live", region=None)
ov.set_tool("pen")
ov.set_color("#ff0000")
ov.set_width(10)


def draw():
    x0, y0 = virtual[0] + 200, virtual[1] + 300
    x1, y1 = virtual[0] + 900, virtual[1] + 500
    store.add(Stroke(tool="line", color="#ff0000", width=10,
                     points=[(x0, y0), (x1, y1)]))
    ov._redraw_strokes()
    root.update()


def finish():
    root.after(4000, stop)


def stop():
    rec.stop()
    root.after(500, quit_app)


def quit_app():
    try:
        ov.close()
    except Exception:
        pass
    root.quit()

root.after(1200, draw)
root.after(1200, finish)
root.mainloop()

path = rec.result_path or list(out.glob("overlay_*.mp4"))[-1]
print('video:', path, path.exists())

frames = out / "frames"
frames.mkdir(exist_ok=True)
cmd = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(path),
       "-vf", "select=eq(n\\,20)", "-vframes", "1", str(frames / "f.png")]
subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
frame_path = frames / "f.png"
if not frame_path.exists():
    print('shot unextracted')
    sys.exit(1)

img = Image.open(frame_path).convert("RGB")
arr = np.asarray(img).astype(int)
red = ((arr[:, :, 0] > 180) & (arr[:, :, 1] < 90) & (arr[:, :, 2] < 90)).sum()
print(f"frame {img.size}, red-pixel: {red}")
if red > 50:
    print('Status: The stroke fell in the video ✓')
else:
    print('Status: the stroke did not get into the video  ⁇  (required to burn the strokes in Recorder))')
    sys.exit(2)
