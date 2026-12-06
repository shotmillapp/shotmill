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

import math
from typing import Callable, Dict, List, Tuple

from PIL import Image, ImageDraw, ImageFont

ICON_SIZE_PX = 22
ICON_STROKE_PX = 2
SPEC = 22.0


class _Canvas:
    def __init__(self, size: int = ICON_SIZE_PX):
        self.size = size
        self.f = size / SPEC
        self.big = Image.new("RGBA", (size * 4, size * 4), (0, 0, 0, 0))
        self.dbig = ImageDraw.Draw(self.big)
        self.crisp = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        self.dcrisp = ImageDraw.Draw(self.crisp)

    def _p(self, x: float, y: float) -> Tuple[float, float]:
        return (x * self.f, y * self.f)

    def _p4(self, x: float, y: float) -> Tuple[float, float]:
        return (x * self.f * 4, y * self.f * 4)

    def _w(self, width: float) -> int:
        return max(1, int(round(width * self.f)))

    def _w4(self, width: float) -> int:
        return max(1, int(round(width * self.f * 4)))

    def sline(self, pts, color, width=ICON_STROKE_PX, joint="curve"):
        self.dbig.line([self._p4(x, y) for x, y in pts], fill=color,
                       width=self._w4(width), joint=joint)

    def sellipse(self, box, color, width=ICON_STROKE_PX):
        x0, y0, x1, y1 = box
        self.dbig.ellipse([self._p4(x0, y0), self._p4(x1, y1)], outline=color,
                          width=self._w4(width))

    def sfill_ellipse(self, box, color):
        x0, y0, x1, y1 = box
        self.dbig.ellipse([self._p4(x0, y0), self._p4(x1, y1)], fill=color)

    def sarc(self, box, start, end, color, width=ICON_STROKE_PX):
        x0, y0, x1, y1 = box
        self.dbig.arc([self._p4(x0, y0), self._p4(x1, y1)], start=start, end=end,
                      fill=color, width=self._w4(width))

    def spolygon(self, pts, color):
        self.dbig.polygon([self._p4(x, y) for x, y in pts], fill=color)

    def stext(self, text, x, y, size, color):
        try:
            font = ImageFont.truetype("segoeuib.ttf",
                                      max(4, int(round(size * self.f * 4))))
        except Exception:
            font = ImageFont.load_default()
        bbox = font.getbbox(text, anchor="ls")
        cx = x * self.f * 4 - (bbox[0] + bbox[2]) / 2.0
        cy = y * self.f * 4 - (bbox[1] + bbox[3]) / 2.0
        self.dbig.text((cx, cy), text, font=font, fill=color, anchor="ls")

    def cline(self, pts, color, width=ICON_STROKE_PX):
        self.dcrisp.line([self._p(x, y) for x, y in pts], fill=color,
                         width=self._w(width))

    def crect(self, box, outline=None, width=ICON_STROKE_PX, fill=None):
        x0, y0, x1, y1 = box
        self.dcrisp.rectangle([self._p(x0, y0), self._p(x1, y1)], outline=outline,
                              width=self._w(width), fill=fill)

    def cfill_rect(self, box, color):
        x0, y0, x1, y1 = box
        self.dcrisp.rectangle([self._p(x0, y0), self._p(x1, y1)], fill=color)

    def cpoly(self, pts, color):
        self.dcrisp.polygon([self._p(x, y) for x, y in pts], fill=color)

    def finish(self) -> Image.Image:
        base = self.big.resize((self.size, self.size), Image.LANCZOS)
        base.alpha_composite(self.crisp)
        return base


def _grip(cv, color):
    r = 1.0
    for x in (8, 14):
        for y in (6, 11, 16):
            cv.sfill_ellipse((x - r, y - r, x + r, y + r), color)


def _pointer(cv, color):
    cx = cy = 11.0
    for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
        ex, ey = cx + dx * 5.2, cy + dy * 5.2
        tx, ty = cx + dx * 8.6, cy + dy * 8.6
        cv.sline([(cx, cy), (ex, ey)], color)
        px, py = -dy, dx
        cv.spolygon([(tx, ty),
                     (ex + px * 3.0, ey + py * 3.0),
                     (ex - px * 3.0, ey - py * 3.0)], color)


