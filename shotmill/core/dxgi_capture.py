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
from ctypes import wintypes
from typing import Optional, Tuple

from PIL import Image

Rect = Tuple[int, int, int, int]

HRESULT = ctypes.c_int32

V_ID3D11_DEVICE_CREATE_TEXTURE2D = 5
V_ID3D11_CONTEXT_MAP = 14
V_ID3D11_CONTEXT_UNMAP = 15
V_ID3D11_CONTEXT_COPY_RESOURCE = 47
V_IDXGI_FACTORY1_ENUM_ADAPTERS1 = 12
V_IDXGI_ADAPTER1_ENUM_OUTPUTS = 7
V_IDXGI_OUTPUT_GET_DESC = 7
V_IDXGI_OUTPUT1_DUPLICATE_OUTPUT = 22
V_IDXGI_DUPLICATION_ACQUIRE_NEXT_FRAME = 8
V_IDXGI_DUPLICATION_RELEASE_FRAME = 14
V_IDXGI_DUPLICATION_GET_DESC = 7
V_IUNKNOWN_RELEASE = 2

D3D_DRIVER_TYPE_HARDWARE = 1
D3D_DRIVER_TYPE_UNKNOWN = 4
D3D11_CREATE_DEVICE_BGRA_SUPPORT = 0x20
D3D11_CPU_ACCESS_READ = 0x00020000
D3D11_USAGE_STAGING = 3
D3D11_MAP_READ = 1
DXGI_FORMAT_R8G8B8A8_UNORM = 28
DXGI_FORMAT_R8G8B8A8_UNORM_SRGB = 29
DXGI_FORMAT_B8G8R8A8_UNORM = 87
DXGI_FORMAT_B8G8R8A8_UNORM_SRGB = 91
DXGI_ERROR_ACCESS_LOST = 0x887A0006
DXGI_ERROR_WAIT_TIMEOUT = 0x887A0027
DXGI_ERROR_NOT_CURRENTLY_AVAILABLE = 0x887A0002
S_OK = 0

_BGRA_FORMATS = (DXGI_FORMAT_B8G8R8A8_UNORM, DXGI_FORMAT_B8G8R8A8_UNORM_SRGB)
_RGBA_FORMATS = (DXGI_FORMAT_R8G8B8A8_UNORM, DXGI_FORMAT_R8G8B8A8_UNORM_SRGB)


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]

IID_IDXGIFactory1 = GUID(0x770AAE78, 0xF26F, 0x4DBA,
                         (ctypes.c_ubyte * 8)(0xA8, 0x29, 0x25, 0x3C, 0x83, 0xD1, 0xB3, 0x87))
IID_ID3D11Resource = GUID(0xDC8E63F3, 0xD12B, 0x4952,
                          (ctypes.c_ubyte * 8)(0xB4, 0x7B, 0x5E, 0x45, 0x02,
                                                0x6A, 0x86, 0x2D))


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class DXGI_OUTPUT_DESC(ctypes.Structure):
    _fields_ = [
        ("DeviceName", ctypes.c_wchar * 32),
        ("DesktopCoordinates", RECT),
        ("AttachedToDesktop", wintypes.BOOL),
        ("Rotation", ctypes.c_int),
        ("Monitor", ctypes.c_void_p),
    ]


class DXGI_OUTDUPL_POINTER_POSITION(ctypes.Structure):
    _fields_ = [("Position", POINT), ("Visible", wintypes.BOOL)]


class DXGI_OUTDUPL_FRAME_INFO(ctypes.Structure):
    _fields_ = [
        ("LastPresentTime", ctypes.c_int64),
        ("LastMouseUpdateTime", ctypes.c_int64),
        ("AccumulatedFrames", wintypes.UINT),
        ("RectsCoalesced", wintypes.BOOL),
        ("ProtectedContentMaskedOut", wintypes.BOOL),
        ("PointerPosition", DXGI_OUTDUPL_POINTER_POSITION),
        ("TotalMetadataBufferSize", wintypes.UINT),
        ("PointerShapeBufferSize", wintypes.UINT),
    ]


