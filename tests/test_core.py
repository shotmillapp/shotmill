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

import sys, time, subprocess
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from shotmill.core.capture import ScreenCapture
from shotmill.core.recorder import Recorder, FFMPEG

out = ROOT / "reports" / "testout"
out.mkdir(parents=True, exist_ok=True)

print('=== Screenshot 1 ===')
cap = ScreenCapture()
img = cap.grab(cap.virtual_geometry())
shot = out / "shot.png"
img.save(shot)
print('   file:', shot, shot.stat().st_size, 'byte, size:', img.size)

print('\n=== 2. Record 6c video with system sound ===')

tone_on = False
try:
    import sounddevice as sd
    rate = 48000
    t = np.linspace(0, 10.0, int(rate*10), endpoint=False)
    tone = (0.25*np.sin(2*np.pi*440*t)).astype(np.float32)
    state = {"i": 0}
    def cb(outdata, frames, time_info, status):
        i = state["i"]; chunk = np.resize(tone[i:i+frames], frames); state["i"] = i+frames
        outdata[:] = chunk.reshape(-1, 1)
    stream = sd.OutputStream(samplerate=rate, channels=1, callback=cb, dtype="float32")
    stream.start(); tone_on = True
except Exception as e:
    print('   pitchless:', e)

rec = Recorder(region=None, fps=15, quality=28, max_width=1280,
               audio_mode="system", output_dir=out, prefix="test")
rec.start()
print("   ffmpeg:", FFMPEG)
t0 = time.time()
while time.time() - t0 < 6:
    time.sleep(0.5)
    print('   frames:', rec.frames)
path = rec.stop()
if tone_on:
    stream.stop(); stream.close()
print('   result:', path, "exists:", path.exists(), "size:", path.stat().st_size if path.exists() else 0)
print('   mistake:', rec.error)
print("   audio errors:", rec._audio.errors if rec._audio else None)

print('\n=== 3. Verification of streams through ffprobe ===')
probe = subprocess.run([FFMPEG, "-hide_banner", "-i", str(path)], capture_output=True, text=True)
for line in probe.stderr.splitlines():
    if "Stream" in line or "Duration" in line:
        print("   ", line.strip())
