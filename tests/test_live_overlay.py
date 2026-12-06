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
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import tkinter as tk

from shotmill.core.capture import ScreenCapture
from shotmill.core.drawing_overlay import DrawingSession
from shotmill.core.recindicator import RecordIndicator
from shotmill.core.strokes import StrokeStore
from shotmill.core.window_geometry import primary_work_area
from screen import grab_widget

GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020

out = ROOT / "reports" / "testout"
out.mkdir(parents=True, exist_ok=True)

root = tk.Tk()
root.withdraw()
cap = ScreenCapture()
virtual = cap.virtual_geometry()

session = DrawingSession(root, virtual, StrokeStore(), mode="live",
                         region=None, save_dir=str(out))
root.update()

print('phase:', session.phase, '| region:', session.region)
assert session.phase == "draw", session.phase
assert session.panel.winfo_ismapped(), 'toolbar not shown'
assert not session.cursor_hint.winfo_ismapped(), 'hint of choosing an area extra'

hwnd = int(session.surface.wm_frame(), 16)
style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
print('the layer is transparent to the mouse (wrapping)):', bool(style & WS_EX_TRANSPARENT))
assert style & WS_EX_TRANSPARENT, 'the layer intercepts the clicks of other programs'
inner_style = ctypes.windll.user32.GetWindowLongW(session.surface.winfo_id(),
                                                   GWL_EXSTYLE)
assert inner_style & WS_EX_TRANSPARENT, 'no flag on the Tk window'

labels = []
for child in session.panel.winfo_children():
    for inner in child.winfo_children():
        for body in inner.winfo_children():
            for row in body.winfo_children():
                for button in row.winfo_children():
                    labels.append(button)
print('buttons:', len(labels))
assert labels, 'blank-panel'

wa = primary_work_area()
print('work area of the main monitor:', wa)
widget = session.panel
print(f"panel: geometry={widget.winfo_geometry()} "
      f"x={widget.winfo_x()} y={widget.winfo_y()}")
assert widget.winfo_x() >= wa[0], widget.winfo_x()
assert widget.winfo_y() >= wa[1], widget.winfo_y()

panel_bottom = widget.winfo_y() + widget.winfo_height()
assert panel_bottom >= wa[3] - 60, (
    'panel not at the bottom of the screen', panel_bottom, wa)
panel_center = widget.winfo_x() + widget.winfo_width() // 2
assert abs(panel_center - (wa[0] + (wa[2] - wa[0]) // 2)) <= 40, (
    'panel off-center', panel_center, wa)

grab_widget(session.panel).save(out / "live_panel_ui.png")
print('live panel:', out / "live_panel_ui.png")
session.close()

stopped = []
paused = []
indicator = RecordIndicator(root, lambda: stopped.append(True),
                             lambda: paused.append(True))
root.update()
assert not indicator.win.winfo_ismapped(), 'indicator'

indicator.show(virtual)
root.update()
print('indicator:', indicator.win.winfo_geometry(),
      '| inscription:', indicator.lbl_state.cget("text"))
assert indicator.win.winfo_ismapped(), "the indicator didn't appear"
assert indicator.lbl_state.cget("text") == 'Recording'
assert indicator.lbl_timer.cget("text") == "00:00"

left = indicator.win.winfo_x()
top = indicator.win.winfo_y()
right = left + indicator.win.winfo_width()
bottom = top + indicator.win.winfo_height()
print('indicator (full screen)):', left, top, right, bottom)
assert right <= wa[2], (right, wa)
assert bottom <= wa[3], (bottom, wa)

assert left <= wa[0] + 40, ('marker', left, wa)
assert bottom >= wa[3] - 40, ('low-lighter', bottom, wa)

region = (virtual[0] + 200, virtual[1] + 150, 640, 400)
indicator.show(virtual, region)
root.update()
left = indicator.win.winfo_x()
top = indicator.win.winfo_y()
right = left + indicator.win.winfo_width()
bottom = top + indicator.win.winfo_height()
print('subfield:', left, top, right, bottom, '| region:', region)

assert top >= region[1] + region[3], ('pointer', top, region)
assert top - (region[1] + region[3]) <= 40, ('pointer', top, region)

region_center = region[0] + region[2] // 2
indicator_center = left + (right - left) // 2
assert abs(indicator_center - region_center) <= 40, (indicator_center, region)

indicator.update_state(75)
root.update()
print('timer:', indicator.lbl_timer.cget("text"))
assert indicator.lbl_timer.cget("text") == "01:15", indicator.lbl_timer.cget("text")

assert not hasattr(indicator, "lbl_frames"), "there's footage in the indicator again"

indicator.update_state(10, paused=True)
root.update()
assert indicator.lbl_state.cget("text") == 'Pause', indicator.lbl_state.cget("text")

indicator.btn_pause.invoke()
root.update()
print('pause button pressed:', paused)
assert paused, 'the "pause" button didn\'t cause a pause'

indicator.btn_stop.invoke()
root.update()
print('stop button pressed:', stopped)
assert stopped, 'the stop button did not cause a stop'

grab_widget(indicator.win).save(out / "record_indicator_ui.png")
print('indicator:', out / "record_indicator_ui.png")

indicator.hide()
root.update()
assert not indicator.win.winfo_ismapped(), "indicator didn't hide"
indicator.close()

print('Status: live-mode and indicator ✓')
root.destroy()
