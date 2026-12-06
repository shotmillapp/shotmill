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

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PROFILE = Path(tempfile.mkdtemp(prefix="shotmill_tray_"))
os.environ["APPDATA"] = str(PROFILE)

from shotmill import main as app_main
from shotmill.core.tray import Tray

app = app_main.ShotmillApp()
root = app.root
root.update()

tray = app.tray
assert tray is not None, 'tray not created'
assert tray.default_label == 'Open Shotmill', tray.default_label

menu = tray.build_menu()
items = [(item.text, item.default) for item in menu.items]
print('tree:', items)
defaults = [text for text, is_default in items if is_default]
print('default point (click on the icon)):', defaults)
assert defaults == ['Open Shotmill'], defaults

texts = [text for text, _is_default in items]
assert 'Create GIF' in texts, texts
assert 'Video recording' in texts, texts

called = []
probe = Tray(
    "Shotmill",
    [('Region screenshot', lambda: called.append('snapshot')),
     ('Open Shotmill', lambda: called.append('window'))],
    lambda: called.append('window'),
    default_label='Open Shotmill',
)
probe.build_menu()(None)
print('click:', called)
assert called == ['window'], called


class FakeControl:
    def __init__(self, paused=False, stopped=False):
        self.paused = paused
        self.stopped = stopped

app._gif_control = FakeControl()
app._gif_started = 1.0
app._refresh_tray()
texts = [item.text for item in app.tray.build_menu().items]
print('tray-menu during recording:', texts)
assert 'Pause GIF recording' in texts, texts
assert 'Stop GIF recording' in texts, texts

app._gif_control.paused = True
app._refresh_tray()
texts = [item.text for item in app.tray.build_menu().items]
print('pause-line:', texts)
assert 'Resume GIF recording' in texts, texts

app._gif_control = None
app._gif_started = 0.0
app._refresh_tray()
texts = [item.text for item in app.tray.build_menu().items]
print('post-record:', texts)
assert 'Pause GIF recording' not in texts, texts
assert 'Stop GIF recording' not in texts, texts

app.on_exit()
try:
    root.destroy()
except Exception:
    pass
print('STATUS: Trey ✓')
