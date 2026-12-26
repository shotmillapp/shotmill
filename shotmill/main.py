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

from __future__ import annotations

import os
import queue
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Optional

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shotmill.core.audio import list_microphones, list_system_outputs
from shotmill.core.capture import ScreenCapture
from shotmill.core.drawing_overlay import DrawingSession
from shotmill.core.foreground import (foreground_window, owns_foreground,
                                      restore_foreground)
from shotmill.core.gifexport import GifControl, record_gif
from shotmill.core.hotkeys import HotkeyRegistry
from shotmill.core.hotkey_picker import HotkeyPicker
from shotmill.core.install import (autostart_command, autostart_enabled,
                                   autostart_value, current_exe,
                                   installed_exe, is_frozen, is_installed,
                                   pip_cleanup, pip_integrate, set_autostart)
from shotmill.core.recorder import Recorder
from shotmill.core.recindicator import RecordIndicator
from shotmill.core.region import select_region
from shotmill.core.settings import Settings
from shotmill.core.single_instance import SingleInstance
from shotmill.core.strokes import StrokeStore
from shotmill.core.toast import Toast
from shotmill.core.tray import Tray
from shotmill.core import theme as ui_theme
from shotmill.core.uikit import CheckRow, Tooltip, UiTheme

APP_NAME = "Shotmill"
DEFAULT_MIC_LABEL = "Default device"
LEGACY_DEFAULT_MIC_LABEL = "(\u043f\u043e \u0443\u043c\u043e\u043b\u0447\u0430\u043d\u0438\u044e)"

GIF_FPS_VALUES = (10, 15, 20, 30)
GIF_FPS_DEFAULT = 15
GIF_DURATIONS = {
    'Until stopped': 0,
    '5 seconds': 5,
    '10 seconds': 10,
    '30 seconds': 30,
    '60 seconds': 60,
    '2 minutes': 120,
}
GIF_DURATION_LABELS = {seconds: label for label, seconds in GIF_DURATIONS.items()}
HOTKEY_ACTIONS = (("region_shot", 'Region screenshot'),
                  ("toggle_record", 'Video recording'))

AUDIO_LABELS = {
    "none": 'No audio',
    "system": 'System audio',
    "mic": 'Microphone',
    "both": 'System audio and microphone',
}
AUDIO_KEYS = {label: key for key, label in AUDIO_LABELS.items()}

SAVE_MODE = "clipboard+file"

_HOTKEY_NAMES = {
    "print_screen": "Print Screen",
    "ctrl": "Ctrl",
    "shift": "Shift",
    "alt": "Alt",
    "alt_gr": "AltGr",
    "cmd": "Win",
    "escape": "Esc",
    "space": "Space",
    "enter": "Enter",
    "tab": "Tab",
    "backspace": "Backspace",
    "delete": "Delete",
    "insert": "Insert",
    "home": "Home",
    "end": "End",
    "page_up": "Page Up",
    "page_down": "Page Down",
    "up": "Up",
    "down": "Down",
    "left": "Left",
    "right": "Right",
}


def pretty_hotkey(value: str) -> str:
    parts = []
    for chunk in str(value or "").split("+"):
        chunk = chunk.strip()
        if not chunk:
            continue
        if chunk.startswith("<") and chunk.endswith(">"):
            name = chunk[1:-1].strip()
            if name in _HOTKEY_NAMES:
                parts.append(_HOTKEY_NAMES[name])
            elif name.startswith("f") and name[1:].isdigit():
                parts.append(name.upper())
            else:
                parts.append(name.replace("_", " ").title())
        elif len(chunk) == 1:
            parts.append(chunk.upper())
        else:
            parts.append(chunk.title())
    return "+".join(parts)


