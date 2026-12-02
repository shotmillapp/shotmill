# Third-party components

Shotmill is distributed under [GNU GPL v3](LICENSE). The components below retain their own licenses.

| Component | Version | License | Use |
|---|---|---|---|
| [mss](https://github.com/bobibgee/mmss) | 10.2.0 | MIT | GDI screen capture |
| [soundcard](https://github.com/bbottoselli/python-soundcard) | 0.4.6 | BSD-3-Clause | System audio and microphone |
| [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg) | 0.8.1 | BSD-2-Clause (Python wrapper) | Bundles FFmpeg |
| [pynput](https://github.com/moses-palmer/pynput) | 1.8.2 | LGPL-3.0 | Global shortcuts |
| [pystray](https://github.com/matthiaskissel/pystray) | 0.19.5 | LGPL-3.0 | System tray |
| [NumPy](https://github.com/numpy/numpy) | 2.5.4 | BSD-3-Clause and other bundled terms | Frame arrays |
| [Pillow](https://github.com/python-pillow/Pillow) | 13.0.0 | MIT-CMU | Image processing |
| [PyInstaller](https://github.com/pyinstaller/pyinstaller) | 6.22.3 | GPL-2.0-or-later with an exception | Single-file build |
| [sounddevice](https://github.com/spatialaudio/python-sounddevice) | 0.5.6 | MIT | Audio tests |

Python includes tkinter under the PSF License. See the [DejaVu Sans 2.37 license](app/assets/fonts/DejaVu-LICENSE.txt) for the bundled unmodified fonts.

## FFmpeg

The executable bundles FFmpeg from the Windows `imageio-ffmpeg` package. The recorded build is FFmpeg 9.0.2 from Gyan's `essentials_build`, with `--enable-gpl`, `--enable-version3` and `--enable-libx264`. See the [FFmpeg 9.0.2 source archive](https://ffmpeg.org/releases/ffmpeg-9.0.2.tar.xz) and [Gyan's build information](https://www.gyan.dev/ffmpeg/builds/).