class D3D11_TEXTURE2D_DESC(ctypes.Structure):
    _fields_ = [
        ("Width", wintypes.UINT),
        ("Height", wintypes.UINT),
        ("MipLevels", wintypes.UINT),
        ("ArraySize", wintypes.UINT),
        ("Format", ctypes.c_int),
        ("SampleDesc_Count", wintypes.UINT),
        ("SampleDesc_Quality", wintypes.UINT),
        ("Usage", ctypes.c_int),
        ("BindFlags", wintypes.UINT),
        ("CPUAccessFlags", wintypes.UINT),
        ("MiscFlags", wintypes.UINT),
    ]


class DXGI_RATIONAL(ctypes.Structure):
    _fields_ = [("Numerator", wintypes.UINT), ("Denominator", wintypes.UINT)]


class DXGI_MODE_DESC(ctypes.Structure):
    _fields_ = [
        ("Width", wintypes.UINT),
        ("Height", wintypes.UINT),
        ("RefreshRate", DXGI_RATIONAL),
        ("Format", ctypes.c_int),
        ("ScanlineOrdering", ctypes.c_int),
        ("Scaling", ctypes.c_int),
    ]


class DXGI_OUTDUPL_DESC(ctypes.Structure):
    _fields_ = [
        ("ModeDesc", DXGI_MODE_DESC),
        ("Rotation", ctypes.c_int),
        ("DesktopImageInSystemMemory", wintypes.BOOL),
    ]


class D3D11_MAPPED_SUBRESOURCE(ctypes.Structure):
    _fields_ = [("pData", ctypes.c_void_p), ("RowPitch", wintypes.UINT),
                ("DepthPitch", wintypes.UINT)]


def _method(ptr, index, restype, *argtypes):
    vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p))[0]
    slot = ctypes.cast(vtbl + index * ctypes.sizeof(ctypes.c_void_p),
                        ctypes.POINTER(ctypes.c_void_p))[0]
    proto = ctypes.CFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
    fn = ctypes.cast(slot, proto)
    return lambda *args: fn(ptr, *args)


def _com_release(ptr) -> None:
    if ptr is None:
        return
    try:
        release = _method(ptr, V_IUNKNOWN_RELEASE, wintypes.ULONG)
        release()
    except Exception:
        pass


