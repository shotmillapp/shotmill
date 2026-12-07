# Third-party components

Shotmill is distributed under [GNU GPL v3](LICENSE). The components below retain their own licenses.

## Bundled in Shotmill.exe

| Component | Version | License | Use |
|---|---|---|---|
| [Python](https://www.python.org/) | 3.13 | PSF License | Runtime, including tkinter |
| [Tcl/Tk](https://www.tcl-lang.org/) | 8.6.15 | Tcl/Tk License (BSD-style) | User interface |
| [mss](https://github.com/BoboTiG/python-mss) | 10.2.0 | MIT | GDI screen capture |
| [SoundCard](https://github.com/bastibe/SoundCard) | 0.4.6 | BSD-3-Clause | System audio and microphone |
| [cffi](https://github.com/python-cffi/cffi) | 2.1.1 | MIT-0 | Dependency of SoundCard |
| [pycparser](https://github.com/eliben/pycparser) | 3.12 | BSD-3-Clause | Dependency of cffi |
| [pynput](https://github.com/moses-palmer/pynput) | 1.8.2 | LGPL-3.0 | Global shortcuts |
| [pystray](https://github.com/moses-palmer/pystray) | 0.19.5 | LGPL-3.0 | System tray |
| [six](https://github.com/benjaminp/six) | 1.17.0 | MIT | Dependency of pynput and pystray |
| [NumPy](https://github.com/numpy/numpy) | 2.5.4 | BSD-3-Clause and other bundled terms | Frame arrays |
| [Pillow](https://github.com/python-pillow/Pillow) | 13.0.0 | MIT-CMU | Image processing |
| [PyInstaller](https://github.com/pyinstaller/pyinstaller) bootloader | 6.22.3 | GPL-2.0-or-later with the bootloader exception | Single-file executable |
| [DejaVu fonts](https://dejavu-fonts.github.io/) | 2.37 | [DejaVu license](shotmill/assets/fonts/DejaVu-LICENSE.txt) | Bundled unmodified fonts |

## Installer

`Shotmill-Setup.exe` is built with [Inno Setup](https://jrsoftware.org/isinfo.php) 6 by [installer/shotmill.iss](installer/shotmill.iss). Its setup and uninstall programs are distributed under the [Inno Setup License](https://jrsoftware.org/files/is/license.txt). The installer copies `Shotmill.exe`, [LICENSE](LICENSE) and this file.

## pip package and running from source

The pip package contains only Shotmill's code, icons and fonts. pip installs mss, SoundCard, pynput, pystray, NumPy, Pillow and imageio-ffmpeg separately. Instead of the FFmpeg build below, this version uses the FFmpeg binary that comes with imageio-ffmpeg.

| Component | Version | License | Use |
|---|---|---|---|
| [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg) | 0.8.1 | BSD-2-Clause; its FFmpeg binary is GPL | FFmpeg for the pip package and when running from source |

## FFmpeg, x264 and zlib

The executable bundles `ffmpeg.exe` built from source by [scripts/build_ffmpeg.sh](scripts/build_ffmpeg.sh):

| Component | Version | License |
|---|---|---|
| [FFmpeg](https://ffmpeg.org/) | 9.0.3 | GPL-2.0-or-later (built with `--enable-gpl`) |
| [x264](https://www.videolan.org/developers/x264.html) | `stable` branch, commit pinned in the script | GPL-2.0-or-later |
| [zlib](https://zlib.net/) | 1.3.2 | zlib License |

The build is static and includes only the formats, codecs and filters Shotmill uses. It is compiled with MinGW-w64, whose runtime libraries are linked under their permissive licenses and the GCC Runtime Library Exception. The script pins the exact source commits. The corresponding source code of FFmpeg, x264 and zlib is attached to every release as `.tar.xz` archives, together with the build script and `BUILDINFO.txt`, which records the commits, compiler and configuration.
