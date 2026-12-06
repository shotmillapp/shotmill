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
sys.path.insert(0, str(Path(__file__).resolve().parent))

PROFILE = Path(tempfile.mkdtemp(prefix="shotmill_docs_"))
os.environ["APPDATA"] = str(PROFILE)

from shotmill.main import ShotmillApp
from screen import grab_widget

OUT = ROOT / "docs" / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)

DEFAULT_DIR = Path(os.environ.get("USERPROFILE", r"C:\Users\user")) / "Pictures" / "Shotmill"

app = ShotmillApp()
root = app.root
root.update()
root.update_idletasks()

app.files_dir.set(str(DEFAULT_DIR))
root.update()


def shoot(name: str) -> None:
    root.update()
    path = OUT / name
    grab_widget(root).save(path)
    print('snapshot:', path, path.stat().st_size, 'bytes')

shoot("main-dark.png")

app.btn_theme_light.invoke()
root.update()
shoot("main-light.png")

app.btn_theme_dark.invoke()
root.update()
app.canvas.yview_moveto(1.0)
root.update()
shoot("settings-dark.png")

app.btn_theme_light.invoke()
root.update()
shoot("settings-light.png")

try:
    app.hotkeys.stop()
    app.tray.stop()
except Exception:
    pass
root.destroy()
print('Status: pictures for README ✓')
