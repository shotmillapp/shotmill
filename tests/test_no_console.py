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

import inspect
import io
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from shotmill.core import recorder

captured = {}
real_popen = subprocess.Popen


def fake_popen(cmd, **kwargs):
    captured["cmd"] = cmd
    captured["kwargs"] = kwargs
    return object()

subprocess.Popen = fake_popen
try:
    recorder.hidden_popen(["ffmpeg", "-version"], stdin=subprocess.DEVNULL)
finally:
    subprocess.Popen = real_popen

assert captured, "hidden_popen didn't call Pope"
kwargs = captured["kwargs"]
flags = kwargs.get("creationflags", 0)
print('launcher:', flags)
if os.name == "nt":
    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    assert no_window, 'there is no CREATE_NO_WINDOW in Python'
    assert flags & no_window, ('console window is not prohibited', flags)
else:
    assert "creationflags" not in kwargs, kwargs

source = inspect.getsource(recorder.Recorder.start)
assert "hidden_popen" in source, 'recorder launches ffmpeg directly'

from shotmill.core import gifexport

gif_captured = {}


class FakeProc:
    def __init__(self):
        self.stdin = io.BytesIO()
        self.pid = 999999


def fake_popen_gif(cmd, **kwargs):
    gif_captured["cmd"] = cmd
    gif_captured["kwargs"] = kwargs
    return FakeProc()

subprocess.Popen = fake_popen_gif
try:
    writer = gifexport._FfmpegWriter(Path(tempfile.gettempdir()) / "shotmill_probe.gif",
                                     100, 100, 10)

    for _ in range(20):
        writer.write(Image.new("RGB", (100, 100), (10, 20, 30)))
finally:
    subprocess.Popen = real_popen

assert gif_captured, 'GIF exporter did not launch ffmpeg'
gif_flags = gif_captured["kwargs"].get("creationflags", 0)
print('launch flags (GIFs)):', gif_flags)
if os.name == "nt":
    assert gif_flags & no_window, ('console window is not prohibited (GIF))', gif_flags)
else:
    assert "creationflags" not in gif_captured["kwargs"], gif_captured["kwargs"]

run_captured = {}


def fake_run(cmd, **kwargs):
    run_captured["cmd"] = cmd
    run_captured["kwargs"] = kwargs

    class Done:
        returncode = 0
        stderr = b""

    return Done()

real_run = subprocess.run
subprocess.run = fake_run
try:
    recorder.hidden_run(["ffmpeg", "-version"], capture_output=True)
finally:
    subprocess.run = real_run

assert run_captured, "hidden_run didn't run"
run_flags = run_captured["kwargs"].get("creationflags", 0)
print('launch flags (finalization)):', run_flags)
if os.name == "nt":
    assert run_flags & no_window, ('console window is not prohibited (finalization))', run_flags)
else:
    assert "creationflags" not in run_captured["kwargs"], run_captured["kwargs"]

for name in ("_finalize",):
    source = inspect.getsource(getattr(recorder.Recorder, name))
    assert "hidden_run(" in source, f"{name} ffmpeg launches without window ban"
    assert "subprocess.run(" not in source, f"{name} launches ffmpeg directly"

assert not hasattr(recorder.Recorder, "_burn_overlay"), (
    'the abstract is superimposed again with a separate passage - the video is encoded twice')

import ast

SPAWN_ATTRS = {"run", "Popen", "call", "check_call", "check_output"}
GUI_COMMANDS = ("explorer",)
violations = []
for path in sorted((ROOT / "shotmill").rglob("*.py")):
    if path.name == "process.py":
        continue
    text = path.read_text(encoding="utf-8-sig")
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        violations.append(f"{path.name}: misunderstood ({exc})")
        continue
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not (isinstance(func, ast.Attribute)
                and isinstance(func.value, ast.Name)
                and func.value.id == "subprocess"
                and func.attr in SPAWN_ATTRS):
            continue
        call_text = ast.get_source_segment(text, node) or ""
        if "creationflags" in call_text:
            continue
        if any(cmd in call_text for cmd in GUI_COMMANDS):
            continue
        violations.append(f"{path.relative_to(ROOT)}: {call_text.splitlines()[0][:80]}")

assert not violations, 'processes start without banning the console window:\n' + "\n".join(violations)
print('no direct launches without creationflags ✓')

from shotmill.core.ffmpeg import FFMPEG

if "imageio_ffmpeg" in FFMPEG:
    import imageio_ffmpeg._utils as iou

    imageio_flags = iou._popen_kwargs().get("creationflags", 0)
    print('flags of imageio-ffmpeg:', imageio_flags)
    if os.name == "nt":
        assert imageio_flags & no_window, ('imageio-ffmpeg launches ffmpeg with window', imageio_flags)
else:
    print('ffmpeg:', FFMPEG)

print('ffmpeg launches without console window ✓')

print('Status: no console window ✓')
