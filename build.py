#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["fonttools==4.69.1", "brotli==1.2.1", "numpy==2.5.5"]
# ///
"""Build Darkmatter Mono, a variable monospace cut from Inter.

Inter's six masters (opsz 14/32 x wght 100/400/900) are taken apart, refitted
to one advance per optical size, each at three widths (see fitter.py), and
merged again. Box drawing, which Inter does not have, comes from Inter Mono.

Reads sources/ and writes fonts/ anew.
"""

import copy
import json
import math
import shutil
from concurrent.futures import ProcessPoolExecutor
from io import BytesIO
from itertools import chain
from pathlib import Path

from fontTools import agl, subset
from fontTools.designspaceLib import (
    AxisDescriptor,
    DesignSpaceDocument,
    InstanceDescriptor,
    SourceDescriptor,
)
from fontTools.fontBuilder import FontBuilder
from fontTools.otlLib.builder import buildStatTable
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import Glyph
from fontTools.varLib import build as merge_masters
from fontTools.varLib import instancer

from fitter import (
    BOLD,
    BOLD_MASTERS,
    DEFAULT,
    EM,
    MASTERS,
    OPSZ,
    PIVOT,
    WDTH,
    WGHT,
    Fitter,
)
from healing import add_healing, add_moves

FAMILY = "Darkmatter Mono"
FILE_NAME = FAMILY.replace(" ", "")
VERSION = "2.500"

HERE = Path(__file__).parent
SOURCES = HERE / "sources"
INTER = (SOURCES / "InterVariable.ttf", SOURCES / "InterVariable-Italic.ttf")
INTER_MONO = SOURCES / "InterMono-Regular.ttf"
OUTPUT = HERE / "fonts"
WEB = OUTPUT / "web"
GLYPHS = WEB / "glyphs"

WEIGHTS = {
    "Thin": 100, "ExtraLight": 200, "Light": 300,
    "Regular": 400, "Medium": 500, "SemiBold": 600,
    "Bold": 700, "ExtraBold": 800, "Black": 900,
}
# Inter's own spacing of the weights in between.
WEIGHT_MAP = [(100, 100), (400, 400), (500, 490), (600, 580), (700, 670), (800, 780), (900, 900)]

# The weight of Inter that each master is cut from. Regular is a little stronger,
# because editors show much of the code in dim colours on a dark ground.
CUT_FROM = {100: 100, 400: 430, BOLD: 684, 900: 900}

WIDTHS = {
    "Condensed": 75, "SemiCondensed": 87.5, "Normal": 100, "SemiExpanded": 112.5, "Expanded": 125,
}

# Alternates of Inter that become the only form: tailed l, serifed I, slashed
# zero, and commas and quotes with a round head.
DEFAULT_FEATURES = ("cv05", "cv08", "zero", "ss03")
# Gone are the features that break the grid (ligatures, kerning, and a choice of
# digit widths), and those that have no use here: other forms of I, l and 0, a
# compact f and t, and signs raised for capitals.
DROP_FEATURES = {
    "calt", "cpsp", "dlig", "kern", "pnum", "tnum",
    "case", "cv12", "cv13", "ss02", "ss04", *DEFAULT_FEATURES,
}
# Glyphs that Inter lacks: boxes and blocks, which fill the cell, and signs.
BOXES = range(0x2500, 0x25A0)
SIGNS = (0x2301, 0x260E, 0x2669, 0x266C)
# The boxes without upright lines: level dashes, diagonals and blocks.
NO_UPRIGHTS = {
    0x2504, 0x2505, 0x2508, 0x2509, 0x254C, 0x254D, 0x2571, 0x2572, 0x2573, *range(0x2580, 0x25A0)}

