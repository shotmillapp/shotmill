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
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path

import numpy as np
import tkinter as tk

sys.path.insert(0, str(Path.cwd() / "app"))
from core.dxgi_capture import (
    D3D11_MAPPED_SUBRESOURCE, D3D11_TEXTURE2D_DESC, DXGI_OUTDUPL_DESC,
    DXGI_OUTDUPL_FRAME_INFO, GUID, HRESULT, IID_ID3D11Resource,
    V_ID3D11_CONTEXT_COPY_RESOURCE, V_ID3D11_CONTEXT_FLUSH, V_ID3D11_CONTEXT_MAP,
    V_ID3D11_CONTEXT_UNMAP, V_ID3D11_DEVICE_CREATE_TEXTURE2D,
    V_IDXGI_DUPLICATION_ACQUIRE_NEXT_FRAME,
    V_IDXGI_DUPLICATION_RELEASE_FRAME, _method,
)
from core.dxgi_capture import DxgiCapture

root = tk.Tk()
root.title("DXGI probe")
root.geometry("400x300+100+100")
root.configure(bg="#ff0000")
canvas = tk.Canvas(root, width=400, height=300, bg="#00ff00", highlightthickness=0)
canvas.pack()
root.update()


def spin():
    deadline = time.time() + 12
    while time.time() < deadline:
        root.update()
        time.sleep(0.02)

threading.Thread(target=spin, daemon=True).start()
time.sleep(1.0)


def grab_raw(cap, flush_before_map=True):
    acquire = _method(cap._duplication, V_IDXGI_DUPLICATION_ACQUIRE_NEXT_FRAME,
                      HRESULT, wintypes.UINT,
                      ctypes.POINTER(DXGI_OUTDUPL_FRAME_INFO),
                      ctypes.POINTER(ctypes.c_void_p))
    info = DXGI_OUTDUPL_FRAME_INFO()
    texture = ctypes.c_void_p()
    hr = acquire(2000, ctypes.byref(info), ctypes.byref(texture))
    if hr != 0:
        return None, f"acquire {hr:#x}"
    release = _method(cap._duplication, V_IDXGI_DUPLICATION_RELEASE_FRAME, HRESULT)
    try:
        query_interface = _method(texture, 0, HRESULT, ctypes.POINTER(GUID),
                                  ctypes.POINTER(ctypes.c_void_p))
        resource = ctypes.c_void_p()
        query_interface(ctypes.byref(IID_ID3D11Resource), ctypes.byref(resource))

        get_desc = _method(cap._duplication, 7, HRESULT,
                           ctypes.POINTER(DXGI_OUTDUPL_DESC))
        desc = DXGI_OUTDUPL_DESC()
        get_desc(ctypes.byref(desc))
        width = int(desc.ModeDesc.Width)
        height = int(desc.ModeDesc.Height)
        fmt = int(desc.ModeDesc.Format)

        staging_desc = D3D11_TEXTURE2D_DESC()
        staging_desc.Width = width
        staging_desc.Height = height
        staging_desc.MipLevels = 1
        staging_desc.ArraySize = 1
        staging_desc.Format = fmt
        staging_desc.SampleDesc_Count = 1
        staging_desc.Usage = 3
        staging_desc.CPUAccessFlags = 0x20000
        staging = ctypes.c_void_p()
        create = _method(cap._device, V_ID3D11_DEVICE_CREATE_TEXTURE2D, HRESULT,
                         ctypes.POINTER(D3D11_TEXTURE2D_DESC), ctypes.c_void_p,
                         ctypes.POINTER(ctypes.c_void_p))
        hr = create(ctypes.byref(staging_desc), None, ctypes.byref(staging))
        if hr != 0:
            return None, f"staging {hr:#x}"

        copy_resource = _method(cap._context, V_ID3D11_CONTEXT_COPY_RESOURCE,
                                HRESULT, ctypes.c_void_p, ctypes.c_void_p)
        hr = copy_resource(staging, resource)
        if hr != 0:
            return None, f"copy {hr:#x}"

        if flush_before_map:
            flush = _method(cap._context, V_ID3D11_CONTEXT_FLUSH, HRESULT)
            flush()

        mapped = D3D11_MAPPED_SUBRESOURCE()
        map_fn = _method(cap._context, V_ID3D11_CONTEXT_MAP, HRESULT,
                         ctypes.c_void_p, wintypes.UINT, ctypes.c_int,
                         wintypes.UINT, ctypes.POINTER(D3D11_MAPPED_SUBRESOURCE))
        hr = map_fn(staging, 0, 1, 0, ctypes.byref(mapped))
        if hr != 0:
            return None, f"map {hr:#x}"
        try:
            raw = ctypes.string_at(mapped.pData, mapped.RowPitch * height)
            buf = np.frombuffer(raw, dtype=np.uint8)[:width * 4 * height]
            buf = buf.reshape(height, width, 4)
            rgb = buf[:, :, [2, 1, 0]] if fmt in (87, 91) else buf[:, :, 0:3]
            return np.ascontiguousarray(rgb), None
        finally:
            unmap = _method(cap._context, V_ID3D11_CONTEXT_UNMAP, HRESULT,
                            ctypes.c_void_p, wintypes.UINT)
            unmap(staging, 0)
    finally:
        release()

cap = DxgiCapture()
for flush in (False, True):
    arr, err = grab_raw(cap, flush)
    if arr is None:
        print(f"flush={flush}: mistake {err}")
        continue
    print(f"flush={flush}: mean={arr.mean():.2f} max={arr.max()} "
          f"unique={len(np.unique(arr))}")
    region = arr[100:400, 100:500]
    print(f"   in the window area: mean={region.mean():.2f} max={region.max()}")
    out = Path("reports/testout")
    Image = __import__("PIL.Image", fromlist=["Image"]).Image
    Image.fromarray(arr[::-1]).save(out / f"probe_flush{int(flush)}.png")
cap.close()
root.destroy()
