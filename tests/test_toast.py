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

PROFILE = Path(tempfile.mkdtemp(prefix="shotmill_toast_"))
os.environ["APPDATA"] = str(PROFILE)

from shotmill.core import toast as toast_module
from shotmill.core.window_geometry import primary_work_area

opened = []
toast_module.open_in_folder = lambda path: opened.append(Path(path))

from shotmill import main as app_main

app = app_main.ShotmillApp()
root = app.root
root.update()

toast = app.toast
target = Path("C:\\Users\\user\\Pictures\\Shotmill\\shot_20261127-200410.png")

toast.show('Screenshot saved', target)
root.update()

assert toast.win.winfo_ismapped(), 'notice not shown'
print('headline:', toast.lbl_title.cget("text"))
assert toast.lbl_title.cget("text") == 'Screenshot saved'
assert toast.lbl_path.cget("text") == str(target), toast.lbl_path.cget("text")

title_need = toast.lbl_title.winfo_reqheight()
path_need = toast.lbl_path.winfo_reqheight()
col_h = toast.text_col.winfo_height()
print(f"column: {col_h} px | heading: {title_need} px| way: {path_need} px")
assert toast.lbl_title.winfo_height() >= title_need, \
    ('headline clipped', toast.lbl_title.winfo_height(), title_need)
assert toast.lbl_path.winfo_height() >= path_need, \
    ('path-cut', toast.lbl_path.winfo_height(), path_need)
assert col_h >= title_need + path_need, (col_h, title_need, path_need)

toast.show('A very long notice heading that should '
            'move on to the second line', target)
root.update()
assert toast.lbl_title.winfo_height() >= toast.lbl_title.winfo_reqheight()
assert toast.text_col.winfo_height() >= (toast.lbl_title.winfo_reqheight()
                                         + toast.lbl_path.winfo_reqheight())
print('two-line notification height:', toast.win.winfo_height())

toast.show('Screenshot saved', target)
root.update()

left, top, right, bottom = primary_work_area()
x = toast.win.winfo_x()
y = toast.win.winfo_y()
w = toast.win.winfo_width()
h = toast.win.winfo_height()
print('notice:', x, y, w, h, '| work-space:', left, top, right, bottom)
assert x + w <= right, (x, w, right)
assert y + h <= bottom, (y, h, bottom)
assert x + w > (right + left) // 2, 'notice'
assert y + h > (bottom + top) // 2, 'notification'

assert toast.lbl_path.bind("<Button-1>"), 'there is no click-through processor on the link'
toast._open()
root.update()
print('openly:', opened)
assert opened == [target], opened

toast.show('Ready')
root.update()
assert not toast.lbl_path.winfo_ismapped(), 'link shown without file'

toast.hide()
root.update()
assert not toast.win.winfo_ismapped(), 'notice not removed'

app.notify_saved('Video saved', target)
app._poll_toast_queue()
root.update()
print('queue:', toast.lbl_title.cget("text"))
assert toast.lbl_title.cget("text") == 'Video saved'
assert toast.win.winfo_ismapped(), 'notification from the queue is not shown'

from screen import grab_widget, grab_widget_dc

out_dir = ROOT / "reports" / "testout"
out_dir.mkdir(parents=True, exist_ok=True)
shot = out_dir / "toast.png"
image = grab_widget(toast.win)
if image.getbbox() is None or max(image.getextrema())[0] > 240:
    image = grab_widget_dc(toast.win)
image.save(shot)
print('snapshot:', shot)

app.on_exit()
print('STATUS: notification ✓')
