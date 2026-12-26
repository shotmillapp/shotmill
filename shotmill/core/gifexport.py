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

import os
import subprocess
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Callable, List, Optional, Tuple

from PIL import Image

from .capture import ScreenCapture
from .ffmpeg import FFMPEG
from .process import hidden_popen, hidden_run, lower_priority
from .recorder import Recorder

Rect = Tuple[int, int, int, int]

# Only for the Pillow fallback; FFmpeg uses a full palette.
GIF_COLORS = 128

# How many frames of the recording the palette is made from.
PALETTE_FRAMES = 100
# Larger frames are read with fewer pixels, which keep their exact colors.
PALETTE_MAX_PIXELS = 600_000
# Up to this size the temporary video keeps the color of every pixel.
FULL_COLOR_MAX_PIXELS = 2560 * 1440
# FFmpeg encodes a GIF on one core, so a long one is encoded in parts.
MAX_PARTS = 6
MIN_PART_FRAMES = 30
PILLOW_MAX_PIXELS = 400_000_000


class _Cancelled(Exception):
    pass


class GifControl:
    def __init__(self) -> None:
        self._stop = threading.Event()
        self._paused = threading.Event()
        self._cancelled = threading.Event()

        self._pause_lock = threading.Lock()
        self._paused_total = 0.0
        self._pause_started: Optional[float] = None

    def stop(self) -> None:
        self._finish_pause()
        self._stop.set()

    def cancel(self) -> None:
        self._finish_pause()
        self._stop.set()
        self._cancelled.set()

    def _finish_pause(self) -> None:
        with self._pause_lock:
            if self._paused.is_set():
                if self._pause_started is not None:
                    self._paused_total += time.time() - self._pause_started
                    self._pause_started = None
                self._paused.clear()

    def pause(self) -> None:
        with self._pause_lock:
            if self._paused.is_set():
                return
            self._paused.set()
            self._pause_started = time.time()

    def resume(self) -> None:
        with self._pause_lock:
            if not self._paused.is_set():
                return
            if self._pause_started is not None:
                self._paused_total += time.time() - self._pause_started
                self._pause_started = None
            self._paused.clear()

    @property
    def stopped(self) -> bool:
        return self._stop.is_set()

    @property
    def cancelled(self) -> bool:
        return self._cancelled.is_set()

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


class _TempVideo(Recorder):
    """The screen as an almost lossless video, the source of the GIF.

    The palette must cover the whole recording, and a large GIF takes longer
    to encode than to record, so the GIF is made afterwards."""

    def __init__(self, region: Rect, fps: int, size: Tuple[int, int],
                 output_dir: Path, prefix: str) -> None:
        super().__init__(region=region, fps=fps, audio_mode="none",
                         output_dir=output_dir, prefix=prefix)
        self.fps = fps
        self.size = size

    def _target_size(self) -> Tuple[int, int]:
        return self.size

    def _video_args(self) -> List[str]:
        # H.264 keeps the color of 2x2 pixels as one value, which blurs small
        # colored text. At twice the size every pixel keeps its own color.
        width, height = self.size
        if width * height <= FULL_COLOR_MAX_PIXELS:
            width, height = width * 2, height * 2
        else:
            width, height = width + width % 2, height + height % 2
        return ["-vf", f"scale={width}:{height}:flags=neighbor,format=yuv420p",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "6",
                "-g", str(self.fps * 2)]

    def finish(self) -> Path:
        self._finish_video()
        self._capture.close()
        if self.error or self.video_path is None or not self.video_path.exists():
            raise RuntimeError("FFmpeg stopped during recording: "
                               f"{self.error or 'no video'}")
        return self.video_path

    def discard(self) -> None:
        self._finish_video()
        self._capture.close()
        self._cleanup()


def _run_all(commands: List[List[str]], control: Optional[GifControl]) -> None:
    """Run FFmpeg commands at the same time. Raise on an error or a cancel."""
    running = []
    try:
        for command in commands:
            errors = tempfile.TemporaryFile()
            running.append((hidden_popen(
                command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=errors), errors))
            try:
                lower_priority(running[-1][0].pid)
            except Exception:
                pass
        while any(proc.poll() is None for proc, _ in running):
            if control is not None and control.cancelled:
                raise _Cancelled()
            time.sleep(0.02)
        for proc, errors in running:
            if proc.returncode != 0:
                errors.seek(0)
                text = errors.read().decode("utf-8", "replace").strip()
                raise RuntimeError(f"FFmpeg could not write the GIF: {text[:200]}")
    finally:
        for proc, errors in running:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)
            errors.close()


