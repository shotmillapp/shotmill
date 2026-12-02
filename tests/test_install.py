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

import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))

from core import install as inst

TEST_RUN_KEY = r"Software\ShotmillTest\Run"
TEST_UNINSTALL_KEY = r"Software\ShotmillTest\Uninstall"

work = Path(tempfile.mkdtemp(prefix="shotmill_install_"))
target_dir = work / "AppData" / "Programs" / "Shotmill"
desktop_dir = work / "Desktop"
programs_dir = work / "StartMenu"
source_exe = work / "source" / "Shotmill.exe"
source_exe.parent.mkdir(parents=True, exist_ok=True)
source_exe.write_bytes(b"fake exe")

log = inst.install(exe=source_exe, target_dir=target_dir, autostart=True,
                   desktop_dir=desktop_dir, programs_dir=programs_dir,
                   run_key=TEST_RUN_KEY, uninstall_key=TEST_UNINSTALL_KEY)
print("\n".join(log))

installed = target_dir / "Shotmill.exe"
assert installed.exists(), installed
assert (target_dir / "Uninstall Shotmill.exe").exists(), 'no-removal'
assert installed.read_bytes() == b"fake exe"

for link in (programs_dir / "Shotmill.lnk", desktop_dir / "Shotmill.lnk"):
    assert link.exists(), f"no label: {link}"
    assert link.stat().st_size > 0, f"label: {link}"
    print('label:', link, link.stat().st_size, 'bytes')

value = inst.autostart_value(TEST_RUN_KEY)
print('boot-up:', value)
assert value is not None, 'autoload not recorded'
assert "--minimized" in value, value
assert str(installed) in value, value
assert inst.autostart_enabled(TEST_RUN_KEY)

import winreg

with winreg.OpenKey(winreg.HKEY_CURRENT_USER, TEST_UNINSTALL_KEY) as key:
    name, _ = winreg.QueryValueEx(key, "DisplayName")
    uninstall_string, _ = winreg.QueryValueEx(key, "UninstallString")
print("DisplayName:", name, "| UninstallString:", uninstall_string)
assert name == "Shotmill"
assert "--uninstall" in uninstall_string

assert inst.set_autostart(False, None, TEST_RUN_KEY)
assert inst.autostart_value(TEST_RUN_KEY) is None
print('autoboot off ✓')

log = inst.uninstall(target_dir=target_dir, desktop_dir=desktop_dir,
                     programs_dir=programs_dir, run_key=TEST_RUN_KEY,
                     uninstall_key=TEST_UNINSTALL_KEY)
print("\n".join(log))
assert not target_dir.exists(), 'installation folder not deleted'
assert not (programs_dir / "Shotmill.lnk").exists(), 'the label on the Start menu remains'
assert not (desktop_dir / "Shotmill.lnk").exists(), 'the label on the desktop remains'
assert inst.autostart_value(TEST_RUN_KEY) is None
try:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, TEST_UNINSTALL_KEY):
        raise AssertionError('register remains')
except FileNotFoundError:
    pass

busy_dir = work / "AppData" / "Programs" / "Shotmill-busy"
inst.install(exe=source_exe, target_dir=busy_dir, autostart=False,
             shortcuts=False, run_key=TEST_RUN_KEY,
             uninstall_key=TEST_UNINSTALL_KEY)
handle = open(busy_dir / "Shotmill.exe", "rb")
try:
    log = inst.uninstall(target_dir=busy_dir, remove_shortcuts=False,
                         run_key=TEST_RUN_KEY, uninstall_key=TEST_UNINSTALL_KEY)
    print("\n".join(log))
    assert any('exit' in line for line in log), log
    assert busy_dir.exists(), 'the folder has to wait for the program to come out'
finally:
    handle.close()

deadline = time.time() + 20
while time.time() < deadline and busy_dir.exists():
    time.sleep(0.5)
assert not busy_dir.exists(), "busy folder didn't leave after leaving"
print('a busy folder is deleted after the program is released ✓')

try:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\ShotmillTest",
                        0, winreg.KEY_ALL_ACCESS) as key:
        while True:
            try:
                sub = winreg.EnumKey(key, 0)
            except OSError:
                break
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, f"Software\\ShotmillTest\\{sub}")
    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, r"Software\ShotmillTest")
except Exception:
    pass
shutil.rmtree(work, ignore_errors=True)

print('STATUS: installation ✓')
