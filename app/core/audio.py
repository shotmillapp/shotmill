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

from __future__ import annotations

import threading
import wave
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np

try:
    import soundcard as sc
except Exception:
    sc = None

RATE = 48000


def list_microphones() -> List[str]:
    if sc is None:
        return []
    names = []
    try:
        for dev in sc.all_microphones(include_loopback=False):
            names.append(dev.name)
    except Exception:
        pass
    return names


def list_system_outputs() -> List[str]:
    if sc is None:
        return []
    names = []
    try:
        for dev in sc.all_microphones(include_loopback=True):
            if getattr(dev, "isloopback", False):
                names.append(dev.name)
    except Exception:
        pass
    return names


def _find_loopback(preferred: str = ""):
    devices = [d for d in sc.all_microphones(include_loopback=True)
               if getattr(d, "isloopback", False)]
    if not devices:
        return None, 'output device for recording system sound not found'
    if preferred:
        for dev in devices:
            if dev.name == preferred:
                return dev, ""

    try:
        speaker = sc.default_speaker()
        for dev in devices:
            if dev.name == getattr(speaker, "name", ""):
                return dev, ""
    except Exception:
        pass
    return devices[0], ""


def _find_microphone(preferred: str = ""):
    devices = list(sc.all_microphones(include_loopback=False))
    if not devices:
        return None, 'no microphone found'
    if preferred:
        for dev in devices:
            if dev.name == preferred:
                return dev, ""
        return None, f"microphone {preferred!r} not found. Connect it or select another device."
    try:
        return sc.default_microphone(), ""
    except Exception:
        return devices[0], ""


class _Source(threading.Thread):
    def __init__(self, device, path: Path, channels: int = 2, rate: int = RATE) -> None:
        super().__init__(daemon=True)
        self.device = device
        self.path = path
        self.channels = channels
        self.rate = rate
        self._stop = threading.Event()
        self._paused = threading.Event()
        self.error: Optional[str] = None
        self.frames = 0

    def run(self) -> None:
        try:
            with self.device.recorder(samplerate=self.rate, channels=self.channels) as rec:
                with wave.open(str(self.path), "wb") as wav:
                    wav.setnchannels(self.channels)
                    wav.setsampwidth(2)
                    wav.setframerate(self.rate)
                    while not self._stop.is_set():
                        block = rec.record(numframes=self.rate // 20)
                        if block is None or len(block) == 0:
                            continue
                        if self._paused.is_set():
                            continue
                        data = np.asarray(block, dtype=np.float32)
                        if data.ndim == 1:
                            data = data[:, None]
                        if data.shape[1] < self.channels:
                            data = np.repeat(data[:, :1], self.channels, axis=1)
                        elif data.shape[1] > self.channels:
                            data = data[:, : self.channels]
                        pcm = np.clip(data, -1.0, 1.0)
                        pcm = (pcm * 32767.0).astype("<i2")
                        wav.writeframes(pcm.tobytes())
                        self.frames += len(pcm)
        except Exception as exc:
            self.error = str(exc)

    def stop(self) -> None:
        self._stop.set()

    def set_paused(self, paused: bool) -> None:
        if paused:
            self._paused.set()
        else:
            self._paused.clear()


class AudioRecorder:
    def __init__(self, mode: str = "system", mic_device: str = "", work_dir: Optional[Path] = None):
        self.mode = mode
        self.mic_device = mic_device
        self.work_dir = Path(work_dir) if work_dir else Path.cwd()
        self.sources: List[_Source] = []
        self.paths: dict = {}
        self.errors: List[str] = []

    def start(self) -> None:
        if self.mode == "none" or sc is None:
            return
        self.work_dir.mkdir(parents=True, exist_ok=True)

        if self.mode in ("system", "both"):
            dev, error = _find_loopback()
            if dev is None:
                self.errors.append(error or 'no output device found')
            else:
                path = self.work_dir / "system.wav"
                src = _Source(dev, path, channels=2)
                src.start()
                self.sources.append(src)
                self.paths["system"] = path

        if self.mode in ("mic", "both"):
            dev, error = _find_microphone(self.mic_device)
            if dev is None:
                self.errors.append(error or 'no microphone found')
            else:
                path = self.work_dir / "mic.wav"
                src = _Source(dev, path, channels=1)
                src.start()
                self.sources.append(src)
                self.paths["mic"] = path

    def stop(self) -> None:
        for src in self.sources:
            src.stop()
        for src in self.sources:
            src.join(timeout=3.0)
        for src in self.sources:
            if src.error:
                self.errors.append(f"{src.device.name}: {src.error}")
            elif src.is_alive():
                self.errors.append(f"{src.device.name}: sound recording is not complete")
        self.sources = []

    def set_paused(self, paused: bool) -> None:
        for src in self.sources:
            src.set_paused(paused)

    def audio_inputs(self) -> List[Path]:
        return [p for p in self.paths.values() if p.exists() and p.stat().st_size > 44]
