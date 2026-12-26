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
import threading
import time
from typing import Optional, Tuple

from PIL import Image, ImageChops

try:
    import mss

    _MSS_FACTORY = getattr(mss, "MSS", None) or mss.mss
except Exception:
    mss = None
    _MSS_FACTORY = None

Rect = Tuple[int, int, int, int]

# While DXGI reports no change during a recording, the last frame of this
# recording is reused, and once this many seconds pass it is checked against
# a GDI capture. A long-running duplication can stop reporting changes.
STALE_CHECK_SECONDS = 1.0
# After this many missed changes the recording continues with GDI.
MISSED_CHANGES_BEFORE_GDI = 2
# When DXGI fails during a recording, the last frame is reused for this long
# while DXGI recovers. GDI, which is slower, is used after that.
RECOVERY_SECONDS = 0.04
# A recording continues with GDI once DXGI has returned only black frames for
# this long while GDI showed a picture.
BLACK_SECONDS = 0.2

_DXGI_SHARED = None
_DXGI_LOCK = threading.Lock()


def shared_dxgi():
    global _DXGI_SHARED
    with _DXGI_LOCK:
        if _DXGI_SHARED is None:
            try:
                from .dxgi_capture import DxgiCapture
                capture = DxgiCapture()
            except Exception:
                return None
            _DXGI_SHARED = capture if capture.available else None
        return _DXGI_SHARED


