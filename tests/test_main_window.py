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

import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

PROFILE = Path(tempfile.mkdtemp(prefix="shotmill_ui_"))
os.environ["APPDATA"] = str(PROFILE)

import tkinter as tk
from tkinter import ttk

from shotmill.main import AUDIO_LABELS, ShotmillApp, pretty_hotkey
from shotmill.core.theme import COLORS
from screen import grab_widget

out = ROOT / "reports" / "testout"
out.mkdir(parents=True, exist_ok=True)

app = ShotmillApp()
root = app.root
root.update()
root.update_idletasks()


def walk(widget):
    for child in widget.winfo_children():
        yield child
        yield from walk(child)


def styled(widget, style):
    try:
        return widget.cget("style") == style
    except Exception:
        return False

assert app.ui.name == "dark", app.ui.name
assert app.ui.colors["surface.0"] == COLORS["dark"]["surface.0"]
root.configure(bg=app.ui.colors["surface.0"])
root.update()
grab_widget(root).save(out / "main_dark.png")
print('dark-themed:', app.ui.name, '| snapshot:', out / "main_dark.png")

titles = [w.cget("text") for w in walk(app._inner)
          if isinstance(w, ttk.Label) and styled(w, "CardTitle.TLabel")]
print('section:', titles)
assert titles == ['Screenshots', 'Video recording', 'Video settings', 'Settings',
                  'Keyboard shortcuts'], titles


def cards_by_title():
    found = {}
    for card in walk(app._inner):
        if not (isinstance(card, ttk.Frame) and styled(card, "Card.TFrame")):
            continue
        names = [w.cget("text") for w in walk(card)
                 if isinstance(w, ttk.Label) and styled(w, "CardTitle.TLabel")]
        if names:
            found[names[0]] = card
    return found

cards = cards_by_title()
assert set(cards) == {'Screenshots', 'Video recording', 'Video settings',
                      'Settings', 'Keyboard shortcuts'}, list(cards)


def labels_of(card):
    return [w.cget("text") for w in walk(card) if isinstance(w, ttk.Label)]

video_labels = labels_of(cards['Video settings'])
print('videocard:', video_labels)
for name in ('Audio', 'Microphone', 'Frames/s', "CRF", 'Max width, px'):
    assert name in video_labels, (name, video_labels)

assert any('video' in text.lower() for text in video_labels), video_labels

general_labels = labels_of(cards['Settings'])
print('setting-card:', general_labels)
for name in ('Audio', 'Microphone', 'Frames/s', "CRF", 'Max width, px'):
    assert name not in general_labels, (name, general_labels)
assert 'Output folder' in general_labels, general_labels
assert 'Theme' in general_labels, general_labels

shot_buttons = [w for w in walk(app._inner)
                if isinstance(w, ttk.Button) and w.cget("text") in
                ('All screens', 'Active window', 'Select region', 'Create GIF')]
print('snapshot:', [(b.cget("text"), b.cget("style")) for b in shot_buttons])
assert len(shot_buttons) == 2, len(shot_buttons)
assert [b.cget("text") for b in shot_buttons] == ['Select region', 'Create GIF'], shot_buttons
accent = [b for b in shot_buttons if b.cget("style") == "Accent.TButton"]
assert len(accent) == 1 and accent[0].cget("text") == 'Select region', accent

assert not hasattr(app, "btn_install"), 'the installation button remains in the program'
assert not hasattr(app, "files_tree"), 'the program has a list of files'
assert not hasattr(app, "save_display"), 'the choice of the mode of preservation'
radios = [w for w in walk(app._inner) if isinstance(w, ttk.Radiobutton)]
print('radio switches:', radios)
assert not radios, 'there are round switches in the window'

print('pause:', app.btn_pause.cget("state"))
assert "disabled" in str(app.btn_pause.cget("state"))

assert app.chk_region_var.get() is False
app.chk_region.command = None
app.chk_region._on_press()
root.update()
print('checkbox:', app.chk_region_var.get())
assert app.chk_region_var.get() is True
app.chk_region._on_press()
root.update()
assert app.chk_region_var.get() is False

app.chk_region.command = app.choose_record_region
app.chk_region._on_press()
root.update()
print('status after inclusion “Only the area”":',
      app.lbl_status.cget("text"))
assert app.chk_region_var.get() is True
app.chk_region._on_press()
root.update()
assert app.chk_region_var.get() is False
app.chk_region.command = None

print('sound:', app.audio_display.get(), "->", app.audio_mode.get())
assert app.audio_display.get() == AUDIO_LABELS[app.audio_mode.get()]
app.audio_display.set(AUDIO_LABELS["mic"])
app._on_audio_picked()
assert app.audio_mode.get() == "mic", app.audio_mode.get()
app.audio_display.set(AUDIO_LABELS["system"])
app._on_audio_picked()
assert app.audio_mode.get() == "system"

