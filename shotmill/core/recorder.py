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

import queue
import subprocess
import threading
import time
from pathlib import Path
from typing import List, Optional, Tuple

from PIL import Image

from .audio import AudioRecorder
from .capture import Rect, ScreenCapture
from .ffmpeg import FFMPEG
from .process import hidden_popen, hidden_run

__all__ = ["Recorder", "hidden_popen", "FFMPEG", "audio_filter"]


# A longer gap between two frames means the computer was asleep, not slow.
MAX_FRAME_GAP = 10.0
# Frames that wait for the encoder. They cover a short delay in FFmpeg; each
# one is a full uncompressed picture.
QUEUED_FRAMES = 6


def audio_filter(count: int, seconds: float) -> str:
    """Mix the sources and end the sound no later than the video.

    Use only filters that scripts/build_ffmpeg.sh enables. The sound may be
    shorter, for example after a microphone was unplugged: the rest of the
    video is silent. ffmpeg's -shortest would cut the video instead."""
    fit = f"atrim=end={seconds:.6f}[a]"
    if count <= 1:
        return f"[1:a]aformat=channel_layouts=stereo,{fit}"
    refs = "".join(f"[{i}:a]" for i in range(1, 1 + count))

    return (f"{refs}amix=inputs={count}:duration=longest:"
            "dropout_transition=0:normalize=0,alimiter=limit=0.95:level=0,"
            + fit)


