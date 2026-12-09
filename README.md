# Shotmill

Offline screenshot, GIF and screen recorder for Windows. Capture a region, annotate it and copy or save the image. Record MP4 with system audio or a microphone.

![Shotmill main window](https://raw.githubusercontent.com/shotmillapp/shotmill/main/docs/screenshot.png)

![Editor with a frame, an arrow and numbered markers](https://raw.githubusercontent.com/shotmillapp/shotmill/main/docs/editor.png)

## Install

Windows 10/11 x64.

- **[Shotmill-Setup.exe](https://github.com/shotmillapp/shotmill/releases/latest/download/Shotmill-Setup.exe)** installs Shotmill for the current user without administrator rights. It adds Shotmill to the Start menu and Installed apps and can start it with Windows. Remove it in Settings > Apps > Installed apps.
- **[Shotmill.exe](https://github.com/shotmillapp/shotmill/releases/latest/download/Shotmill.exe)** is the portable program. Run it from any folder; nothing is installed.

The files are unsigned, so Windows SmartScreen may warn about an unknown publisher. Each release lists SHA-256 checksums.

Open Shotmill from the system tray. Press `Print Screen` for a screenshot or `Ctrl+Shift+R` for recording. Shortcuts, output folders and **Start with Windows** are in Settings.

### With pip

Needs Python 3.13 or later from [python.org](https://www.python.org/downloads/windows/) with Tcl/Tk, which the installer includes by default.

```powershell
py -m pip install shotmill
py -m shotmill
```

To install the latest code from GitHub instead, use `py -m pip install git+https://github.com/shotmillapp/shotmill.git`.

The first start adds Shotmill to the Start menu; after that, start it from there. **Start with Windows** in Settings works the same as in the installed program. This version uses the FFmpeg binary of the `imageio-ffmpeg` package.

To remove it, close Shotmill and run:

```powershell
py -m shotmill --uninstall
py -m pip uninstall shotmill
```

The first command removes the Start menu shortcut and Start with Windows. Settings stay in `%APPDATA%\Shotmill`.

## Run from source

Windows 10/11 x64 and Python 3.13 with Tcl/Tk.

```powershell
git clone https://github.com/shotmillapp/shotmill.git
cd shotmill
python -m pip install -r requirements.txt
python -m shotmill
```

When running from source, Shotmill uses the FFmpeg binary of the `imageio-ffmpeg` package unless `vendor\ffmpeg\ffmpeg.exe` exists.

## Build

The release executable bundles a minimal FFmpeg built by `scripts/build_ffmpeg.sh` on Linux with MinGW-w64. Every CI run publishes it as the `ffmpeg` artifact. Put `ffmpeg.exe` from that artifact in `vendor\ffmpeg\`, then:

```powershell
python -m pip install -r requirements-build.txt
python tests\check_ffmpeg.py vendor\ffmpeg\ffmpeg.exe
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1
```

The build produces `dist\Shotmill.exe`. To build the installer, install [Inno Setup 6](https://jrsoftware.org/isinfo.php) and run `iscc /DAppVersion=1.0.3 installer\shotmill.iss`, which writes `out\Shotmill-Setup.exe`. For a local test build without the minimal FFmpeg, pass `-AllowImageioFFmpeg` to `build.ps1`. Do not distribute such a build. See [LICENSE](LICENSE) and [third-party notices](THIRD-PARTY-NOTICES.md).
