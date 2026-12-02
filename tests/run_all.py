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

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = Path(__file__).resolve().parent

TESTS = [
    "test_resize",
    "test_style",
    "test_session",
    "test_panel_drag",
    "test_panel_on_top",
    "test_draw_tools",
    "test_ctrlc_hidden",
    "test_frozen",
    "test_pixel_match",
    "test_drag_smooth",
    "test_region_overlay",
    "test_hint_stable",
    "test_panel_look",
    "test_live_overlay",
    "test_no_console",
    "test_main_window",
    "test_checkbox",
    "test_install",
    "test_geometry",
    "test_tooltip",
    "test_arrow",
    "test_text_frame",
    "test_text_edit",
    "test_icons",
    "test_hotkeys",
    "test_keyhook",
    "test_gif",
    "test_cursor",
    "test_cancel",
    "test_audio",
    "test_audit",
    "test_toast",
    "test_panel_click",
    "test_recording_ui",
    "test_tray",
]

SCREEN_TESTS = [
    "test_core",
    "test_dxgi",
    "test_fidelity",
    "test_persist",
    "test_ctrlc",
    "test_ctrlc_live",
    "test_loopback",
    "test_live_video",
    "test_app_flow",
]


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    args = sys.argv[1:]
    visible = False
    if args and args[0] == "--visible":
        visible = True
        args = args[1:]
    names = args or (SCREEN_TESTS if visible else TESTS)
    results = []
    for name in names:
        script = TOOLS / f"{name}.py"
        if not script.exists():
            print(f"=== {name}: no file ===")
            results.append((name, 2))
            continue
        print(f"=== {name} ===", flush=True)
        t0 = time.perf_counter()
        cmd = [sys.executable, str(TOOLS / "run_hidden.py"), str(script)]
        if visible:
            cmd = [sys.executable, str(script)]
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        dt = time.perf_counter() - t0
        sys.stdout.write(proc.stdout or "")
        if proc.stderr:
            sys.stdout.write(proc.stderr)
        print(f"--- {name}: code {proc.returncode} ({dt:.1f} s) ---", flush=True)
        results.append((name, proc.returncode))

    print('\n================ RESULTS ================')
    bad = [r for r in results if r[1] != 0]
    for name, code in results:
        print(f"{'OK  ' if code == 0 else 'FAIL'}  {name}  (code {code})")
    print(f"Failed: {len(bad)} of {len(results)}")
    return 1 if bad else 0

if __name__ == "__main__":
    raise SystemExit(main())
