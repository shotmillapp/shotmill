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
#
# Installs Shotmill-Setup.exe silently for the current user, checks the
# result, uninstalls and checks that nothing is left. Meant for CI: it
# refuses to run where Shotmill is already installed unless -Force is given.
param(
    [string]$Setup = 'out\Shotmill-Setup.exe',
    [string]$Exe = 'out\Shotmill.exe',
    [switch]$Force
)
$ErrorActionPreference = 'Stop'

$appDir = Join-Path $env:LOCALAPPDATA 'Programs\Shotmill'
$runKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$uninstallKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{08465A54-7849-4E66-8EE1-9F9DFCF0D7C6}_is1'
$startMenu = Join-Path ([Environment]::GetFolderPath('Programs')) 'Shotmill.lnk'
$desktop = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Shotmill.lnk'
$log = Join-Path $env:RUNNER_TEMP 'shotmill-setup.log'
if (-not $env:RUNNER_TEMP) { $log = Join-Path $env:TEMP 'shotmill-setup.log' }

function Check([bool]$ok, [string]$what) {
    if (-not $ok) { throw "FAIL: $what" }
    Write-Output "OK   $what"
}

function RunValue {
    (Get-ItemProperty -Path $runKey -Name Shotmill -ErrorAction SilentlyContinue).Shotmill
}

if (((Test-Path $uninstallKey) -or (Test-Path $appDir)) -and -not $Force) {
    throw "Shotmill is already installed in $appDir. This test uninstalls it; pass -Force to continue."
}

Write-Output '=== Install'
$p = Start-Process -FilePath $Setup -PassThru -Wait -ArgumentList @(
    '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART',
    '/TASKS="autostart,desktopicon"', "/LOG=`"$log`"")
Check ($p.ExitCode -eq 0) "setup exit code $($p.ExitCode)"

$installed = Join-Path $appDir 'Shotmill.exe'
Check (Test-Path $installed) "program installed in $appDir"
Check ((Get-FileHash $installed).Hash -eq (Get-FileHash $Exe).Hash) 'installed program matches the build'
Check (Test-Path (Join-Path $appDir 'LICENSE.txt')) 'license installed'
Check (Test-Path (Join-Path $appDir 'THIRD-PARTY-NOTICES.md')) 'third-party notices installed'
Check (Test-Path $startMenu) 'Start menu shortcut'
Check (Test-Path $desktop) 'desktop shortcut'
Check ((RunValue) -eq "`"$installed`" --minimized") "Start with Windows: $(RunValue)"
$entry = Get-ItemProperty -Path $uninstallKey
Check ($entry.DisplayName -eq 'Shotmill') 'entry in Installed apps'
Check ([bool]$entry.DisplayVersion) "version in Installed apps: $($entry.DisplayVersion)"

Write-Output '=== Reinstall without Start with Windows'
$p = Start-Process -FilePath $Setup -PassThru -Wait -ArgumentList @(
    '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/MERGETASKS="!autostart"', "/LOG=`"$log`"")
Check ($p.ExitCode -eq 0) "setup exit code $($p.ExitCode)"
Check ($null -eq (RunValue)) 'Start with Windows removed'

Write-Output '=== Uninstall'
# The program can enable Start with Windows itself; uninstall must remove it.
Set-ItemProperty -Path $runKey -Name Shotmill -Value "`"$installed`" --minimized"
$uninstaller = (Get-ItemProperty -Path $uninstallKey).UninstallString.Trim('"')
$p = Start-Process -FilePath $uninstaller -PassThru -Wait -ArgumentList @(
    '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART')
Check ($p.ExitCode -eq 0) "uninstaller exit code $($p.ExitCode)"
# The uninstaller finishes in a copy of itself; wait for it.
$deadline = (Get-Date).AddSeconds(60)
while (((Test-Path $uninstallKey) -or (Test-Path $installed) -or $null -ne (RunValue)) -and
       (Get-Date) -lt $deadline) {
    Start-Sleep -Milliseconds 500
}
Check (-not (Test-Path $uninstallKey)) 'entry removed from Installed apps'
Check (-not (Test-Path $installed)) 'program removed'
Check (-not (Test-Path $startMenu)) 'Start menu shortcut removed'
Check (-not (Test-Path $desktop)) 'desktop shortcut removed'
Check ($null -eq (RunValue)) 'Start with Windows removed'

Write-Output 'STATUS: setup OK'