# The web files have one alphabet each, so a page loads only the letters it
# shows. A browser takes a letter and its accent from the same file, so the
# accents come with every alphabet that needs them. Inter's private codes are
# left out; those glyphs are still there as OpenType features.
ALPHABETS = {
    "latin": "U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, "
             "U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2190-2193, U+2212, "
             "U+2215, U+FEFF, U+FFFD",
    "latin-ext": "U+0041-005A, U+0061-007A, U+00C0-036F, U+1D00-1EFF, U+20A0-20C0, "
                 "U+2C60-2C7F, U+A700-A7FF",
    "greek": "U+0300-03FF, U+1F00-1FFF",
    "cyrillic": "U+0300-036F, U+0400-052F, U+2DE0-2DFF, U+A640-A69F, U+A92E",
    "symbols": "U+0E3F, U+2070-209F, U+20D0-20F0, U+2100-2BFF, U+2E00-2E7F, "
               "U+1F100-1F1FF, U+1F800-1F8FF",
}
# A page that shows every glyph needs a character for each, and hundreds have
# none. It gets the font in other pieces: glyph n under the private code
# GLYPH_CODES + n, and so many glyphs to a file.
GLYPH_CODES = 0xF0000
GLYPHS_PER_FILE = 480
NO_ADVANCE = 0xFFFF  # how varLib marks a glyph that a master leaves to the others


# -- taking Inter apart ---------------------------------------------------
def open_font(data):
    # Keeping Inter's timestamp makes two builds byte-for-byte the same.
    return TTFont(BytesIO(data), recalcTimestamp=False)


def to_bytes(font):
    out = BytesIO()
    font.save(out)
    return out.getvalue()


def grid_safe(path):
    """Inter without the features that would break the grid."""
    font = open_font(path.read_bytes())
    records = [font[tag].table.FeatureList.FeatureRecord for tag in ("GSUB", "GPOS")]
    tags = {record.FeatureTag for record in chain(*records)}
    cut = subset.Subsetter(subset.Options(
        layout_features=sorted(tags - DROP_FEATURES), layout_closure=False, glyph_names=True,
        notdef_outline=True, name_IDs=["*"], name_languages=["*"], name_legacy=True,
    ))
    cut.populate(glyphs=font.getGlyphOrder())
    cut.subset(font)
    return to_bytes(font)


def cut_master(data, opsz, wght):
    font = instancer.instantiateVariableFont(
        open_font(data), {"opsz": opsz, "wght": CUT_FROM[wght]},
        overlap=instancer.OverlapMode.KEEP_AND_SET_FLAGS,
    )
    font["head"].unitsPerEm = EM
    if (opsz, wght) == (14, 100):
        # Here, and only here, Inter has the caron of ť left of the stem.
        font["glyf"]["tcaron"].components[1].x += 300
    return to_bytes(font)


# -- layout tables --------------------------------------------------------
def subtables(table, index):
    for st in table.LookupList.Lookup[index].SubTable:
        yield getattr(st, "ExtSubTable", st)


def substitutions(font, tag):
    """What a feature puts in place of single glyphs, as {name: name}."""
    for rec in font["GSUB"].table.FeatureList.FeatureRecord:
        for i in rec.Feature.LookupListIndex if rec.FeatureTag == tag else ():
            for st in subtables(font["GSUB"].table, i):
                yield getattr(st, "mapping", {})


def swapped_names(font):
    """{name: the name it trades places with}, from DEFAULT_FEATURES."""
    swap = {}

    def trade(a, b):
        if a != b and a not in swap and b not in swap:
            swap[a], swap[b] = b, a

    pairs = [pair for tag in DEFAULT_FEATURES
             for mapping in substitutions(font, tag) for pair in mapping.items()]
    for a, b in pairs:
        trade(a, b)
    # Those features leave out a few letters with the square dots of ss07.
    for mapping in substitutions(font, "ss07"):
        for a, b in pairs:
            if a in mapping and b in mapping:
                trade(mapping[a], mapping[b])
    return swap


