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

import tkinter as tk
from tkinter import font as tkfont
from typing import Callable, Optional, Tuple

from PIL import ImageTk

from .drawing_overlay import (covered_or_misordered, exclude_from_capture,
                              no_activate)
from .icons import icon_image
from .theme import px, theme_colors, tk_font
from .window_geometry import place_window, primary_work_area, work_area

C = theme_colors("overlay")


class RecordIndicator:
    def __init__(self, master: tk.Misc, on_stop: Callable[[], None],
                 on_pause: Optional[Callable[[], None]] = None,
                 stop_hint: str = 'Stop recording',
                 pause_hint: str = 'Pause recording',
                 limit: int = 0,
                 state_label: str = 'Recording',
                 on_start: Optional[Callable[[], None]] = None,
                 start_hint: str = 'Start recording') -> None:
        self.master = master
        self.on_stop = on_stop
        self.on_pause = on_pause
        self.on_start = on_start
        self.stop_hint = stop_hint
        self.pause_hint = pause_hint
        self.start_hint = start_hint

        self.limit = limit
        self.state_label = state_label
        self._images = []
        self._paused = False
        self._saving = False
        self._armed = False

        self._frozen_elapsed: Optional[int] = None
        self._top_job = None
        # Returns True while another window should stay above the indicator.
        self.stay_below: Optional[Callable[[], bool]] = None

        self.win = tk.Toplevel(master)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=C["overlay.edge.outer"])
        exclude_from_capture(self.win)

        outer = tk.Frame(self.win, bg=C["overlay.edge.outer"])
        inner = tk.Frame(outer, bg=C["overlay.edge.inner"])
        body = tk.Frame(inner, bg=C["surface.1"])
        body.pack(padx=1, pady=1)
        inner.pack(padx=1, pady=1)
        outer.pack()

        row = tk.Frame(body, bg=C["surface.1"])
        row.pack(padx=px(10), pady=px(6))

        dot = self._icon("record", C["danger.fg"])
        tk.Label(row, image=dot, bg=C["surface.1"], bd=0,
                 highlightthickness=0).pack(side=tk.LEFT, padx=(0, px(6)))

        text_col = tk.Frame(row, bg=C["surface.1"])
        text_col.pack(side=tk.LEFT)

        state_font = tkfont.Font(root=master, font=tk_font(13))
        timer_font = tkfont.Font(root=master, font=tk_font(13, mono=True))
        widest = max(state_font.measure(text) for text in
                     ('Ready', 'Recording', 'GIF recording', 'Video recording', 'Pause'))
        self.lbl_state = tk.Label(text_col, text='Recording', bg=C["surface.1"],
                                  fg=C["text.primary"], font=state_font,
                                  anchor="w")
        self.lbl_state.pack(anchor="w")
        self.lbl_timer = tk.Label(text_col, text="00:00", bg=C["surface.1"],
                                  fg=C["text.primary"], font=timer_font,
                                  anchor="w")
        self.lbl_timer.pack(anchor="w")

        text_col.pack_propagate(False)
        text_col.configure(
            width=widest + px(4),
            height=max(state_font.metrics("linespace"),
                       timer_font.metrics("linespace")) * 2)

        tk.Frame(row, bg=C["border.subtle"], width=1,
                 height=px(30)).pack(side=tk.LEFT, padx=px(10))

        self.start_icon = self._icon("play", C["text.primary"])
        self.start_icon_dim = self._icon("play", C["text.disabled"])
        self.btn_start = self._button(row, 'Start', self.start_icon,
                                      self._start, self.start_hint)
        self.btn_start.pack(side=tk.LEFT, padx=(0, px(6)))

        self.pause_icon = self._icon("pause", C["text.primary"])
        self.pause_icon_dim = self._icon("pause", C["text.disabled"])
        self.btn_pause = self._button(row, 'Pause', self.pause_icon,
                                      self._pause, self.pause_hint)

        self.stop_icon = self._icon("stop", C["danger.fg"])
        self.stop_icon_dim = self._icon("stop", C["text.disabled"])
        self.btn_stop = self._button(row, 'Stop', self.stop_icon,
                                     self._stop, self.stop_hint,
                                     bg=C["danger.bg"],
                                     activebg=C["danger.hover"],
                                     fg=C["danger.fg"])
        self.btn_stop.pack(side=tk.LEFT)
        # stop_hint may change while the indicator exists.
        self.btn_stop.bind("<Enter>", lambda _e: self._hint(self.stop_hint))

        self.tooltip = tk.Toplevel(master)
        self.tooltip.overrideredirect(True)
        self.tooltip.attributes("-topmost", True)
        exclude_from_capture(self.tooltip)
        tip_outer = tk.Frame(self.tooltip, bg=C["overlay.edge.outer"])
        tip_inner = tk.Frame(tip_outer, bg=C["overlay.edge.inner"])
        tip_body = tk.Frame(tip_inner, bg=C["surface.1"])
        tip_body.pack(padx=1, pady=1)
        tip_inner.pack(padx=1, pady=1)
        tip_outer.pack()
        self.tip_label = tk.Label(tip_body, text="", bg=C["surface.1"],
                                  fg=C["text.primary"], font=tk_font(13),
                                  padx=px(10), pady=px(6))
        self.tip_label.pack()
        self.tooltip.withdraw()

        self._set_enabled(self.btn_start, False, self.start_icon,
                          self.start_icon_dim)

        self.win.withdraw()

    def _icon(self, name: str, color: str):
        image = ImageTk.PhotoImage(icon_image(name, px(22), color))
        self._images.append(image)
        return image

    def _button(self, parent, text: str, image, command, hint: str,
                bg: str = "", activebg: str = "", fg: str = ""):
        button = tk.Button(
            parent, text=text, image=image, compound="left", command=command,
            font=tk_font(13),
            bg=bg or C["surface.2"],
            activebackground=activebg or C["surface.hover"],
            fg=fg or C["text.primary"],
            activeforeground=fg or C["text.primary"],
            disabledforeground=C["text.disabled"],
            bd=px(3), relief=tk.FLAT, highlightthickness=0,
            padx=px(6), pady=px(2), cursor="hand2")
        button.image = image
        button.bind("<Enter>", lambda _e: self._hint(hint))
        button.bind("<Leave>", lambda _e: self._hide_hint())
        return button

    def _apply_paused(self, paused: bool) -> None:
        try:
            if paused == self._paused:
                return
            self._paused = paused
            self.btn_pause.configure(text='Resume' if paused else 'Pause')
            icon = self._icon("resume" if paused else "pause", C["text.primary"])
            self.btn_pause.configure(image=icon)
            self.btn_pause.image = icon

            self._refit()
        except Exception:
            pass

    def _refit(self) -> None:
        try:
            if not self.win.winfo_ismapped():
                return
            self.win.update_idletasks()
            width = self.win.winfo_reqwidth()
            height = self.win.winfo_reqheight()
            if not width or not height:
                return

            center = self.win.winfo_rootx() + self.win.winfo_width() // 2
            place_window(self.win, width, height, center - width // 2,
                         self.win.winfo_rooty())
        except Exception:
            pass

    def _hint(self, text: str) -> None:
        try:
            self.tip_label.configure(text=text)
            x = self.win.winfo_rootx() + self.win.winfo_width() // 2
            y = self.win.winfo_rooty() + self.win.winfo_height() + px(6)
            self.tooltip.update_idletasks()
            place_window(self.tooltip, self.tooltip.winfo_reqwidth(),
                         self.tooltip.winfo_reqheight(), int(x), int(y))
            self.tooltip.deiconify()
            no_activate(self.tooltip)
            self.tooltip.lift()
        except Exception:
            pass

    def _hide_hint(self) -> None:
        try:
            self.tooltip.withdraw()
        except Exception:
            pass

    def _stop(self) -> None:
        self._hide_hint()
        try:
            self.on_stop()
        except Exception:
            pass

    def _start(self) -> None:
        self._hide_hint()
        if self.on_start is None:
            return
        try:
            self.on_start()
        except Exception:
            pass

    def _set_enabled(self, button, enabled: bool, bright, dim) -> None:
        try:
            button.configure(state="normal" if enabled else "disabled")
            image = bright if enabled else dim
            button.configure(image=image)
            button.image = image
        except Exception:
            pass

    def set_armed(self, armed: bool = True) -> None:
        self._armed = armed
        try:
            if armed:
                self.lbl_state.configure(text='Ready')

                self._apply_paused(False)
                if not self.btn_start.winfo_manager():
                    self.btn_start.pack(side=tk.LEFT, padx=(0, px(6)),
                                        before=self.btn_stop)
                self._set_enabled(self.btn_start, True, self.start_icon,
                                  self.start_icon_dim)

                self.btn_pause.pack_forget()
            else:
                self.btn_start.pack_forget()
                if not self.btn_pause.winfo_manager():
                    self.btn_pause.pack(side=tk.LEFT, padx=(0, px(6)),
                                        before=self.btn_stop)
                self._set_enabled(self.btn_pause, True, self.pause_icon,
                                  self.pause_icon_dim)

            self._refit()
        except Exception:
            pass

    def set_paused(self, paused: bool) -> None:
        try:
            if not self._saving and not self._armed:
                self.lbl_state.configure(
                    text='Pause' if paused else self.state_label)
            self._apply_paused(paused)
        except Exception:
            pass

    def _pause(self) -> None:
        self._hide_hint()
        try:
            if self.on_pause:
                self.on_pause()
        except Exception:
            pass

    def show(self, virtual: Optional[Tuple[int, int, int, int]] = None,
             region: Optional[Tuple[int, int, int, int]] = None) -> None:
        try:
            self.win.update_idletasks()
            width = self.win.winfo_reqwidth()
            height = self.win.winfo_reqheight()
            if virtual is not None:
                vx, vy, vw, vh = virtual
            else:
                vx, vy = 0, 0
                vw = self.master.winfo_screenwidth()
                vh = self.master.winfo_screenheight()
            left, top = self._position(width, height, vx, vy, vw, vh, region)
            place_window(self.win, width, height, int(left), int(top))
            self.win.deiconify()
            # Clicking Start, Pause or Stop must not take the foreground from
            # the app being recorded.
            no_activate(self.win)
            self.raise_top()
        except Exception:
            pass
        self._keep_on_top()

    def _position(self, width: int, height: int, vx: int, vy: int, vw: int,
                  vh: int, region: Optional[Tuple[int, int, int, int]]):
        gap = px(12)
        if region:
            rx, ry, rw, rh = region
            left = rx + max(0, (rw - width) // 2)
            top = ry + rh + gap
            wa = work_area(rx + rw // 2, ry + rh // 2,
                           (vx, vy, vx + vw, vy + vh))
            if top + height <= wa[3] - gap:
                return self._clamp(left, top, width, height, wa)
        wa = primary_work_area()
        left = wa[0] + gap
        top = wa[3] - height - gap
        return self._clamp(left, top, width, height, wa)

    @staticmethod
    def _clamp(left: int, top: int, width: int, height: int,
               wa: Tuple[int, int, int, int]) -> Tuple[int, int]:
        gap = px(12)
        wa_left, wa_top, wa_right, wa_bottom = wa
        left = max(wa_left + gap, min(left, wa_right - width - gap))
        top = max(wa_top + gap, min(top, wa_bottom - height - gap))
        return int(left), int(top)

    def _keep_on_top(self) -> None:
        """While shown, put the indicator back over windows that cover it.

        A full-screen app opened during a recording is often topmost too and
        would hide Stop until the recording ends."""
        if self._top_job is not None:
            return

        def tick() -> None:
            self._top_job = None
            try:
                if not self.win.winfo_ismapped():
                    return
                frame = int(self.win.wm_frame(), 16)
                own = {frame, int(self.tooltip.wm_frame(), 16)}
                below = self.stay_below is not None and self.stay_below()
                if not below and covered_or_misordered(frame, set(), own):
                    import ctypes

                    HWND_TOPMOST = -1
                    SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE = 0x1, 0x2, 0x10
                    ctypes.windll.user32.SetWindowPos(
                        ctypes.c_void_p(frame), ctypes.c_void_p(HWND_TOPMOST),
                        0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)
            except Exception:
                pass
            try:
                self._top_job = self.master.after(500, tick)
            except Exception:
                self._top_job = None

        try:
            self._top_job = self.master.after(500, tick)
        except Exception:
            self._top_job = None

    def raise_top(self) -> None:
        try:
            if self.win.winfo_ismapped():
                self.win.lift()
        except Exception:
            pass

    def hide(self) -> None:
        self._hide_hint()
        try:
            self.win.withdraw()
        except Exception:
            pass

    def set_saving(self, saving: bool = True) -> None:
        self._saving = saving
        try:
            if saving:
                self.lbl_state.configure(text='Saving…')
                self._set_enabled(self.btn_pause, False, self.pause_icon,
                                  self.pause_icon_dim)
                self._set_enabled(self.btn_stop, False, self.stop_icon,
                                  self.stop_icon_dim)
            else:
                self._set_enabled(self.btn_pause, True, self.pause_icon,
                                  self.pause_icon_dim)
                self._set_enabled(self.btn_stop, True, self.stop_icon,
                                  self.stop_icon_dim)
        except Exception:
            pass

    def update_state(self, elapsed: int = 0, paused: bool = False) -> None:
        try:
            if self._frozen_elapsed is not None:
                elapsed = self._frozen_elapsed
            seconds_left = max(0, int(elapsed))
            if self.limit:
                seconds_left = max(0, self.limit - seconds_left)
            minutes, seconds = divmod(seconds_left, 60)
            self.lbl_timer.configure(text=f"{minutes:02d}:{seconds:02d}")
            if not self._saving:
                if self._armed:
                    self.lbl_state.configure(text='Ready')
                else:
                    self.lbl_state.configure(text='Pause' if paused else self.state_label)
            self._apply_paused(paused)
        except Exception:
            pass

    def freeze(self, elapsed: int) -> None:
        self._frozen_elapsed = max(0, int(elapsed))
        self.update_state(self._frozen_elapsed, False)

    def unfreeze(self) -> None:
        self._frozen_elapsed = None

    def close(self) -> None:
        if self._top_job is not None:
            try:
                self.master.after_cancel(self._top_job)
            except Exception:
                pass
            self._top_job = None
        self.hide()
        for widget in (self.tooltip, self.win):
            try:
                widget.destroy()
            except Exception:
                pass
