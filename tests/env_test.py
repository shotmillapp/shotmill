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

import numpy as np, time, sys

print("== mss screen capture ==")
import mss
with mss.mss() as sct:
    mon = sct.monitors[1]
    img = sct.grab(mon)
    print("   monitors:", sct.monitors)
    print("   grabbed:", img.size, "bytes", len(img.rgb))

print("== soundcard devices ==")
import soundcard as sc
print("   speakers:", [d.name for d in sc.all_speakers()][:5])
print("   microphones:", [d.name for d in sc.all_microphones()][:5])


def rms(x):
    x = np.asarray(x, dtype=np.float32)
    return float(np.sqrt(np.mean(x ** 2))) if x.size else 0.0

print("== loopback capture (speakers) ==")
try:
    spk = sc.default_speaker()
    with spk.recorder(samplerate=48000, channels=2) as rec:
        t0 = time.time()
        chunks = []
        while time.time() - t0 < 2.0:
            chunks.append(rec.record(numframes=48000 // 10))
        data = np.concatenate(chunks, axis=0)
    print("   OK samples", data.shape, "rms %.1f" % rms(data))
except Exception as e:
    print("   FAIL:", type(e).__name__, e)

print("== microphone capture ==")
try:
    mic = sc.default_microphone()
    with mic.recorder(samplerate=48000, channels=1) as rec:
        t0 = time.time()
        chunks = []
        while time.time() - t0 < 2.0:
            chunks.append(rec.record(numframes=48000 // 10))
        data = np.concatenate(chunks, axis=0)
    print("   OK samples", data.shape, "rms %.1f" % rms(data))
except Exception as e:
    print("   FAIL:", type(e).__name__, e)

print("== sounddevice mic ==")
try:
    import sounddevice as sd
    dev = sd.query_devices(kind="input")
    print("   default input:", sd.default.device)
    idx = [d["name"] for d in sd.query_devices() if d["max_input_channels"] > 0]
    print("   inputs:", idx[:6])
except Exception as e:
    print("   FAIL:", e)
