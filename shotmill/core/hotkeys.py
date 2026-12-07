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
from typing import Callable, Dict, List, Optional, Tuple

from .keyhook import KeyboardHook

try:
    from pynput import keyboard
except Exception:
    keyboard = None

VK_CONTROL = 0x11
VK_SHIFT = 0x10
VK_ALT = 0x12
VK_LWIN = 0x5B
VK_RWIN = 0x5C
VK_C = 0x43

ALL_MODIFIER_VKS = (VK_CONTROL, VK_SHIFT, VK_ALT, VK_LWIN, VK_RWIN)

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

SPECIAL_KEYS = {
    "print_screen": 0x2C, "prtsc": 0x2C,
    "esc": 0x1B, "escape": 0x1B,
    "enter": 0x0D, "return": 0x0D,
    "space": 0x20, "tab": 0x09, "backspace": 0x08,
    "delete": 0x2E, "insert": 0x2D,
    "home": 0x24, "end": 0x23,
    "page_up": 0x21, "page_down": 0x22,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "caps_lock": 0x14, "num_lock": 0x90, "scroll_lock": 0x91,
}
for _index in range(1, 13):
    SPECIAL_KEYS[f"f{_index}"] = 0x6F + _index

MODIFIER_KEYS = {
    "ctrl": (VK_CONTROL, MOD_CONTROL),
    "shift": (VK_SHIFT, MOD_SHIFT),
    "alt": (VK_ALT, MOD_ALT),
}


class HotkeyManager:
    def __init__(self, mapping: Dict[str, Callable[[], None]]) -> None:
        self.mapping = {k: v for k, v in mapping.items() if k}
        self._listener = None
        self.error: Optional[str] = None

    def start(self) -> None:
        if keyboard is None or not self.mapping:
            return
        try:
            self._listener = keyboard.GlobalHotKeys(self.mapping)
            self._listener.daemon = True
            self._listener.start()
        except Exception as exc:
            self.error = str(exc)
            self._listener = None

    def stop(self) -> None:
        if self._listener is not None:
            try:
                self._listener.stop()
            except Exception:
                pass
            self._listener = None


class GlobalHotkey:
    def __init__(self, vk: int, modifiers: int = MOD_CONTROL, hotkey_id: int = 0xB01) -> None:
        self.vk = vk
        self.modifiers = modifiers
        self.hotkey_id = hotkey_id
        self._thread: Optional[threading.Thread] = None
        self._tid = 0
        self._stop = threading.Event()
        self.registered = False

    def start(self, callback: Callable[[], None]) -> bool:
        self._thread = threading.Thread(target=self._loop, args=(callback,),
                                        name=f"hotkey-{self.hotkey_id}", daemon=True)
        self._thread.start()
        return self.registered

    def _loop(self, callback: Callable[[], None]) -> None:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        self._tid = kernel32.GetCurrentThreadId()
        if not user32.RegisterHotKey(None, self.hotkey_id,
                                     self.modifiers | MOD_NOREPEAT, self.vk):
            return
        self.registered = True
        msg = wintypes.MSG()
        try:
            while not self._stop.is_set():
                result = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if result in (0, -1):
                    break
                if msg.message == WM_HOTKEY and msg.wParam == self.hotkey_id:
                    try:
                        callback()
                    except Exception:
                        pass
        finally:
            try:
                user32.UnregisterHotKey(None, self.hotkey_id)
            except Exception:
                pass
            self.registered = False

    def stop(self) -> None:
        self._stop.set()
        if self._tid:
            try:
                ctypes.windll.user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
            except Exception:
                pass
        if self._thread:
            self._thread.join(timeout=2.0)
        self._thread = None


