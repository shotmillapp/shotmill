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

import json
import os
import shutil
from pathlib import Path
from typing import Any, Dict, Optional

APP_DIR_NAME = "Shotmill"

DEFAULTS: Dict[str, Any] = {

    "files_dir": str(Path.home() / "Pictures" / "Shotmill"),
    "fps": 30,
    "quality": 22,
    "max_width": 1920,
    "audio_mode": "system",
    "mic_device": "",
    "overlay_png": "",
    "hotkeys": {

        "region_shot": "<print_screen>",
        "toggle_record": "<ctrl>+<shift>+r",
    },
    "filename_prefix": "shot",
    "video_prefix": "rec",

    "gif_seconds": 0,

    "gif_fps": 15,
}


def _checked(value: Any, default: Any) -> Any:
    """value with the type of default, or None when it can't be used.

    A hand-edited or damaged settings.json must not stop the app from
    starting; a bad value falls back to the default."""
    if isinstance(default, bool):
        return value if isinstance(value, bool) else None
    if isinstance(default, int):
        if isinstance(value, bool):
            return None
        try:
            return int(value)
        except (TypeError, ValueError, OverflowError):
            return None
    if isinstance(default, str):
        return value if isinstance(value, str) else None
    return value


def config_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    d = Path(base) / APP_DIR_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


def config_path() -> Path:
    return config_dir() / "settings.json"


class Settings:
    def __init__(self) -> None:
        self.path = config_path()
        self.data: Dict[str, Any] = json.loads(json.dumps(DEFAULTS))

        self.last_error: Optional[str] = None
        self.load()

    @property
    def backup_path(self) -> Path:
        return self.path.with_name(self.path.name + ".bak")

    def load(self) -> None:
        raw = None
        try:
            if self.path.exists():
                raw = self._read(self.path)
        except Exception as exc:
            self.last_error = f"could not read settings: {exc}"
        if raw is None:
            try:
                if self.backup_path.exists():
                    raw = self._read(self.backup_path)
                    self.last_error = 'settings restored from backup'
            except Exception:
                raw = None
        if isinstance(raw, dict):
            self._merge(raw)
        self.ensure_dirs()

    def _read(self, path: Path) -> Dict[str, Any]:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError('settings file corrupted')
        return data

    def _merge(self, raw: Dict[str, Any]) -> None:
        legacy = raw.pop("shots_dir", None) or raw.pop("videos_dir", None)
        raw.pop("videos_dir", None)
        if legacy and not raw.get("files_dir"):
            raw["files_dir"] = legacy
        for key, value in raw.items():
            if key == "hotkeys":
                if not isinstance(value, dict):
                    continue
                value = {k: v for k, v in value.items() if isinstance(v, str)}
                if value.get("region_shot") == "<ctrl>+<print_screen>":
                    value["region_shot"] = "<print_screen>"
                self.data["hotkeys"].update(value)
            elif key in DEFAULTS:
                value = _checked(value, DEFAULTS[key])
                if value is not None:
                    self.data[key] = value
            else:
                self.data[key] = value

    def update(self, values: Dict[str, Any]) -> None:
        self.data.update(values)
        self.save()

    def set_hotkey(self, hotkey_id: str, description: str) -> None:
        self.data.setdefault("hotkeys", {})[hotkey_id] = description
        self.save()

    def save(self) -> None:
        try:
            payload = json.dumps(self.data, ensure_ascii=False, indent=2)
        except Exception as exc:
            self.last_error = f"settings not saved: {exc}"
            return
        tmp = self.path.with_name(self.path.name + ".tmp")
        try:
            tmp.write_text(payload, encoding="utf-8")
            os.replace(str(tmp), str(self.path))

            try:
                shutil.copy2(str(self.path), str(self.backup_path))
            except Exception:
                pass
            self.last_error = None
        except Exception as exc:
            self.last_error = f"settings not saved: {exc}"
            try:
                if tmp.exists():
                    tmp.unlink()
            except Exception:
                pass

    def ensure_dirs(self) -> None:
        for key in ("files_dir",):
            try:
                Path(self.data[key]).mkdir(parents=True, exist_ok=True)
            except Exception:
                pass

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self.data[key] = value
        self.save()

    @property
    def hotkeys(self) -> Dict[str, str]:
        return self.data["hotkeys"]
