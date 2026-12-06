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

import sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PIL import Image

from shotmill.main import ShotmillApp
from shotmill.core.capture import ScreenCapture

out = ROOT / "reports" / "testout"
out.mkdir(parents=True, exist_ok=True)

app = ShotmillApp()
app.settings.data["files_dir"] = str(out)
app.settings.data["fps"] = 10
app.settings.data["max_width"] = 960
root = app.root
root.withdraw()
cap = ScreenCapture()


def step_shot():
    app.take_screenshot()


def shot_check():
    img = cap.grab(cap.virtual_geometry())
    img.save(out / "app_frozen.png")
    print('frozen screen removed:', out / "app_frozen.png")
    ov = app.drawing
    assert ov is not None, 'overlay not created'

    from shotmill.core.strokes import Stroke
    ov.store.add(Stroke(tool="arrow", color="#00ff66", width=10,
                        points=[(400, 400), (900, 700)]))
    ov._redraw_strokes()
    root.update()
    root.after(600, shot_save)


def shot_save():
    ov = app.drawing
    ov.save()
    root.after(800, step_record)


def step_record():
    app.start_recording()


def record_check():
    img = cap.grab(cap.virtual_geometry())
    img.save(out / "app_recording.png")
    print('overlay taped:', out / "app_recording.png")
    root.after(2500, record_stop)


def record_stop():
    app.stop_recording()
    root.after(6000, finish)


def finish():
    files = sorted(out.glob("shot_*.png"), key=lambda p: p.stat().st_mtime)
    print('saved pictures:', [f.name for f in files[-3:]])
    videos = sorted(out.glob("rec_*.mp4"), key=lambda p: p.stat().st_mtime)
    print('video:', [(f.name, f.stat().st_size) for f in videos[-3:]])
    try:
        app.hotkeys.stop(); app.tray.stop()
    except Exception:
        pass
    root.quit()

root.after(1200, step_shot)
root.after(3000, shot_check)
root.mainloop()
print('Ready')