def _passthrough(cv, color):
    cv.spolygon([(4, 3), (4, 17), (8, 13), (11, 19), (13, 18), (10, 12), (15, 12)],
                color)
    cv.sline([(15, 17), (19, 17)], color, width=2)
    cv.spolygon([(17, 15), (19, 17), (17, 19)], color)


def _pen(cv, color):
    cv.spolygon([(3.5, 18.5), (4.2, 14.2), (15.2, 3.2),
                 (18.8, 6.8), (7.8, 17.8)], color)


def _line(cv, color):
    cv.sline([(4, 17), (18, 5)], color)
    for x, y in ((4, 17), (18, 5)):
        cv.sfill_ellipse((x - 1, y - 1, x + 1, y + 1), color)


def _arrow(cv, color):
    start = (3.5, 19.0)
    end = (13.0, 7.5)
    cv.sline([start, end], color, width=2.4)
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = math.hypot(dx, dy)
    ux, uy = dx / length, dy / length
    px, py = -uy, ux
    tip = (end[0] + ux * 5.2, end[1] + uy * 5.2)
    base = (end[0] - ux * 0.6, end[1] - uy * 0.6)
    cv.spolygon([tip,
                 (base[0] + px * 4.1, base[1] + py * 4.1),
                 (base[0] - px * 4.1, base[1] - py * 4.1)], color)


def _rect(cv, color):
    cv.crect((3, 5, 19, 17), outline=color, width=ICON_STROKE_PX)


def _ellipse(cv, color):
    cv.sellipse((3, 5, 19, 17), color)


def _text(cv, color):
    cv.spolygon([(4.0, 4.5), (18.0, 4.5), (18.0, 6.6),
                 (12.2, 6.6), (12.2, 18.0), (9.8, 18.0),
                 (9.8, 6.6), (4.0, 6.6)], color)


def _number(cv, color):
    cv.sellipse((3, 3, 19, 19), color)
    cv.stext("1", 11, 11, 10.5, color)


def _blur(cv, color):
    for y in (6, 11, 16):
        for x in (6, 11, 16):
            r = 2.0 if (x, y) == (11, 11) else 1.0
            cv.sfill_ellipse((x - r, y - r, x + r, y + r), color)


def _redact(cv, color):
    cv.cfill_rect((3, 6, 19, 16), color)


def _undo(cv, color):
    cx, cy, r = 11.8, 11.5, 6.2
    t0, t1 = 110.0, -160.0
    steps = 40
    pts = []
    for i in range(steps + 1):
        t = math.radians(t0 + (t1 - t0) * i / steps)
        pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
    cv.sline(pts, color, width=2.2)
    end = pts[-1]
    t = math.radians(t1)
    dx, dy = math.sin(t), -math.cos(t)
    px, py = -dy, dx
    tip = (end[0] + dx * 3.6, end[1] + dy * 3.6)
    cv.spolygon([tip,
                 (end[0] + px * 3.0, end[1] + py * 3.0),
                 (end[0] - px * 3.0, end[1] - py * 3.0)], color)


def _region(cv, color):
    t = 2.0
    length = 6.4
    for (x, y), sx, sy in (((3.2, 3.2), 1, 1), ((18.8, 3.2), -1, 1),
                           ((3.2, 18.8), 1, -1), ((18.8, 18.8), -1, -1)):
        cv.spolygon([(x, y),
                     (x + sx * length, y),
                     (x + sx * length, y + sy * t),
                     (x + sx * t, y + sy * t),
                     (x + sx * t, y + sy * length),
                     (x, y + sy * length)], color)


def _trash(cv, color):
    cv.cline([(5, 8), (17, 8)], color)
    cv.sline([(6, 8), (7.5, 19)], color)
    cv.sline([(16, 8), (14.5, 19)], color)
    cv.cline([(7.5, 19), (14.5, 19)], color)
    cv.cline([(4, 5), (18, 5)], color)
    cv.sline([(9, 5), (9, 3), (13, 3), (13, 5)], color)


