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

"""One running Shotmill per user session.

Two copies would compete for the same shortcuts and show two tray icons. The
first copy holds a mutex and waits on an event; a later copy sets the event,
so that the first one shows its window, and exits. The installer checks the
same mutex to find a running Shotmill.
"""

from __future__ import annotations

import ctypes
import threading
from ctypes import wintypes
from typing import Callable, Optional

from .install import APP_MUTEX

SHOW_EVENT = APP_MUTEX + "Show"
ERROR_ALREADY_EXISTS = 183
WAIT_OBJECT_0 = 0
INFINITE = 0xFFFFFFFF
ASFW_ANY = 0xFFFFFFFF


class SingleInstance:
    def __init__(self, mutex: str = APP_MUTEX, event: str = SHOW_EVENT) -> None:
        self.first = True
        self._mutex = None
        self._event = None
        self._event_existed = False
        self._thread: Optional[threading.Thread] = None
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.CreateEventW.restype = wintypes.HANDLE
            kernel32.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL,
                                              wintypes.BOOL, wintypes.LPCWSTR]
            kernel32.CreateMutexW.restype = wintypes.HANDLE
            kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL,
                                              wintypes.LPCWSTR]
            kernel32.SetEvent.argtypes = [wintypes.HANDLE]
            kernel32.WaitForSingleObject.restype = wintypes.DWORD
            kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
            self._kernel32 = kernel32
            # The event comes first: a copy that finds the mutex must also
            # find the event, even while the first copy is still starting.
            self._event = kernel32.CreateEventW(None, False, False, event)
            self._event_existed = ctypes.get_last_error() == ERROR_ALREADY_EXISTS
            self._mutex = kernel32.CreateMutexW(None, False, mutex)
            if self._mutex:
                self.first = ctypes.get_last_error() != ERROR_ALREADY_EXISTS
        except Exception:
            # Never refuse to start because of this check.
            self.first = True

    def show_running(self) -> bool:
        """Ask the running copy to show its window.

        False when it can't be asked: Shotmill 1.0.4 and older have no
        event."""
        if not self._event or not self._event_existed:
            return False
        try:
            # Only the process the user has just started may pass on the right
            # to come to the foreground.
            ctypes.windll.user32.AllowSetForegroundWindow(ASFW_ANY)
        except Exception:
            pass
        return bool(self._kernel32.SetEvent(self._event))

    def on_show(self, callback: Callable[[], None]) -> None:
        """Call callback, on a separate thread, when another copy is started."""
        if not self._event or self._thread is not None:
            return

        def wait() -> None:
            while (self._kernel32.WaitForSingleObject(self._event, INFINITE)
                   == WAIT_OBJECT_0):
                try:
                    callback()
                except Exception:
                    pass

        self._thread = threading.Thread(target=wait, name="show-window",
                                        daemon=True)
        self._thread.start()