class KeyWatcher:
    def __init__(self, vk: int = VK_C, modifier: int = VK_CONTROL,
                 allow_shift: bool = True,
                 extra_modifiers: tuple = (),
                 exact: bool = False) -> None:
        self.vk = vk
        self.modifier = modifier
        self.allow_shift = allow_shift
        # exact: no other Ctrl/Shift/Alt/Win may be held, like RegisterHotKey.
        self.exact = exact

        self.modifiers = tuple([modifier] if modifier else []) + tuple(extra_modifiers)
        self.fired = 0
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()

    def start(self, callback: Callable[[], None]) -> bool:
        self._thread = threading.Thread(target=self._loop, args=(callback,),
                                        name="keywatch", daemon=True)
        self._thread.start()
        return True

    def _loop(self, callback: Callable[[], None]) -> None:
        user32 = ctypes.windll.user32
        was_down = False
        while not self._stop.is_set():
            try:
                key = user32.GetAsyncKeyState(self.vk) & 0x8000
                shift = user32.GetAsyncKeyState(VK_SHIFT) & 0x8000
                mods = all(user32.GetAsyncKeyState(m) & 0x8000
                           for m in self.modifiers)
            except Exception:
                return
            if self.exact:
                # Fire only when the key itself goes down with exactly the
                # right modifiers; releasing an extra modifier later does not.
                down = bool(key)
                fire = (down and not was_down and mods
                        and not extra_modifier_down(self.modifiers))
            else:
                down = bool(key) and mods
                fire = down and not was_down
            if fire and (self.allow_shift or not shift):
                self.fired += 1
                try:
                    callback()
                except Exception:
                    pass

                time.sleep(0.05)
                while not self._stop.is_set():
                    if not (user32.GetAsyncKeyState(self.vk) & 0x8000):
                        break
                    time.sleep(0.02)
            was_down = down
            time.sleep(0.02)

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=1.0)
        self._thread = None


def _char_vk(char: str) -> Optional[int]:
    if len(char) == 1 and char.isascii():
        if char.isalpha():
            return ord(char.upper())
        if char.isdigit():
            return ord(char)
    try:
        result = ctypes.windll.user32.VkKeyScanW(ord(char))
    except Exception:
        return None
    if result is None or result < 0:
        return None
    return result & 0xFF


def parse_combination(description: str) -> Optional[Tuple[int, int, Tuple[int, ...]]]:
    if not description:
        return None
    parts = [part.strip().lower() for part in description.split("+") if part.strip()]
    if not parts:
        return None
    modifiers = 0
    modifier_vks: List[int] = []
    key_vk: Optional[int] = None
    for part in parts:
        if part.startswith("<") and part.endswith(">"):
            name = part[1:-1]
            if name in MODIFIER_KEYS:
                vk, mask = MODIFIER_KEYS[name]
                modifiers |= mask
                modifier_vks.append(vk)
                continue
            if name in SPECIAL_KEYS and key_vk is None:
                key_vk = SPECIAL_KEYS[name]
                continue
            return None
        if len(part) == 1 and key_vk is None:
            key_vk = _char_vk(part)
            if key_vk is None:
                return None
            continue

        if part in SPECIAL_KEYS and key_vk is None:
            key_vk = SPECIAL_KEYS[part]
            continue
        return None
    if key_vk is None:
        return None
    return key_vk, modifiers, tuple(modifier_vks)

MODIFIER_VK_ALIASES = {
    0xA0: VK_SHIFT, 0xA1: VK_SHIFT,
    0xA2: VK_CONTROL, 0xA3: VK_CONTROL,
    0xA4: VK_ALT, 0xA5: VK_ALT,
}


def normalize_vk(vk: int) -> int:
    return MODIFIER_VK_ALIASES.get(vk, vk)


def _key_down(vk: int) -> bool:
    return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)


def extra_modifier_down(required: tuple) -> bool:
    """True when Ctrl, Shift, Alt or Win is held but not part of the shortcut.

    RegisterHotKey matches modifiers exactly; the fallbacks use this so that
    PrtScr does not also fire on Shift+PrtScr or Win+PrtScr.
    """
    for vk in ALL_MODIFIER_VKS:
        if vk in required:
            continue
        try:
            if _key_down(vk):
                return True
        except Exception:
            return False
    return False


