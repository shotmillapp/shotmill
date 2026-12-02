
# Shotmill - local screenshot and screen recorder.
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
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$env:PYTHONIOENCODING = 'utf-8'

python -c "from tkinter import Tcl; Tcl()"
if ($LASTEXITCODE -ne 0) { throw 'Python with a working Tcl/Tk runtime is required.' }

Write-Output '=== Building Shotmill.exe (PyInstaller) ==='
python -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --name Shotmill `
    --icon "$root\app\shotmill.ico" `
    --manifest "$root\app\shotmill.manifest" `
    --version-file "$root\scripts\version_info.txt" `
    --add-data "$root\app\assets;assets" `
    --collect-all soundcard `
    --collect-all imageio_ffmpeg `
    --hidden-import pystray._win32 `
    --hidden-import PIL._tkinter_finder `
    --distpath "$root\dist" `
    --workpath "$root\build" `
    --specpath "$root\build" `
    "$root\app\main.py"

if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit code $LASTEXITCODE" }

$exe = "$root\dist\Shotmill.exe"
if (-not (Test-Path $exe)) { throw "Output file $exe was not created" }
$size = [math]::Round((Get-Item $exe).Length / 1MB, 1)
Write-Output "=== DONE: $exe ($size MB) ==="
