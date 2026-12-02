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
import numpy as np
import soundcard as sc

print('== soundcard: loopback devices ==')
mics = sc.all_microphones(include_loopback=True)
for d in mics:
    kind = "LOOPBACK" if getattr(d, "isloopback", False) else "mic"
    print("  [%s] %s" % (kind, d.name))

loop_devs = [d for d in mics if getattr(d, "isloopback", False)]
if not loop_devs:
    print('there are no loopback devices')
    sys.exit(1)

dev = loop_devs[0]
print('\n== record loopback 3c, play the tone in parallel ==')
chunks = []
try:
    import sounddevice as sd
    rate = 48000
    t = np.linspace(0, 5.0, int(rate*5), endpoint=False)
    tone = (0.3 * np.sin(2*np.pi*440*t)).astype(np.float32)
    state = {"i": 0}
    def cb(outdata, frames, time_info, status):
        i = state["i"]
        chunk = np.resize(tone[i:i+frames], frames)
        state["i"] = i + frames
        outdata[:] = chunk.reshape(-1, 1)
    with sd.OutputStream(samplerate=rate, channels=1, callback=cb, dtype="float32"):
        with dev.recorder(samplerate=48000, channels=2) as rec:
            t0 = time.time()
            while time.time() - t0 < 3.0:
                chunks.append(rec.record(numframes=48000 // 10))
except Exception as e:
    print("FAIL:", type(e).__name__, e)

if chunks:
    data = np.concatenate(chunks, axis=0)
    rms = float(np.sqrt(np.mean(data.astype(np.float32) ** 2)))
    print("frames:", len(data), "shape:", data.shape, "rms: %.5f" % rms,
          "max: %.4f" % float(np.max(np.abs(data))))
    print('STATUS:', 'Sound snatched' if rms > 0.001 else 'silence')
else:
    print('no data')
