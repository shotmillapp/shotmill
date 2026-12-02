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

import ctypes
import msvcrt
import os
import sys
from ctypes import wintypes

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

DESKTOP_ALL = 0x000001FF
CREATE_NEW_CONSOLE = 0x00000010
STARTF_USESHOWWINDOW = 0x00000001
STARTF_USESTDHANDLES = 0x00000100
SW_HIDE = 0
INFINITE = 0xFFFFFFFF


class STARTUPINFOW(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("lpReserved", wintypes.LPWSTR),
        ("lpDesktop", wintypes.LPWSTR),
        ("lpTitle", wintypes.LPWSTR),
        ("dwX", wintypes.DWORD),
        ("dwY", wintypes.DWORD),
        ("dwXSize", wintypes.DWORD),
        ("dwYSize", wintypes.DWORD),
        ("dwXCountChars", wintypes.DWORD),
        ("dwYCountChars", wintypes.DWORD),
        ("dwFillAttribute", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("wShowWindow", wintypes.WORD),
        ("cbReserved2", wintypes.WORD),
        ("lpReserved2", ctypes.POINTER(ctypes.c_byte)),
        ("hStdInput", wintypes.HANDLE),
        ("hStdOutput", wintypes.HANDLE),
        ("hStdError", wintypes.HANDLE),
    ]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("hProcess", wintypes.HANDLE),
        ("hThread", wintypes.HANDLE),
        ("dwProcessId", wintypes.DWORD),
        ("dwThreadId", wintypes.DWORD),
    ]


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: run_hidden.py <script.py> [args...]")
        return 2
    script = os.path.abspath(sys.argv[1])
    args = sys.argv[2:]

    os.environ["PYTHONIOENCODING"] = "utf-8"
    os.environ["PYTHONUTF8"] = "1"

    desktop_name = f"shotmill_hidden_{os.getpid()}"
    desktop = user32.CreateDesktopW(desktop_name, None, None, 0, DESKTOP_ALL, None)
    if not desktop:
        print('CreateDesktopW did not work:', ctypes.get_last_error())
        return 3

    cmd = subprocess_cmd = f'"{sys.executable}" "{script}" ' + " ".join(f'"{a}"' for a in args)
    cmd_buf = ctypes.create_unicode_buffer(subprocess_cmd)

    out_path = os.path.join(os.environ.get("TEMP", "."), f"hidden_{os.getpid()}.log")
    out_fd = os.open(out_path, os.O_CREAT | os.O_TRUNC | os.O_RDWR)
    os.set_inheritable(out_fd, True)
    out_handle = wintypes.HANDLE(msvcrt.get_osfhandle(out_fd))

    si = STARTUPINFOW()
    si.cb = ctypes.sizeof(STARTUPINFOW)
    si.lpDesktop = desktop_name
    si.dwFlags = STARTF_USESHOWWINDOW | STARTF_USESTDHANDLES
    si.wShowWindow = SW_HIDE
    si.hStdOutput = out_handle
    si.hStdError = out_handle
    si.hStdInput = out_handle
    pi = PROCESS_INFORMATION()

    ok = kernel32.CreateProcessW(
        None, cmd_buf, None, None, True, CREATE_NEW_CONSOLE, None, None,
        ctypes.byref(si), ctypes.byref(pi))
    if not ok:
        print('CreateProcessW did not work:', ctypes.get_last_error())
        user32.CloseDesktop(desktop)
        return 4

    kernel32.WaitForSingleObject(pi.hProcess, INFINITE)
    code = wintypes.DWORD()
    kernel32.GetExitCodeProcess(pi.hProcess, ctypes.byref(code))
    kernel32.CloseHandle(pi.hThread)
    kernel32.CloseHandle(pi.hProcess)
    user32.CloseDesktop(desktop)

    try:
        with open(out_path, "rb") as fh:
            data = fh.read()

        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()
    except Exception:
        pass
    return int(code.value)

if __name__ == "__main__":
    raise SystemExit(main())
