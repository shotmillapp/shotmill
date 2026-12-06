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
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PROFILE = Path(tempfile.mkdtemp(prefix="shotmill_keys_"))
os.environ["APPDATA"] = str(PROFILE)

import tkinter as tk

from shotmill.core.hotkeys import (MOD_CONTROL, MOD_SHIFT, HotkeyRegistry, KeySuppressor,
                           parse_combination, pynput_supports)
from shotmill.core.hotkey_picker import HotkeyPicker, describe_event
from shotmill.core.settings import Settings

parsed = parse_combination("<ctrl>+<shift>+r")
print("ctrl+shift+r:", parsed)
assert parsed is not None
vk, modifiers, modifier_vks = parsed
assert vk == 0x52, vk
assert modifiers == MOD_CONTROL | MOD_SHIFT, modifiers
assert len(modifier_vks) == 2, modifier_vks

parsed = parse_combination("<print_screen>")
print("print screen:", parsed)
assert parsed is not None
assert parsed[0] == 0x2C, parsed
assert parsed[1] == 0, parsed

parsed = parse_combination("f5")
print("f5:", parsed)
assert parsed is not None and parsed[0] == 0x74, parsed

assert parse_combination("<ctrl>") is None, 'keyless'
assert parse_combination("") is None
assert parse_combination('<no, no>') is None

assert pynput_supports("<ctrl>+r") is True
assert pynput_supports("<print_screen>") is False
assert pynput_supports("<ctrl>+<up>") is False

fired = []
suppressor = KeySuppressor(vk=0x2C, modifier_vks=(),
                            callback=lambda: fired.append("prtsc"))

assert suppressor._handle_event(0x2C, True) is True
print('Print Screen intercepted and redeemed:', fired)
assert fired == ["prtsc"], fired
assert suppressor.fired == 1

assert suppressor._handle_event(0x2C, True) is True
assert fired == ["prtsc"], fired

assert suppressor._handle_event(0x2C, False) is True

assert suppressor._handle_event(0x2C, True) is True
assert fired == ["prtsc", "prtsc"], fired

assert suppressor._handle_event(0x41, True) is False
assert fired == ["prtsc", "prtsc"], fired

combo = KeySuppressor(vk=0x52, modifier_vks=(0x11, 0x10),
                       callback=lambda: fired.append("r"))
assert combo._handle_event(0x11, True) is False, 'ctrl cannot be extinguished'
assert combo._handle_event(0x10, True) is False, 'shift cannot be extinguished'
assert fired == ["prtsc", "prtsc"], 'it worked without a keyboard'
assert combo._handle_event(0x52, True) is True
assert fired == ["prtsc", "prtsc", "r"], fired

combo3 = KeySuppressor(vk=0x53, modifier_vks=(0x11,),
                        callback=lambda: fired.append("s"))
assert combo3._handle_event(0xA2, True) is False
assert combo3._handle_event(0x53, True) is True
assert fired == ["prtsc", "prtsc", "r", "s"], fired

combo2 = KeySuppressor(vk=0x54, modifier_vks=(0x11,),
                        callback=lambda: fired.append("t"))
assert combo2._handle_event(0x54, True) is False, 'worked without ctrl'
assert combo2._handle_event(0x11, True) is True
assert fired == ["prtsc", "prtsc", "r", "s", "t"], fired
print('combination with modifiers: OK')

root = tk.Tk()
root.withdraw()


class FakeEvent:
    def __init__(self, keysym, state=0):
        self.keysym = keysym
        self.state = state

assert describe_event(FakeEvent("r", 0x0004 | 0x0001)) == "<ctrl>+<shift>+r"
assert describe_event(FakeEvent("R", 0x0001)) == "<shift>+r"
assert describe_event(FakeEvent("Print")) == "<print_screen>"
assert describe_event(FakeEvent("F5")) == "<f5>"
assert describe_event(FakeEvent("Shift_L")) is None
print('description of the presses: OK')

picker = HotkeyPicker(root, 'Set keyboard shortcut')
picker._on_key(FakeEvent("k", 0x0004))
root.update()
print('chosen:', picker.result)
assert picker.result == "<ctrl>+k", picker.result

picker = HotkeyPicker(root, 'Set keyboard shortcut')
assert picker.win.bind("<Escape>"), 'Esc is not assigned'
picker._close(None)
root.update()
assert picker.result is None, picker.result
print('cancellation: okay')

fired = []
registry = HotkeyRegistry()
registry.set({
    "region_shot": ("<print_screen>", lambda: fired.append("shot")),
    "toggle_record": ("<ctrl>+<shift>+r", lambda: fired.append("record")),
})
registry.start()
print('registered:', registry.registered("region_shot"),
      registry.registered("toggle_record"))
assert registry.registered("region_shot"), 'Print Screen is not registered'
assert registry.registered("toggle_record"), 'Ctrl+Shift+R is not registered'
assert registry.description("region_shot") == "<print_screen>"
registry.stop()
assert not registry.registered("region_shot")

config_dir = PROFILE / "Shotmill"
config_dir.mkdir(parents=True, exist_ok=True)
(config_dir / "settings.json").write_text(json.dumps({
    "hotkeys": {"region_shot": "<ctrl>+<print_screen>",
                "toggle_record": "<ctrl>+<shift>+r"}
}), encoding="utf-8")
settings = Settings()
print('post-transfer:', settings.hotkeys["region_shot"])
assert settings.hotkeys["region_shot"] == "<print_screen>", settings.hotkeys

settings.set_hotkey("region_shot", "<ctrl>+<shift>+s")
saved = json.loads((config_dir / "settings.json").read_text(encoding="utf-8"))
print('shift:', saved["hotkeys"])
assert saved["hotkeys"]["region_shot"] == "<ctrl>+<shift>+s"

root.destroy()
print('STATUS: Hot keys ✓')
