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
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PROFILE = Path(tempfile.mkdtemp(prefix="shotmill_gif_"))
os.environ["APPDATA"] = str(PROFILE)
OUT = Path(tempfile.mkdtemp(prefix="shotmill_gif_out_"))

import tkinter as tk

from PIL import Image

from shotmill import main as app_main
from shotmill.core import gifexport

REGION = (100, 100, 200, 150)


class FakeScreen:
    def virtual_geometry(self):
        return (0, 0, 800, 600)

    def grab(self, region=None):
        img = Image.new("RGB", (800, 600), (18, 28, 38))
        for x in range(800):
            img.putpixel((x, 300), (250, 120, 40))
        return img


class FakeGifCapture:
    timeouts = []

    cursor_calls = []

    def __init__(self, *args, **kwargs):
        self.n = 0

    def grab(self, region=None, dxgi_timeout_ms=250, with_cursor=False):
        self.n += 1
        FakeGifCapture.timeouts.append(dxgi_timeout_ms)
        FakeGifCapture.cursor_calls.append(with_cursor)
        left, top, width, height = region
        img = Image.new("RGB", (width, height), (10, 20, 30))

        offset = (self.n * 7) % max(1, width)
        img.paste((240, 60, 60), (offset, 0, offset + 12, height))
        return img

    def close(self):
        pass

app_main.select_region = lambda *args, **kwargs: REGION
gifexport.ScreenCapture = FakeGifCapture

errors = []


class FakeMessagebox:
    @staticmethod
    def showerror(title, message):
        errors.append(f"{title}: {message}")

    @staticmethod
    def showinfo(title, message):
        errors.append(f"{title}: {message}")

app_main.messagebox = FakeMessagebox

app = app_main.ShotmillApp()
root = app.root
root.update()
app.capture = FakeScreen()
app.files_dir.set(str(OUT))
root.update()

statuses = []
app.make_gif()

assert app.gif_indicator.win.winfo_ismapped(), 'gIF indicator not shown'

assert app.gif_drawing is not None, 'overlay of the region not created'
assert app.gif_drawing.surface.winfo_ismapped(), 'field-frame not shown'
assert app.gif_drawing.region == REGION, app.gif_drawing.region

assert not app.gif_drawing.panel.winfo_ismapped(), 'toolbar'

gif_texts = [item for item in app.gif_drawing.canvas.find_all()
             if app.gif_drawing.canvas.type(item) == "text"]
print('text elements on the overlay of GIF:', len(gif_texts))
assert not gif_texts, 'a plaque with the size of the area will fall into the GIF'

assert app.gif_indicator.lbl_state.cget("text") == 'Ready', \
    app.gif_indicator.lbl_state.cget("text")
assert str(app.gif_indicator.btn_start.cget("state")) == "normal", \
    app.gif_indicator.btn_start.cget("state")

assert not app.gif_indicator.btn_pause.winfo_manager(), \
    '“Pause” should not be on the screen before the start'

assert app.gif_indicator.btn_start.cget("text") == 'Start', \
    app.gif_indicator.btn_start.cget("text")
assert app.gif_indicator.btn_pause.cget("text") == 'Pause', \
    app.gif_indicator.btn_pause.cget("text")
assert app.gif_indicator.btn_stop.cget("text") == 'Stop', \
    app.gif_indicator.btn_stop.cget("text")

assert not app.gif_indicator.btn_pause.winfo_manager(), \
    '“Pause” should not be on the screen before the start'

assert app.gif_indicator.lbl_timer.cget("text") == "00:00", \
    app.gif_indicator.lbl_timer.cget("text")

assert app.gif_drawing.armed, 'frame is not edited before the start'

app.gif_indicator.btn_start.invoke()
root.update()
assert not app.gif_drawing.armed, 'after the start, the frame is not edited'

assert not app.gif_indicator.btn_start.winfo_manager(), \
    'the "Start" button remained in the record'
assert str(app.gif_indicator.btn_pause.cget("state")) == "normal", \
    app.gif_indicator.btn_pause.cget("state")

assert app.gif_indicator.btn_pause.image is app.gif_indicator.pause_icon, \
    'the pause after the start should be bright'

assert app.gif_indicator.btn_pause.cget("text") == 'Pause', \
    app.gif_indicator.btn_pause.cget("text")
assert app.gif_indicator.btn_stop.cget("text") == 'Stop', \
    app.gif_indicator.btn_stop.cget("text")
assert app.gif_indicator.btn_stop.winfo_manager(), 'stop button is missing'

deadline = time.time() + 15
timers = []

while time.time() < deadline:
    root.update()
    text = app.lbl_status.cget("text")
    if text not in statuses:
        statuses.append(text)
    timer = app.gif_indicator.lbl_timer.cget("text")
    if not timers or timers[-1] != timer:
        timers.append(timer)
    if timer != "00:00":
        break
    time.sleep(0.05)

assert app.gif_indicator.lbl_state.cget("text") == 'GIF recording', \
    app.gif_indicator.lbl_state.cget("text")