def palette_command(video: Path, palette: Path, size: Tuple[int, int],
                    frames: int) -> List[str]:
    step = max(1, frames // PALETTE_FRAMES)
    width, height = size
    while width * height > PALETTE_MAX_PIXELS:
        width, height = width // 2, height // 2
    return [FFMPEG, "-y", "-loglevel", "error", "-i", str(video), "-vf",
            f"select=not(mod(n\\,{step})),scale={width}:{height}:flags=neighbor,"
            "palettegen", "-frames:v", "1", str(palette)]


def gif_command(video: Path, palette: Path, target: Path, size: Tuple[int, int],
                fps: int, first: int, count: int) -> List[str]:
    """Write count frames of the video, from the frame first, to a GIF."""
    seek = ["-ss", f"{(first - 0.5) / fps:.6f}"] if first else []
    return [FFMPEG, "-y", "-loglevel", "error", *seek, "-i", str(video),
            "-i", str(palette), "-filter_complex",
            f"[0:v]setpts=N/{fps}/TB,scale={size[0]}:{size[1]}:flags=neighbor[v];"
            "[v][1:v]paletteuse=dither=bayer:bayer_scale=3:diff_mode=rectangle",
            "-frames:v", str(count), "-r", str(fps), "-loop", "0", str(target)]


def join_gifs(parts: List[Path], target: Path) -> None:
    """Join GIFs of one size and one global palette, as gif_command writes them."""
    head = b""
    with open(target, "wb") as out:
        for part in parts:
            data = part.read_bytes()
            # Header and screen description, the palette, the loop extension.
            size = 13 + (3 << ((data[10] & 7) + 1) if data[10] & 0x80 else 0)
            if data[size:size + 2] == b"\x21\xff":
                size += 19
            if data[-1:] != b"\x3b" or (head and data[:size] != head):
                raise RuntimeError("the parts of the GIF do not match")
            out.write(data[len(head):-1])
            head = data[:size]
        out.write(b"\x3b")


def _convert(video: Path, target: Path, size: Tuple[int, int], fps: int,
             frames: int, control: Optional[GifControl]) -> None:
    folder = video.parent
    palette = folder / "palette.png"
    _run_all([palette_command(video, palette, size, frames)], control)
    count = max(1, min(MAX_PARTS, (os.cpu_count() or 2) // 2,
                       frames // MIN_PART_FRAMES))
    edges = [frames * index // count for index in range(count + 1)]
    parts = [folder / f"part{index}.gif" for index in range(count)]
    _run_all([gif_command(video, palette, part, size, fps, first, last - first)
              for part, first, last in zip(parts, edges, edges[1:])], control)
    joined = folder / "joined.gif"
    join_gifs(parts, joined)
    joined.replace(target)


class _PillowWriter:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.frames = []

    def write(self, image: Image.Image) -> None:
        self.frames.append(image.quantize(colors=GIF_COLORS, method=Image.FASTOCTREE))

    def close(self, elapsed: float) -> None:
        if not self.frames:
            raise RuntimeError('No frames captured')

        duration = max(20, int(1000 * elapsed / len(self.frames)))
        self.frames[0].save(self.path, save_all=True, append_images=self.frames[1:],
                            duration=duration, loop=0, optimize=True)


_FFMPEG_GIF_OK: Optional[bool] = None


def ffmpeg_gif_available() -> bool:
    global _FFMPEG_GIF_OK
    if _FFMPEG_GIF_OK is None:
        _FFMPEG_GIF_OK = False
        try:
            exe = FFMPEG
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "probe.gif"
                vf = ("split[a][b];[a]palettegen=max_colors=16[p];[b][p]paletteuse")
                cmd = [exe, "-y", "-loglevel", "error", "-f", "rawvideo",
                       "-pix_fmt", "rgb24", "-s", "16x16", "-r", "2", "-i", "-",
                       "-vf", vf, "-loop", "0", str(out)]
                proc = hidden_run(cmd, input=b"\x00" * 1536,
                                  stdout=subprocess.DEVNULL,
                                  stderr=subprocess.PIPE, timeout=30)
                _FFMPEG_GIF_OK = proc.returncode == 0 and out.exists()
        except Exception:
            _FFMPEG_GIF_OK = False
    return _FFMPEG_GIF_OK


def record_gif(
    region: Rect,
    output_dir: str,
    prefix: str = "gif",
    seconds: float = 0.0,
    fps: int = 10,
    max_width: int = 0,
    on_progress: Optional[Callable[[int, int], None]] = None,
    control: Optional[GifControl] = None,
    on_limit: Optional[Callable[[str], None]] = None,
    max_frames: int = 1800,
    max_pixels: int = 1800 * 1920 * 1080,
    on_saving: Optional[Callable[[], None]] = None,
) -> Optional[Path]:
    fps = max(1, min(30, int(fps)))

    total_frames = max(1, int(seconds * fps)) if (seconds and seconds > 0) else 0

    width, height = int(region[2]), int(region[3])
    if max_width and width > max_width:
        ratio = max_width / width
        width = int(max_width)
        height = max(1, int(height * ratio))

    folder = Path(output_dir)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = folder / f"{prefix}_{stamp}.gif"

    if ffmpeg_gif_available():
        return _record_with_ffmpeg(region, path, prefix, seconds, fps,
                                   (width, height), total_frames, on_progress,
                                   control, on_limit, max_frames, max_pixels,
                                   on_saving)
    return _record_with_pillow(region, path, seconds, fps, (width, height),
                               total_frames, on_progress, control, on_limit,
                               max_frames, on_saving)


def _record_with_ffmpeg(region, path, prefix, seconds, fps, size, total_frames,
                        on_progress, control, on_limit, max_frames, max_pixels,
                        on_saving) -> Optional[Path]:
    video = _TempVideo(region, fps, size, path.parent, prefix)
    max_frames = max(1, min(max_frames, max_pixels // (size[0] * size[1])))
    try:
        video.start()
        while video.capturing:
            if control is not None:
                if control.stopped:
                    break
                if control.paused != video.paused:
                    video.pause() if control.paused else video.resume()
            if seconds and seconds > 0 and video.active_elapsed >= seconds:
                break
            if video.frames >= max_frames:
                if on_limit:
                    on_limit(f"recording limit reached ({max_frames // fps} s)")
                break
            if on_progress:
                done = video.frames
                on_progress(min(done, total_frames) if total_frames else done,
                            total_frames)
            time.sleep(0.02)
        source = video.finish()
        if control is not None and control.cancelled:
            return None
        if on_saving:
            on_saving()
        frames = min(video.frames, total_frames or max_frames, max_frames)
        if not frames:
            return None
        _convert(source, path, size, fps, frames, control)
        return path
    except _Cancelled:
        return None
    finally:
        video.discard()


def _record_with_pillow(region, path, seconds, fps, size, total_frames,
                        on_progress, control, on_limit, max_frames,
                        on_saving) -> Optional[Path]:
    """Used when FFmpeg can't write a GIF. All frames stay in memory."""
    width, height = size
    max_frames = max(1, min(max_frames, PILLOW_MAX_PIXELS // (width * height)))
    cap = ScreenCapture()
    writer = _PillowWriter(path)
    started = time.time()
    next_at = started

    deadline = started + seconds if (seconds and seconds > 0) else None
    try:
        was_paused = False
        while True:
            if control is not None:
                if control.stopped:
                    break
                if control.paused:
                    was_paused = True
                    time.sleep(0.02)
                    continue
            if was_paused:
                next_at = time.time()
                was_paused = False

            active = time.time() - started - (control.paused_seconds if control else 0.0)
            if deadline is not None and active >= seconds:
                break
            img = cap.grab(region, dxgi_timeout_ms=15, with_cursor=True,
                           reuse_last_frame=True)
            if img is None:
                break
            if img.width != width or img.height != height:
                img = img.resize((width, height), Image.BILINEAR)
            writer.write(img)
            if on_progress:
                on_progress(len(writer.frames), total_frames)

            if len(writer.frames) >= max_frames:
                if on_limit:
                    on_limit(f"recording limit reached ({max_frames // fps} s)")
                break

            next_at += 1.0 / fps
            delay = next_at - time.time()
            if delay > 0:
                time.sleep(delay)
    finally:
        cap.close()

    if (control is not None and control.cancelled) or not writer.frames:
        return None
    if on_saving:
        on_saving()
    writer.close(time.time() - started
                 - (control.paused_seconds if control else 0.0))
    return path
