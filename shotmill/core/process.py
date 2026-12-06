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


def hidden_popen(cmd, **kwargs) -> "subprocess.Popen":
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        if flags:
            kwargs["creationflags"] = flags
    return subprocess.Popen(cmd, **kwargs)


def hidden_run(cmd, **kwargs) -> "subprocess.CompletedProcess":
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        if flags:
            kwargs["creationflags"] = flags
    return subprocess.run(cmd, **kwargs)


def patch_imageio_ffmpeg() -> None:
    if os.name != "nt":
        return
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    if not flags:
        return
    try:
        import imageio_ffmpeg._io as iio
        import imageio_ffmpeg._utils as iou
    except Exception:
        return
    if getattr(iou, "_shotmill_patched", False):
        return

    original = iou._popen_kwargs

    def patched(prevent_sigint=False):
        kwargs = dict(original(prevent_sigint))
        kwargs["creationflags"] = kwargs.get("creationflags", 0) | flags
        return kwargs

    iou._popen_kwargs = patched
    iio._popen_kwargs = patched
    iou._shotmill_patched = True


def lower_priority(pid: int) -> None:
    if os.name != "nt":
        return
    import ctypes

    process_set_information = 0x0800
    below_normal = 0x00004000
    handle = ctypes.windll.kernel32.OpenProcess(process_set_information,
                                                 False, int(pid))
    if not handle:
        return
    try:
        ctypes.windll.kernel32.SetPriorityClass(handle, below_normal)
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)