def move_anchors(font, fitter, m):
    """Follow the refitted outlines with the mark-to-base anchors."""
    gpos = font["GPOS"].table
    for i in range(len(gpos.LookupList.Lookup)):
        for st in subtables(gpos, i):
            if type(st).__name__ != "MarkBasePos":
                continue
            rows = []
            for name, original in zip(st.BaseCoverage.glyphs, st.BaseArray.BaseRecord):
                for form in fitter.forms[name]:
                    move, rec = fitter.moves[m].get(name + form), copy.copy(original)
                    rec.BaseAnchor = [copy.copy(anchor) for anchor in rec.BaseAnchor]
                    for anchor in filter(None, rec.BaseAnchor if move else ()):
                        lean = (anchor.YCoordinate - PIVOT) * fitter.shear
                        anchor.XCoordinate = round(move(anchor.XCoordinate - lean) + lean)
                    rows.append((fitter.swap.get(name, name) + form, rec))
            rows.sort(key=lambda row: font.getGlyphID(row[0]))
            st.BaseCoverage.glyphs = [name for name, _ in rows]
            st.BaseArray.BaseRecord = [rec for _, rec in rows]


# -- putting it together --------------------------------------------------
def from_inter_mono(cell):
    """{code point: glyph} for BOXES and SIGNS, set to the cell."""
    font = TTFont(INTER_MONO)
    glyphs, cmap = font.getGlyphSet(), font.getBestCmap()
    out = {}
    for cp in (*BOXES, *SIGNS):
        if cp not in cmap:
            continue
        glyph, pen = glyphs[cmap[cp]], TTGlyphPen(None)
        recording = DecomposingRecordingPen(glyphs)
        glyph.draw(recording)
        for op, points in recording.value:
            moved = [move_box_point(cp, x, y, glyph.width, cell) for x, y in points]
            getattr(pen, op)(*[(round(x), round(y)) for x, y in moved])
        out[cp] = pen.glyph(dropImpliedOnCurves=False)
    return out


def move_box_point(cp, x, y, old, new):
    """Where a point goes when its glyph moves to a cell of another width."""
    k, half, from_middle = new / old, old / 2, x - old / 2
    if cp in SIGNS:
        # They shrink in proportion, around half the cap height.
        return new / 2 + from_middle * min(1, k), 745 + (y - 745) * min(1, k)
    if cp in NO_UPRIGHTS:
        return x * k, y
    # Upright lines stand near the middle and keep their thickness. From there
    # to the edge the scale changes gradually, so round corners stay round.
    d, core = abs(from_middle), 150
    if d > core:
        d += (new / 2 - half) * ((d - core) / (half - core)) ** 2
    return new / 2 + math.copysign(d, from_middle), y


def assemble(font, fitter, m):
    """Put the refitted glyphs, and those Inter lacks, into one master."""
    glyphs, advances = dict(fitter.glyphs[m]), dict(fitter.advances[m])
    for cp, glyph in from_inter_mono(m.cell).items():
        name = f"uni{cp:04X}"
        glyphs[name], advances[name] = glyph, m.cell
        for table in font["cmap"].tables:
            if table.isUnicode():
                table.cmap[cp] = name
    order = list(dict.fromkeys([*fitter.order, *glyphs]))
    font.setGlyphOrder(order)
    glyf = font["glyf"]
    glyf.glyphOrder = order
    glyf.glyphs.update(glyphs)
    set_metrics(font, advances)
    move_anchors(font, fitter, m)
    font["post"].isFixedPitch = 1
    font["OS/2"].panose.bProportion = 9
    font["OS/2"].xAvgCharWidth = m.cell
    font["OS/2"].recalcUnicodeRanges(font)


def assemble_bold(font, fitter, m, order):
    """Put the small letters into a master that leaves everything else to the others."""
    font.setGlyphOrder(order)
    glyf = font["glyf"]
    glyf.glyphOrder = order
    glyf.glyphs = {name: fitter.glyphs[m].get(name, Glyph()) for name in order}
    set_metrics(font, dict.fromkeys(order, NO_ADVANCE) | fitter.advances[m])
    del font["GPOS"]


