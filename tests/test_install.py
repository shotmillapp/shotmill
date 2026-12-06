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

"""Start with Windows, install location and the installer contract."""

import re
import shutil
import sys
import tempfile
import winreg
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from shotmill.core import install as inst

TEST_ROOT = r"Software\ShotmillTest"
TEST_RUN_KEY = TEST_ROOT + r"\Run"

work = Path(tempfile.mkdtemp(prefix="shotmill_install_"))
try:
    target_dir = work / "Programs" / "Shotmill"
    exe = inst.installed_exe(target_dir)
    assert exe == target_dir / "Shotmill.exe", exe
    assert not inst.is_installed(target_dir)
    assert not inst.set_autostart(True, exe, TEST_RUN_KEY), 'autostart for a missing exe'
    assert inst.autostart_value(TEST_RUN_KEY) is None

    target_dir.mkdir(parents=True)
    exe.write_bytes(b"fake exe")
    assert inst.is_installed(target_dir)

    assert inst.set_autostart(True, exe, TEST_RUN_KEY)
    assert inst.autostart_enabled(TEST_RUN_KEY)
    assert inst.autostart_value(TEST_RUN_KEY) == f'"{exe}" --minimized'
    print('autostart enabled ✓')

    assert inst.set_autostart(False, None, TEST_RUN_KEY)
    assert inst.set_autostart(False, None, TEST_RUN_KEY), 'disabling twice'
    assert not inst.autostart_enabled(TEST_RUN_KEY)
    print('autostart disabled ✓')
finally:
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, TEST_RUN_KEY)
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, TEST_ROOT)
    except OSError:
        pass
    shutil.rmtree(work, ignore_errors=True)

assert inst.hold_app_mutex()
assert inst.hold_app_mutex(), 'second call'
print('app mutex ✓')

# Setup must agree with the program on paths, the Run value and the mutex.
iss = (ROOT / "installer" / "shotmill.iss").read_text(encoding="utf-8")
assert f'#define AppMutex "{inst.APP_MUTEX}"' in iss, 'AppMutex differs from APP_MUTEX'
assert r'DefaultDirName={userpf}\Shotmill' in iss
assert inst.install_dir().parent.name == "Programs"
assert 'ValueName: "Shotmill"' in iss
assert r'Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"' in iss
assert 'ValueData: """{app}\\Shotmill.exe"" --minimized"' in iss, 'Run value differs'

# One version for the program, the EXE resources and Setup.
info = (ROOT / "scripts" / "version_info.txt").read_text(encoding="utf-8")
numbers = tuple(int(n) for n in inst.APP_VERSION.split("."))
assert f"filevers={numbers + (0,)}" in info, 'filevers differs from APP_VERSION'
assert f"prodvers={numbers + (0,)}" in info, 'prodvers differs from APP_VERSION'
for field in ("FileVersion", "ProductVersion"):
    found = re.search(rf"StringStruct\('{field}', '([^']+)'\)", info)
    assert found and found.group(1) == inst.APP_VERSION, f'{field} differs from APP_VERSION'
print('installer and version metadata agree ✓')

print('STATUS: installation ✓')