class KeySuppressor:
    def __init__(self, vk: int, modifier_vks: tuple = (),
                 callback: Optional[Callable[[], None]] = None) -> None:
        self.vk = vk
        self.modifier_vks = tuple(modifier_vks)
        self.callback = callback
        self.error: Optional[str] = None
        self.fired = 0
        self._hook: Optional[KeyboardHook] = None
        self._pressed: set = set()
        self._fired = False
        self._suppress_up: set = set()

    def start(self) -> bool:
        if self.callback is None:
            return False
        hook = KeyboardHook(self._handle_event)
        if hook.start():
            self._hook = hook
            return True
        self.error = hook.error
        self._hook = None
        return False

    def stop(self) -> None:
        if self._hook is not None:
            self._hook.stop()
            self._hook = None
        self._pressed.clear()
        self._suppress_up.clear()
        self._fired = False

    def _matches(self) -> bool:
        if self.vk not in self._pressed:
            return False
        if not all(modifier in self._pressed for modifier in self.modifier_vks):
            return False
        return not extra_modifier_down(self.modifier_vks)

    def _handle_event(self, vk: int, pressed: bool) -> bool:
        vk = normalize_vk(vk)
        if pressed:
            repeat = vk in self._pressed
            self._pressed.add(vk)
            if self._fired:
                return vk == self.vk or vk in self.modifier_vks
            # Like RegisterHotKey: only a fresh press of the key itself fires.
            if vk != self.vk or repeat or not self._matches():
                return False
            self._fired = True
            self.fired += 1
            self._suppress_up.add(vk)
            try:
                self.callback()
            except Exception:
                pass

            return True
        was_suppressed = vk in self._suppress_up
        self._suppress_up.discard(vk)
        self._pressed.discard(vk)
        if vk == self.vk:
            self._fired = False
        return was_suppressed


class HotkeyRegistry:
    def __init__(self) -> None:
        self._items: List[dict] = []
        self.error: Optional[str] = None

    def set(self, mapping: Dict[str, Tuple[str, Callable[[], None]]]) -> None:
        self.stop()
        self._items = []
        for index, (hotkey_id, (description, callback)) in enumerate(mapping.items()):
            parsed = parse_combination(description)
            if parsed is None:
                continue
            vk, modifiers, _modifier_vks = parsed
            self._items.append({
                "id": hotkey_id,
                "description": description,
                "callback": callback,
                "system": GlobalHotkey(vk=vk, modifiers=modifiers,
                                       hotkey_id=0xB10 + index),
                "fallback": None,
                "suppressor": None,
                "watcher": None,
            })

    def start(self) -> None:
        for item in self._items:
            item["system"].start(item["callback"])

        time.sleep(0.3)
        for item in self._items:
            if item["system"].registered:
                continue
            description = item["description"]
            parsed = parse_combination(description)
            if parsed is None:
                continue
            vk, _modifiers, modifier_vks = parsed

            suppressor = KeySuppressor(vk=vk, modifier_vks=modifier_vks,
                                       callback=item["callback"])
            if suppressor.start():
                item["suppressor"] = suppressor
                continue
            watcher = KeyWatcher(vk=vk, modifier=0, extra_modifiers=modifier_vks,
                                 exact=True)
            watcher.start(item["callback"])
            item["watcher"] = watcher

            reason = f" ({suppressor.error})" if suppressor.error else ""
            self.error = 'Some shortcuts are detected through keyboard polling' + reason

    def stop(self) -> None:
        for item in self._items:
            item["system"].stop()
            if item["fallback"] is not None:
                item["fallback"].stop()
                item["fallback"] = None
            if item.get("suppressor") is not None:
                item["suppressor"].stop()
                item["suppressor"] = None
            if item["watcher"] is not None:
                item["watcher"].stop()
                item["watcher"] = None
        self._items = []

    def registered(self, hotkey_id: str) -> bool:
        for item in self._items:
            if item["id"] == hotkey_id:
                return bool(item["system"].registered or item["fallback"]
                            or item.get("suppressor") or item["watcher"])
        return False

    def description(self, hotkey_id: str) -> str:
        for item in self._items:
            if item["id"] == hotkey_id:
                return str(item["description"])
        return ""

    def mechanism(self, hotkey_id: str) -> str:
        for item in self._items:
            if item["id"] == hotkey_id:
                if item["system"].registered:
                    return "system"
                if item.get("suppressor") is not None:
                    return "suppress"
                if item["watcher"] is not None:
                    return "watch"
                return "none"
        return "none"