def set_metrics(font, advances):
    glyf = font["glyf"]
    for name in glyf.keys():
        glyf[name].recalcBounds(glyf)
        font["hmtx"].metrics[name] = (advances[name], getattr(glyf[name], "xMin", 0))


def stop_clipping(fonts):
    """Make room for the tallest accents: Windows cuts off what lies outside.

    The line height comes from the typographic metrics, which stay Inter's.
    """
    drawn = [g for font in fonts for g in font["glyf"].glyphs.values() if g.numberOfContours]
    for font in fonts:
        font["OS/2"].usWinAscent = max(g.yMax for g in drawn)
        font["OS/2"].usWinDescent = -min(g.yMin for g in drawn)


def designspace(fonts, italic):
    doc = DesignSpaceDocument()
    doc.addAxis(AxisDescriptor(
        tag="opsz", name="Optical Size", minimum=14, default=14, maximum=32))
    doc.addAxis(AxisDescriptor(
        tag="wdth", name="Width", minimum=WDTH[0], default=100, maximum=WDTH[-1]))
    weight = AxisDescriptor(
        tag="wght", name="Weight", minimum=100, default=400, maximum=900, map=WEIGHT_MAP)
    doc.addAxis(weight)
    for style, w in WEIGHTS.items():
        if italic:
            style = f"{style} Italic".replace("Regular ", "")
        doc.addInstance(InstanceDescriptor(
            styleName=style, postScriptFontName=f"{FILE_NAME}-{style.replace(' ', '')}",
            location={"Optical Size": 14, "Width": 100, "Weight": weight.map_forward(w)}))
    for m, font in fonts.items():
        doc.addSource(SourceDescriptor(
            font=font, name=f"{m}", copyInfo=m == DEFAULT,
            location={"Optical Size": m.opsz, "Width": m.wdth, "Weight": m.wght}))
    return doc


def set_names(font, italic):
    name = font["name"]
    style = "Italic" if italic else "Regular"
    inter = f"{name.getDebugName(0)} (https://github.com/rsms/inter)"
    values = {
        0: f"{inter}. Monospaced adaptation copyright 2026 "
           "The Inter Mono Project Authors and Darkmatter.",
        1: FAMILY,
        2: style,
        3: f"{VERSION};{FILE_NAME}-{style}",
        4: FAMILY + (" Italic" if italic else ""),
        5: f"Version {VERSION}; monospaced, derived from Inter 4.001",
        6: f"{FILE_NAME}-{style}",
        8: "Darkmatter",
        9: "After Inter by Rasmus Andersson",
        10: "An unofficial monospaced adaptation of Inter, the typeface by Rasmus "
            "Andersson (https://rsms.me/inter). It is not affiliated with or endorsed "
            "by the Inter project. Box drawing from Inter Mono 1.611.",
        25: FILE_NAME + ("Italic" if italic else ""),
    }
    for i in (*values, 11, 12, 16, 17, 21, 22):
        name.removeNames(nameID=i)
    for i, value in values.items():
        name.setName(value, i, 3, 1, 0x409)
    font["OS/2"].achVendID = "NONE"
    font["head"].fontRevision = float(VERSION)


def add_stat(font, italic):
    # flags 2: left out of a style's name, as in "Bold" for "Text Bold Roman"
    weights = {w: {"value": w, "name": name} for name, w in WEIGHTS.items()}
    weights[400] |= {"flags": 2, "linkedValue": 700}
    widths = {w: {"value": w, "name": name} for name, w in WIDTHS.items()}
    widths[100]["flags"] = 2
    slope = {"value": 0, "name": "Roman", "flags": 2, "linkedValue": 1}
    if italic:
        slope = {"value": 1, "name": "Italic"}
    sizes = [{"value": 14, "name": "Text", "flags": 2}, {"value": 32, "name": "Display"}]
    buildStatTable(font, [
        {"tag": "opsz", "name": "Optical Size", "values": sizes},
        {"tag": "wdth", "name": "Width", "values": list(widths.values())},
        {"tag": "wght", "name": "Weight", "values": list(weights.values())},
        {"tag": "ital", "name": "Italic", "values": [slope]},
    ], elidedFallbackName="Italic" if italic else "Regular", macNames=False)