app.gif_indicator.btn_stop.invoke()

print('status immediately after "Stop"":', app.lbl_status.cget("text"))
assert app.lbl_status.cget("text") == 'Saving GIF…', \
    app.lbl_status.cget("text")
assert app.gif_indicator.lbl_state.cget("text") == 'Saving…', \
    app.gif_indicator.lbl_state.cget("text")

assert str(app.gif_indicator.btn_stop.cget("state")) == "disabled", \
    app.gif_indicator.btn_stop.cget("state")

deadline = time.time() + 30
while time.time() < deadline:
    root.update()
    text = app.lbl_status.cget("text")
    if text not in statuses:
        statuses.append(text)
    timer = app.gif_indicator.lbl_timer.cget("text")
    if not timers or timers[-1] != timer:
        timers.append(timer)
    if text.startswith('GIF saved') or text == 'GIF could not be created':
        break
    time.sleep(0.05)

print('statuses:', statuses)
print('timer:', timers)
assert not errors, errors
assert 'GIF could not be created' not in statuses, statuses
assert statuses[-1].startswith('GIF saved'), statuses[-1]

assert timers[0] == "00:00", timers
assert timers[-1] != "00:00", timers

assert str(app.gif_indicator.btn_stop.cget("state")) == "normal", \
    app.gif_indicator.btn_stop.cget("state")

assert not app.gif_indicator.win.winfo_ismapped(), 'gIF indicator not removed'
assert app.gif_drawing is None, 'field frame not removed'

files = sorted(OUT.glob("*.gif"))
print('file:', [f.name for f in files])
assert len(files) == 1, files

print('frame-waiting, ms:', sorted(set(FakeGifCapture.timeouts)))
assert max(FakeGifCapture.timeouts) <= 50, \
    f"wait too long for a frame: {max(FakeGifCapture.timeouts)}"

assert FakeGifCapture.cursor_calls, 'gIF personnel were not requested at all'
assert all(FakeGifCapture.cursor_calls), \
    'gIF got a frame without a cursor'
gif = Image.open(files[0])
frames = getattr(gif, "n_frames", 1)
durations = []
index = 0
while True:
    durations.append(gif.info.get("duration") or 0)
    index += 1
    try:
        gif.seek(index)
    except EOFError:
        break
total_ms = sum(durations)
print('gIF personnel:', frames, 'size:', gif.size,
      '| duration, Ms:', total_ms)
assert frames >= 5, frames

assert 500 <= total_ms <= 12000, total_ms

assert str(app.btn_gif.cget("state")) == "normal", app.btn_gif.cget("state")

assert files[0].parent == OUT, files[0]

OUT2 = Path(tempfile.mkdtemp(prefix="shotmill_gif_stop_"))
app.files_dir.set(str(OUT2))
root.update()
app.make_gif()

app.gif_indicator.btn_start.invoke()

deadline = time.time() + 15
while time.time() < deadline:
    root.update()
    if app.gif_indicator.lbl_timer.cget("text") != "00:00":
        break
    time.sleep(0.05)
timer_before = app.gif_indicator.lbl_timer.cget("text")
print('timer:', timer_before)

t_stop = time.perf_counter()
app.gif_indicator.btn_stop.invoke()

timer_after = app.gif_indicator.lbl_timer.cget("text")
print('timer immediately after "Stop"":', timer_after)
assert timer_after == timer_before, (timer_before, timer_after)

deadline = time.time() + 15
while time.time() < deadline:
    root.update()

    assert app.gif_indicator.lbl_timer.cget("text") == timer_after, \
        app.gif_indicator.lbl_timer.cget("text")
    if app.lbl_status.cget("text").startswith('GIF saved'):
        break
    time.sleep(0.05)

saved_after = time.perf_counter() - t_stop
print('stand-up:', app.lbl_status.cget("text"))
print('time from "Stop" to file message: %.0f ms' % (saved_after * 1000))
assert app.lbl_status.cget("text").startswith('GIF saved'), \
    app.lbl_status.cget("text")

assert saved_after < 1.5, 'file status came too late: %.0f ms' % (saved_after * 1000)
stopped_files = list(OUT2.glob("*.gif"))
print('files after stopping:', [f.name for f in stopped_files])
assert len(stopped_files) == 1, 'after the “Stop” GIF should be preserved'
assert not app.gif_indicator.win.winfo_ismapped(), 'indicator not removed'
assert str(app.btn_gif.cget("state")) == "normal"

OUT4 = Path(tempfile.mkdtemp(prefix="shotmill_gif_cancel_"))
app.files_dir.set(str(OUT4))
root.update()
app.make_gif()

app.gif_indicator.btn_start.invoke()

deadline = time.time() + 15
while time.time() < deadline:
    root.update()
    if app.gif_indicator.lbl_timer.cget("text") != "00:00":
        break
    time.sleep(0.05)

app.gif_drawing.handle_escape()