class ShotmillApp:
    def __init__(self) -> None:
        self.settings = Settings()
        self.capture = ScreenCapture()
        self.recorder: Optional[Recorder] = None

        self._finalizing = False

        self._finalize_thread = None

        self._record_started = False
        self._record_region: Optional[tuple] = None
        self.drawing: Optional[DrawingSession] = None
        self.stroke_store: Optional[StrokeStore] = None
        self.hotkeys = None
        self.tray: Optional[Tray] = None
        self._hidden = False
        self._exiting = False
        # Quit was chosen, but a recording is still being saved.
        self._quitting = False
        self._selecting = False
        self._main_before_record = "hidden"

        ui_theme.register_fonts()

        self.root = tk.Tk()
        self.root.title(APP_NAME)
        self.root.geometry("560x720")
        self.root.minsize(420, 480)
        self._app_icons = self._make_window_icons()
        self.theme_var = tk.StringVar(value=self._stored_theme())
        self.ui = UiTheme(self.root, self.theme_var.get())
        self.root.configure(bg=self.ui.colors["surface.0"])
        self.tooltip = Tooltip(self.root, self.ui)
        self.indicator = RecordIndicator(self.root, self.stop_recording,
                                         self.toggle_pause,
                                         on_start=self.start_video_recording)

        self.gif_indicator = RecordIndicator(self.root, self.stop_gif,
                                              self.toggle_gif_pause,
                                              stop_hint='Stop GIF recording and save the file',
                                              pause_hint='Pause GIF recording',
                                              limit=int(self.settings.get("gif_seconds") or 0),
                                              state_label='GIF recording',
                                              on_start=self.start_gif_recording)
        self._gif_control: Optional[GifControl] = None
        self._gif_started = 0.0
        self._gif_limit_reason: Optional[str] = None
        self._gif_saving = False
        self._gif_region = None
        self._gif_opts: dict = {}
        self._gif_on_progress = None
        self._gif_on_limit = None
        self.gif_drawing = None
        # The screenshot editor. Kept apart from self.drawing, which is the
        # video recording overlay, so a screenshot never replaces it.
        self.shot_drawing: Optional[DrawingSession] = None
        # The editor keeps itself on top too; without this both would raise
        # themselves in turn and flicker.
        for indicator in (self.indicator, self.gif_indicator):
            indicator.stay_below = lambda: self.shot_drawing is not None

        self._gif_thread = None

        self.gif_fps = tk.IntVar(
            value=int(self.settings.get("gif_fps") or GIF_FPS_DEFAULT))

        self.toast = Toast(self.root)
        self._toast_queue = queue.Queue()

        self._ui_queue = queue.Queue()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.root.bind("<Control-c>", self._on_ctrl_c)

        self.root.bind("<Unmap>", self._on_root_unmap, add="+")
        self._build_ui()
        self._start_tray()
        self._start_hotkeys()
        self.root.after(500, self._tick)

        self.root.after(60, self._poll_ui_queue_fast)
        if "--minimized" in sys.argv:
            self._hidden = True
            self.root.withdraw()

    def _make_window_icons(self) -> list:
        photos = []
        try:
            from PIL import ImageTk

            from shotmill.core.app_icon import make_icon_image

            for size in (16, 24, 32, 48, 64):
                photos.append(ImageTk.PhotoImage(make_icon_image(size),
                                                master=self.root))
            self.root.iconphoto(True, *photos)
        except Exception:
            photos = []
        return photos

    def _on_root_unmap(self, _event=None) -> None:
        for name in ("drawing", "gif_drawing", "shot_drawing"):
            session = getattr(self, name, None)
            if session is not None:
                try:
                    session.hide_tooltip()
                except Exception:
                    pass

    def _stored_theme(self) -> str:
        value = str(self.settings.get("theme") or "").strip().lower()
        return value if value in ("dark", "light") else "dark"

    def _build_ui(self) -> None:
        ui = self.ui

        status = ttk.Frame(self.root, style="App.TFrame")
        status.pack(side=tk.BOTTOM, fill=tk.X)
        self.lbl_status = ttk.Label(status, text='Ready', style="Status.TLabel",
                                    anchor="w")
        self.lbl_status.pack(side=tk.LEFT, padx=20, pady=8)

        body = ttk.Frame(self.root, style="App.TFrame")
        body.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        self.canvas = tk.Canvas(body, bg=ui.colors["surface.0"],
                                highlightthickness=0, bd=0)
        scrollbar = ttk.Scrollbar(body, orient=tk.VERTICAL,
                                  command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        ui.register_repaint(self._repaint_canvas)

        inner = ttk.Frame(self.canvas, style="App.TFrame")
        self._inner = inner
        self._inner_window = self.canvas.create_window((0, 0), window=inner,
                                                       anchor=tk.NW)
        inner.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.root.bind("<Configure>", self._on_root_configure)

        self.root.bind_all("<MouseWheel>", self._on_mousewheel, add="+")

        header = ttk.Frame(inner, style="App.TFrame")
        header.pack(fill=tk.X, padx=20, pady=(20, 12))
        ttk.Label(header, text=APP_NAME, style="Title.TLabel").pack(side=tk.LEFT)

        card = self._section(inner, 'Screenshots')
        grid = ttk.Frame(card, style="Card.TFrame")
        grid.pack(fill=tk.X)
        grid.columnconfigure(0, weight=1, uniform="shots")
        grid.columnconfigure(1, weight=1, uniform="shots")
        hk = self.settings.hotkeys
        actions = [
            ('Select region', "region", self.take_screenshot,
             "accent", f"Region screenshot · {pretty_hotkey(hk.get('region_shot'))}"),
            ('Create GIF', "gif", self.make_gif,
             "normal", 'Record an animated GIF'),
        ]
        for index, (label, icon, command, variant, tip) in enumerate(actions):
            row, column = divmod(index, 2)
            button = ui.button(
                grid, label, command, icon=icon, variant=variant,
                role="text.on_accent" if variant == "accent" else "text.primary",
            )
            button.grid(row=row, column=column, sticky="ew",
                        padx=(0, 8) if column == 0 else (8, 0),
                        pady=(0, 8) if row == 0 else 0)
            self.tooltip.attach(button, tip)
            if icon == "gif":
                self.btn_gif = button

        card = self._section(inner, 'Video recording')
        row = ttk.Frame(card, style="Card.TFrame")
        row.pack(fill=tk.X)
        self.btn_record = ui.button(row, 'Start recording', self.toggle_record,
                                    icon="record")
        self.btn_record.pack(side=tk.LEFT, padx=(0, 8))
        self.btn_pause = ui.button(row, 'Pause', self.toggle_pause_any, icon="pause")
        self.btn_pause.pack(side=tk.LEFT)
        self.btn_pause.configure(state="disabled")
        self.tooltip.attach(self.btn_pause, 'Start recording first')
        self.chk_region_var = tk.BooleanVar(value=False)
        self.chk_region = CheckRow(card, ui, 'Region only',
                                   self.chk_region_var, self.choose_record_region)
        self.chk_region.pack(anchor=tk.W, pady=(10, 0))

        card = self._section(inner, 'Video settings')
        self.audio_mode = tk.StringVar(value=self.settings.get("audio_mode"))
        saved_mic = self.settings.get("mic_device")
        self.mic_device = tk.StringVar(value=(DEFAULT_MIC_LABEL
                                             if saved_mic in (None, "", LEGACY_DEFAULT_MIC_LABEL)
                                             else saved_mic))
        self.fps = tk.IntVar(value=self.settings.get("fps"))
        self.quality = tk.IntVar(value=self.settings.get("quality"))
        self.max_width = tk.IntVar(value=self.settings.get("max_width"))

        row = ttk.Frame(card, style="Card.TFrame")
        row.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(row, text='Audio', style="CardBody.TLabel", width=18,
                  anchor="w").pack(side=tk.LEFT)
        self.audio_display = tk.StringVar(
            value=AUDIO_LABELS.get(self.audio_mode.get(), self.audio_mode.get()))
        combo = ui.combobox(row, textvariable=self.audio_display,
                            values=list(AUDIO_LABELS.values()))
        combo.pack(side=tk.LEFT)
        combo.bind("<<ComboboxSelected>>", self._on_audio_picked)

        row = ttk.Frame(card, style="Card.TFrame")
        row.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(row, text='Microphone', style="CardBody.TLabel", width=18,
                  anchor="w").pack(side=tk.LEFT)
        mics = list_microphones()
        self.mic_combo = ui.combobox(row, textvariable=self.mic_device,
                                     values=[DEFAULT_MIC_LABEL, *mics])
        self.mic_combo.pack(side=tk.LEFT)
        self.mic_combo.bind("<<ComboboxSelected>>", self._on_mic_picked)

        self.lbl_audio_hint = ttk.Label(card, text="", style="CardHint.TLabel",
                                        justify=tk.LEFT, wraplength=440)
        self.lbl_audio_hint.pack(anchor=tk.W, pady=(0, 8))

        row = ttk.Frame(card, style="Card.TFrame")
        row.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(row, text='FPS', style="CardBody.TLabel").pack(side=tk.LEFT,
                                                                      padx=(0, 8))
        spin_fps = ui.spinbox(row, textvariable=self.fps, from_=5, to=60, width=5)
        spin_fps.pack(side=tk.LEFT, padx=(0, 16))
        ttk.Label(row, text='Quality', style="CardBody.TLabel").pack(side=tk.LEFT,
                                                                   padx=(0, 8))
        spin_quality = ui.spinbox(row, textvariable=self.quality, from_=10, to=40,
                                  width=5)
        spin_quality.pack(side=tk.LEFT, padx=(0, 16))
        ttk.Label(row, text='Max width, px', style="CardBody.TLabel").pack(
            side=tk.LEFT, padx=(0, 8))
        spin_width = ui.spinbox(row, textvariable=self.max_width, from_=0, to=3840,
                                width=7)
        spin_width.pack(side=tk.LEFT)
        self.tooltip.attach(spin_fps, 'Frame rate: 5 to 60 FPS')
        self.tooltip.attach(spin_quality, 'CRF: lower values give higher quality and larger files')
        self.tooltip.attach(spin_width,
                            'Maximum width in pixels (0 for no limit)')
        ttk.Label(card, text='Audio, frame rate, '
                             'quality, and output size',
                  style="CardHint.TLabel", justify=tk.LEFT,
                  wraplength=440).pack(anchor=tk.W)

        card = self._section(inner, 'Settings')
        self.files_dir = tk.StringVar(value=self.settings.get("files_dir"))

        self._path_row(card, 'Output folder', self.files_dir, self._pick_files)

        row = ttk.Frame(card, style="Card.TFrame")
        row.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(row, text='Theme', style="CardBody.TLabel", width=18,
                  anchor="w").pack(side=tk.LEFT)

        self.btn_theme_dark = ui.button(row, 'Dark',
                                        lambda: self._set_theme("dark"))
        self.btn_theme_dark.pack(side=tk.LEFT, padx=(0, 8))
        self.btn_theme_light = ui.button(row, 'Light',
                                         lambda: self._set_theme("light"))
        self.btn_theme_light.pack(side=tk.LEFT)

        row = ttk.Frame(card, style="Card.TFrame")
        row.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(row, text='GIF duration', style="CardBody.TLabel", width=18,
                  anchor="w").pack(side=tk.LEFT)
        self.gif_seconds = tk.IntVar(value=int(self.settings.get("gif_seconds") or 0))
        self.gif_duration_display = tk.StringVar(
            value=GIF_DURATION_LABELS.get(self.gif_seconds.get(), 'Until stopped'))
        combo = ui.combobox(row, textvariable=self.gif_duration_display,
                            values=list(GIF_DURATIONS.keys()))
        combo.pack(side=tk.LEFT)
        combo.bind("<<ComboboxSelected>>", self._on_gif_duration_picked)
        self.tooltip.attach(combo, 'Record until you press Stop or reach the frame limit')

        row = ttk.Frame(card, style="Card.TFrame")
        row.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(row, text='GIF FPS', style="CardBody.TLabel", width=18,
                  anchor="w").pack(side=tk.LEFT)
        self.gif_fps_display = tk.StringVar(value=str(self.gif_fps.get()))
        combo_fps = ui.combobox(row, textvariable=self.gif_fps_display,
                                 values=[str(v) for v in GIF_FPS_VALUES])
        combo_fps.pack(side=tk.LEFT)
        combo_fps.bind("<<ComboboxSelected>>", self._on_gif_fps_picked)
        self.tooltip.attach(combo_fps,
                            'Higher frame rates make smoother GIFs and larger files')
        ttk.Label(card, text='GIF recording is limited to '
                  '1,800 frames',
                  style="CardHint.TLabel").pack(anchor=tk.W, pady=(0, 8))

        # The Run value is the source of truth: Setup and its uninstaller
        # change it without touching settings.json.
        self.autostart_var = tk.BooleanVar(value=autostart_enabled())
        self.chk_autostart = CheckRow(card, ui, 'Start with Windows',
                                      self.autostart_var, self._toggle_autostart)
        self.chk_autostart.pack(anchor=tk.W, pady=(0, 8))
        self._apply_autostart_state(silent=True)

        ttk.Label(card, text='Settings are saved automatically',
                  style="CardHint.TLabel").pack(anchor=tk.W)
        self._watch_settings()
        self._refresh_theme_buttons()
        self._refresh_audio_hint()

        mic = self._mic_name()
        if mic and self.audio_mode.get() == "system":
            self.audio_mode.set("both")
            self.audio_display.set(AUDIO_LABELS["both"])
            self.set_status(f"Recording system audio and {mic}")
            self._refresh_audio_hint()
            self._schedule_save()

        card = self._section(inner, 'Keyboard shortcuts')
        self.hotkey_rows = {}
        for key, label in HOTKEY_ACTIONS:
            row = ttk.Frame(card, style="Card.TFrame")
            row.pack(fill=tk.X, pady=(0, 6))
            ttk.Label(row, text=label, style="CardBody.TLabel", width=18,
                      anchor="w").pack(side=tk.LEFT)
            value = ttk.Label(row, text="", style="CardBody.TLabel", anchor="w")
            value.pack(side=tk.LEFT, fill=tk.X, expand=True)
            button = ui.button(row, 'Change',
                                lambda k=key: self._capture_hotkey(k))
            button.pack(side=tk.LEFT)
            self.hotkey_rows[key] = (value, button)
        for label, combo in (('Copy and save', "Ctrl+C"),
                             ('Save only', "Ctrl+S")):
            row = ttk.Frame(card, style="Card.TFrame")
            row.pack(fill=tk.X, pady=(0, 6))
            ttk.Label(row, text=label, style="CardBody.TLabel", width=18,
                      anchor="w").pack(side=tk.LEFT)
            ttk.Label(row, text=combo, style="CardBody.TLabel").pack(side=tk.LEFT)
        ttk.Label(card, text='Use Ctrl+C or Ctrl+S while editing a screenshot',
                  style="CardHint.TLabel").pack(anchor=tk.W)
        self.lbl_hotkey_note = ttk.Label(card, text="", style="CardHint.TLabel",
                                         justify=tk.LEFT, wraplength=490)
        self.lbl_hotkey_note.pack(anchor=tk.W)

    def _section(self, parent, title: str):
        card = ttk.Frame(parent, style="Card.TFrame", padding=(12, 12))
        card.pack(fill=tk.X, padx=20, pady=(0, 16))
        ttk.Label(card, text=title, style="CardTitle.TLabel").pack(anchor=tk.W,
                                                                   pady=(0, 10))
        return card

    def _path_row(self, parent, label: str, var, command) -> None:
        row = ttk.Frame(parent, style="Card.TFrame")
        row.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(row, text=label, style="CardBody.TLabel", width=18,
                  anchor="w").pack(side=tk.LEFT)
        entry = ttk.Entry(row, textvariable=var)
        entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        entry.bind("<Return>", lambda _e: self._schedule_save())
        entry.bind("<FocusOut>", lambda _e: self._schedule_save())
        button = self.ui.button(row, "", command, icon="folder")
        button.configure(width=3)
        button.pack(side=tk.LEFT, padx=(8, 0))
        self.tooltip.attach(button, f"Select a folder: {label.lower()}")

    def _on_audio_picked(self, _event=None) -> None:
        self.audio_mode.set(AUDIO_KEYS.get(self.audio_display.get(),
                                           self.audio_mode.get()))
        self._refresh_audio_hint()
        mic = self._mic_name()
        if mic and self.audio_mode.get() not in ("mic", "both"):
            self.set_status(f"This audio mode does not record {mic}")
        self._schedule_save()

    def _on_mic_picked(self, _event=None) -> None:
        mic = self._mic_name()
        if mic and self.audio_mode.get() == "system":
            self.audio_mode.set("both")
            self.audio_display.set(AUDIO_LABELS["both"])
            self.set_status(f"Recording system audio and {mic}")
        elif mic and self.audio_mode.get() == "none":
            self.set_status('Audio is disabled')
        self._refresh_audio_hint()
        self._schedule_save()

    def _refresh_audio_hint(self) -> None:
        mode = self.audio_mode.get()
        mic = self._mic_name()
        if mode == "none":
            text = 'Audio is disabled.'
            warn = True
        elif mode == "system":
            if mic:
                text = f"System audio mode does not record {mic}."
                warn = True
            else:
                text = 'System audio is recorded.'
                warn = False
        elif mode == "mic":
            text = (f"Recording microphone: {mic}." if mic
                    else 'The default microphone is recorded.')
            warn = False
        else:
            text = (f"Recording system audio and {mic}." if mic
                    else 'System audio and the default microphone are recorded.')
            warn = False
        try:
            self.lbl_audio_hint.configure(text=text,
                                          style="CardWarn.TLabel" if warn
                                          else "CardHint.TLabel")
        except Exception:
            pass

    def _on_gif_duration_picked(self, _event=None) -> None:
        self.gif_seconds.set(GIF_DURATIONS.get(self.gif_duration_display.get(), 0))
        self._schedule_save()

    def _on_gif_fps_picked(self, _event=None) -> None:
        try:
            value = int(self.gif_fps_display.get())
        except Exception:
            value = GIF_FPS_DEFAULT
        if value not in GIF_FPS_VALUES:
            value = GIF_FPS_DEFAULT
        self.gif_fps.set(value)
        self._schedule_save()

    def _watch_settings(self) -> None:
        for var in (self.files_dir, self.audio_mode, self.mic_device,
                    self.fps, self.quality, self.max_width, self.gif_seconds,
                    self.gif_fps):
            try:
                var.trace_add("write", lambda *_args: self._schedule_save())
            except Exception:
                pass

    def _schedule_save(self) -> None:
        job = getattr(self, "_save_job", None)
        if job:
            try:
                self.root.after_cancel(job)
            except Exception:
                pass
        try:
            self._save_job = self.root.after(400, self._save_now)
        except Exception:
            pass

    def _save_now(self) -> None:
        self._save_job = None
        values = {}
        try:
            values["files_dir"] = self.files_dir.get()
            values["audio_mode"] = self.audio_mode.get()
            values["mic_device"] = self._mic_name()
            values["fps"] = int(self.fps.get() or 30)
            values["quality"] = int(self.quality.get() or 22)
            values["max_width"] = int(self.max_width.get() or 0)
            values["gif_seconds"] = int(self.gif_seconds.get() or 0)
            values["gif_fps"] = int(self.gif_fps.get() or GIF_FPS_DEFAULT)
        except Exception:
            return
        try:
            self.settings.update(values)
            self.settings.ensure_dirs()
        except Exception:
            pass

    def _set_theme(self, name: str) -> None:
        self.theme_var.set(name)
        self._apply_theme(name)

    def _refresh_theme_buttons(self) -> None:
        current = self.ui.name
        for button, name in ((self.btn_theme_dark, "dark"),
                             (self.btn_theme_light, "light")):
            try:
                button.configure(style="Accent.TButton" if name == current
                                 else "TButton")
            except Exception:
                pass

    def _apply_theme(self, name: Optional[str] = None) -> None:
        value = name or self.theme_var.get()
        self.ui.set_theme(value)
        self.settings.set("theme", value)
        self._refresh_theme_buttons()
        self.set_status('Dark theme selected' if value == "dark" else 'Light theme selected')

    def _autostart_target(self) -> Optional[Path]:
        if is_frozen() and is_installed():
            return installed_exe()
        return current_exe()

    def _toggle_autostart(self) -> None:
        enabled = bool(self.autostart_var.get())
        ok = set_autostart(enabled, self._autostart_target())
        if ok:
            self.settings.set("autostart", enabled)
            self.set_status('Start with Windows is enabled' if enabled
                            else 'Start with Windows is disabled')
            return
        self.autostart_var.set(not enabled)
        self.set_status('Could not change startup settings')

    def _apply_autostart_state(self, silent: bool = False) -> None:
        if not self.autostart_var.get():
            return
        target = self._autostart_target()
        if target is None:
            if not silent:
                self.set_status('Install Shotmill to enable Start with Windows')
            return
        if autostart_value() != autostart_command(target):
            set_autostart(True, target)

    def _repaint_canvas(self) -> None:
        try:
            self.canvas.configure(bg=self.ui.colors["surface.0"])
        except Exception:
            pass

    def _on_inner_configure(self, _event=None) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        try:
            width = max(240, self._inner.winfo_width() - 40)

            self.lbl_hotkey_note.configure(wraplength=width)
        except Exception:
            pass

    def _on_root_configure(self, _event=None) -> None:
        try:
            if self.ui.refresh_scale():
                self.ui.set_theme(self.ui.name)
        except Exception:
            pass

    def _on_canvas_configure(self, event) -> None:
        self.canvas.itemconfigure(self._inner_window, width=event.width)

    def _on_mousewheel(self, event) -> None:
        try:
            widget = event.widget
            if widget is None:
                return
            if widget.winfo_toplevel() is not self.root:
                return
            self.canvas.yview_scroll(-3 if event.delta > 0 else 3, "units")
        except Exception:
            pass

    def _tray_items(self):
        items = [
            ('Region screenshot', lambda: self._safe(self.take_screenshot)),
            ('Create GIF', lambda: self._safe(self.make_gif)),
            ('Video recording', lambda: self._safe(self.toggle_record)),
        ]
        try:
            gif = self._gif_control
            if gif is not None and self._gif_started and not gif.stopped:
                items.append((
                    'Resume GIF recording' if gif.paused else 'Pause GIF recording',
                    lambda: self._safe(self.toggle_gif_pause)))
                items.append(('Stop GIF recording',
                              lambda: self._safe(self.stop_gif)))
            elif self.recorder is not None and self._record_started:
                items.append((
                    'Resume recording' if self.recorder.paused else 'Pause recording',
                    lambda: self._safe(self.toggle_pause)))
                items.append(('Stop recording',
                              lambda: self._safe(self.stop_recording)))
        except Exception:
            pass
        items.append(('Open Shotmill', lambda: self._safe(self.show_window)))
        items.append(('Open output folder',
                      lambda: self._safe(self._open_folder,
                                          self.settings.get("files_dir"))))
        return items

    def _refresh_tray(self) -> None:
        try:
            if self.tray is not None:
                self.tray.set_items(self._tray_items())
        except Exception:
            pass

    def _start_tray(self) -> None:
        self.tray = Tray(
            APP_NAME,
            self._tray_items(),
            # pystray calls these on its own thread; Tk must run them.
            lambda: self._safe(self.show_window),
            lambda: self._safe(self.on_exit),

            default_label='Open Shotmill',
        )
        self.tray.start()

    def _start_hotkeys(self) -> None:
        self.hotkeys = HotkeyRegistry()
        self._apply_hotkeys()

    def _apply_hotkeys(self) -> None:
        hk = self.settings.hotkeys
        mapping = {}
        action = hk.get("region_shot") or ""
        if action:
            mapping["region_shot"] = (action,
                                      lambda: self._safe(self.take_screenshot))
        action = hk.get("toggle_record") or ""
        if action:
            mapping["toggle_record"] = (action,
                                        lambda: self._safe(self.toggle_record))
        self.hotkeys.set(mapping)
        self.hotkeys.start()
        self._refresh_hotkey_rows()

    def _refresh_hotkey_rows(self) -> None:
        hk = self.settings.hotkeys
        suppressed = []
        watched = []
        for key, (value, button) in self.hotkey_rows.items():
            description = hk.get(key) or ""
            value.configure(text=pretty_hotkey(description) if description
                            else 'Not set')
            try:
                button.configure(state="normal" if description else "disabled")
            except Exception:
                pass
            mechanism = self.hotkeys.mechanism(key) if description else "none"
            if mechanism == "suppress":
                suppressed.append(pretty_hotkey(description))
            elif mechanism == "watch":
                watched.append(pretty_hotkey(description))
        notes = []
        if suppressed:
            names = ", ".join(suppressed)
            notes.append(f"Shotmill handles {names} before other apps receive it.")
        if watched:
            names = ", ".join(watched)
            notes.append(f"Other apps may also react to {names}.")
        if notes:
            self.lbl_hotkey_note.configure(text="\n".join(notes))
        else:
            self.lbl_hotkey_note.configure(text="")

    def _capture_hotkey(self, key: str) -> None:
        self.hotkeys.stop()
        names = dict(HOTKEY_ACTIONS)
        taken = {value: names.get(other, other)
                 for other, value in self.settings.hotkeys.items()
                 if other != key and value}
        picker = HotkeyPicker(self.root, 'Set keyboard shortcut', taken=taken)
        description = picker.pick()
        if self._exiting:
            return
        if description:
            self.settings.set_hotkey(key, description)
            self._apply_hotkeys()
            self.set_status(f"Shortcut: {pretty_hotkey(description)}")
        else:
            self._apply_hotkeys()
            self.set_status('Shortcut unchanged')

    def _safe(self, fn, *args) -> None:
        self.run_in_ui(lambda: fn(*args))

    def _on_ctrl_c(self, event=None) -> None:
        # In a text field Ctrl+C copies the selected text, nothing else.
        if isinstance(getattr(event, "widget", None),
                      (tk.Entry, ttk.Entry, tk.Spinbox, tk.Text)):
            return
        drawing = self.shot_drawing or self.drawing
        if drawing is not None:
            try:
                drawing.handle_ctrl_c()
            except Exception:
                pass
            return
        try:
            path = self._last_shot()
            if path is None:
                self.set_status('No screenshots to copy')
                return
            from PIL import Image

            from shotmill.core import clipboard

            ok = clipboard.set_image(Image.open(path).convert("RGB"))
            if ok:
                self.set_status(f"Copied to clipboard: {path.name}")
            else:
                self.set_status('Could not copy to clipboard')
        except Exception as exc:
            self.set_status(f"Could not copy: {exc}")

    def _last_shot(self) -> Optional[Path]:
        folder = Path(self.settings.get("files_dir"))
        if not folder.exists():
            return None
        files = [f for f in folder.iterdir()
                 if f.is_file() and f.suffix.lower() in (".png", ".jpg", ".jpeg")]
        if not files:
            return None
        return max(files, key=lambda p: p.stat().st_mtime)

    def _selection_open(self) -> bool:
        """True while the screenshot editor or a region selection is open,
        or Shotmill is about to quit."""
        if self._quitting:
            return True
        if self.shot_drawing is not None:
            self.set_status('Finish the current screenshot first')
            return True
        if self._selecting:
            self.set_status('Finish selecting the region first')
            return True
        return False

    def _select_region(self, *args, **kwargs):
        self._selecting = True
        try:
            return select_region(self.root, *args, **kwargs)
        finally:
            self._selecting = False

    def take_screenshot(self) -> None:
        if self._selection_open():
            return
        try:
            virtual = self.capture.virtual_geometry()
            background = self.capture.grab(virtual)
            marquee = None

            store = StrokeStore()
            state = {"path": None}

            def on_save(path: str) -> None:
                state["path"] = path
                self.set_status(f"Screenshot saved: {path}")
                self.notify_saved('Screenshot saved', path)

            overlay = DrawingSession(
                self.root, virtual, store, mode="frozen", background=background,
                on_save=on_save, region=marquee,
                save_dir=self.settings.get("files_dir"),
                filename_prefix=self.settings.get("filename_prefix"),
                on_copy=lambda: self.set_status('Screenshot copied to clipboard'),
                save_mode=SAVE_MODE,
            )
            self.shot_drawing = overlay
            try:
                self.root.wait_window(overlay.surface)
            finally:
                self.shot_drawing = None
            if not state["path"]:
                self.set_status('Screenshot canceled')
        except Exception as exc:
            if self._exiting:
                return
            messagebox.showerror('Error', f"Could not capture screenshot: {exc}")

    def make_gif(self) -> None:
        if self._selection_open():
            return
        if self._gif_control is not None:
            self.set_status('Stop the current GIF recording first')
            return
        if self.recorder is not None:
            self.set_status('Stop the video recording first')
            return
        try:
            seconds = int(self.gif_seconds.get() or 0)
            fps = int(self.gif_fps.get() or GIF_FPS_DEFAULT)
            virtual = self.capture.virtual_geometry()
            image = self.capture.grab(virtual)
            when = (f"Recording {seconds} seconds" if seconds
                    else 'Record until stopped')
            region = self._select_region(
                image, virtual,
                hint=f"Select the GIF recording region. "
                     f"Release to confirm. "
                     f"{when}. Esc to cancel")
            if region is None:
                self.set_status('GIF canceled')
                return
            self.set_status(f"Ready to record GIF. {when}")

            self._gif_queue = queue.Queue()

            try:
                self.root.after(60, self._poll_gif_queue_fast)
            except Exception:
                pass

            files_dir = self.files_dir.get() or self.settings.get("files_dir")
            max_width = int(self.max_width.get() or 0)
            control = GifControl()
            self._gif_control = control
            self._gif_started = 0.0
            self._gif_limit_reason = None
            self._gif_saving = False

            self._gif_region = region
            self._gif_opts = {
                "seconds": seconds,
                "fps": fps,
                "files_dir": files_dir,
                "max_width": max_width,
                "when": when,
            }

            def on_progress(done: int, total: int) -> None:
                self._gif_queue.put(("progress", done, total))

            def on_limit(reason: str) -> None:
                self._gif_queue.put(("limit", reason))

            def on_saving() -> None:
                self._gif_queue.put(("saving",))

            self._gif_on_progress = on_progress
            self._gif_on_limit = on_limit
            self._gif_on_saving = on_saving

            self.gif_indicator.limit = seconds

            try:
                self.gif_indicator.unfreeze()
            except Exception:
                pass
            self.gif_indicator.update_state(0)
            self.gif_indicator.set_armed(True)
            self.gif_indicator.show(virtual, region)

            self.gif_drawing = DrawingSession(
                self.root, virtual, StrokeStore(), mode="live", region=region,
                show_panel=False, armed=True,
                on_region=self._on_gif_region,
                on_ctrl_c=lambda: self.root.after(0, self.stop_gif),
                on_escape=lambda: self.root.after(0, self.cancel_gif),
                on_copy=lambda: self.set_status('Frame copied to clipboard'))

            self.gif_indicator.raise_top()
            self.btn_gif.configure(state="disabled")
        except Exception as exc:
            if self._exiting:
                return
            self._gif_control = None
            self._gif_queue = None
            self._gif_started = 0.0
            self._close_gif_overlay()
            try:
                self.btn_gif.configure(state="normal")
            except Exception:
                pass
            messagebox.showerror('Error', f"Could not create GIF: {exc}")

    def _on_gif_region(self, region) -> None:
        self._gif_region = region
        try:
            self.gif_indicator.show(self.capture.virtual_geometry(), region)
        except Exception:
            pass

    def start_gif_recording(self) -> None:
        if self._gif_started or self._gif_control is None:
            return
        region = self._gif_region
        opts = self._gif_opts
        self._gif_started = time.time()
        self.gif_indicator.set_armed(False)

        try:
            self.gif_indicator.unfreeze()
        except Exception:
            pass
        self._sync_pause_ui()
        self.set_status(f"Recording GIF… {opts['when']}")
        try:
            if self.gif_drawing is not None:
                self.gif_drawing.set_armed(False)
        except Exception:
            pass

        def work() -> None:
            try:
                path = record_gif(region, opts["files_dir"],
                                  prefix="gif",
                                  seconds=float(opts["seconds"]),
                                  fps=opts["fps"],
                                  max_width=opts["max_width"],
                                  on_progress=self._gif_on_progress,
                                  control=self._gif_control,
                                  on_limit=self._gif_on_limit,
                                  on_saving=self._gif_on_saving)
                self._gif_queue.put(("done", path, None))
            except Exception as exc:
                self._gif_queue.put(("done", None, str(exc)))

        self._gif_thread = threading.Thread(target=work, daemon=True)
        self._gif_thread.start()

    def stop_gif(self) -> None:
        control = self._gif_control
        if control is None:
            return
        if not self._gif_started:
            self.cancel_gif()
            return
        control.stop()

        self.set_status('Saving GIF…')
        self._gif_saving = True
        try:
            self.gif_indicator.set_saving()
        except Exception:
            pass

        try:
            elapsed = int(time.time() - self._gif_started - control.paused_seconds)
            self.gif_indicator.freeze(elapsed)
        except Exception:
            pass

    def cancel_gif(self) -> None:
        control = self._gif_control
        if control is None:
            return
        if not self._gif_started:
            self._gif_control = None
            self._gif_saving = False
            self._close_gif_overlay()
            try:
                self.btn_gif.configure(state="normal")
            except Exception:
                pass
            self._sync_pause_ui()
            self.set_status('GIF recording canceled')
            return
        control.cancel()
        self.set_status('GIF recording canceled')

    def _close_gif_drawing(self) -> None:
        drawing = getattr(self, "gif_drawing", None)
        self.gif_drawing = None
        if drawing is not None:
            try:
                drawing.close()
            except Exception:
                pass

    def _close_gif_overlay(self) -> None:
        self._close_gif_drawing()
        try:
            self.gif_indicator.hide()
        except Exception:
            pass

    def toggle_gif_pause(self) -> None:
        control = self._gif_control
        if control is None or not self._gif_started or control.stopped:
            return
        if control.paused:
            control.resume()
            self.set_status('Recording GIF…')
        else:
            control.pause()
            self.set_status('Pause')

        try:
            self.gif_indicator.set_paused(control.paused)
        except Exception:
            pass
        self._sync_pause_ui()

    def toggle_pause_any(self) -> None:
        if self._gif_control is not None and self._gif_started:
            self.toggle_gif_pause()
        else:
            self.toggle_pause()

    def _sync_pause_ui(self) -> None:
        active = False
        paused = False
        try:
            control = self._gif_control
            if control is not None and self._gif_started and not control.stopped:
                active = True
                paused = control.paused
            elif self.recorder is not None and self._record_started:
                active = True
                paused = self.recorder.paused
        except Exception:
            active = False
        try:
            self.btn_pause.configure(state="normal" if active else "disabled",
                                     text='Resume' if paused else 'Pause')
            self.ui.set_icon(self.btn_pause, "resume" if paused else "pause",
                             role="text.primary")
            self.tooltip.set_text(
                self.btn_pause,
                'Resume recording' if paused else 'Pause recording'
                if active else 'Start recording first')
        except Exception:
            pass
        self._refresh_tray()

    def _poll_gif_queue_fast(self) -> None:
        try:
            self._poll_gif_queue()
        except Exception:
            pass
        control = getattr(self, "_gif_control", None)
        pending = getattr(self, "_gif_queue", None)

        if control is not None or (pending is not None and not pending.empty()):
            try:
                self.root.after(60, self._poll_gif_queue_fast)
            except Exception:
                pass

    def _poll_gif_queue(self) -> None:
        pending = getattr(self, "_gif_queue", None)
        if pending is None:
            return
        while True:
            try:
                item = pending.get_nowait()
            except queue.Empty:
                return
            kind = item[0]
            if kind == "progress":
                if self._gif_saving:
                    continue
                done, total = item[1], item[2]
                if total:
                    if done >= total:
                        self._gif_saving = True
                        self.set_status('Saving GIF…')
                        try:
                            self.gif_indicator.set_saving()
                        except Exception:
                            pass
                        continue
                    self.set_status(f"Recording GIF… {done} of {total} frames")
                else:
                    self.set_status(f"GIF recording… {done} frames")
            elif kind == "limit":
                self._gif_limit_reason = item[1]
                self._gif_saving = True
                self.set_status('Saving GIF…')
                try:
                    self.gif_indicator.set_saving()
                except Exception:
                    pass
            elif kind == "saving":
                # A long GIF takes a while to encode: free the screen now.
                self._gif_saving = True
                self.set_status('Saving GIF…')
                self._close_gif_drawing()
                try:
                    self.gif_indicator.set_saving()
                except Exception:
                    pass
            elif kind == "done":
                path, error = item[1], item[2]
                self._gif_queue = None
                control = self._gif_control
                self._gif_control = None
                cancelled = control is not None and control.cancelled
                self._gif_saving = False
                try:
                    self.gif_indicator.set_saving(False)
                except Exception:
                    pass
                self._close_gif_overlay()
                try:
                    self.btn_gif.configure(state="normal")
                except Exception:
                    pass
                self._sync_pause_ui()
                if cancelled:
                    self.set_status('GIF recording canceled')
                elif error:
                    self.set_status('GIF could not be created')
                    messagebox.showerror('Error',
                                         f"Could not create GIF: {error}")
                elif path:
                    reason = getattr(self, "_gif_limit_reason", None)
                    self._gif_limit_reason = None
                    if reason:
                        self.set_status(f"GIF saved: {path} ({reason})")
                    else:
                        self.set_status(f"GIF saved: {path}")
                    self.notify_saved('GIF saved', path)
                else:
                    self.set_status('GIF could not be created')
                if self._quitting:
                    self.on_exit()
                    return

    def pick_region(self):
        virtual = self.capture.virtual_geometry()
        image = self.capture.grab(virtual)
        return self._select_region(image, virtual)

    def choose_record_region(self) -> None:
        if self.chk_region_var.get():
            self.set_status('Choose a region when recording starts')
        else:
            self.set_status('Full-screen recording')

    def toggle_record(self) -> None:
        if self.recorder is not None:
            self.stop_recording()
        else:
            self.start_recording()

    def start_recording(self) -> None:
        if self._selection_open():
            return
        if self._gif_control is not None:
            self.set_status('Stop the GIF recording first')
            return
        if self._finalizing:
            self.set_status('Wait until the previous recording finishes saving')
            return
        self._main_before_record = self._main_window_state()
        region = None
        if self.chk_region_var.get():
            try:
                region = self.pick_region()
            except Exception as exc:
                self.set_status(f"Could not capture the screen: {exc}")
                return
            if region is None:
                self.set_status('Recording canceled')
                return
            self.set_status(f"Recording region: {region[2]}×{region[3]}")
        overlay = self.settings.get("overlay_png") or ""
        try:
            self.recorder = Recorder(
                region=region,
                fps=int(self.fps.get() or 30),
                quality=int(self.quality.get() or 22),
                max_width=int(self.max_width.get() or 0),
                audio_mode=self.audio_mode.get(),
                mic_device=self._mic_name(),
                output_dir=Path(self.settings.get("files_dir")),
                prefix=self.settings.get("video_prefix"),
                overlay_png=Path(overlay) if overlay else None,
            )
        except Exception as exc:
            self.recorder = None
            self.set_status(f"Could not prepare recording: {exc}")
            return

        self._record_started = False
        self._record_region = region

        self.btn_record.configure(text='Cancel recording', style="Danger.TButton")
        self.ui.set_icon(self.btn_record, "stop", role="danger.fg")
        self.btn_pause.configure(state="disabled")
        self.set_status('Adjust the region, then select Start')

        try:
            virtual = self.capture.virtual_geometry()
            self.stroke_store = StrokeStore()

            self.drawing = DrawingSession(self.root, virtual, self.stroke_store, mode="live",
                                          region=region,
                                          show_panel=False,
                                          armed=True,
                                          on_region=self._on_record_region,
                                          on_ctrl_c=lambda: self.root.after(0, self.stop_recording),
                                          on_escape=lambda: self.root.after(0, self.stop_recording),
                                          on_copy=lambda: self.set_status('Frame copied to clipboard'))

            self.indicator.update_state(0)
            self.indicator.set_armed(True)
            self.indicator.show(virtual, region)
        except Exception as exc:
            self._cleanup_failed_recording()
            messagebox.showerror('Error', f"Could not start recording: {exc}")

    def _cleanup_failed_recording(self) -> None:
        self.recorder = None
        self._record_started = False
        drawing = getattr(self, "drawing", None)
        if drawing is not None:
            try:
                drawing.close()
            except Exception:
                pass
            self.drawing = None
        try:
            self.btn_record.configure(text='Start recording', style="Accent.TButton")
            self.ui.set_icon(self.btn_record, "record", role="text.on_accent")
            self.btn_pause.configure(state="disabled")
            self.indicator.hide()
        except Exception:
            pass

    def _on_record_region(self, region) -> None:
        self._record_region = region
        try:
            self.indicator.show(self.capture.virtual_geometry(), region)
        except Exception:
            pass

    def start_video_recording(self) -> None:
        if self._record_started or self.recorder is None:
            return
        region = self._record_region
        self._record_started = True
        self.indicator.set_armed(False)
        self.btn_record.configure(text='Stop recording', style="Danger.TButton")
        self.ui.set_icon(self.btn_record, "stop", role="danger.fg")
        self.btn_pause.configure(state="normal")
        self._sync_pause_ui()
        self.set_status('Recording…')
        try:
            if self.drawing is not None:
                self.drawing.set_armed(False)
        except Exception:
            pass

        try:
            if region is not None:
                self.recorder.region = region
        except Exception:
            pass
        self.recorder.start()

        stop_key = self.settings.hotkeys.get("toggle_record") or ""
        self.indicator.stop_hint = ('Stop recording · ' + pretty_hotkey(stop_key)
                                    if stop_key else 'Stop recording')

        if self._main_before_record != "hidden":
            self._hide_main_window()

    def stop_recording(self) -> None:
        recorder = self.recorder
        self.recorder = None
        if recorder is None:
            return
        if not self._record_started:
            self._record_started = False
            if self.drawing is not None:
                try:
                    self.drawing.close()
                except Exception:
                    pass
                self.drawing = None
            self.btn_record.configure(text='Start recording', style="Accent.TButton")
            self.ui.set_icon(self.btn_record, "record", role="text.on_accent")
            self._sync_pause_ui()
            self.indicator.hide()
            self.set_status('Recording canceled')
            return
        if self._main_before_record == "active":
            # Show it before the overlay closes, so the overlay hands the
            # foreground back to it and not to some other app.
            self._restore_main_window()
        if self.drawing is not None:
            try:
                self.drawing.close()
            except Exception:
                pass
            self.drawing = None
        self.btn_record.configure(text='Start recording', style="Accent.TButton")
        self.ui.set_icon(self.btn_record, "record", role="text.on_accent")
        self._sync_pause_ui()
        self.indicator.hide()
        self.set_status('Processing file…')

        self._finalizing = True

        def finish() -> None:
            try:
                path = recorder.stop()
            except Exception as exc:
                self.run_in_ui(lambda: messagebox.showerror(
                    'Error', f"Could not save video: {exc}"))

                self.run_in_ui(self._restore_main_window)
                self.run_in_ui(self._end_finalizing)
                return

            def report() -> None:
                try:
                    audio_errors = list(getattr(recorder, "audio_errors", []) or [])
                    if recorder.error:
                        self.set_status(f"Video saved without audio: {path} "
                                        f"({recorder.error})")
                        self.notify_saved('Video saved without audio', path)
                    elif audio_errors:
                        self.set_status(f"Video saved: {path} (audio warning: {audio_errors[0]})")
                        self.notify_saved("Video saved with an audio warning", path)
                    else:
                        self.set_status(f"Video saved: {path}")
                        self.notify_saved('Video saved', path)
                finally:
                    self._end_finalizing()
                    if self.recorder is None:
                        self._restore_main_window()

            self.run_in_ui(report)

        self._finalize_thread = threading.Thread(target=finish, daemon=True)
        self._finalize_thread.start()

    def _end_finalizing(self) -> None:
        self._finalizing = False
        if self._quitting:
            self.on_exit()

    def toggle_pause(self) -> None:
        if self.recorder is None or not self._record_started:
            return
        if self.recorder.paused:
            self.recorder.resume()
            self.set_status('Recording…')
        else:
            self.recorder.pause()
            self.set_status('Pause')

        try:
            self.indicator.set_paused(self.recorder.paused)
        except Exception:
            pass
        self._sync_pause_ui()

    def _mic_name(self) -> str:
        value = self.mic_device.get()
        return "" if value in ("", DEFAULT_MIC_LABEL, LEGACY_DEFAULT_MIC_LABEL) else value

    def notify_saved(self, message: str, path) -> None:
        try:
            self._toast_queue.put((message, Path(path)))
        except Exception:
            pass

    def _poll_toast_queue(self) -> None:
        while True:
            try:
                message, path = self._toast_queue.get_nowait()
            except queue.Empty:
                return
            try:
                self.toast.show(message, path)
            except Exception:
                pass

    def run_in_ui(self, func) -> None:
        try:
            self._ui_queue.put(func)
        except Exception:
            pass

    def _poll_ui_queue(self) -> None:
        while True:
            try:
                func = self._ui_queue.get_nowait()
            except queue.Empty:
                return
            try:
                func()
            except Exception:
                pass

    def _poll_ui_queue_fast(self) -> None:
        # Schedule the next poll first: a queued action may open a window and
        # wait for it, and Quit must still work meanwhile.
        try:
            self.root.after(60, self._poll_ui_queue_fast)
        except Exception:
            pass
        try:
            self._poll_ui_queue()
        except Exception:
            pass

    def _tick(self) -> None:
        self.root.after(500, self._tick)
        self._poll_toast_queue()
        self._poll_gif_queue()
        control = self._gif_control
        if control is not None:
            if self._gif_started:
                elapsed = int(time.time() - self._gif_started
                              - control.paused_seconds)
            else:
                elapsed = 0
            self.gif_indicator.update_state(elapsed, control.paused)
        if self.recorder is not None and self._record_started:
            elapsed = int(self.recorder.active_elapsed)
            state = 'Pause' if self.recorder.paused else 'Recording'
            self.set_status(f"{state} · {elapsed // 60:02d}:{elapsed % 60:02d}")
            self.indicator.update_state(elapsed, self.recorder.paused)

    def set_status(self, text: str) -> None:
        if self._exiting:
            return
        self.lbl_status.configure(text=text)

    def _pick_files(self) -> None:
        path = filedialog.askdirectory(initialdir=self.files_dir.get())
        if path:
            self.files_dir.set(path)

    def show_window(self) -> None:
        if self._quitting:
            # Opened again while the recording was being saved: stay.
            self._quitting = False
            self._apply_hotkeys()
        try:
            self._hidden = False
            self.root.deiconify()
            self.root.lift()
            self.root.focus_force()
        except Exception:
            pass

    def _show_main_window(self) -> None:
        if self._hidden:
            return
        try:
            self.root.deiconify()
            self.root.lift()
        except Exception:
            pass

    def _main_window_state(self) -> str:
        """How the main window looks: "active", "shown" or "hidden".

        Minimized counts as hidden."""
        try:
            if (self._hidden or self.root.state() != "normal"
                    or not self.root.winfo_viewable()):
                return "hidden"
            if owns_foreground(int(self.root.wm_frame(), 16)):
                return "active"
            return "shown"
        except Exception:
            return "hidden"

    def _restore_main_window(self) -> None:
        """Bring the main window back after a recording, as it was before.

        A recording started from another app (with the hotkey or the tray)
        must not pull the main window over that app when it is saved."""
        state, self._main_before_record = self._main_before_record, "hidden"
        if state == "hidden" or self._hidden:
            return
        if state == "active":
            self._show_main_window()
            return
        previous = foreground_window()
        try:
            self.root.deiconify()
            self.root.lower()
        except Exception:
            pass
        restore_foreground(previous)

    def _hide_main_window(self) -> None:
        try:
            self.root.withdraw()
        except Exception:
            pass

    def _open_folder(self, path: str) -> None:
        try:
            folder = Path(path)
            folder.mkdir(parents=True, exist_ok=True)
            os.startfile(str(folder))
        except Exception:
            pass

    def on_close(self) -> None:
        if self.recorder is not None:
            if not messagebox.askyesno('Recording',
                                        "Stop the recording and close Shotmill?"):
                return
            self.stop_recording()
        if self.tray is not None and not self.tray.error:
            self._hidden = True
            self.root.withdraw()
            return
        self.on_exit()

    def _save_before_quit(self) -> bool:
        """Finish a running recording, with its sound, before Shotmill quits.

        Returns False when there is nothing to wait for. Otherwise
        _end_finalizing() or, for a GIF, _poll_gif_queue() calls on_exit()
        again once the file is saved."""
        if self.recorder is not None and self._record_started:
            self._main_before_record = "hidden"
            self.stop_recording()
        gif = self._gif_control is not None and bool(self._gif_started)
        if gif and not self._gif_control.stopped:
            self.stop_gif()
        if not self._finalizing and not gif:
            return False
        self._quitting = True
        self._hidden = True
        self.root.withdraw()
        if self.hotkeys:
            self.hotkeys.stop()
        if self.shot_drawing is not None:
            self.shot_drawing.close()
        return True

    def on_exit(self) -> None:
        if self._save_before_quit():
            return
        self._exiting = True
        try:
            self._save_now()
        except Exception:
            pass

        control = getattr(self, "_gif_control", None)
        if control is not None:
            try:
                control.stop()
            except Exception:
                pass
            thread = getattr(self, "_gif_thread", None)
            if thread is not None:
                try:
                    thread.join(timeout=5.0)
                except Exception:
                    pass
            self._gif_control = None
            self._gif_queue = None
        session = getattr(self, "drawing", None)
        if session is not None:
            try:
                session.close()
            except Exception:
                pass
        if self.recorder is not None:
            try:
                self.recorder.abort()
            except Exception:
                pass
            self.recorder = None
        if self.hotkeys:
            self.hotkeys.stop()
        if self.tray:
            self.tray.stop()
        try:
            self.indicator.close()
        except Exception:
            pass
        try:
            self.gif_indicator.close()
        except Exception:
            pass
        try:
            self.toast.close()
        except Exception:
            pass
        for name in ("gif_drawing", "shot_drawing"):
            drawing = getattr(self, name, None)
            if drawing is not None:
                try:
                    drawing.close()
                except Exception:
                    pass
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


def _selftest_capture(out_dir: Path, lines: list, require) -> None:
    from shotmill.core.recorder import FFMPEG

    capture = ScreenCapture()
    image = capture.grab(capture.virtual_geometry())
    shot = out_dir / "selftest.png"
    image.save(shot)
    require("screenshot", image.convert("RGB").getbbox())
    lines.append(f"Screenshot: {shot} ({shot.stat().st_size} bytes, {image.size[0]}x{image.size[1]})")
    lines.append(f"Capture mode: {capture.mode.upper()}"
                 + (f" ({capture.dxgi_error})" if capture.mode != "dxgi" else ""))

    rec = Recorder(region=None, fps=15, quality=30, max_width=1280,
                   audio_mode="system", output_dir=out_dir, prefix="selftest")
    rec.start()
    time.sleep(4)
    video = rec.stop()
    lines.append(f"Video: {video} ({video.stat().st_size if video.exists() else 0} bytes)")
    lines.append(f"Frames: {rec.frames}")
    if rec.error:
        lines.append(f"Recording error: {rec.error}")
    # Four seconds at 15 fps.
    require("video", not rec.error and rec.frames >= 45
            and video.exists() and video.stat().st_size)
    if rec._audio and rec._audio.errors:
        lines.append(f"Audio errors: {rec._audio.errors}")
    lines.append(f"ffmpeg: {FFMPEG}")


def run_selftest() -> int:
    """Try the main functions and print a report. Returns 1 if one fails.

    Missing audio devices and DXGI are only reported: a build server has
    neither."""
    import tempfile

    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    out_dir = Path(tempfile.gettempdir()) / "shotmill_selftest"
    out_dir.mkdir(parents=True, exist_ok=True)
    lines = []
    failed = []

    def require(name: str, ok: object) -> None:
        if not ok:
            failed.append(name)

    try:
        _selftest_capture(out_dir, lines, require)
    except Exception as exc:
        lines.append(f"Capture error: {exc}")
        failed.append("capture")

    try:
        from PIL import Image

        from shotmill.core.gifexport import ffmpeg_gif_available, record_gif

        vx, vy, vw, vh = ScreenCapture(use_dxgi=False).virtual_geometry()
        width = min(640, max(64, vw - 8))
        height = min(360, max(64, vh - 8))
        gif = record_gif((vx, vy, width, height), str(out_dir),
                         prefix="selftest_gif", seconds=2.0, fps=15)
        if gif is None:
            lines.append('GIF: not created')
            failed.append("GIF")
        else:
            probe = Image.open(gif)
            require("GIF", getattr(probe, 'n_frames', 1) > 1)
            lines.append(f"GIF: {gif.name} ({gif.stat().st_size} bytes, "
                         f"{getattr(probe, 'n_frames', 1)} frames, "
                         f"{probe.size[0]}x{probe.size[1]}, encoder="
                         f"{'ffmpeg' if ffmpeg_gif_available() else 'Pillow'})")
    except Exception as exc:
        lines.append(f"GIF error: {exc}")
        failed.append("GIF")
    lines.append(f"Microphones: {list_microphones()}")
    lines.append(f"Audio output devices: {list_system_outputs()}")

    try:
        from PIL import Image

        from shotmill.core.clipboard import get_image_size, set_image

        probe = Image.new("RGB", (64, 48), (12, 200, 90))
        ok = set_image(probe)
        size = get_image_size()
        lines.append(f"Clipboard: write={'OK' if ok else 'no'}, "
                     f"image size={size}")
        require("clipboard", ok and size == probe.size)
    except Exception as exc:
        lines.append(f"Clipboard error: {exc}")
        failed.append("clipboard")

    try:
        from shotmill.core import theme as ui_theme

        registered = ui_theme.register_fonts()
        font_file = ui_theme.font_path()
        families = []
        try:
            import tkinter as tk
            import tkinter.font as tkfont

            probe_root = tk.Tk()
            probe_root.withdraw()
            families = sorted(f for f in tkfont.families()
                              if f.startswith("DejaVu"))
            probe_root.destroy()
        except Exception:
            families = []
        lines.append(f"DejaVu fonts: registration={'OK' if registered else 'no'}, "
                     f"file={'present' if font_file else 'no'}, "
                     f"tk={', '.join(families) if families else 'not found'}")
        require("fonts", registered and font_file)
        lines.append(f"Display scaling: {round(ui_theme.dpi_scale() * 100)}%")
    except Exception as exc:
        lines.append(f"Font error: {exc}")
        failed.append("fonts")

    try:
        from shotmill.core.hotkeys import (MOD_ALT, MOD_CONTROL, GlobalHotkey,
                                  HotkeyManager, KeyWatcher)
        from shotmill.core.keyhook import KeyboardHook

        listener = HotkeyManager({"<ctrl>+<alt>+<f12>": lambda: None})
        listener.start()
        time.sleep(0.4)
        alive = bool(listener._listener is not None and listener._listener.is_alive())
        lines.append(f"Keyboard listener (pynput): {'OK' if alive else 'unavailable'}"
                     + (f", error: {listener.error}" if listener.error else ""))
        require("keyboard listener", alive)
        listener.stop()

        hook = KeyboardHook(lambda vk, pressed: False)
        hook_ok = hook.start()
        lines.append(f"Low-level hook (WH_KEYBOARD_LL): "
                     f"{'OK' if hook_ok else 'unavailable'}"
                     + (f", error: {hook.error}" if hook.error else ""))
        require("low-level hook", hook_ok)
        hook.stop()

        probe = GlobalHotkey(0x7B, MOD_CONTROL | MOD_ALT, 0xB02)
        probe.start(lambda: None)
        time.sleep(0.4)
        lines.append(f"System shortcut (RegisterHotKey): "
                     f"{'OK' if probe.registered else 'unavailable'}")
        require("system shortcut", probe.registered)
        probe.stop()

        watcher = KeyWatcher()
        watcher.start(lambda: None)
        time.sleep(0.3)
        watch_alive = bool(watcher._thread is not None and watcher._thread.is_alive())
        lines.append(f"Keyboard polling (GetAsyncKeyState): "
                     f"{'OK' if watch_alive else 'unavailable'}")
        require("keyboard polling", watch_alive)
        watcher.stop()
    except Exception as exc:
        lines.append(f"Shortcut error: {exc}")
        failed.append("shortcuts")
    lines.append(f"Result: {'FAILED: ' + ', '.join(failed) if failed else 'OK'}")

    report = "\n".join(lines)
    report_path = out_dir / "selftest.txt"
    report_path.write_text(report, encoding="utf-8")
    try:
        print(report)
    except Exception:
        pass
    return 1 if failed else 0


def run_uninstall() -> int:
    """Remove what Shotmill added outside the pip package."""
    done = pip_cleanup()
    text = "\n".join(done) if done else "Nothing to remove."
    text += "\n\nTo remove the program, run:\npy -m pip uninstall shotmill"
    print(text)
    try:
        root = tk.Tk()
        root.withdraw()
        messagebox.showinfo(APP_NAME, text, parent=root)
        root.destroy()
    except Exception:
        pass
    return 0


def show_already_running() -> None:
    root = tk.Tk()
    root.withdraw()
    messagebox.showinfo(APP_NAME, "Shotmill is already running. "
                                  "Open it from its icon near the clock.",
                        parent=root)
    root.destroy()


def main() -> None:
    if "--selftest" in sys.argv:
        raise SystemExit(run_selftest())
    if "--uninstall" in sys.argv:
        raise SystemExit(run_uninstall())
    instance = SingleInstance()
    if not instance.first:
        # Started with Windows and by hand at once: nothing to show.
        if "--minimized" not in sys.argv and not instance.show_running():
            show_already_running()
        return
    try:
        pip_integrate()
    except Exception:
        pass
    app = ShotmillApp()
    instance.on_show(lambda: app.run_in_ui(app.show_window))
    app.run()


if __name__ == "__main__":
    main()
