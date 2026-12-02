# Shotmill

Offline screenshot, GIF and screen recorder for Windows. Capture a region, annotate it and copy or save the image. Record MP4 with system audio or a microphone.

**[Download Shotmill.exe for Windows x64](https://github.com/shotmillapp/shotmill/releases/latest/download/Shotmill.exe)**

Run the executable and open Shotmill from the system tray. Press `Print Screen` for a screenshot or `Ctrl+Shift+R` for recording. Shortcuts and output folders are configurable in Settings.

## Build

Windows 10/11 x64 and Python 3.13 with Tcl/Tk.

```powershell
python -m pip install -r requirements.txt
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1
python tests\run_hidden.py tests\test_arrow.py
```

The build produces `dist\Shotmill.exe`. See [LICENSE](LICENSE) and [third-party notices](THIRD-PARTY-NOTICES.md).
