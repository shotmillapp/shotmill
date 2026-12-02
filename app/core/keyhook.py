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
import sys
import threading
from ctypes import wintypes
from typing import Callable, Optional

WH_KEYBOARD_LL = 13
HC_ACTION = 0
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105
WM_QUIT = 0x0012
PM_NOREMOVE = 0x0000

HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_int, wintypes.WPARAM,
                               wintypes.LPARAM)


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


def _prepare_api() -> bool:
    try:
        user32 = ctypes.windll.user32
        user32.SetWindowsHookExW.argtypes = [wintypes.INT, HOOKPROC,
                                             ctypes.c_void_p, wintypes.DWORD]
        user32.SetWindowsHookExW.restype = ctypes.c_void_p
        user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
        user32.UnhookWindowsHookEx.restype = wintypes.BOOL
        user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                          wintypes.WPARAM, wintypes.LPARAM]
        user32.CallNextHookEx.restype = ctypes.c_long
        user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), ctypes.c_void_p,
                                       wintypes.UINT, wintypes.UINT]
        user32.GetMessageW.restype = ctypes.c_int
        user32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), ctypes.c_void_p,
                                        wintypes.UINT, wintypes.UINT, wintypes.UINT]
        user32.PeekMessageW.restype = wintypes.BOOL
        user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT,
                                              wintypes.WPARAM, wintypes.LPARAM]
        user32.PostThreadMessageW.restype = wintypes.BOOL
    except Exception:
        return False
    return True


class KeyboardHook:
    def __init__(self, on_event: Callable[[int, bool], bool],
                 name: str = "shotmill-keyhook") -> None:
        self._on_event = on_event
        self._name = name
        self._thread: Optional[threading.Thread] = None
        self._thread_id = 0
        self._hook = None
        self._proc = None
        self._ready = threading.Event()
        self._finished = threading.Event()
        self.error: Optional[str] = None
        self.active = False

    def start(self, timeout: float = 3.0) -> bool:
        if not sys.platform.startswith("win"):
            self.error = 'interception is only available in Windows'
            return False
        if not _prepare_api():
            self.error = 'it was not possible to prepare Win32 functions'
            return False
        self._thread = threading.Thread(target=self._run, name=self._name,
                                        daemon=True)
        self._thread.start()
        self._ready.wait(timeout)
        return self.active

    def stop(self) -> None:
        thread = self._thread
        if thread is None:
            return
        try:
            if self._ready.is_set() and self._thread_id:
                ctypes.windll.user32.PostThreadMessageW(self._thread_id,
                                                         WM_QUIT, 0, 0)
        except Exception:
            pass
        thread.join(2.0)
        if thread.is_alive():
            try:
                if self._hook:
                    ctypes.windll.user32.UnhookWindowsHookEx(self._hook)
            except Exception:
                pass
        self._thread = None

    def _run(self) -> None:
        user32 = ctypes.windll.user32
        msg = wintypes.MSG()
        self._thread_id = ctypes.windll.kernel32.GetCurrentThreadId()

        try:
            user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_NOREMOVE)
        except Exception:
            pass
        self._proc = HOOKPROC(self._dispatch)
        try:
            self._hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._proc,
                                                  None, 0)
        except Exception as exc:
            self.error = str(exc)
            self._hook = None
        if not self._hook:
            if not self.error:
                self.error = "Could not install keyboard hook"
            self._ready.set()
            self._finished.set()
            return
        self.active = True
        self._ready.set()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        except Exception:
            pass
        finally:
            self.active = False
            try:
                if self._hook:
                    user32.UnhookWindowsHookEx(self._hook)
            except Exception:
                pass
            self._hook = None
            self._finished.set()

    def _dispatch(self, code: int, wparam: int, lparam: int) -> int:
        try:
            if code == HC_ACTION:
                if wparam in (WM_KEYDOWN, WM_SYSKEYDOWN):
                    pressed = True
                elif wparam in (WM_KEYUP, WM_SYSKEYUP):
                    pressed = False
                else:
                    return 0
                data = ctypes.cast(lparam,
                                   ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                if self._on_event(int(data.vkCode), pressed):
                    return 1
        except Exception:
            pass
        try:
            return ctypes.windll.user32.CallNextHookEx(None, code, wparam, lparam)
        except Exception:
            return 0