deadline = time.time() + 15
while time.time() < deadline:
    root.update()
    if not app.gif_indicator.win.winfo_ismapped():
        break
    time.sleep(0.05)

print('status:', app.lbl_status.cget("text"))
assert app.lbl_status.cget("text") == 'GIF recording canceled', \
    app.lbl_status.cget("text")
assert list(OUT4.glob("*.gif")) == [], 'after cancellation, the file should not be saved'
assert str(app.btn_gif.cget("state")) == "normal"

OUT3 = Path(tempfile.mkdtemp(prefix="shotmill_gif_pause_"))
app.files_dir.set(str(OUT3))
root.update()
app.make_gif()

app.gif_indicator.btn_start.invoke()

deadline = time.time() + 15
while time.time() < deadline:
    root.update()
    if app.gif_indicator.lbl_timer.cget("text") != "00:00":
        break
    time.sleep(0.05)

app.gif_indicator.btn_pause.invoke()

assert app.gif_indicator.btn_pause.cget("text") == 'Resume', \
    app.gif_indicator.btn_pause.cget("text")
assert app.gif_indicator.lbl_state.cget("text") == 'Pause', \
    app.gif_indicator.lbl_state.cget("text")

assert str(app.btn_pause.cget("state")) == "normal", app.btn_pause.cget("state")
assert app.btn_pause.cget("text") == 'Resume', app.btn_pause.cget("text")


def wait_for(predicate, timeout=5.0):
    limit = time.time() + timeout
    while time.time() < limit:
        root.update()
        if predicate():
            return True
        time.sleep(0.05)
    return False

assert wait_for(lambda: app.gif_indicator.lbl_state.cget("text") == 'Pause'), \
    app.gif_indicator.lbl_state.cget("text")
print('pause:', app.gif_indicator.lbl_state.cget("text"))

timer_paused = app.gif_indicator.lbl_timer.cget("text")
time.sleep(1.6)
root.update()
print('timer:', timer_paused, "->", app.gif_indicator.lbl_timer.cget("text"))
assert app.gif_indicator.lbl_timer.cget("text") == timer_paused, \
    'the timer is on pause - the pause does not work'
assert app.gif_indicator.lbl_state.cget("text") == 'Pause'

frames_paused = app._gif_control.paused_seconds
assert frames_paused >= 1.0, frames_paused

app.gif_indicator.btn_pause.invoke()
assert wait_for(lambda: app.gif_indicator.lbl_state.cget("text") == 'GIF recording'), \
    app.gif_indicator.lbl_state.cget("text")

assert app.gif_indicator.btn_pause.cget("text") == 'Pause', \
    app.gif_indicator.btn_pause.cget("text")
assert app.btn_pause.cget("text") == 'Pause', app.btn_pause.cget("text")

app.gif_indicator.btn_stop.invoke()

deadline = time.time() + 30
while time.time() < deadline:
    root.update()
    if app.lbl_status.cget("text").startswith('GIF saved'):
        break
    time.sleep(0.05)

print('post-pause:', app.lbl_status.cget("text"))
assert app.lbl_status.cget("text").startswith('GIF saved'), \
    app.lbl_status.cget("text")
assert list(OUT3.glob("*.gif")), 'after a pause, the file should be saved'

gif_file = sorted(OUT3.glob("*.gif"))[0]
durations = []
with Image.open(gif_file) as gif:
    index = 0
    while True:
        try:
            gif.seek(index)
        except EOFError:
            break
        durations.append(gif.info.get("duration") or 0)
        index += 1
total_ms = sum(durations)
print('personnel in GIF after a pause:', len(durations), 'duration, Ms:', total_ms)
assert total_ms > 200, total_ms
assert total_ms < 2200, f"gIF\'s on hold: {total_ms} ms"

assert str(app.btn_pause.cget("state")) == "disabled", app.btn_pause.cget("state")

OUT5 = Path(tempfile.mkdtemp(prefix="shotmill_gif_limit_"))
app.files_dir.set(str(OUT5))
app.gif_seconds.set(5)
root.update()
app.make_gif()

app.gif_indicator.btn_start.invoke()

limit_timers = []
deadline = time.time() + 30
while time.time() < deadline:
    root.update()
    timer = app.gif_indicator.lbl_timer.cget("text")
    if not limit_timers or limit_timers[-1] != timer:
        limit_timers.append(timer)
    if app.lbl_status.cget("text").startswith('GIF saved'):
        break
    time.sleep(0.05)

print('countdown:', limit_timers)
assert limit_timers[0] == "00:05", limit_timers
assert limit_timers[-1] <= "00:01", limit_timers
assert app.lbl_status.cget("text").startswith('GIF saved'), \
    app.lbl_status.cget("text")
assert list(OUT5.glob("*.gif")), 'limit the record must save the file'
assert app.gif_indicator.limit == 5, app.gif_indicator.limit

app.gif_seconds.set(0)
root.update()

app.on_exit()
try:
    root.destroy()
except Exception:
    pass
print('Status: GIF ✓')