class DxgiCapture:
    BLACK_FRAME_ERROR = "DXGI returned a black frame"
    NO_NEW_IMAGE_ERROR = "DXGI has no new desktop image"

    def __init__(self) -> None:
        self._no_new_image = False
        self._lock = threading.Lock()
        self._device = ctypes.c_void_p()
        self._context = ctypes.c_void_p()
        self._factory = ctypes.c_void_p()
        self._adapter = ctypes.c_void_p()
        self._output = ctypes.c_void_p()
        self._duplication = ctypes.c_void_p()
        self._staging = ctypes.c_void_p()
        self._staging_size: Optional[Tuple[int, int, int]] = None
        self._desktop_rect = RECT()
        self._ready = False
        self.error: Optional[str] = None
        self.device_name = ""
        self.warm = False
        self._last_full = None
        self._raw_mode = "BGRX"
        self._reduplicated_at = 0.0
        self._init()

    def _init(self) -> None:
        try:
            dxgi = ctypes.WinDLL("dxgi")
            d3d11 = ctypes.WinDLL("d3d11")

            dxgi.CreateDXGIFactory1.restype = HRESULT
            dxgi.CreateDXGIFactory1.argtypes = [ctypes.POINTER(GUID),
                                                 ctypes.POINTER(ctypes.c_void_p)]
            d3d11.D3D11CreateDevice.restype = HRESULT
            d3d11.D3D11CreateDevice.argtypes = [
                ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, wintypes.UINT,
                ctypes.c_void_p, wintypes.UINT, wintypes.UINT,
                ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(ctypes.c_void_p)]

            hr = dxgi.CreateDXGIFactory1(ctypes.byref(IID_IDXGIFactory1),
                                         ctypes.byref(self._factory))
            if hr != S_OK:
                self.error = f"CreateDXGIFactory1: {hr:#x}"
                return

            enum_adapters1 = _method(self._factory, V_IDXGI_FACTORY1_ENUM_ADAPTERS1,
                                     HRESULT, wintypes.UINT,
                                     ctypes.POINTER(ctypes.c_void_p))

            adapters = []
            for index in range(8):
                adapter = ctypes.c_void_p()
                if enum_adapters1(index, ctypes.byref(adapter)) != S_OK:
                    break
                enum_outputs = _method(adapter, V_IDXGI_ADAPTER1_ENUM_OUTPUTS,
                                       HRESULT, wintypes.UINT,
                                       ctypes.POINTER(ctypes.c_void_p))
                probe = ctypes.c_void_p()
                if enum_outputs(0, ctypes.byref(probe)) == S_OK and probe.value:
                    _com_release(probe)
                    adapters.append(adapter)
                else:
                    _com_release(adapter)
            if not adapters:
                self.error = 'No DXGI output adapter found'
                return

            feature_level = ctypes.c_int()
            for adapter in adapters:
                hr = d3d11.D3D11CreateDevice(
                    adapter, D3D_DRIVER_TYPE_UNKNOWN, None,
                    D3D11_CREATE_DEVICE_BGRA_SUPPORT, None, 0, 7,
                    ctypes.byref(self._device), ctypes.byref(feature_level),
                    ctypes.byref(self._context))
                if hr == S_OK:
                    self._adapter = adapter
                    break
                self._device = ctypes.c_void_p()
                self._context = ctypes.c_void_p()
            if not self._device.value:
                hr = d3d11.D3D11CreateDevice(
                    None, D3D_DRIVER_TYPE_HARDWARE, None,
                    D3D11_CREATE_DEVICE_BGRA_SUPPORT, None, 0, 7,
                    ctypes.byref(self._device), ctypes.byref(feature_level),
                    ctypes.byref(self._context))
                if hr != S_OK:
                    self.error = f"D3D11CreateDevice: {hr:#x}"
                    return

            last_error = 'DuplicateOutput failed'
            for adapter in adapters:
                for output in self._adapter_outputs(adapter):
                    self._output = output
                    if self._duplicate():
                        self._adapter = adapter
                        get_output_desc = _method(
                            self._output, V_IDXGI_OUTPUT_GET_DESC, HRESULT,
                            ctypes.POINTER(DXGI_OUTPUT_DESC))
                        desc = DXGI_OUTPUT_DESC()
                        if get_output_desc(ctypes.byref(desc)) == S_OK:
                            self._desktop_rect = desc.DesktopCoordinates
                            self.device_name = desc.DeviceName
                        self._ready = True
                        self._warmup()
                        return
                    last_error = self.error or last_error
                    _com_release(output)
                    self._output = ctypes.c_void_p()
            self.error = last_error
        except Exception as exc:
            self.error = str(exc)
            self._ready = False

    def _warmup(self, attempts: int = 12, delay: float = 0.1) -> None:
        self.warm = False
        for _ in range(attempts):
            try:
                image = self._grab_frame(1000)
            except Exception:
                image = None
            if image is not None and not self._is_blank(image):
                self.warm = True
                self.error = None
                return
            time.sleep(delay)
        self.error = self.BLACK_FRAME_ERROR
        self._ready = False

    def _adapter_outputs(self, adapter):
        outputs = []
        if not adapter.value:
            return outputs
        try:
            enum_outputs = _method(adapter, V_IDXGI_ADAPTER1_ENUM_OUTPUTS,
                                   HRESULT, wintypes.UINT,
                                   ctypes.POINTER(ctypes.c_void_p))
            index = 0
            while True:
                output = ctypes.c_void_p()
                if enum_outputs(index, ctypes.byref(output)) != S_OK:
                    break
                if not output.value:
                    break
                outputs.append(output)
                index += 1
                if index > 16:
                    break
        except Exception:
            pass
        return outputs

    def _duplicate(self) -> bool:
        duplicate_output = _method(self._output, V_IDXGI_OUTPUT1_DUPLICATE_OUTPUT,
                                   HRESULT, ctypes.c_void_p,
                                   ctypes.POINTER(ctypes.c_void_p))
        duplication = ctypes.c_void_p()
        hr = duplicate_output(self._device, ctypes.byref(duplication))
        if hr != S_OK:
            self.error = f"DuplicateOutput: {hr:#x}"
            self._ready = False
            return False
        _com_release(self._duplication)
        self._duplication = duplication
        return True

    def restart(self) -> bool:
        """Create the duplication again. A duplication that ran for a long
        time can stop reporting desktop changes; a new one starts with the
        current desktop image."""
        with self._lock:
            if not self._ready:
                return False
            return self._reduplicate(force=True)

    def _reduplicate(self, force: bool = False) -> bool:
        """Replace the duplication, at most once a second unless forced.

        The old duplication is released first: after ACCESS_LOST it is
        invalid. If a new one cannot be created yet (a secure desktop or a
        mode change still in progress), a later frame tries again."""
        now = time.monotonic()
        if not force and now - self._reduplicated_at < 1.0:
            return False
        self._reduplicated_at = now
        if not self._output.value:
            return False
        _com_release(self._duplication)
        self._duplication = ctypes.c_void_p()
        self._last_full = None
        if not self._duplicate():
            self._ready = True
            return False
        self.error = None
        return True

    @property
    def available(self) -> bool:
        return self._ready

    def desktop_rect(self) -> Rect:
        r = self._desktop_rect
        return (int(r.left), int(r.top), int(r.right - r.left), int(r.bottom - r.top))

    def contains(self, region: Rect) -> bool:
        if not self._ready:
            return False
        rx, ry, rw, rh = region
        left, top, width, height = self.desktop_rect()
        return (rx >= left and ry >= top and rx + rw <= left + width
                and ry + rh <= top + height)

    def grab(self, region: Optional[Rect] = None,
             timeout_ms: int = 250,
             retries: int = 3,
             reuse_last_frame: bool = False) -> Optional[Image.Image]:
        """Return the desktop image, or None.

        With reuse_last_frame=False, only a frame whose desktop image changed
        since the last grab is used. When DXGI reports no change, None is
        returned so that the caller can capture another way: the duplication
        does not always report changes, and an old frame would show the
        screen as it was at an earlier grab."""
        with self._lock:
            if not self._ready:
                return None
            array = None
            for attempt in range(max(1, retries)):
                frame = self._grab_frame(timeout_ms,
                                         new_image_only=not reuse_last_frame)
                if frame is None:
                    if self._no_new_image:
                        break
                    if attempt + 1 < retries:
                        time.sleep(0.05)
                    continue
                if self._is_blank(frame):
                    self.error = self.BLACK_FRAME_ERROR
                    if attempt + 1 < retries:
                        time.sleep(0.08)
                        continue
                    break
                array = frame
                break
            if array is None and reuse_last_frame:
                array = self._last_full
            if array is None:
                if self._no_new_image:
                    self.error = self.NO_NEW_IMAGE_ERROR
                return None
            self.error = None
            return self._image_from(array, region)

    @staticmethod
    def _is_blank(array) -> bool:
        # The fourth byte is not a color and can be 255 in a black frame.
        try:
            if array[::16, ::16, :3].any():
                return False
            return not array[:, :, :3].any()
        except Exception:
            return False

    def _grab_frame(self, timeout_ms: int,
                    new_image_only: bool = False) -> Optional[Image.Image]:
        """Acquire the next frame. On a timeout the desktop has not changed
        since the last frame, so the last frame is returned, unless
        new_image_only is set: then None is returned and _no_new_image is set,
        as it is for a frame that only moved the mouse pointer."""
        self._no_new_image = False
        if not self._duplication.value and not self._reduplicate():
            self.error = self.error or "no desktop duplication"
            return None
        acquire = _method(self._duplication, V_IDXGI_DUPLICATION_ACQUIRE_NEXT_FRAME,
                          HRESULT, wintypes.UINT,
                          ctypes.POINTER(DXGI_OUTDUPL_FRAME_INFO),
                          ctypes.POINTER(ctypes.c_void_p))
        release = _method(self._duplication, V_IDXGI_DUPLICATION_RELEASE_FRAME,
                          HRESULT)

        frame_info = DXGI_OUTDUPL_FRAME_INFO()
        texture = ctypes.c_void_p()
        # HRESULT is signed; the DXGI error constants are unsigned.
        hr = acquire(timeout_ms, ctypes.byref(frame_info),
                     ctypes.byref(texture)) & 0xFFFFFFFF
        if hr != S_OK:
            if hr == DXGI_ERROR_WAIT_TIMEOUT:
                if new_image_only:
                    self._no_new_image = True
                    return None
                return self._last_full
            if hr in (DXGI_ERROR_ACCESS_LOST, DXGI_ERROR_NOT_CURRENTLY_AVAILABLE):
                self.error = f"lost access to desktop frames: {hr:#x}"
                if hr == DXGI_ERROR_ACCESS_LOST:
                    self._reduplicate(force=True)
            else:
                self.error = f"AcquireNextFrame: {hr:#x}"
            return None
        if new_image_only and frame_info.LastPresentTime == 0:
            _com_release(texture)
            release()
            self._no_new_image = True
            return None
        try:
            image = self._read_texture(texture)
        finally:
            _com_release(texture)
            release()
        if image is not None and not self._is_blank(image):
            self._last_full = image
        return image

    def _image_from(self, array, region: Optional[Rect]) -> Image.Image:
        try:
            import numpy as np
        except Exception:
            return None
        if region:
            part = self._slice(array, region)
        else:
            part = array
        try:
            height, width = part.shape[:2]
            return Image.frombytes("RGB", (width, height),
                                   np.ascontiguousarray(part),
                                   "raw", self._raw_mode)
        except Exception:
            return None

    def _slice(self, array, region: Rect):
        left, top, _, _ = self.desktop_rect()
        x = int(region[0]) - left
        y = int(region[1]) - top
        w = int(region[2])
        h = int(region[3])
        x = max(0, min(x, array.shape[1] - 1))
        y = max(0, min(y, array.shape[0] - 1))
        w = max(1, min(w, array.shape[1] - x))
        h = max(1, min(h, array.shape[0] - y))
        return array[y:y + h, x:x + w]

    def _read_texture(self, texture) -> Optional[Image.Image]:
        query_interface = _method(texture, 0, HRESULT, ctypes.POINTER(GUID),
                                  ctypes.POINTER(ctypes.c_void_p))
        resource = ctypes.c_void_p()
        if query_interface(ctypes.byref(IID_ID3D11Resource),
                           ctypes.byref(resource)) != S_OK:
            self.error = 'QueryInterface (ID3D11Resource) failed'
            self._ready = False
            return None
        try:
            if not self._ensure_staging():
                return None

            copy_resource = _method(self._context, V_ID3D11_CONTEXT_COPY_RESOURCE,
                                    HRESULT, ctypes.c_void_p, ctypes.c_void_p)
            if copy_resource(self._staging, resource) != S_OK:
                self.error = 'CopyResource failed'
                return None

            map_fn = _method(self._context, V_ID3D11_CONTEXT_MAP, HRESULT,
                             ctypes.c_void_p, wintypes.UINT, ctypes.c_int,
                             wintypes.UINT,
                             ctypes.POINTER(D3D11_MAPPED_SUBRESOURCE))
            unmap_fn = _method(self._context, V_ID3D11_CONTEXT_UNMAP, HRESULT,
                               ctypes.c_void_p, wintypes.UINT)
            mapped = D3D11_MAPPED_SUBRESOURCE()
            if map_fn(self._staging, 0, D3D11_MAP_READ, 0,
                      ctypes.byref(mapped)) != S_OK:
                self.error = 'Map failed'
                return None
            try:
                return self._to_array(mapped, self._staging_size[0],
                                      self._staging_size[1], self._staging_size[2])
            finally:
                unmap_fn(self._staging, 0)
        finally:
            _com_release(resource)

    def _ensure_staging(self) -> bool:
        try:
            get_desc = _method(self._duplication, V_IDXGI_DUPLICATION_GET_DESC,
                               HRESULT, ctypes.POINTER(DXGI_OUTDUPL_DESC))
            desc = DXGI_OUTDUPL_DESC()
            if get_desc(ctypes.byref(desc)) != S_OK:
                self.error = 'IDXGIOutputDuplication::GetDesc failed'
                return False
            width = int(desc.ModeDesc.Width)
            height = int(desc.ModeDesc.Height)
            fmt = int(desc.ModeDesc.Format)
        except Exception as exc:
            self.error = str(exc)
            return False
        if width <= 0 or height <= 0:
            self.error = 'Invalid duplication frame size'
            return False
        if fmt not in _BGRA_FORMATS + _RGBA_FORMATS:
            self.error = f"unsupported desktop format: {fmt}"
            self._ready = False
            return False
        if self._staging_size != (width, height, fmt):
            if not self._create_staging(width, height, fmt):
                return False
        return True

    def _create_staging(self, width: int, height: int, fmt: int) -> bool:
        staging_desc = D3D11_TEXTURE2D_DESC()
        staging_desc.Width = width
        staging_desc.Height = height
        staging_desc.MipLevels = 1
        staging_desc.ArraySize = 1
        staging_desc.Format = fmt
        staging_desc.SampleDesc_Count = 1
        staging_desc.Usage = D3D11_USAGE_STAGING
        staging_desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ
        create_texture2d = _method(self._device, V_ID3D11_DEVICE_CREATE_TEXTURE2D,
                                   HRESULT, ctypes.POINTER(D3D11_TEXTURE2D_DESC),
                                   ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))
        texture = ctypes.c_void_p()
        if create_texture2d(ctypes.byref(staging_desc), None,
                            ctypes.byref(texture)) != S_OK:
            self.error = 'failed to create a staging texture'
            self._ready = False
            return False
        _com_release(self._staging)
        self._staging = texture
        self._staging_size = (width, height, fmt)
        return True

    def _to_array(self, mapped: D3D11_MAPPED_SUBRESOURCE, width: int,
                  height: int, fmt: int):
        try:
            import numpy as np
        except Exception:
            return None
        pitch = int(mapped.RowPitch)
        if pitch <= 0 or height <= 0 or width <= 0:
            return None
        size = pitch * height
        needed = width * 4 * height
        try:
            raw = (ctypes.c_char * size).from_address(mapped.pData)
            buf = np.frombuffer(raw, dtype=np.uint8)
        except Exception:
            return None
        if buf.size < needed:
            return None
        buf = buf[:height * pitch].reshape(height, pitch)
        buf = buf[:, :width * 4].reshape(height, width, 4)
        # Pillow reorders the colors, and only in the captured region.
        self._raw_mode = "BGRX" if fmt in _BGRA_FORMATS else "RGBX"
        return buf.copy()

    def close(self) -> None:
        with self._lock:
            for attr in ("_staging", "_duplication", "_output", "_adapter",
                         "_context", "_device", "_factory"):
                ptr = getattr(self, attr, None)
                if ptr is not None and ptr.value:
                    _com_release(ptr)
                    setattr(self, attr, ctypes.c_void_p())
            self._staging_size = None
            self._ready = False
