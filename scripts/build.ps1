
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

$version = python -c "from shotmill.core.install import APP_VERSION; print(APP_VERSION)"
if ($LASTEXITCODE -ne 0 -or $version -notmatch '^\d+\.\d+\.\d+$') { throw "Unexpected APP_VERSION: $version" }
$fileVersion = "$($version.Replace('.', ', ')), 0"
$versionFile = "$root\build\version_info.txt"
New-Item -ItemType Directory -Force "$root\build" | Out-Null
[IO.File]::WriteAllText($versionFile, @"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($fileVersion), prodvers=($fileVersion), mask=0x3F, flags=0x0,
                    OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'Shotmill contributors'),
      StringStruct('FileDescription', 'Shotmill - local screenshot and screen recorder'),
      StringStruct('FileVersion', '$version'),
      StringStruct('InternalName', 'Shotmill'),
      StringStruct('LegalCopyright', 'Copyright (C) 2026 Shotmill contributors. GPL-3.0-or-later'),
      StringStruct('OriginalFilename', 'Shotmill.exe'),
      StringStruct('ProductName', 'Shotmill'),
      StringStruct('ProductVersion', '$version')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"@)

Write-Output "=== Building Shotmill.exe $version (PyInstaller) ==="
python -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --name Shotmill `
    --icon "$root\shotmill\shotmill.ico" `
    --manifest "$root\shotmill\shotmill.manifest" `
    --version-file $versionFile `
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
