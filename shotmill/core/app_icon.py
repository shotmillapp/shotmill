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

from pathlib import Path

from PIL import Image, ImageDraw

OUTER = "#0A1516"
BORDER = "#A6CABF"
PLATE = "#17322F"
BASE = "#789F95"
BLADE = "#76E0BD"
HUB = "#EDF4F2"

ICO_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def make_icon_image(size: int = 64) -> Image.Image:
    canvas_size = size * 4
    scale = canvas_size / 64
    image = Image.new("RGBA", (canvas_size, canvas_size))
    draw = ImageDraw.Draw(image)

    def box(*coordinates):
        return tuple(round(value * scale) for value in coordinates)

    draw.rounded_rectangle(box(2, 2, 62, 62), radius=round(15 * scale), fill=OUTER)
    draw.rounded_rectangle(box(5, 5, 59, 59), radius=round(12 * scale), fill=BORDER)
    draw.rounded_rectangle(box(8, 8, 56, 56), radius=round(9 * scale), fill=PLATE)

    draw.polygon([box(29, 27), box(35, 27), box(41, 51), box(23, 51)], fill=BASE)
    draw.rounded_rectangle(box(29, 43, 35, 52), radius=round(2 * scale), fill=PLATE)

    for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        sail = [box(32 + dx * length - dy * offset, 27 + dy * length + dx * offset)
                for length, offset in ((2, -1.25), (2, 1.25), (12, 3.25), (12, -3.25))]
        draw.polygon(sail, fill=BLADE)

    draw.ellipse(box(29, 24, 35, 30), fill=HUB)
    return image.resize((size, size), Image.Resampling.LANCZOS)


def write_icon_assets(directory: Path) -> None:
    directory = Path(directory)
    largest = make_icon_image(ICO_SIZES[-1])
    largest.save(directory / "shotmill.png")
    largest.save(
        directory / "shotmill.ico",
        sizes=[(size, size) for size in ICO_SIZES],
        append_images=[make_icon_image(size) for size in ICO_SIZES[:-1]],
    )

if __name__ == "__main__":
    write_icon_assets(Path(__file__).resolve().parents[1])
