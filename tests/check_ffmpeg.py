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

"""Run every FFmpeg pipeline Shotmill and its tests use against one binary.

Usage: python tests/check_ffmpeg.py [path\\to\\ffmpeg.exe]
Without an argument the binary Shotmill would use is checked.
"""

import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from shotmill.core import gifexport  # noqa: E402
from shotmill.core.recorder import audio_filter  # noqa: E402

W, H, FPS, FRAMES = 320, 180, 30, 45
SECONDS = FRAMES / FPS


def run(exe, args, stdin=None):
    proc = subprocess.run([exe, "-y", "-hide_banner", "-loglevel", "error", *args],
                          input=stdin, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.decode("utf-8", "replace").strip())


def write_wav(path, freq, seconds=1.5, rate=48000, channels=2):
    t = np.arange(int(rate * seconds)) / rate
    tone = (np.sin(2 * np.pi * freq * t) * 8000).astype(np.int16)
    pcm = np.repeat(tone[:, None], channels, axis=1)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(pcm.tobytes())


def frames_rgb():
    out = bytearray()
    for i in range(FRAMES):
        frame = np.zeros((H, W, 3), dtype=np.uint8)
        frame[:, : (i * W) // FRAMES] = (40, 200, 160)
        out += frame.tobytes()
    return bytes(out)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    if len(sys.argv) > 1:
        exe = str(Path(sys.argv[1]).resolve())
    else:
        from shotmill.core.recorder import FFMPEG
        exe = FFMPEG
    print("ffmpeg:", exe)
    work = Path(tempfile.mkdtemp(prefix="shotmill_ffcheck_"))
    raw = frames_rgb()
    video = work / "video.mp4"
    overlay = work / "overlay.png"
    Image.new("RGBA", (W, H), (255, 0, 0, 0)).save(overlay)
    sys_wav, mic_wav = work / "system.wav", work / "mic.wav"
    write_wav(sys_wav, 440)
    write_wav(mic_wav, 660, channels=1)
    palette = work / "palette.png"
    Image.new("P", (16, 16)).save(palette)

    def gif_from_video() -> None:
        size, source, colors = (W, H), work / "temp.mp4", work / "colors.png"
        temp = gifexport._TempVideo((0, 0, W, H), FPS, size, work, "temp")
        run(exe, ["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                  "-r", str(FPS), "-i", "-", *temp._video_args(), str(source)], raw)
        run(exe, gifexport.palette_command(source, colors, size, FRAMES)[4:])
        parts = [work / "part0.gif", work / "part1.gif"]
        half = FRAMES // 2
        run(exe, gifexport.gif_command(source, colors, parts[0], size, FPS, 0, half)[4:])
        run(exe, gifexport.gif_command(source, colors, parts[1], size, FPS, half,
                                       FRAMES - half)[4:])
        gifexport.join_gifs(parts, work / "joined.gif")
        gif = Image.open(work / "joined.gif")
        if gif.n_frames != FRAMES:
            raise RuntimeError(f"{gif.n_frames} frames, not {FRAMES}")

    checks = [
        ("rawvideo to H.264 MP4", lambda: run(exe, [
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
            "-i", "-", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
            "-pix_fmt", "yuv420p", str(video)], raw)),
        ("mux video with one audio track", lambda: run(exe, [
            "-i", str(video), "-i", str(sys_wav),
            "-filter_complex", audio_filter(1, SECONDS), "-map", "0:v", "-map", "[a]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
            str(work / "one.mp4")])),
        ("mix two tracks with overlay", lambda: run(exe, [
            "-i", str(video), "-i", str(sys_wav), "-i", str(mic_wav), "-i", str(overlay),
            "-filter_complex",
            "[0:v][3:v]overlay=0:0:format=auto[v];" + audio_filter(2, SECONDS),
            "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "160k", str(work / "two.mp4")])),
        ("mix to WAV", lambda: run(exe, [
            "-i", str(sys_wav), "-i", str(mic_wav), "-filter_complex",
            audio_filter(2, SECONDS).replace("[1:a][2:a]", "[0:a][1:a]"),
            "-map", "[a]", "-c:a", "pcm_s16le", str(work / "mix.wav")])),
        ("GIF with fixed palette", lambda: run(exe, [
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", "15",
            "-i", "-", "-i", str(palette), "-filter_complex",
            "[0:v][1:v]paletteuse=dither=bayer:bayer_scale=3:diff_mode=rectangle",
            "-loop", "0", str(work / "fixed.gif")], raw)),
        ("GIF with generated palette", lambda: run(exe, [
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", "2",
            "-i", "-", "-vf", "split[a][b];[a]palettegen=max_colors=16[p];[b][p]paletteuse",
            "-loop", "0", str(work / "gen.gif")], raw)),
        ("GIF from a temporary video", gif_from_video),
        ("extract a frame to PNG", lambda: run(exe, [
            "-i", str(work / "two.mp4"), "-vf", "select=eq(n\\,20)", "-vframes", "1",
            str(work / "frame.png")])),
    ]

    failed = 0
    for name, check in checks:
        try:
            check()
            print(f"OK    {name}")
        except Exception as exc:
            failed += 1
            print(f"FAIL  {name}: {exc}")
    frame = work / "frame.png"
    if frame.exists():
        pixel = Image.open(frame).convert("RGB").getpixel((5, H // 2))
        if abs(pixel[1] - 200) > 30:
            failed += 1
            print(f"FAIL  decoded frame colour {pixel}")
    print(f"Failed: {failed} of {len(checks)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
