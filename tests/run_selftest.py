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

import ctypes
import struct
import subprocess
import sys
import tempfile
from ctypes import wintypes
from pathlib import Path

CF_DIB = 8
GMEM_MOVEABLE = 0x0002

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
user32.GetClipboardData.restype = wintypes.HANDLE
kernel32.GlobalSize.restype = ctypes.c_size_t


def save_clipboard():
    if not user32.OpenClipboard(None):
        return None
    try:
        handle = user32.GetClipboardData(CF_DIB)
        if not handle:
            return None
        size = kernel32.GlobalSize(handle)
        if not size:
            return None
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return None
        try:
            return ctypes.string_at(ptr, size)
        finally:
            kernel32.GlobalUnlock(handle)
    except Exception:
        return None
    finally:
        user32.CloseClipboard()


def restore_clipboard(data) -> bool:
    if not data:
        return False
    for _ in range(10):
        if user32.OpenClipboard(None):
            break
        import time
        time.sleep(0.05)
    else:
        return False
    try:
        user32.EmptyClipboard()
        handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        if not handle:
            return False
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return False
        try:
            ctypes.memmove(ptr, data, len(data))
        finally:
            kernel32.GlobalUnlock(handle)
        return bool(user32.SetClipboardData(CF_DIB, handle))
    finally:
        user32.CloseClipboard()


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    exe = sys.argv[1] if len(sys.argv) > 1 else r"dist\Shotmill.exe"
    exe_path = str(Path(exe).resolve())
    if not Path(exe_path).is_file():
        print('executable not found:', exe_path)
        return 2
    saved = save_clipboard()
    print('clipboard saved:', 'yes' if saved else 'no picture')

    try:
        proc = subprocess.run([exe_path, "--selftest"], capture_output=True,
                              text=True, encoding="utf-8", errors="replace",
                              timeout=300)
    except subprocess.TimeoutExpired:
        print('self-test timed out after 300 s')
        if saved:
            restore_clipboard(saved)
        return 3
    out = proc.stdout or ""
    sys.stdout.write(out)
    if proc.stderr:
        sys.stdout.write(proc.stderr)

    if saved:
        ok = restore_clipboard(saved)
        print('clipboard restored:', 'yes' if ok else 'no')
    return proc.returncode

if __name__ == "__main__":
    raise SystemExit(main())