class Recorder:
    def __init__(
        self,
        region: Optional[Rect] = None,
        fps: int = 30,
        quality: int = 22,
        max_width: int = 1920,
        audio_mode: str = "system",
        mic_device: str = "",
        output_dir: Optional[Path] = None,
        prefix: str = "rec",
        overlay_png: Optional[Path] = None,
    ) -> None:
        self.region = region
        self.fps = max(5, int(fps))
        self.quality = int(quality)
        self.max_width = int(max_width)
        self.audio_mode = audio_mode
        self.mic_device = mic_device
        self.output_dir = Path(output_dir) if output_dir else Path.cwd()
        self.prefix = prefix
        self.overlay_png = overlay_png

        self._capture = ScreenCapture()
        self._audio: Optional[AudioRecorder] = None
        self._proc: Optional[subprocess.Popen] = None
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._writer: Optional[threading.Thread] = None
        # A picture and how many frames of the video it fills; None at the end.
        self._queue: "queue.Queue[Optional[Tuple[Image.Image, int]]]" = queue.Queue(
            maxsize=QUEUED_FRAMES)
        self._write_failed = threading.Event()
        self._paused = threading.Event()
        self._lock = threading.Lock()

        self._pause_lock = threading.Lock()
        self._paused_total = 0.0
        self._pause_started: Optional[float] = None

        self.temp_dir: Optional[Path] = None
        self.video_path: Optional[Path] = None
        self.result_path: Optional[Path] = None
        self.error: Optional[str] = None
        self.frames = 0
        self.started_at = 0.0

        self._stamp = ""

    @staticmethod
    def _unique_temp_dir(base: Path) -> Path:
        candidate = base.with_name(base.name + "_tmp")
        index = 1
        while candidate.exists():
            candidate = base.with_name(f"{base.name}_tmp{index}")
            index += 1
        return candidate

    def start(self) -> None:
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self._stamp = time.strftime("%Y%m%d-%H%M%S")
        base = self.output_dir / f"{self.prefix}_{self._stamp}"
        self.temp_dir = self._unique_temp_dir(base)
        self.temp_dir.mkdir(parents=True, exist_ok=True)
        self.video_path = self.temp_dir / "video.mp4"

        width, height = self._target_size()
        cmd = [
            FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{width}x{height}", "-r", str(self.fps),
            "-i", "-", "-an",
            *self._video_args(),
            str(self.video_path),
        ]
        self._proc = hidden_popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE
        )
        self._stop.clear()

        if self.audio_mode != "none":
            self._audio = AudioRecorder(self.audio_mode, self.mic_device, self.temp_dir)
            self._audio.start()

        # After the audio devices are found, which can take a while.
        self.started_at = time.time()
        self._writer = threading.Thread(target=self._write_frames,
                                        name="recorder-writer", daemon=True)
        self._writer.start()
        self._thread = threading.Thread(target=self._loop, name="recorder", daemon=True)
        self._thread.start()

    def _video_args(self) -> List[str]:
        return ["-c:v", "libx264", "-preset", "veryfast",
                "-crf", str(self.quality), "-pix_fmt", "yuv420p"]

    def _target_size(self) -> Tuple[int, int]:
        left, top, width, height = self.region or self._capture.virtual_geometry()
        if self.max_width and width > self.max_width:
            scale = self.max_width / float(width)
            width = int(round(width * scale))
            height = int(round(height * scale))
        return max(2, width - width % 2), max(2, height - height % 2)

    def _loop(self) -> None:
        """Capture the screen. _write_frames() sends the pictures to FFmpeg, so
        the next capture does not wait for the encoder."""
        frame_index = 0
        previous: Optional[Image.Image] = None
        try:
            while not self._stop.is_set():
                if self._paused.is_set():
                    time.sleep(0.02)
                    continue

                # Take the newest image and do not wait for the next one: the
                # wait can end after the time for this frame.
                img = self._capture.grab(self.region, dxgi_timeout_ms=0,
                                         with_cursor=True,
                                         reuse_last_frame=True)
                # The file plays at a constant fps. When a capture took longer
                # than one frame, repeat the previous frame for the time that
                # passed; otherwise the video would play too fast.
                missed = self._frames_due() - frame_index - 1
                if missed > MAX_FRAME_GAP * self.fps:
                    with self._pause_lock:
                        self._paused_total += missed / float(self.fps)
                    missed = 0
                if missed > 0:
                    if not self._put((previous or img, missed)):
                        break
                    frame_index += missed
                if not self._put((img, 1)):
                    break
                frame_index += 1
                previous = img

                deadline = (self.started_at + self.paused_seconds
                            + frame_index / float(self.fps))
                delay = deadline - time.time()
                if delay > 0:
                    time.sleep(delay)
        except Exception as exc:
            self.error = str(exc)
        finally:
            self._put(None)

    def _put(self, item: Optional[Tuple[Image.Image, int]]) -> bool:
        """Queue a picture. False once FFmpeg no longer takes frames."""
        while not self._write_failed.is_set():
            try:
                self._queue.put(item, timeout=0.1)
                return True
            except queue.Full:
                continue
        return False

    def _write_frames(self) -> None:
        size = self._target_size()
        try:
            while True:
                item = self._queue.get()
                if item is None:
                    return
                img, count = item
                if img.size != size:
                    img = img.resize(size, Image.BILINEAR)
                payload = img.tobytes()
                for _ in range(count):
                    if not self._write(payload):
                        return
                    self.frames += 1
        except Exception as exc:
            self.error = str(exc)
        finally:
            self._write_failed.set()
            self._close_stdin()

    def _frames_due(self) -> int:
        """How many frames the video should have by now."""
        return int(self.active_elapsed * self.fps) + 1

    def _write(self, payload: bytes) -> bool:
        with self._lock:
            if self._proc and self._proc.stdin:
                try:
                    self._proc.stdin.write(payload)
                    return True
                except (OSError, ValueError):
                    self._stop.set()
        return False

    def pause(self) -> None:
        with self._pause_lock:
            if self._paused.is_set():
                return
            self._paused.set()
            self._pause_started = time.time()
        if self._audio:
            self._audio.set_paused(True)

    def resume(self) -> None:
        with self._pause_lock:
            if not self._paused.is_set():
                return
            if self._pause_started is not None:
                self._paused_total += time.time() - self._pause_started
                self._pause_started = None
            self._paused.clear()
        if self._audio:
            self._audio.set_paused(False)

    @property
    def paused(self) -> bool:
        return self._paused.is_set()

    @property
    def paused_seconds(self) -> float:
        with self._pause_lock:
            total = self._paused_total
            if self._paused.is_set() and self._pause_started is not None:
                total += time.time() - self._pause_started
            return total

    @property
    def active_elapsed(self) -> float:
        if not self.started_at:
            return 0.0
        return max(0.0, time.time() - self.started_at - self.paused_seconds)

    @property
    def audio_errors(self) -> List[str]:
        return list(self._audio.errors) if self._audio else []

    @property
    def capturing(self) -> bool:
        """False once the capture ended, also after an error."""
        return bool(self._thread and self._thread.is_alive())

    def _finish_video(self) -> None:
        self._stop.set()
        if not self._join_threads(10.0):
            self._close_stdin()

        self._wait_ffmpeg()

    def stop(self) -> Path:
        self._finish_video()

        if self._audio:
            self._audio.stop()

        try:
            return self._finalize()
        finally:
            try:
                self._capture.close()
            except Exception:
                pass

    def abort(self) -> Optional[Path]:
        self._stop.set()
        self._join_threads(5.0)
        self._close_stdin()
        if self._proc:
            try:
                self._proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                try:
                    self._proc.kill()
                    self._proc.wait(timeout=5)
                except Exception:
                    pass
            except Exception:
                pass
        if self._audio:
            try:
                self._audio.stop()
            except Exception:
                pass
        saved: Optional[Path] = None
        stamp = self._stamp or time.strftime("%Y%m%d-%H%M%S")
        if self.video_path and self.video_path.exists():
            saved = self.output_dir / f"{self.prefix}_{stamp}_video.mp4"
            try:
                self.video_path.replace(saved)
                self.result_path = saved
            except Exception as exc:
                self.error = f"failed to save the interrupted recording: {exc}"
                saved = None
        self._cleanup()
        try:
            self._capture.close()
        except Exception:
            pass
        return saved

    def _join_threads(self, timeout: float) -> bool:
        """Wait until the captured frames are written. False on a timeout."""
        deadline = time.monotonic() + timeout
        for thread in (self._thread, self._writer):
            if thread:
                thread.join(timeout=max(0.0, deadline - time.monotonic()))
                if thread.is_alive():
                    return False
        return True

    def _close_stdin(self) -> None:
        try:
            if self._proc and self._proc.stdin and not self._proc.stdin.closed:
                self._proc.stdin.close()
        except Exception:
            pass

    def _wait_ffmpeg(self, timeout: float = 60.0) -> None:
        proc = self._proc
        if proc is None:
            return
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                proc.kill()
                proc.wait(timeout=5)
            except Exception:
                pass
            self.error = self.error or "FFmpeg did not exit in time"
        except Exception as exc:
            self.error = self.error or str(exc)
        err = ""
        try:
            if proc.stderr:
                err = proc.stderr.read().decode("utf-8", "ignore")
        except Exception:
            pass
        if proc.returncode not in (0, None) and err.strip():
            self.error = err.strip()[:500]

    def _finalize(self) -> Path:
        assert self.temp_dir is not None
        stamp = self._stamp or time.strftime("%Y%m%d-%H%M%S")
        out = self.output_dir / f"{self.prefix}_{stamp}.mp4"
        if not self.video_path or not self.video_path.exists():
            self.error = self.error or 'video file not created'
            self._cleanup()
            return out

        audio_inputs: List[Path] = self._audio.audio_inputs() if self._audio else []
        overlay = self.overlay_png
        has_overlay = bool(overlay and Path(overlay).exists())

        cmd = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
               "-i", str(self.video_path)]
        for path in audio_inputs:
            cmd += ["-i", str(path)]
        if has_overlay:
            cmd += ["-i", str(overlay)]
        overlay_index = 1 + len(audio_inputs)

        chains = []
        if has_overlay:
            chains.append(f"[0:v][{overlay_index}:v]overlay=0:0:format=auto[v]")
            video_map = "[v]"
        else:
            video_map = "0:v"
        if audio_inputs:
            chains.append(audio_filter(len(audio_inputs),
                                       self.frames / float(self.fps)))
            audio_map = "[a]"
        else:
            audio_map = ""
        if chains:
            cmd += ["-filter_complex", ";".join(chains)]

        cmd += ["-map", video_map]
        if audio_map:
            cmd += ["-map", audio_map]
        if has_overlay:
            cmd += ["-c:v", "libx264", "-preset", "veryfast",
                    "-crf", str(self.quality), "-pix_fmt", "yuv420p"]
        else:
            cmd += ["-c:v", "copy"]
        if audio_map:
            cmd += ["-c:a", "aac", "-b:a", "160k"]
        cmd.append(str(out))

        error = ""
        try:
            proc = hidden_run(cmd, stdout=subprocess.DEVNULL,
                              stderr=subprocess.PIPE, timeout=300)
            if proc.returncode != 0:
                error = proc.stderr.decode("utf-8", "ignore").strip()[:500]
        except Exception as exc:
            error = str(exc)

        if error:
            self.error = self.error or error
            fallback = self.output_dir / f"{self.prefix}_{stamp}_video.mp4"
            try:
                self.video_path.replace(fallback)
                self.result_path = fallback
            except Exception as exc:
                self.error = f"{self.error}; could not save recording: {exc}"
            self._cleanup()
            return fallback

        self.result_path = out
        self._cleanup()
        return out

    def _cleanup(self) -> None:
        try:
            if self.temp_dir and self.temp_dir.exists():
                for item in self.temp_dir.iterdir():
                    try:
                        item.unlink()
                    except Exception:
                        pass
                self.temp_dir.rmdir()
        except Exception:
            pass
