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
from shotmill.core.drawing_overlay import DrawingSession
from shotmill.core.strokes import StrokeStore, Stroke

out = ROOT / "reports" / "testout"
out.mkdir(parents=True, exist_ok=True)

root = tk.Tk()
root.withdraw()
cap = ScreenCapture()
virtual = cap.virtual_geometry()

rec = Recorder(region=None, fps=10, quality=26, max_width=960,
               audio_mode="none", output_dir=out, prefix="live")
rec.start()

store = StrokeStore()
session = DrawingSession(root, virtual, store, mode="live")
session.set_tool("pen")


class Ev:
    def __init__(self, x, y):
        self.x, self.y = x, y


def pick():
    session.on_press(Ev(250, 250))
    session.on_drag(Ev(900, 600))
    session.on_release(Ev(900, 600))
    root.update()
    print('phase:', session.phase, 'region:', session.region)
    assert session.phase == "draw"

    session.store.add(Stroke(tool="arrow", color="#ff0000", width=10,
                             points=[(session.region[0] + 40, session.region[1] + 40),
                                     (session.region[0] + 560, session.region[1] + 280)]))
    session._redraw_strokes()
    root.update()


def grab():
    cap.grab(virtual).save(out / "live_ui.png")
    print('live-action:', out / "live_ui.png")


def stop():
    rec.stop()
    root.after(700, quit_app)


def quit_app():
    session.close()
    root.quit()

root.after(800, pick)
root.after(1600, grab)
root.after(4200, stop)
root.mainloop()

path = rec.result_path or sorted(out.glob("live_*.mp4"))[-1]
print('video:', path)

frames = out / "frames2"
frames.mkdir(exist_ok=True)
subprocess.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(path),
                "-vf", "select=eq(n\\,25)", "-vframes", "1", str(frames / "f.png")],
               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
fp = frames / "f.png"
img = Image.open(fp).convert("RGB")
arr = np.asarray(img).astype(int)
red = ((arr[:, :, 0] > 180) & (arr[:, :, 1] < 90) & (arr[:, :, 2] < 90)).sum()
print(f"frame {img.size}, red-pixel: {red}")
print('STATUS:', 'touch-up ✓' if red > 40 else 'a stroke NOT in the video ✗')
sys.exit(0 if red > 40 else 2)
