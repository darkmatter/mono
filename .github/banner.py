#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["fonttools==4.69.1"]
# ///
"""Draw the README's banner, banner.svg, with the font in fonts/.

Every column has its own weight, from Thin to Black, and all are equally wide.
The letters are outlines, because a picture in a README cannot load a font.
"""

from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

HERE = Path(__file__).parent
FONT = HERE.parent / "fonts" / "DarkmatterMono.ttf"

ABOVE = "0123456789(){}[]<>"
NAME = " darkmatter mono"  # with a cursor after it
BELOW = "for if => != && +="
COLUMNS = len(ABOVE)
WIDTH = 1280  # in pixels; the rest is in font units

GROUND, INK, ACCENT = "#110d0a", "#fff6ee", "#ffe1c7"  # as in the icon on dm.sh


def main():
    font = TTFont(FONT)
    names = font.getBestCmap()
    cuts = [
        font.getGlyphSet(location={"opsz": 32, "wght": 100 + 800 * column / (COLUMNS - 1)})
        for column in range(COLUMNS)
    ]
    cell = round(cuts[0]["space"].width)
    ascent = font["hhea"].ascent
    line = ascent - font["hhea"].descent
    width, height = COLUMNS * cell, 3 * line
    pixel = width / WIDTH

    def letters(text, row, faint):
        for column, character in enumerate(text):
            if character == " ":
                continue
            pen = SVGPathPen(cuts[column], ntos=lambda number: str(round(number)))
            cuts[column][names[ord(character)]].draw(pen)
            # Thin strokes look darker than thick ones, so they are less faint.
            opacity = f' opacity="{0.42 - 0.2 * column / (COLUMNS - 1):.2f}"' if faint else ""
            place = f"translate({column * cell} {row * line + ascent}) scale(1 -1)"
            yield f'<path{opacity} transform="{place}" d="{pen.getCommands()}"/>'

    grid = "".join(f"M{column * cell} 0V{height}" for column in range(1, COLUMNS))
    grid += "".join(f"M0 {row * line}H{width}" for row in (1, 2))
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height / pixel:.0f}" '
        f'viewBox="0 0 {width} {height}">',
        f"<title>{NAME.strip()}</title>",
        f'<rect width="{width}" height="{height}" fill="{GROUND}"/>',
        f'<g fill="none" stroke="{ACCENT}" stroke-width="{1.5 * pixel:.0f}">',
        f'<path opacity=".14" d="{grid}"/>',
        f'<path opacity=".22" d="M0 0H{width}V{height}H0Z"/>',
        "</g>",
        f'<g fill="{INK}">',
        *letters(ABOVE, 0, faint=True),
        *letters(NAME, 1, faint=False),
        *letters(BELOW, 2, faint=True),
        "</g>",
        f'<path fill="{ACCENT}" d="M{len(NAME) * cell} {line}h{cell}v{line}h-{cell}Z"/>',
        "</svg>",
    ]
    (HERE / "banner.svg").write_text("\n".join(svg) + "\n")


if __name__ == "__main__":
    main()
