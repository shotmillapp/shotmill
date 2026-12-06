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

"""Checks a pip installation of Shotmill.

Run with the Python of the environment Shotmill was installed into, in
isolated mode so the source tree is not importable:

    venv\\Scripts\\python -I tests\\test_pip.py
"""

import shutil
import sys
import sysconfig
import tempfile
import winreg
from importlib import metadata
from pathlib import Path

import shotmill
from shotmill.core import install as inst
from shotmill.core import theme

TEST_RUN_KEY = r"Software\ShotmillTest\Run"


def check(ok, what):
    if not ok:
        raise AssertionError(what)
    print("ok  ", what)


package_dir = Path(shotmill.__file__).resolve().parent
check("site-packages" in str(package_dir).lower(),
      f"imported from the installation: {package_dir}")
check(metadata.version("shotmill") == inst.APP_VERSION,
      f"package version {metadata.version('shotmill')} matches APP_VERSION")

for name in ("shotmill.ico", "shotmill.png"):
    check((package_dir / name).is_file(), f"{name} installed")
fonts = sorted(p.name for p in theme.assets_dir().joinpath("fonts").glob("*.ttf"))
check(len(fonts) == 4, f"fonts installed: {fonts}")

launcher = Path(sysconfig.get_path("scripts")) / "shotmill.exe"
check(launcher.is_file(), f"gui launcher created: {launcher}")
check(inst.launcher_exe() == launcher, "launcher_exe() finds it")
check(inst.current_exe() == launcher, "current_exe() is the launcher")

work = Path(tempfile.mkdtemp(prefix="shotmill_pip_"))
programs = work / "Programs"
try:
    if inst.is_installed():
        print("skip shortcut checks: Shotmill-Setup installation present")
    else:
        check(inst.pip_integrate(programs), "Start menu shortcut created")
        link = inst.start_menu_shortcut(programs)
        check(link.is_file() and link.stat().st_size > 0, f"{link.name} exists")
        check(not inst.pip_integrate(programs), "existing shortcut is kept")

    check(inst.set_autostart(True, launcher, TEST_RUN_KEY), "autostart enabled")
    check(inst.autostart_value(TEST_RUN_KEY) == f'"{launcher}" --minimized',
          "Run value starts the launcher minimized")

    done = inst.pip_cleanup(programs, TEST_RUN_KEY)
    print("     cleanup:", done)
    check(inst.autostart_value(TEST_RUN_KEY) is None, "cleanup disables autostart")
    check(not inst.start_menu_shortcut(programs).exists(), "cleanup removes the shortcut")
finally:
    shutil.rmtree(work, ignore_errors=True)
    for key in (TEST_RUN_KEY, r"Software\ShotmillTest"):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)
        except OSError:
            pass

print("STATUS: pip installation ok")
sys.exit(0)
