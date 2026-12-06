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
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFilter, ImageFont

Point = Tuple[float, float]

DRAW_TOOLS = ("pen", "line", "arrow", "rect", "text", "number", "blur")

ARROW_HEAD_RATIO = 7.0
ARROW_WING_RATIO = 2.8
ARROW_SHAFT_SCALE = 1.3
ARROW_HEAD_MIN = 16
ARROW_WING_MIN = 8

@dataclass


class Stroke:
    tool: str
    color: str
    width: int
    points: List[Point] = field(default_factory=list)
    text: str = ""

    size: int = 0

    box: Optional[Tuple[float, float, float, float]] = None


class StrokeStore:
    def __init__(self) -> None:
        self.strokes: List[Stroke] = []

    def add(self, stroke: Stroke) -> None:
        self.strokes.append(stroke)

    def remove(self, stroke: Stroke) -> None:
        try:
            self.strokes.remove(stroke)
        except ValueError:
            pass

    def undo(self) -> None:
        if self.strokes:
            self.strokes.pop()

    def clear(self) -> None:
        self.strokes.clear()

    @property
    def count(self) -> int:
        return len(self.strokes)

    def render(self, draw: ImageDraw.ImageDraw, offset: Tuple[int, int] = (0, 0),
               scale: float = 1.0) -> None:
        number = 0
        for stroke in self.strokes:
            if stroke.tool == "number":
                number += 1
                render_stroke(draw, stroke, offset, scale, number)
            else:
                render_stroke(draw, stroke, offset, scale)

    def blur_regions(self, offset: Tuple[int, int] = (0, 0),
                     scale: float = 1.0) -> List[Tuple[int, int, int, int]]:
        out = []
        for stroke in self.strokes:
            if stroke.tool != "blur" or len(stroke.points) < 2:
                continue
            pts = _points(stroke, offset, scale)
            x0 = int(min(pts[0][0], pts[-1][0]))
            y0 = int(min(pts[0][1], pts[-1][1]))
            x1 = int(max(pts[0][0], pts[-1][0]))
            y1 = int(max(pts[0][1], pts[-1][1]))
            if x1 > x0 and y1 > y0:
                out.append((x0, y0, x1, y1))
        return out

    def to_image(self, size: Tuple[int, int], offset: Tuple[int, int] = (0, 0),
                 scale: float = 1.0, background=None):
        img = Image.new("RGBA", size, background or (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        self.render(draw, offset=offset, scale=scale)
        return img


def _points(stroke: Stroke, offset: Tuple[int, int], scale: float) -> List[Point]:
    ox, oy = offset
    return [(x * scale - ox, y * scale - oy) for x, y in stroke.points]


def arrow_outline(start: Point, tip: Point, width: int) -> List[Point]:
    dx, dy = tip[0] - start[0], tip[1] - start[1]
    length = math.hypot(dx, dy)
    if length == 0:
        return []
    ux, uy = dx / length, dy / length
    head = min(max(ARROW_HEAD_MIN, width * ARROW_HEAD_RATIO), length * 0.68)
    wing = min(max(ARROW_WING_MIN, width * ARROW_WING_RATIO), head * 0.72)
    shaft = min(width * ARROW_SHAFT_SCALE / 2, wing * 0.72)
    neck = head * 0.76
    bevel = shaft * 0.48
    profile = ((0, 0), (head, wing), (neck, shaft), (length - bevel, shaft),
               (length, shaft - bevel), (length, bevel - shaft),
               (length - bevel, -shaft), (neck, -shaft), (head, -wing))
    return [(tip[0] - ux * back - uy * across, tip[1] - uy * back + ux * across)
            for back, across in profile]


def arrow_patch(outline: List[Point]):
    if not outline:
        return None
    xs, ys = zip(*outline)
    left, top = math.floor(min(xs)), math.floor(min(ys))
    width = math.ceil(max(xs)) - left + 1
    height = math.ceil(max(ys)) - top + 1
    area = width * height
    if area > 1_500_000:
        return None
    factor = 4 if area <= 250_000 else 2
    mask = Image.new("L", (width * factor, height * factor))
    ImageDraw.Draw(mask).polygon(
        [((x - left) * factor, (y - top) * factor) for x, y in outline], fill=255)
    return mask.resize((width, height), Image.Resampling.BOX), left, top


def text_metrics(text: str, size: int) -> Tuple[int, int]:
    font = _font(max(8, int(size)))
    try:
        bbox = ImageDraw.Draw(Image.new("L", (1, 1))).textbbox(
            (0, 0), text or " ", font=font, anchor="la")
        return (max(1, int(round(bbox[2] - bbox[0]))),
                max(1, int(round(bbox[3] - bbox[1]))))
    except Exception:
        return max(1, len(text or " ") * size // 2), max(1, int(size))


def number_radius(width: int) -> int:
    return max(15, int(round(max(1, int(width)) * 4.5)))


def number_font_size(radius: int) -> int:
    return max(16, int(round(max(1, int(radius)) * 1.45)))


def ink_center(text: str, size: int) -> Tuple[float, float]:
    font = _font(max(8, int(size)))
    try:
        bbox = font.getbbox(text or " ", anchor="ls")
        return ((bbox[0] + bbox[2]) / 2.0, (bbox[1] + bbox[3]) / 2.0)
    except Exception:
        return (0.0, 0.0)


def shape_mask(kind: str, p0: Point, p1: Point, width: int):
    width = max(1, int(width))
    x0, y0 = min(p0[0], p1[0]), min(p0[1], p1[1])
    x1, y1 = max(p0[0], p1[0]), max(p0[1], p1[1])
    if kind in ("rect", "ellipse"):
        half = width / 2.0
        x0 -= half
        y0 -= half
        x1 += half
        y1 += half
    elif kind == "fill":
        pass
    pad = width + 2 if kind == "line" else 2
    left = int(math.floor(x0)) - pad
    top = int(math.floor(y0)) - pad
    right = int(math.ceil(x1)) + pad
    bottom = int(math.ceil(y1)) + pad
    w = right - left + 1
    h = bottom - top + 1
    if w <= 0 or h <= 0 or w * h > 2_000_000:
        return None
    factor = 4 if w * h <= 250_000 else 2
    mask = Image.new("L", (w * factor, h * factor))
    draw = ImageDraw.Draw(mask)

    box = ((x0 - left) * factor, (y0 - top) * factor,
           (x1 - left) * factor, (y1 - top) * factor)
    if kind == "line":
        ax = (p0[0] - left) * factor
        ay = (p0[1] - top) * factor
        bx = (p1[0] - left) * factor
        by = (p1[1] - top) * factor
        draw.line([(ax, ay), (bx, by)], fill=255, width=width * factor)
        radius = width * factor / 2.0
        for cx, cy in ((ax, ay), (bx, by)):
            draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius],
                         fill=255)
    elif kind == "rect":
        radius = max(2.0, min(width * 1.6, 12.0)) * factor
        radius = min(radius, (box[2] - box[0]) / 2.0, (box[3] - box[1]) / 2.0)
        draw.rounded_rectangle(box, radius=radius, outline=255,
                               width=max(1, int(width * factor)))
    elif kind == "fill":
        draw.ellipse(box, fill=255)
    else:
        draw.ellipse(box, outline=255, width=max(1, int(width * factor)))
    return mask.resize((w, h), Image.Resampling.BOX), left, top


def ink_on(color: str) -> str:
    value = (color or "").strip().lower()
    if value.startswith("#") and len(value) == 7:
        try:
            red = int(value[1:3], 16)
            green = int(value[3:5], 16)
            blue = int(value[5:7], 16)
        except ValueError:
            return "#000000"
        brightness = 0.299 * red + 0.587 * green + 0.114 * blue
        return "#000000" if brightness > 140 else "#ffffff"
    return "#000000"


def render_stroke(draw: ImageDraw.ImageDraw, stroke: Stroke,
                  offset: Tuple[int, int] = (0, 0), scale: float = 1.0,
                  number: int = 0) -> None:
    pts = _points(stroke, offset, scale)
    if not pts:
        return
    width = max(1, int(stroke.width * scale))
    color = stroke.color

    if stroke.tool == "pen":
        if len(pts) >= 2:
            draw.line(pts, fill=color, width=width, joint="curve")
        else:
            draw.ellipse([pts[0][0] - width, pts[0][1] - width,
                          pts[0][0] + width, pts[0][1] + width], fill=color)
    elif stroke.tool == "line":
        _draw_shape(draw, "line", pts[0], pts[-1], width, color)
    elif stroke.tool == "arrow":
        outline = arrow_outline(pts[0], pts[-1], width)
        if outline:
            patch = arrow_patch(outline)
            if patch is None:
                draw.polygon(outline, fill=color)
            else:
                mask, left, top = patch
                draw.bitmap((left, top), mask, fill=color)
    elif stroke.tool == "rect":
        _draw_shape(draw, "rect", pts[0], pts[-1], width, color)
    elif stroke.tool == "ellipse":
        _draw_shape(draw, "ellipse", pts[0], pts[-1], width, color)
    elif stroke.tool == "fill":
        draw.rectangle([pts[0], pts[-1]], fill=color)
    elif stroke.tool == "text":
        size = stroke.size or max(12, width * 5)
        font = _font(size)

        draw.text(pts[0], stroke.text, fill=color, font=font, anchor="la")
    elif stroke.tool == "number":
        r = number_radius(width)
        x, y = pts[0]
        patch = shape_mask("fill", (x - r, y - r), (x + r, y + r), 1)
        if patch is not None:
            mask, left, top = patch
            draw.bitmap((left, top), mask, fill=color)
        else:
            draw.ellipse([x - r, y - r, x + r, y + r], fill=color, outline=color)
        label = str(number)
        size = number_font_size(r)
        font = _font(size)
        dx, dy = ink_center(label, size)

        draw.text((x - dx, y - dy), label, fill=ink_on(color), font=font, anchor="ls")
    elif stroke.tool == "blur":
        pass


def _draw_shape(draw: ImageDraw.ImageDraw, kind: str, p0: Point, p1: Point,
                width: int, color: str) -> None:
    patch = shape_mask(kind, p0, p1, width)
    if patch is None:
        if kind == "line":
            draw.line([p0, p1], fill=color, width=width)
        elif kind == "rect":
            draw.rectangle([p0, p1], outline=color, width=width)
        else:
            draw.ellipse([p0, p1], outline=color, width=width)
        return
    mask, left, top = patch
    draw.bitmap((left, top), mask, fill=color)


def apply_blur(image: Image.Image, regions: List[Tuple[int, int, int, int]],
               radius: float = 8.0) -> Image.Image:
    if not regions:
        return image
    for box in regions:
        x0, y0, x1, y1 = box
        x0 = max(0, min(x0, image.width))
        x1 = max(0, min(x1, image.width))
        y0 = max(0, min(y0, image.height))
        y1 = max(0, min(y1, image.height))
        if x1 - x0 < 2 or y1 - y0 < 2:
            continue
        patch = image.crop((x0, y0, x1, y1)).filter(ImageFilter.GaussianBlur(radius))
        image.paste(patch, (x0, y0))
    return image


def _font(size: int) -> ImageFont.FreeTypeFont:
    for name in ("segoeuib.ttf", "segoeui.ttf", "arial.ttf", "calibri.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    return ImageFont.load_default()