def build(source, masters):
    """One variable font (roman or italic) from Inter's six masters."""
    inter = {cut: open_font(data) for cut, data in masters.items()}
    fitter = Fitter(inter, swapped_names(TTFont(source)))
    fitter.run()
    fonts = {m: open_font(masters[m.inter]) for m in MASTERS + BOLD_MASTERS}
    for m in MASTERS:
        assemble(fonts[m], fitter, m)
        add_moves(fonts[m], fitter, m.cell)
    for m in BOLD_MASTERS:
        assemble_bold(fonts[m], fitter, m, fonts[DEFAULT].getGlyphOrder())
    stop_clipping(fonts.values())
    italic = fitter.shear > 0
    font, _, _ = merge_masters(designspace(fonts, italic), optimize=True)
    add_healing(font, fitter)
    set_names(font, italic)
    add_stat(font, italic)
    path = OUTPUT / (FILE_NAME + ("-Italic" if italic else "") + ".ttf")
    font.save(path)
    return path


def pack_for_web(path, alphabet):
    """One alphabet of a finished font as WOFF2."""
    font = open_font(path.read_bytes())
    cut = subset.Subsetter(subset.Options(
        layout_features=["*"], notdef_outline=True, name_IDs=["*"],
    ))
    cut.populate(unicodes=subset.parse_unicodes(ALPHABETS[alphabet].replace(" ", "")))
    cut.subset(font)
    font.flavor = "woff2"
    font.save(WEB / f"{path.stem}-{alphabet}.woff2")


def glyph_runs(path):
    """The glyph IDs in each file for a page that shows every glyph."""
    ids = range(TTFont(path)["maxp"].numGlyphs)
    return [ids[i:i + GLYPHS_PER_FILE] for i in ids[::GLYPHS_PER_FILE]]


def pack_glyphs(path, run):
    """A run of glyphs of a finished font as WOFF2, each under its private code."""
    font = open_font(path.read_bytes())
    order, metrics = font.getGlyphOrder(), font["hmtx"].metrics
    shown = {GLYPH_CODES + i: order[i] for i in run}
    for code, name in shown.items():
        # No code can lead to .notdef itself, and marks have no width.
        if name == ".notdef" or (metrics[name][0] == 0 and font["glyf"][name].numberOfContours):
            shown[code] = add_centred(font, name)
    del font["HVAR"]  # has no widths for the added glyphs, and gvar has them all
    FontBuilder(font=font).setupCharacterMap(shown)
    cut = subset.Subsetter(subset.Options(
        layout_features=[], notdef_outline=True, name_IDs=["*"],
    ))
    cut.populate(unicodes=shown)
    cut.subset(font)
    font.flavor = "woff2"
    font.save(GLYPHS / f"{path.stem}-{run.start}.woff2")


def add_centred(font, name):
    """Add a glyph without width that has another one's outline in the middle.

    Marks sit elsewhere at every optical size, so this goes by the large one.
    """
    drawn, pen = BoundsPen(None), TTGlyphPen(font.getGlyphSet())
    font.getGlyphSet(location={"opsz": OPSZ[-1]})[name].draw(drawn)
    middle = round((drawn.bounds[0] + drawn.bounds[2]) / 2)
    pen.addComponent(name, (1, 0, 0, 1, -middle, 0))
    glyf, copy = font["glyf"], f"{name}.centred"
    font.setGlyphOrder([*font.getGlyphOrder(), copy])
    glyf[copy] = pen.glyph()
    font["hmtx"][copy] = (0, glyf[name].xMin - middle)
    font["gvar"].variations[copy] = []
    return copy


