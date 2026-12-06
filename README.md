# Shotmill

Offline screenshot, GIF and screen recorder for Windows. Capture a region, annotate it and copy or save the image. Record MP4 with system audio or a microphone.

**[Download Shotmill.exe for Windows x64](https://github.com/shotmillapp/shotmill/releases/latest/download/Shotmill.exe)**

Run the executable and open Shotmill from the system tray. Press `Print Screen` for a screenshot or `Ctrl+Shift+R` for recording. Shortcuts and output folders are configurable in Settings.

## Run from source

Windows 10/11 x64 and Python 3.13 with Tcl/Tk.

```powershell
git clone https://github.com/shotmillapp/shotmill.git
cd shotmill
python -m pip install -r requirements.txt
python app\main.py
```

When running from source, Shotmill uses the FFmpeg binary of the `imageio-ffmpeg` package unless `vendor\ffmpeg\ffmpeg.exe` exists.

## Build

The release executable bundles a minimal FFmpeg built by `scripts/build_ffmpeg.sh` on Linux with MinGW-w64. Every CI run publishes it as the `ffmpeg` artifact. Put `ffmpeg.exe` from that artifact in `vendor\ffmpeg\`, then:

```powershell
python -m pip install -r requirements.txt
python tests\check_ffmpeg.py vendor\ffmpeg\ffmpeg.exe
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1
python tests\run_hidden.py tests\test_arrow.py
```

The build produces `dist\Shotmill.exe`. For a local test build without the minimal FFmpeg, pass `-AllowImageioFFmpeg` to `build.ps1`. Do not distribute such a build. See [LICENSE](LICENSE) and [third-party notices](THIRD-PARTY-NOTICES.md).
