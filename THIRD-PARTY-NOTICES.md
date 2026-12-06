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
| [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg) | 0.8.1 | BSD-2-Clause (Python wrapper) | Bundles FFmpeg |
| [pynput](https://github.com/moses-palmer/pynput) | 1.8.2 | LGPL-3.0 | Global shortcuts |
| [pystray](https://github.com/moses-palmer/pystray) | 0.19.5 | LGPL-3.0 | System tray |
| [six](https://github.com/benjaminp/six) | 1.17.0 | MIT | Dependency of pynput and pystray |
| [NumPy](https://github.com/numpy/numpy) | 2.5.4 | BSD-3-Clause and other bundled terms | Frame arrays |
| [Pillow](https://github.com/python-pillow/Pillow) | 13.0.0 | MIT-CMU | Image processing |
| [PyInstaller](https://github.com/pyinstaller/pyinstaller) bootloader | 6.22.3 | GPL-2.0-or-later with the bootloader exception | Single-file executable |
| [DejaVu fonts](https://dejavu-fonts.github.io/) | 2.37 | [DejaVu license](app/assets/fonts/DejaVu-LICENSE.txt) | Bundled unmodified fonts |

## Development only

| Component | Version | License | Use |
|---|---|---|---|
| [python-sounddevice](https://github.com/spatialaudio/python-sounddevice) | 0.5.6 | MIT | Audio tests, not bundled |

## FFmpeg

The executable bundles the Windows FFmpeg binary shipped in the `imageio-ffmpeg` 0.8.1 package: FFmpeg 9.0.2, `essentials_build` from [gyan.dev](https://www.gyan.dev/ffmpeg/builds/). It is a static build configured with `--enable-gpl --enable-version3`, so the binary is licensed under GNU GPL v3. Besides FFmpeg itself it statically links third-party libraries, among them x264, x265, Xvid, libaom, libvpx, LAME, Opus, Vorbis, Speex, Theora, opencore-amr, VisualOn AMR-WB, rubberband, libass, FreeType, HarfBuzz, fribidi, fontconfig, cairo, GnuTLS, libxml2, libssh, libsrt, ZeroMQ, zimg, vid.stab, libvmaf, OpenJPEG, libwebp, SDL2 and OpenAL Soft. Run the bundled binary with `-version` for the exact configuration.

- FFmpeg source: [ffmpeg-9.0.2.tar.xz](https://ffmpeg.org/releases/ffmpeg-9.0.2.tar.xz)
- Build information and component list: [gyan.dev FFmpeg builds](https://www.gyan.dev/ffmpeg/builds/)
