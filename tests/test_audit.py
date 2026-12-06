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
sys.path.insert(0, str(Path(__file__).resolve().parent))

PROFILE = Path(tempfile.mkdtemp(prefix="shotmill_audit_"))
os.environ["APPDATA"] = str(PROFILE)

import tkinter as tk
from PIL import Image

from shotmill import main as app_main
from shotmill.core import audio as core_audio
from shotmill.core import recorder as core_recorder
from shotmill.core.drawing_overlay import DrawingSession
from shotmill.core.gifexport import GifControl
from shotmill.core.settings import Settings
from shotmill.core.strokes import Stroke, StrokeStore, ink_on

print('=== 1. annotations at a negative start of the virtual screen ===')

VIRTUAL = (-100, 0, 400, 300)
background = Image.new("RGB", (VIRTUAL[2], VIRTUAL[3]), (30, 30, 30))
root = tk.Tk()
root.withdraw()

store = StrokeStore()
session = DrawingSession(root, VIRTUAL, store, mode="frozen", background=background,
                         region=(10, 10, 120, 90))
root.update()

store.add(Stroke(tool="rect", color="#FF0000", width=4,
                 points=[(30, 30), (60, 60)]))
result = session.build_result()
assert result is not None, 'build_result returns empty'
print('score:', result.size)
assert result.size == (120, 90), result.size
pixels = result.convert("RGB").getdata()
red = sum(1 for p in pixels if p[0] > 150 and p[1] < 90 and p[2] < 90)
print('red pixels in the picture:', red)
assert red > 50, ('the story went beyond the picture: '
                  f"red-pixel {red}")

session.region = None
whole = session.build_result()
assert whole is not None and whole.size == (VIRTUAL[2], VIRTUAL[3]), whole
red_all = sum(1 for p in whole.convert("RGB").getdata()
              if p[0] > 150 and p[1] < 90 and p[2] < 90)
print('red pixels all over the screen:', red_all)
assert red_all > 50, 'disappeared in the full screenshot'
session.close()
root.destroy()

print('=== 2. video recording is not lost if the sound reduction is broken ===')
work = Path(tempfile.mkdtemp(prefix="shotmill_rec_"))
rec = core_recorder.Recorder(output_dir=work, prefix="rec")
rec.temp_dir = work / "rec_20260101-000000_tmp"
rec.temp_dir.mkdir(parents=True, exist_ok=True)
rec.video_path = rec.temp_dir / "video.mp4"
rec.video_path.write_bytes(b"fake video")
rec._stamp = "20260101-000000"

original_run = core_recorder.hidden_run


def broken_run(cmd, **kwargs):
    raise RuntimeError("ffmpeg didn't start")

core_recorder.hidden_run = broken_run
try:
    saved = rec._finalize()
finally:
    core_recorder.hidden_run = original_run

print('saved-file:', saved)
assert Path(saved).exists(), 'record lost: no file'
assert Path(saved).stat().st_size > 0, 'note-book'
assert not rec.temp_dir.exists(), 'the temporary folder remains in the user folder'

print('=== 3. file name - by the time the recording begins ===')
rec2 = core_recorder.Recorder(output_dir=work, prefix="rec")
rec2.temp_dir = work / "rec_20260101-000001_tmp"
rec2.temp_dir.mkdir(parents=True, exist_ok=True)
rec2.video_path = rec2.temp_dir / "video.mp4"
rec2.video_path.write_bytes(b"fake video")
rec2._stamp = "20260101-000001"
core_recorder.hidden_run = broken_run
try:
    saved2 = rec2._finalize()
finally:
    core_recorder.hidden_run = original_run
assert "20260101-000001" in Path(saved2).name, Path(saved2).name
print('filename:', Path(saved2).name)

print('=== 4. the mixing of two tracks does not interrupt the second ===')
filter_text = core_recorder.audio_filter(2)
print('filter:', filter_text)
assert "duration=longest" in filter_text, filter_text
assert "normalize=0" in filter_text, filter_text

print('=== 5. settings: Atomic recording and recovery from copy ===')
settings = Settings()
settings.data["files_dir"] = str(work)
settings.save()
assert settings.path.exists(), 'settings file not recorded'
assert settings.backup_path.exists(), 'backup not created'
settings.save()

settings.path.write_text('{ json', encoding="utf-8")
restored = Settings()
print('post-file:', restored.get("files_dir"))
assert restored.get("files_dir") == str(work), 'settings not restored from the copy'
assert restored.last_error, 'reading error not reported'

print('=== 6. the pause is taken into account in the recording time of the GIF ===')
control = GifControl()
control.pause()
time.sleep(0.25)
control.stop()
print('pause taken into account:', round(control.paused_seconds, 3))
assert control.paused_seconds >= 0.2, control.paused_seconds

print('=== 7. the chosen microphone is not replaced by another ===')
if core_audio.sc is None:
    print('soundcard unavailable – check missed')
else:
    devices = list(core_audio.sc.all_microphones(include_loopback=False))
    if not devices:
        print('there are no microphones - check missed')
    else:
        dev, error = core_audio._find_microphone("__there's no microphone like that__")
        print('device:', dev, '| mistake:', error)
        assert dev is None, 'the program replaced the chosen microphone with another'
        assert 'not found' in error, error
        dev2, error2 = core_audio._find_microphone(devices[0].name)
        assert dev2 is not None, error2
        assert not error2, error2

print('=== 8. the digit of the note is read on a dark circle ===')
assert ink_on("#000000") == "#ffffff", ink_on("#000000")
assert ink_on("#FFFFFF") == "#000000", ink_on("#FFFFFF")
assert ink_on("#FF0000") == "#ffffff", ink_on("#FF0000")
print('contrasting:', ink_on("#000000"), ink_on("#FFFFFF"))

print("=== 9. the hot key is not lost due to Tk from someone else's stream ===")


class StubApp:
    def __init__(self):
        self.calls = []

    def run_in_ui(self, func):
        self.calls.append(func)

    def after(self, *args, **kwargs):
        raise AssertionError('referral')

stub = StubApp()
app_main.ShotmillApp._safe(stub, print, 'check-up')
assert len(stub.calls) == 1, 'the action did not fall into the queue of the main stream'

print('=== 10. the second GIF recording and video recording do not run on top of the first ===')


class StubGif:
    def __init__(self):
        self._gif_control = object()
        self.recorder = None
        self._finalizing = False
        self.status = ""

    def set_status(self, text):
        self.status = text

stub_gif = StubGif()
app_main.ShotmillApp.make_gif(stub_gif)
print('status:', stub_gif.status)
assert stub_gif.status == "Stop the current GIF recording first", stub_gif.status

stub_gif2 = StubGif()
app_main.ShotmillApp.start_recording(stub_gif2)
print('status:', stub_gif2.status)
assert "GIF" in stub_gif2.status, stub_gif2.status

print("=== 11. Exit does not wait for audio mixing ===")
assert hasattr(core_recorder.Recorder, "abort"), "Recorder must support an immediate abort"
src = (ROOT / "shotmill" / "main.py").read_text(encoding="utf-8")
assert "self.recorder.abort()" in src, "Exit must abort the recorder"
assert "self.recorder.stop()" not in src.split("def on_exit")[1], \
    'the exit still causes a complete stop()'

print('\nAll checks passed')
