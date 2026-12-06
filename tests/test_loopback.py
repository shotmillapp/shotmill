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
import tempfile
import time
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from shotmill.core.audio import AudioRecorder, list_system_outputs

print('loopback:', list_system_outputs())

work = Path(tempfile.mkdtemp(prefix="shotmill_audio_"))
rec = AudioRecorder(mode="system", work_dir=work)
rec.start()
print('starter error:', rec.errors)
time.sleep(2.0)
rec.stop()

print('recorder:', rec.errors)
inputs = rec.audio_inputs()
if not inputs:
    print('SYSTEM SOUND NOT RECORDED')
    raise SystemExit(1)

path = inputs[0]
with wave.open(str(path), "rb") as wav:
    frames = wav.getnframes()
    rate = wav.getframerate()
    ch = wav.getnchannels()
print(f"file: {path.name} ({path.stat().st_size} B), {rate} Hz, {ch} channel), {frames} frames")
print('Status: System sound is recorded ✓')
