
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
param(
    # ffmpeg.exe built by scripts/build_ffmpeg.sh.
    [string]$FFmpeg = '',
    # Local test builds only: bundle the imageio-ffmpeg binary instead.
    [switch]$AllowImageioFFmpeg
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$env:PYTHONIOENCODING = 'utf-8'

python -c "from tkinter import Tcl; Tcl()"
if ($LASTEXITCODE -ne 0) { throw 'Python with a working Tcl/Tk runtime is required.' }

if (-not $FFmpeg) { $FFmpeg = Join-Path $root 'vendor\ffmpeg\ffmpeg.exe' }
if (Test-Path $FFmpeg) {
    $ffmpegPath = (Resolve-Path $FFmpeg).Path
    Write-Output "=== Bundling FFmpeg: $ffmpegPath ==="
    $ffmpegArgs = @('--add-binary', "$ffmpegPath;ffmpeg", '--exclude-module', 'imageio_ffmpeg')
} elseif ($AllowImageioFFmpeg) {
    Write-Warning 'Bundling the imageio-ffmpeg binary. This build is for local testing only, do not distribute it.'
    $ffmpegArgs = @('--collect-all', 'imageio_ffmpeg')
} else {
    throw ("FFmpeg not found at $FFmpeg. Build it with scripts/build_ffmpeg.sh, " +
           "or download the 'ffmpeg' artifact of a CI run into vendor\ffmpeg, " +
           "or pass -AllowImageioFFmpeg for a local test build.")
}

Write-Output '=== Building Shotmill.exe (PyInstaller) ==='
python -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --name Shotmill `
    --icon "$root\shotmill\shotmill.ico" `
    --manifest "$root\shotmill\shotmill.manifest" `
    --version-file "$root\scripts\version_info.txt" `
    --add-data "$root\shotmill\assets;assets" `
    --paths "$root" `
    --collect-all soundcard `
    @ffmpegArgs `
    --hidden-import pystray._win32 `
    --hidden-import PIL._tkinter_finder `
    --distpath "$root\dist" `
    --workpath "$root\build" `
    --specpath "$root\build" `
    "$root\shotmill\main.py"

if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit code $LASTEXITCODE" }

$exe = "$root\dist\Shotmill.exe"
if (-not (Test-Path $exe)) { throw "Output file $exe was not created" }
$size = [math]::Round((Get-Item $exe).Length / 1MB, 1)
Write-Output "=== DONE: $exe ($size MB) ==="