def write_glyph_list(path):
    """[name, code points...] of every glyph, in the font's order."""
    font = TTFont(path)
    codes = font["cmap"].buildReversed()
    # Of several characters, the one that the glyph is named after comes first.
    rows = [[name, *sorted(codes.get(name, ()), key=lambda c: (chr(c) != agl.toUnicode(name), c))]
            for name in font.getGlyphOrder()]
    style = "italic" if path.stem.endswith("Italic") else "regular"
    (GLYPHS / f"{style}.json").write_text(
        "[\n" + ",\n".join(json.dumps(row) for row in rows) + "\n]\n")


def font_face(path, family, part, ranges, display):
    return f"""@font-face {{
  font-family: "{family}";
  font-style: {"italic" if path.stem.endswith("Italic") else "normal"};
  font-weight: 100 900;
  font-stretch: 75% 125%;
  font-display: {display};
  src: url("./{path.stem}-{part}.woff2") format("woff2");
  unicode-range: {ranges};
}}
"""


def write_css(paths):
    # Where two ranges have the same character, the rule further down wins.
    (WEB / "index.css").write_text("\n".join(
        font_face(path, FAMILY, alphabet, ranges, "swap")
        for path in paths for alphabet, ranges in reversed(ALPHABETS.items())))
    # Another font has nothing to show for a private code, so don't swap.
    (GLYPHS / "index.css").write_text("\n".join(
        font_face(path, f"{FAMILY} Glyphs", run.start,
                  f"U+{GLYPH_CODES + run[0]:X}-{GLYPH_CODES + run[-1]:X}", "block")
        for path in paths for run in glyph_runs(path)))


def write_metadata(paths):
    """What a page about the font wants to show, read from the finished files."""
    fonts = [TTFont(path) for path in paths]
    def name(i, font=fonts[0]):
        return font["name"].getDebugName(i)
    metrics = fonts[0]["OS/2"]
    (WEB / "metadata.json").write_text(json.dumps({
        "family": name(1),
        "version": name(5),
        "designer": name(9),
        "manufacturer": name(8),
        "copyright": name(0),
        "license": "SIL Open Font License 1.1",
        "licenseUrl": "https://openfontlicense.org",
        "unitsPerEm": fonts[0]["head"].unitsPerEm,
        "ascender": metrics.sTypoAscender,
        "descender": metrics.sTypoDescender,
        "lineGap": metrics.sTypoLineGap,
        "capHeight": metrics.sCapHeight,
        "xHeight": metrics.sxHeight,
        "axes": {axis.axisTag: {
            "name": name(axis.axisNameID),
            "min": axis.minValue, "default": axis.defaultValue, "max": axis.maxValue,
        } for axis in fonts[0]["fvar"].axes},
        "styles": [{
            "subfamily": name(2, font),
            "fullName": name(4, font),
            "postScriptName": name(6, font),
            "glyphs": font["maxp"].numGlyphs,
        } for font in fonts],
    }, indent=2, ensure_ascii=False) + "\n")


def main():
    shutil.rmtree(OUTPUT, ignore_errors=True)
    GLYPHS.mkdir(parents=True)
    with ProcessPoolExecutor() as pool:
        cuts = [
            {(o, w): pool.submit(cut_master, font, o, w) for o in OPSZ for w in CUT_FROM}
            for font in pool.map(grid_safe, INTER)
        ]
        fonts = [pool.submit(build, source, {m: c.result() for m, c in cut.items()})
                 for source, cut in zip(INTER, cuts)]
        paths = [font.result() for font in fonts]
        webs = [pool.submit(pack_for_web, path, name) for path in paths for name in ALPHABETS]
        webs += [pool.submit(pack_glyphs, path, run) for path in paths for run in glyph_runs(path)]
        webs += [pool.submit(write_glyph_list, path) for path in paths]
        write_css(paths)
        write_metadata(paths)
        for web in webs:
            web.result()
    for path in sorted(OUTPUT.rglob("*.*")):
        print(path.relative_to(HERE))


if __name__ == "__main__":
    main()
