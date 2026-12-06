# Shotmill - local screenshot and screen recorder.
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

"""Locate the ffmpeg executable.

The packaged program always uses the ffmpeg.exe bundled next to its code,
built by scripts/build_ffmpeg.sh. When running from source, the order is:
SHOTMILL_FFMPEG, vendor/ffmpeg/ffmpeg.exe, the imageio-ffmpeg package,
then ffmpeg on PATH.
"""

import os
import sys
from pathlib import Path

from .process import patch_imageio_ffmpeg

EXE_NAME = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"


def find_ffmpeg() -> str:
    if getattr(sys, "frozen", False):
        bundled = Path(getattr(sys, "_MEIPASS", "")) / "ffmpeg" / EXE_NAME
        if bundled.is_file():
            return str(bundled)
    else:
        override = os.environ.get("SHOTMILL_FFMPEG", "")
        if override and Path(override).is_file():
            return override
        vendored = Path(__file__).resolve().parents[2] / "vendor" / "ffmpeg" / EXE_NAME
        if vendored.is_file():
            return str(vendored)

    try:
        import imageio_ffmpeg
    except Exception:
        return "ffmpeg"
    patch_imageio_ffmpeg()
    return imageio_ffmpeg.get_ffmpeg_exe()


FFMPEG = find_ffmpeg()