app.btn_theme_light.invoke()
root.update()
assert app.ui.name == "light", app.ui.name
assert app.ui.colors["surface.0"] == COLORS["light"]["surface.0"]
assert app.settings.get("theme") == "light", app.settings.get("theme")
assert app.btn_theme_light.cget("style") == "Accent.TButton", app.btn_theme_light.cget("style")
assert app.btn_theme_dark.cget("style") == "TButton", app.btn_theme_dark.cget("style")
grab_widget(root).save(out / "main_light.png")
print('bright-themed:', app.ui.name, '| snapshot:', out / "main_light.png")

accent_light = [b for b in shot_buttons if b.cget("text") == 'Select region']
assert accent_light and accent_light[0].cget("style") == "Accent.TButton"

app.btn_theme_dark.invoke()
root.update()
assert app.ui.name == "dark", app.ui.name

files_dir = Path(tempfile.mkdtemp(prefix="shotmill_files_"))
print('file-folder:', app.files_dir.get())
assert app.files_dir.get() == app.settings.get("files_dir")
assert app.settings.get("shots_dir") is None, "there's still a file of pictures"
assert app.settings.get("videos_dir") is None, "there's still a video folder"
labels = [w.cget("text") for w in walk(app._inner)
          if isinstance(w, ttk.Label) and styled(w, "CardBody.TLabel")]
print('signatures:', labels[:6])
assert 'Output folder' in labels, labels
assert 'Screenshot folder' not in labels
assert 'Video folder' not in labels
assert 'Preservation of the picture' not in labels

app.files_dir.set(str(files_dir))
deadline = time.time() + 3
while time.time() < deadline and app._save_job is not None:
    root.update()
    time.sleep(0.05)
root.update()
saved_path = PROFILE / "Shotmill" / "settings.json"
saved = saved_path.read_text(encoding="utf-8")
print('setting-file:', saved_path)
data = json.loads(saved)
assert data["files_dir"] == str(files_dir), data.get("files_dir")
assert "shots_dir" not in data and "videos_dir" not in data, data.keys()
assert '"audio_mode"' in saved and '"theme"' in saved
assert "save_mode" not in data, 'there is still a mode of saving the picture'

assert set(app.hotkey_rows) == {"region_shot", "toggle_record"}, app.hotkey_rows
region_text = app.hotkey_rows["region_shot"][0].cget("text")
record_text = app.hotkey_rows["toggle_record"][0].cget("text")
print('hot-key:', region_text, "|", record_text)
assert region_text == "Print Screen", region_text
assert record_text == "Ctrl+Shift+R", record_text

for key, (_value, button) in app.hotkey_rows.items():
    assert button.cget("text") == 'Change', (key, button.cget("text"))

assert app.hotkeys is not None, 'hot keys not registered'
print('Print Screen is registered:', app.hotkeys.registered("region_shot"))
assert app.hotkeys.registered("region_shot")

assert pretty_hotkey("<print_screen>") == "Print Screen"
assert pretty_hotkey("<ctrl>+<print_screen>") == "Ctrl+Print Screen"
assert pretty_hotkey("<ctrl>+<shift>+r") == "Ctrl+Shift+R"

app.canvas.yview_moveto(0.0)
root.update()
before = app.canvas.yview()[0]

app.btn_record.event_generate("<MouseWheel>", delta=-120)
root.update()
after = app.canvas.yview()[0]
print('wheel-wheel:', before, "->", after)
assert after > before, "the mouse wheel doesn't scroll through the window"

app.canvas.yview_moveto(1.0)
root.update()
grab_widget(root).save(out / "main_light_bottom.png")
print('bottom-shot:', out / "main_light_bottom.png")

app.canvas.yview_moveto(1.0)
root.update()
grab_widget(root).save(out / "main_settings_dark.png")
print('snapshot:', out / "main_settings_dark.png")

assert app.chk_autostart.frame.winfo_exists(), "there's no autoload checkbox"
assert app.chk_autostart.text_label.cget("text") == 'Start with Windows'
print('checkbox:', app.autostart_var.get())

if app.tray is not None and not app.tray.error:
    app.on_close()
    root.update()
    print('after the window closes: hidden =', app._hidden)
    assert app._hidden, 'the window closed instead of folding into a tray'
    assert not root.winfo_ismapped(), 'the window remained on the screen'
    app.show_window()
    root.update()
    assert root.winfo_ismapped(), "the window didn't come back on Tray's command"
    print('window closing: left in tremble ✓')
else:
    print('tray is not available - closing check missed')

try:
    app.hotkeys.stop()
    app.tray.stop()
except Exception:
    pass
root.destroy()
print('Status: Main window ✓')
