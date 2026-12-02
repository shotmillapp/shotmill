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

import threading
from typing import Callable, List, Optional, Tuple

from PIL import Image

from core.app_icon import make_icon_image


class Tray:
    def __init__(self, title: str, menu_items: List[Tuple[str, Callable[[], None]]],
                 on_activate: Callable[[], None],
                 on_exit: Optional[Callable[[], None]] = None,
                 default_label: Optional[str] = None) -> None:
        self.title = title
        self.menu_items = menu_items
        self.on_activate = on_activate
        self.on_exit = on_exit
        self.default_label = default_label
        self._icon = None
        self._menu = None
        self._thread: Optional[threading.Thread] = None
        self.error: Optional[str] = None

    def build_menu(self, pystray_module=None):
        if pystray_module is None:
            import pystray as pystray_module

        def quit_app(icon, item):
            if self.on_exit is not None:
                self.on_exit()
            else:
                icon.stop()

        default_label = self.default_label
        if default_label is None and self.menu_items:
            default_label = self.menu_items[0][0]

        return pystray_module.Menu(
            *[
                pystray_module.MenuItem(
                    label,
                    (lambda fn: (lambda icon, item: fn()))(action),
                    default=(label == default_label),
                )
                for label, action in self.menu_items
            ],
            pystray_module.Menu.SEPARATOR,
            pystray_module.MenuItem('Quit', quit_app),
        )

    def set_items(self, items: List[Tuple[str, Callable[[], None]]]) -> None:
        self.menu_items = list(items)
        try:
            if self._icon is not None:
                self._icon.update_menu(self.build_menu())
        except Exception:
            pass

    def start(self) -> None:
        try:
            import pystray
        except Exception as exc:
            self.error = str(exc)
            return
        try:
            self._menu = self.build_menu(pystray)
            self._icon = pystray.Icon("shotmill", make_icon_image(), self.title, self._menu)
            self._thread = threading.Thread(target=self._icon.run, daemon=True)
            self._thread.start()
        except Exception as exc:
            self.error = str(exc)
            self._icon = None

    def stop(self) -> None:
        if self._icon is not None:
            try:
                self._icon.stop()
            except Exception:
                pass
            self._icon = None
