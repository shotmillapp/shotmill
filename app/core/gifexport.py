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

import subprocess
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional, Tuple

from PIL import Image

from .capture import ScreenCapture
from .process import hidden_popen, hidden_run, patch_imageio_ffmpeg

Rect = Tuple[int, int, int, int]

GIF_COLORS = 128

PALETTE_SOURCE_WIDTH = 320

PALETTE_SEED_FRAMES = 12
PALETTE_SEED_SECONDS = 1.5
PALETTE_SEED_MAX_PIXELS = 30_000_000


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


class _FfmpegWriter:
    def __init__(self, path: Path, width: int, height: int, fps: int) -> None:
        self.path = path
        self.width = width
        self.height = height
        self.fps = fps
        self._proc = None
        self._errfile = None
        self._palette_dir = None
        self._seed = []
        self._last_seed = None
        self._seed_started = time.time()
        self._seed_pixels = 0
        self.count = 0
        self.last_frame = None

        self.pixels_per_frame = 0

    def _palette_file(self, frames) -> Path:
        small_w = max(2, min(PALETTE_SOURCE_WIDTH, self.width))
        small_h = max(2, small_w * self.height // max(1, self.width))
        merged = Image.new("RGB", (small_w * len(frames), small_h))
        for index, frame in enumerate(frames):
            merged.paste(frame.resize((small_w, small_h), Image.BILINEAR),
                         (index * small_w, 0))
        pal = merged.quantize(colors=GIF_COLORS, method=Image.MEDIANCUT)
        colors = list(pal.getpalette() or [])
        colors = colors[: GIF_COLORS * 3]

        while len(colors) < GIF_COLORS * 3:
            colors.append(0)
        sheet = Image.new("RGB", (16, 16), (0, 0, 0))
        for index in range(GIF_COLORS):
            sheet.putpixel((index % 16, index // 16),
                           tuple(colors[index * 3: index * 3 + 3]))
        self._palette_dir = Path(tempfile.mkdtemp(prefix="shotmill_pal_"))
        target = self._palette_dir / "palette.png"
        sheet.save(target)
        return target

    def _start(self) -> None:
        import imageio_ffmpeg

        patch_imageio_ffmpeg()
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        palette = self._palette_file(self._seed)

        self._errfile = tempfile.TemporaryFile()
        self._proc = hidden_popen(
            [exe, "-y", "-loglevel", "error", "-f", "rawvideo",
             "-pix_fmt", "rgb24", "-s", f"{self.width}x{self.height}",
             "-r", str(self.fps), "-i", "-", "-i", str(palette),
             "-filter_complex",
             "[0:v][1:v]paletteuse=dither=bayer:bayer_scale=3:diff_mode=rectangle",
             "-loop", "0", str(self.path)],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=self._errfile)

        try:
            from .process import lower_priority

            lower_priority(self._proc.pid)
        except Exception:
            pass
        seed, self._seed = self._seed, []
        self._seed_pixels = 0
        for frame in seed:
            self._send(frame)

    def _send(self, image: Image.Image) -> None:
        try:
            self._proc.stdin.write(image.tobytes())
        except (BrokenPipeError, OSError) as exc:
            raise RuntimeError(f"FFmpeg stopped during recording: {exc}") from exc
        self.count += 1
        self.last_frame = image

    def write(self, image: Image.Image) -> None:
        if image.mode != "RGB":
            image = image.convert("RGB")
        if self._proc is None:
            self._seed.append(image)
            self._last_seed = image
            self._seed_pixels += self.width * self.height
            if (len(self._seed) >= PALETTE_SEED_FRAMES
                    or time.time() - self._seed_started >= PALETTE_SEED_SECONDS
                    or self._seed_pixels >= PALETTE_SEED_MAX_PIXELS):
                self._start()
            return
        self._send(image)

    def close(self, elapsed: float) -> None:
        if self._proc is None:
            if self._seed:
                self._start()
        if self._proc is None:
            return
        try:
            self._proc.stdin.close()
        except Exception:
            pass

        try:
            code = self._proc.wait(timeout=120)
        except Exception:
            try:
                self._proc.kill()
                code = self._proc.wait(timeout=5)
            except Exception:
                code = -1
        err = ""
        try:
            self._errfile.seek(0)
            err = self._errfile.read().decode("utf-8", "replace")
        except Exception:
            pass
        self._cleanup()
        if code != 0:
            raise RuntimeError(f"ffmpeg didn\'t record GIF: {err.strip()[:200]}")

    def _cleanup(self) -> None:
        try:
            if self._errfile is not None:
                self._errfile.close()
        except Exception:
            pass
        self._errfile = None
        if self._palette_dir is not None:
            import shutil

            try:
                shutil.rmtree(self._palette_dir, ignore_errors=True)
            except Exception:
                pass
            self._palette_dir = None

    def abort(self) -> None:
        if self._proc is not None:
            try:
                self._proc.stdin.close()
            except Exception:
                pass
            try:
                self._proc.kill()
                self._proc.wait(timeout=5)
            except Exception:
                pass
        self._cleanup()
        self._seed = []
        try:
            if self.path.exists():
                self.path.unlink()
        except Exception:
            pass


class _PillowWriter:
    def __init__(self, path: Path, width: int, height: int, fps: int) -> None:
        self.path = path
        self.fps = fps
        self.pixels_per_frame = width * height
        self.count = 0
        self.last_frame = None
        self.frames = []

    def write(self, image: Image.Image) -> None:
        self.frames.append(image.quantize(colors=GIF_COLORS, method=Image.FASTOCTREE))
        self.count += 1
        self.last_frame = image

    def close(self, elapsed: float) -> None:
        if not self.frames:
            raise RuntimeError('No frames captured')

        duration = int(1000 * elapsed / len(self.frames))
        duration = max(20, min(duration, int(1000 / self.fps)))
        self.frames[0].save(self.path, save_all=True, append_images=self.frames[1:],
                            duration=duration, loop=0, optimize=True)

    def abort(self) -> None:
        self.frames = []

_FFMPEG_GIF_OK: Optional[bool] = None


def ffmpeg_gif_available() -> bool:
    global _FFMPEG_GIF_OK
    if _FFMPEG_GIF_OK is None:
        _FFMPEG_GIF_OK = False
        try:
            import imageio_ffmpeg

            patch_imageio_ffmpeg()
            exe = imageio_ffmpeg.get_ffmpeg_exe()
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
    max_pixels: int = 400_000_000,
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

    cap = ScreenCapture()
    writer = None
    pixels = 0
    started = time.time()
    next_at = started

    deadline = started + seconds if (seconds and seconds > 0) else None
    try:
        if ffmpeg_gif_available():
            writer = _FfmpegWriter(path, width, height, fps)
        else:
            writer = _PillowWriter(path, width, height, fps)
        count = 0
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
            img = cap.grab(region, dxgi_timeout_ms=15, with_cursor=True)
            if img is None:
                break
            if img.width != width or img.height != height:
                img = img.resize((width, height), Image.BILINEAR)
            writer.write(img)
            count += 1
            pixels += writer.pixels_per_frame
            if on_progress:
                on_progress(writer.count, total_frames)

            if writer.count >= max_frames or pixels >= max_pixels:
                if on_limit:
                    if writer.count >= max_frames:
                        reason = f"recording limit reached ({writer.count // fps} s)"
                    else:
                        reason = "the frame buffer exceeded available memory"
                    on_limit(reason)
                break

            next_at += 1.0 / fps
            delay = next_at - time.time()
            if delay > 0:
                time.sleep(delay)
    except Exception:
        if writer is not None:
            try:
                writer.abort()
            except Exception:
                pass
        raise
    finally:
        cap.close()

    if control is not None and control.cancelled:
        try:
            writer.abort()
        except Exception:
            pass
        return None
    if not count:
        try:
            writer.abort()
        except Exception:
            pass
        return None

    active = time.time() - started - (control.paused_seconds if control else 0.0)
    try:
        writer.close(active)
    except Exception:
        try:
            writer.abort()
        except Exception:
            pass
        raise
    return path