class ScreenCapture:
    def __init__(self, use_dxgi: bool = True) -> None:
        self._sct = None
        self._lock = threading.Lock()
        self._dxgi = None
        self._dxgi_failed = False
        self._dxgi_no_change = False
        self._dxgi_recovering = False
        self._dxgi_black = False
        self._last_frame: Optional[Image.Image] = None
        self._last_region: Optional[Rect] = None
        self._last_frame_at = 0.0
        self._missed_changes = 0
        self._black_since: Optional[float] = None
        self.mode = "gdi"
        self.dxgi_error: Optional[str] = None
        if use_dxgi:
            self._init_dxgi()

    def _init_dxgi(self) -> None:
        capture = shared_dxgi()
        if capture is not None:
            self._dxgi = capture
            self.mode = "dxgi"
        else:
            self.dxgi_error = 'DXGI unavailable'

    def _session(self):
        if self._sct is None:
            self._sct = _MSS_FACTORY()
        return self._sct

    def virtual_geometry(self) -> Rect:
        with self._lock:
            mon = self._session().monitors[0]
        return int(mon["left"]), int(mon["top"]), int(mon["width"]), int(mon["height"])

    def grab(self, region: Optional[Rect] = None,
             dxgi_timeout_ms: int = 250,
             with_cursor: bool = False,
             reuse_last_frame: bool = False) -> Image.Image:
        """Capture the screen.

        DXGI is used only when it delivers a new desktop image, and GDI
        otherwise. Recording passes reuse_last_frame=True: between frames an
        unchanged screen is normal, so the last frame of this recording is
        reused. A frame from before this recording is never reused, and a
        reused frame is checked against GDI every STALE_CHECK_SECONDS. A
        recording never waits for a failed DXGI: the next frame tries again.

        Without a region the image covers all monitors."""
        if self._dxgi is not None and not self._dxgi_failed:
            image = self._grab_dxgi(region, dxgi_timeout_ms,
                                    recording=reuse_last_frame)
            if image is not None:
                self.mode = "dxgi"
                self._black_since = None
                if reuse_last_frame:
                    self._remember(image, region)
                return self._with_cursor(image, region, with_cursor)
            if reuse_last_frame:
                if self._dxgi_no_change:
                    image = self._unchanged_frame(region)
                elif self._dxgi_recovering:
                    image = self._recent_frame(region)
                if image is not None:
                    return self._with_cursor(image, region, with_cursor)
        image = self._grab_gdi(region)
        if reuse_last_frame:
            self._check_black(image)
            self._remember(image, region)
        return self._with_cursor(image, region, with_cursor)

    def _remember(self, image: Image.Image, region: Optional[Rect]) -> None:
        self._last_frame = image
        self._last_region = region
        self._last_frame_at = time.monotonic()

    def _unchanged_frame(self, region: Optional[Rect]) -> Optional[Image.Image]:
        """The last frame of this recording, while DXGI reports no change.

        None when this recording has no frame of this region yet. Once
        STALE_CHECK_SECONDS pass, the screen is captured with GDI instead; if
        it changed, DXGI missed the change and its duplication is restarted."""
        last = self._last_frame
        if last is None or self._last_region != region:
            return None
        if time.monotonic() - self._last_frame_at < STALE_CHECK_SECONDS:
            return last
        fresh = self._grab_gdi(region)
        if _differs(fresh, last):
            # The change can also have come just now, during the GDI capture.
            image = self._grab_dxgi(region, 15, recording=True)
            if image is not None:
                self._remember(image, region)
                return image
            self._missed_change()
        self._remember(fresh, region)
        return fresh

    def _recent_frame(self, region: Optional[Rect]) -> Optional[Image.Image]:
        """The last frame of this recording, while DXGI recovers."""
        if (self._last_region == region
                and time.monotonic() - self._last_frame_at < RECOVERY_SECONDS):
            return self._last_frame
        return None

    def _check_black(self, image: Image.Image) -> None:
        """Stop using DXGI when it keeps returning black frames.

        One black frame is normal while an application switches to full
        screen, and the screen itself can be black."""
        if not self._dxgi_black or image.getbbox() is None:
            self._black_since = None
            return
        now = time.monotonic()
        if self._black_since is None:
            self._black_since = now
        elif now - self._black_since >= BLACK_SECONDS:
            self._dxgi_failed = True

    def _missed_change(self) -> None:
        self._missed_changes += 1
        self.dxgi_error = "DXGI missed a desktop change"
        if self._missed_changes >= MISSED_CHANGES_BEFORE_GDI:
            self._dxgi_failed = True
            return
        restart = getattr(self._dxgi, "restart", None)
        if restart is None:
            return
        try:
            restart()
        except Exception:
            self._dxgi_failed = True

    def _with_cursor(self, image: Image.Image, region: Optional[Rect],
                     with_cursor: bool) -> Image.Image:
        if not with_cursor:
            return image
        try:
            from .cursor import draw_cursor
            if region is None:
                # Starts left of or above 0 when a monitor is placed there.
                region = self.virtual_geometry()
            return draw_cursor(image, region)
        except Exception:
            return image

    def _grab_dxgi(self, region: Optional[Rect],
                   timeout_ms: int = 250,
                   recording: bool = False) -> Optional[Image.Image]:
        self._dxgi_no_change = False
        self._dxgi_recovering = False
        self._dxgi_black = False
        capture = self._dxgi
        if capture is None:
            return None
        try:
            # DXGI captures one monitor. The whole desktop of several
            # monitors, or a region across two of them, comes from GDI.
            if not capture.contains(region or self.virtual_geometry()):
                return None
            # Between retries the capture sleeps, which a recording shows as
            # a freeze.
            image = capture.grab(region, timeout_ms=timeout_ms,
                                 retries=1 if recording else 3,
                                 reuse_last_frame=False)
        except Exception as exc:
            self.dxgi_error = str(exc)
            image = None
        if image is None:
            self.dxgi_error = capture.error or 'DXGI did not return the frame'
            no_new = getattr(capture, "NO_NEW_IMAGE_ERROR", None)
            self._dxgi_no_change = bool(no_new) and capture.error == no_new
            self._dxgi_black = bool(capture.error) and capture.error == getattr(
                capture, "BLACK_FRAME_ERROR", None)
            self._dxgi_recovering = not (self._dxgi_no_change or self._dxgi_black)
            if self._dxgi_black and not recording:
                self._dxgi_failed = True
        return image

    def _grab_gdi(self, region: Optional[Rect]) -> Image.Image:
        self.mode = "gdi"
        with self._lock:
            sct = self._session()
            if region is None:
                mon = sct.monitors[0]
            else:
                left, top, width, height = region
                mon = {"left": left, "top": top, "width": width, "height": height}
            raw = sct.grab(mon)
            return Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")

    def close(self) -> None:
        with self._lock:
            if self._sct is not None:
                try:
                    self._sct.close()
                except Exception:
                    pass
                self._sct = None

user32 = ctypes.windll.user32


def _set_dpi_awareness() -> None:
    try:
        if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass

_set_dpi_awareness()


def _differs(a: Image.Image, b: Image.Image) -> bool:
    """True when two captures of the same region show different content.

    Small differences (a blinking caret, rounding between DXGI and GDI) are
    ignored: at least 0.2% of the pixels must differ clearly."""
    if a.size != b.size:
        return True
    diff = ImageChops.difference(a.convert("RGB"), b.convert("RGB")).convert("L")
    changed = diff.point(lambda v: 255 if v > 24 else 0).histogram()[255]
    return changed > a.width * a.height * 0.002
