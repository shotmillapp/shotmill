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

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PROFILE = Path(tempfile.mkdtemp(prefix="shotmill_audio_"))
os.environ["APPDATA"] = str(PROFILE)

import tkinter as tk

from shotmill.main import AUDIO_LABELS, ShotmillApp

MIC = "Test microphone"

folder = PROFILE / "Shotmill"
folder.mkdir(parents=True, exist_ok=True)
(folder / "settings.json").write_text(json.dumps({
    "audio_mode": "system",
    "mic_device": MIC,
}, ensure_ascii=False), encoding="utf-8")

app = ShotmillApp()
root = app.root
root.update()

print('sound mode:', app.audio_mode.get())
print('microphone:', app.mic_device.get())
print("Audio hint:", app.lbl_audio_hint.cget("text"))

assert app.audio_mode.get() == "both", app.audio_mode.get()
assert app.audio_display.get() == AUDIO_LABELS["both"], app.audio_display.get()
assert MIC in app.lbl_audio_hint.cget("text"), app.lbl_audio_hint.cget("text")
assert app.lbl_audio_hint.cget("style") == "CardHint.TLabel"
print("Selecting a microphone enables system audio and microphone capture")

app.audio_mode.set("none")
app._refresh_audio_hint()
root.update()
text = app.lbl_audio_hint.cget("text")
print("Audio hint with audio disabled:", text)
assert text == "Audio is disabled.", text
assert app.audio_mode.get() == "none", app.audio_mode.get()

app.audio_mode.set("system")
app.audio_display.set(AUDIO_LABELS["system"])
app._refresh_audio_hint()
root.update()
text = app.lbl_audio_hint.cget("text")
print("System audio hint with a microphone selected:", text)
assert text == f"System audio mode does not record {MIC}.", text

app.mic_device.set(MIC)
app._on_mic_picked()
root.update()
print("Audio mode:", app.audio_mode.get())
print("Audio hint:", app.lbl_audio_hint.cget("text"))
assert app.audio_mode.get() == "both", app.audio_mode.get()
assert app.lbl_audio_hint.cget("style") == "CardHint.TLabel"
print('choosing a microphone includes it in the recording ✓')

from shotmill.core.recorder import Recorder, audio_filter

rec = Recorder(region=(0, 0, 16, 16), audio_mode="none")
assert rec.audio_errors == [], rec.audio_errors


class FakeAudio:
    def __init__(self):
        self.errors = ['the microphone is occupied by another application']

    def audio_inputs(self):
        return []

rec._audio = FakeAudio()
print('phonomy:', rec.audio_errors)
assert rec.audio_errors == ['the microphone is occupied by another application'], rec.audio_errors
print('sound errors are available to the app ✓')

import wave

import numpy as np

from shotmill.core.recorder import FFMPEG

work = Path(tempfile.mkdtemp(prefix="shotmill_mix_"))
rate = 48000
seconds = 1.0
samples = int(rate * seconds)
tone = (np.sin(np.arange(samples) * 2 * np.pi * 440 / rate) * 8000).astype("<i2")

tone_path = work / "tone.wav"
with wave.open(str(tone_path), "wb") as wav:
    wav.setnchannels(1)
    wav.setsampwidth(2)
    wav.setframerate(rate)
    wav.writeframes(tone.tobytes())

silent_path = work / "silent.wav"
with wave.open(str(silent_path), "wb") as wav:
    wav.setnchannels(2)
    wav.setsampwidth(2)
    wav.setframerate(rate)
    wav.writeframes(np.zeros(samples * 2, dtype="<i2").tobytes())


def level_of(sources, count):
    out = work / "out.wav"
    cmd = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(silent_path)]
    for path in sources:
        cmd += ["-i", str(path)]
    cmd += ["-filter_complex", audio_filter(count), "-map", "[a]",
            "-c:a", "pcm_s16le", str(out)]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace")
    assert proc.returncode == 0, proc.stderr
    with wave.open(str(out), "rb") as wav:
        frames = wav.getnframes()
        channels = wav.getnchannels()
        data = np.frombuffer(wav.readframes(frames), dtype="<i2").astype(float)
    return float(np.sqrt(np.mean(data ** 2))), channels

tone_rms = float(np.sqrt(np.mean(tone.astype(float) ** 2)))
print('tone: RMS=%.1f' % tone_rms)

one_rms, one_ch = level_of([tone_path], 1)
print('microphone one: RMS=%.1f, channel=%d' % (one_rms, one_ch))
assert one_rms > tone_rms * 0.6, (one_rms, tone_rms)

two_rms, two_ch = level_of([silent_path, tone_path], 2)
print('system (silence) + microphone: RMS=%.1f, channel=%d' % (two_rms, two_ch))

assert two_rms > tone_rms * 0.6, (two_rms, tone_rms)
print('the microphone in conjunction with the system sound does not lose volume ✓')

print('STATUS: Sound ✓')
root.destroy()