def _save(cv, color):
    cv.cline([(11, 4), (11, 13)], color)
    cv.cpoly([(8, 11), (14, 11), (11, 14)], color)
    cv.sline([(4, 14), (4, 19)], color)
    cv.sline([(18, 14), (18, 19)], color)
    cv.cline([(4, 19), (18, 19)], color)


def _copy(cv, color):
    cv.crect((3, 3, 15, 15), outline=color, width=ICON_STROKE_PX)
    cv.cfill_rect((4, 4, 6, 14), color)
    cv.cfill_rect((4, 4, 14, 6), color)
    cv.crect((7, 7, 19, 19), outline=color, width=ICON_STROKE_PX)


def _close(cv, color):
    cv.sline([(5, 5), (17, 17)], color)
    cv.sline([(5, 17), (17, 5)], color)


def _screen(cv, color):
    cv.crect((3, 4, 19, 15), outline=color, width=ICON_STROKE_PX)
    cv.cline([(11, 15), (11, 18)], color)
    cv.cline([(7, 18), (15, 18)], color)


def _window(cv, color):
    cv.crect((3, 4, 19, 18), outline=color, width=ICON_STROKE_PX)
    cv.cline([(3, 8), (19, 8)], color)


def _gif(cv, color):
    cv.crect((3, 6, 15, 18), outline=color, width=ICON_STROKE_PX)
    cv.crect((7, 3, 19, 15), outline=color, width=ICON_STROKE_PX)
    cv.cpoly([(9, 9), (9, 15), (14, 12)], color)


def _record(cv, color):
    cv.sfill_ellipse((6, 6, 16, 16), color)


def _stop(cv, color):
    cv.cfill_rect((6, 6, 16, 16), color)


def _pause(cv, color):
    cv.cfill_rect((6.5, 5, 9.5, 17), color)
    cv.cfill_rect((12.5, 5, 15.5, 17), color)


def _resume(cv, color):
    cv.cpoly([(7, 4), (18, 11), (7, 18)], color)


def _folder(cv, color):
    cv.sline([(3, 18), (3, 5), (9, 5), (10, 8), (19, 8), (19, 18)], color)
    cv.cline([(3, 18), (19, 18)], color)


def _chevron(cv, color):
    cv.sline([(6, 9), (11, 14), (16, 9)], color)


def _check(cv, color):
    cv.sline([(5, 11), (9, 15), (17, 7)], color)


def _palette(cv, color):
    cv.sellipse((3, 3, 19, 19), color)
    for x, y in ((6, 6), (16, 6), (6, 16), (16, 16)):
        cv.sfill_ellipse((x - 1.5, y - 1.5, x + 1.5, y + 1.5), color)


def _fill(cv, color):
    cv.cfill_rect((3, 5, 19, 17), color)

_DRAWERS: Dict[str, Callable[[_Canvas, str], None]] = {
    "grip": _grip,
    "pointer": _pointer,
    "passthrough": _passthrough,
    "pen": _pen,
    "line": _line,
    "arrow": _arrow,
    "rect": _rect,
    "ellipse": _ellipse,
    "text": _text,
    "number": _number,
    "blur": _blur,
    "redact": _redact,
    "undo": _undo,
    "region": _region,
    "trash": _trash,
    "save": _save,
    "copy": _copy,
    "close": _close,
    "screen": _screen,
    "window": _window,
    "gif": _gif,
    "record": _record,
    "stop": _stop,
    "pause": _pause,
    "resume": _resume,
    "play": _resume,
    "folder": _folder,
    "chevron": _chevron,
    "check": _check,
    "palette": _palette,
    "fill": _fill,
}


def icon_image(name: str, size: int = ICON_SIZE_PX, color: str = "#EDF4F2") -> Image.Image:
    drawer = _DRAWERS.get(name)
    cv = _Canvas(size)
    if drawer is None:
        cv.crect((4, 4, 18, 18), outline=color, width=ICON_STROKE_PX)
    else:
        drawer(cv, color)
    return cv.finish()


def icon_names() -> List[str]:
    return sorted(_DRAWERS)
