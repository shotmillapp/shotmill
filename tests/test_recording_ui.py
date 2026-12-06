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

PROFILE = Path(tempfile.mkdtemp(prefix="shotmill_recui_"))
os.environ["APPDATA"] = str(PROFILE)

from shotmill import main as app_main


class FakeRecorder:
    def __init__(self, *args, **kwargs):
        self.started_at = time.time()
        self.paused = False
        self.error = None
        self.frames = 0

        self.audio_errors = []
        self._paused_total = 0.0
        self._pause_started = None

    def start(self):
        pass

    def pause(self):
        if not self.paused:
            self.paused = True
            self._pause_started = time.time()

    def resume(self):
        if self.paused:
            self._paused_total += time.time() - (self._pause_started or time.time())
            self._pause_started = None
            self.paused = False

    @property
    def paused_seconds(self):
        total = self._paused_total
        if self.paused and self._pause_started:
            total += time.time() - self._pause_started
        return total

    @property
    def active_elapsed(self):
        return max(0.0, time.time() - self.started_at - self.paused_seconds)

    def stop(self):
        return ROOT / "reports" / "testout" / "fake_rec.mp4"

app_main.Recorder = FakeRecorder

app = app_main.ShotmillApp()
root = app.root
root.update()

app.chk_region_var.set(False)
app.start_recording()
root.update()

drawing = app.drawing
assert drawing is not None, 'overrecord not created'

assert app.indicator.lbl_state.cget("text") == 'Ready', \
    app.indicator.lbl_state.cget("text")
assert str(app.indicator.btn_start.cget("state")) == "normal", \
    app.indicator.btn_start.cget("state")

assert not app.indicator.btn_pause.winfo_manager(), \
    '“Pause” should not be on the screen before the start'
assert drawing.armed, 'frame is not edited before the start'

assert app.indicator.lbl_timer.cget("text") == "00:00", \
    app.indicator.lbl_timer.cget("text")

app.indicator.btn_start.invoke()
root.update()
assert not drawing.armed, 'after the start, the frame is not edited'

assert not app.indicator.btn_start.winfo_manager(), \
    'the "Start" button remained in the record'
assert str(app.indicator.btn_pause.cget("state")) == "normal", \
    app.indicator.btn_pause.cget("state")

assert app.indicator.btn_pause.cget("text") == 'Pause', \
    app.indicator.btn_pause.cget("text")
assert app.indicator.btn_stop.cget("text") == 'Stop', \
    app.indicator.btn_stop.cget("text")
assert app.indicator.btn_stop.winfo_manager(), 'stop button is missing'

assert drawing.show_panel is False, 'toolbar allowed when recording video'
assert not drawing.panel.winfo_ismapped(), 'the drawing panel opened when recording the video'

assert drawing.surface.winfo_ismapped(), 'overrecord not shown'

texts = [item for item in drawing.canvas.find_all()
         if drawing.canvas.type(item) == "text"]
print('textual elements on the overlay:', len(texts))
assert not texts, 'the size of the area will be recorded'

assert app.indicator.win.winfo_ismapped(), 'recorder not shown'

app.indicator.btn_pause.invoke()
assert app.indicator.btn_pause.cget("text") == 'Resume', \
    app.indicator.btn_pause.cget("text")
assert app.indicator.lbl_state.cget("text") == 'Pause', \
    app.indicator.lbl_state.cget("text")

assert str(app.btn_pause.cget("state")) == "normal", app.btn_pause.cget("state")
assert app.btn_pause.cget("text") == 'Resume', app.btn_pause.cget("text")

app.indicator.btn_pause.invoke()
assert app.indicator.btn_pause.cget("text") == 'Pause', \
    app.indicator.btn_pause.cget("text")
assert app.indicator.lbl_state.cget("text") == 'Recording', \
    app.indicator.lbl_state.cget("text")
assert app.btn_pause.cget("text") == 'Pause', app.btn_pause.cget("text")

app.indicator.btn_pause.invoke()
time.sleep(0.9)
root.update()
timer_paused = app.indicator.lbl_timer.cget("text")
time.sleep(1.4)
root.update()
print('timer:', timer_paused, "->", app.indicator.lbl_timer.cget("text"))
assert app.indicator.lbl_timer.cget("text") == timer_paused, \
    'the timer is on pause - the pause does not work'
assert 'Pause' in app.lbl_status.cget("text"), app.lbl_status.cget("text")
app.indicator.btn_pause.invoke()
root.update()
assert app.indicator.lbl_state.cget("text") == 'Recording', \
    app.indicator.lbl_state.cget("text")

assert not root.winfo_ismapped(), 'the main window is not hidden during recording'

lifts = []
surface_lift = drawing.surface.lift
indicator_raise = app.indicator.raise_top


def counted_surface_lift(*args, **kwargs):
    lifts.append('overlaid')
    return surface_lift(*args, **kwargs)


def counted_indicator_raise(*args, **kwargs):
    lifts.append('indicator')
    return indicator_raise(*args, **kwargs)

drawing.surface.lift = counted_surface_lift
app.indicator.raise_top = counted_indicator_raise

deadline = time.time() + 1.5
while time.time() < deadline:
    root.update()
    time.sleep(0.05)

print('window lifts in 1.5s:', lifts)
assert 'overlaid' not in lifts, 'overlay goes up the timer - the indicator flashes'
assert 'indicator' not in lifts, 'the indicator goes up the timer - the window flashes'

assert app.indicator.win.winfo_ismapped(), 'the indicator disappeared during the recording'
print('timer:', app.indicator.lbl_timer.cget("text"))

app.stop_recording()

deadline = time.time() + 6
while time.time() < deadline:
    root.update()
    if root.winfo_ismapped():
        break
    time.sleep(0.05)

assert root.winfo_ismapped(), 'the main window did not return after the recording'
assert not app.indicator.win.winfo_ismapped(), 'indicator not removed after recording'
assert drawing._closed, 'overlap not closed after recording'
assert app.recorder is None, 'recorder not dropped'

assert str(app.btn_pause.cget("state")) == "disabled", app.btn_pause.cget("state")
assert app.btn_pause.cget("text") == 'Pause', app.btn_pause.cget("text")

app.on_exit()
try:
    root.destroy()
except Exception:
    pass
print('STATUS: recording interface ✓')
