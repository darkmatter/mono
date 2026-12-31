"""Refits Inter's glyphs to one advance per optical size and width.

Squeezing an outline sideways also thins its stems. To avoid that, the x
coordinates come from a heavier (or, when widening, lighter) point on Inter's
weight axis, picked so the stems have the wanted thickness after scaling. The
y coordinates stay those of the real weight.

Inter has no width axis. A glyph is laid out in the cell of the normal width
first; the narrow and wide masters scale that design sideways, the same way.

Everything happens in unslanted space: italics are sheared upright when read
and sheared back when written.
"""

import copy
import math
import unicodedata
from itertools import combinations
from string import digits
from typing import NamedTuple

import numpy as np
from fontTools.ttLib.tables import ttProgram
from fontTools.ttLib.tables._g_l_y_f import Glyph, GlyphCoordinates

import signs
from arches import RUNS, Arch, draw_arch
from curves import close_up, contours, find_dots, follow, keep_dots, settle

# Inter has 2048 units to the em. With more of them the same outlines come out
# smaller, which leaves room for wide letters: the x-height is 0.486 em and the
# cell 0.6 em wide, as in Source Code Pro.
EM = 2300
# The cell at normal width, by optical size (0.6 and 0.55 em). Inter's running
# text is 8.4% narrower at 32 than at 14; the cell follows that ratio, so it
# tightens the way Inter does. It never depends on weight, so bold and regular
# code stay aligned.
ADVANCE = {14: 1380, 32: 1265}
OPSZ = (14, 32)
WDTH = (75, 100, 125)  # in percent of the normal cell
WGHT = (100, 400, 900)
BOLD = 670  # what CSS calls 700. Only small letters have a master here, for OVAL.

# Inter's bold letters fill the cell. Its light ones are narrower and would look tall
# and skinny, so letters and digits are as wide as in a bolder weight of Inter.
WIDTH_FROM = {100: 450, 400: 600, BOLD: 762, 900: 900}
# How wide small letters are after that. The sides of a bold o are so heavy that it
# looks round, and widened like the regular one it is a circle from semibold on.
OVAL = {100: 1, 400: 1, BOLD: 0.94, 900: 0.94}
SIDEBEARING_POWER = 1.3  # how fast side bearings give way when squeezing
WIDEN_SHARE = 0.55  # part of the spare width a narrow letter's ink takes up
LOOSEN = 25  # extra side space for letters about as wide as the cell
# Widths in cells of the glyphs that do not follow Inter's.
INK = {"I": 0.68, "t": 0.79, **signs.INK}
GROWTH = 0.45  # the part of a bolder stroke's extra thickness that widens such a glyph
# How much stems thin as a glyph is squeezed: heavy m and w need it to keep
# their counters open, hairlines cannot afford it.
STEM_POWER = {100: 0.1, 400: 0.3, BOLD: 0.46, 900: 0.6}
# The same in the narrow cells, which squeeze every glyph alike.
NARROW_POWER = {100: 0.1, 400: 0.3, BOLD: 0.62, 900: 0.9}
OVERHANG = 30  # how far ink may reach into the next cell
SHAFT = 0.35  # least part of an arrow that is shaft,
SHAFT_BETWEEN_HEADS = 0.14  # and of one whose heads alone overflow the cell
# What a narrow letter lends a wide one beside it, in cells. An m between two
# of them gets the width it has in Inter.
ROOM = 0.17
NARROW, WIDE = 0.68, 1.17  # the widths in Inter, in cells, up to and from which they do

X_HEIGHT = 1118
PIVOT = X_HEIGHT / 2  # italics are centred at half the x-height
# The forms of a letter that trades room, by the edges of its cell that move.
SIDES = {"": (0, 0), ".left": (1, 0), ".right": (0, 1), ".both": (1, 1)}
# The letters that do, by code point: Latin with pinyin, Romanian, Vietnamese and
# Welsh, Greek, and Cyrillic. U+0237 is j without its dot, and the glyph of U+0269
# is also the Greek iota.
TRADING = (
    range(0x41, 0x180), range(0x1CD, 0x1DD), range(0x218, 0x21C), range(0x237, 0x238),
    range(0x269, 0x26A), range(0x1E00, 0x1F00), range(0x386, 0x3CF), range(0x400, 0x460),
)
# By suffix: small and boxed characters, and the f of fi, which reaches into the i.
NO_FULL_SIZE = {"sups", "subs", "numr", "dnom", "circled", "squared", "i"}
ENCLOSING = ("uni20DD", "uni20DE")
GUILLEMETS = "«»"
# What keeps its proportions, besides the characters that Unicode calls symbols.
SHAPES = "©®°•℗◦◁▷⊕⊖⊗⊘⨸"
SHAPE_NAMES = (*ENCLOSING, "diamondwhite_x")


class Stemmed(NamedTuple):
    """A letter around one stem: how far it reaches left and right of it, in cells."""

    arms: tuple  # what Inter draws there
    foot: tuple = (0, 0)  # the slabs that are added, as thick as the bar of t
    flag: float = 0
    tip: float = 0  # the straight end of the left arm, which leaves the curve its shape
    arch: Arch | None = None  # that of f and r; the arms are then the bar of f
    lower: float = 0  # how far below Inter's that bar is, in em

    @property
    def reach(self):
        arch = self.arch.reach if self.arch else 0
        return max(self.arms[0], self.foot[0], self.flag), max(self.arms[1], self.foot[1], arch)


# These would leave their cell half empty. Slabs fill it, and they tell i, l and 1
# apart. The f and r have none, but arms. That of r is short, and it bends soon and
# comes down a little at its end, as in Cousine. That of f is Source Code Pro's round
# hook, with a low bar, so that there is as much room between the two.
STEMMED = {
    "dotlessi": Stemmed((0, 0), foot=(0.28, 0.28), flag=0.28),
    "l.ss02": Stemmed((0, 0.31), flag=0.25),
    "uni0237": Stemmed((0.44, 0), flag=0.36, tip=0.20),
    "r": Stemmed((0, 0), arch=Arch(reach=0.47, crown=0.62, round=0.9, drop=0.12)),
    "f": Stemmed((0.25, 0.34), arch=Arch(reach=0.425, crown=0.45, round=1, drop=0.2), lower=0.04),
    "one": Stemmed((0.27, 0), foot=(0.28, 0.28)),
}
BARE = ("dotlessi", "uni0237", "l.ss02")  # of these, Inter has no more than the stem
# In cells, from the middle: the hook of j may stand out, and below the arms of f
# and r there is nothing.
ASIDE = {"uni0237": -0.08, "f": 0.045, "r": 0.05}


class Master(NamedTuple):
    opsz: int
    wdth: int
    wght: int

    @property
    def inter(self):
        """The master of Inter it is cut from: (opsz, wght)."""
        return self.opsz, self.wght

    @property
    def stretch(self):
        return self.wdth / 100

    @property
    def cell(self):
        return round(ADVANCE[self.opsz] * self.stretch)

    @property
    def slim(self):
        """How thick its stems are, compared with those at normal width."""
        return min(1, self.stretch) ** NARROW_POWER[self.wght]


MASTERS = [Master(o, d, w) for o in OPSZ for d in WDTH for w in WGHT]
BOLD_MASTERS = [Master(o, d, BOLD) for o in OPSZ for d in WDTH]
DEFAULT = Master(14, 100, 400)


def neighbours(masters):
    """The pairs of masters that are interpolated directly."""
    weights = sorted({m.wght for m in masters})
    return [
        (m, n) for m, n in combinations(masters, 2)
        if abs(WDTH.index(m.wdth) - WDTH.index(n.wdth)) < 2
        and abs(weights.index(m.wght) - weights.index(n.wght)) < 2
    ]


class Room(NamedTuple):
    """How far the edges of a cell move outwards for a form, in cells."""

    left: float = 0
    right: float = 0

    @property
    def width(self):
        return 1 + self.left + self.right


class Move(NamedTuple):
    """Where a glyph's x coordinates went: from src, scaled, to dst."""

    src: float
    scale: float
    dst: float

    def __call__(self, x):
        return self.dst + (x - self.src) * self.scale


class Fitter:
    """Refits one Inter file (roman or italic), given as {(opsz, wght): TTFont}.

    `swap` maps glyph names to the names they trade places with, so that an
    alternate becomes the default form. After `run`, `glyphs` and `advances`
    hold the result per master, under the new names.
    """

    def __init__(self, fonts, swap):
        self.fonts = fonts
        self.swap = swap
        base = fonts[DEFAULT.inter]
        self.order = base.getGlyphOrder()
        self.shear = math.tan(math.radians(-base["post"].italicAngle))
        # Not the private codes that Inter gives its alternates.
        self.code = {n: cp for cp, n in sorted(base.getBestCmap().items(), reverse=True)
                     if unicodedata.category(chr(cp)) != "Co"}
        self.marks = {g for g, c in base["GDEF"].table.GlyphClassDef.classDefs.items() if c == 3}
        self.originals = {}
        self.outlines = {}
        self.dotted = {}
        self.stem = {cut: np.ptp(self.original(cut, "l")[0][:, 0]) for cut in fonts}
        self.groups = {}  # {name: "narrow", "wide" or None}
        self.forms = {}  # {name: {suffix: Room}}
        every = MASTERS + BOLD_MASTERS
        self.moves = {m: {} for m in every}  # by source name and form, for marks and anchors
        self.glyphs = {m: {} for m in every}
        self.advances = {m: {} for m in every}

    def run(self):
        done = set()
        for name in self.order:
            self.refit(name, done)

    def refit(self, name, done):
        """Put a glyph, and any it is composed of, on the grid."""
        if name in done:
            return
        done.add(name)
        base = self.accented_base(name)
        if base:
            for c in self.fonts[DEFAULT.inter]["glyf"][name].components:
                self.refit(c.glyphName, done)
        group = self.groups[base] if base else self.group(name)
        self.groups[name] = group if self.trades(name) else None
        self.forms[name] = self.forms_of(name)
        # Some marks are 1 unit wide in some masters and 0 in others.
        zero = self.fonts[DEFAULT.inter]["hmtx"][name][0] <= 1 or name in self.marks
        zero = zero and name not in ENCLOSING
        flat = zero and self.is_flat(name)
        masters = MASTERS + BOLD_MASTERS if flat or self.is_oval(base or name) else MASTERS
        for form, room in self.forms[name].items():
            drawn = {}
            for m in masters:
                source = self.fonts[m.inter]["glyf"][name]
                if source.numberOfContours == 0:
                    shift = 0 if zero else (m.cell - self.fonts[m.inter]["hmtx"][name][0]) / 2
                    self.moves[m][name] = Move(0, 1, shift)
                    self.put(m, name, copy.deepcopy(source), 0 if zero else None)
                elif flat:
                    drawn[m] = self.fit_mark(m, name)
                elif zero:
                    # Without components: those may be glyphs that moved in their cell.
                    self.put(m, name, self.make(*self.outline(m.inter, name)), 0)
                elif base:
                    self.put(m, name, self.accented(m, name, base, form, room), form=form)
                else:
                    drawn[m] = self.fit(m, name, form, room)
            if drawn:
                _, ends, flags = self.outline(DEFAULT.inter, name)
                originals = {m: self.outline(m.inter, name)[0] for m in drawn}
                settle(originals, drawn, neighbours(masters), ends, flags)
                for m, p in drawn.items():
                    slabs = self.slabs(m, name, room, p) if name in STEMMED else []
                    self.put(m, name, self.make(p, ends, flags, slabs), 0 if zero else None, form)

    def trades(self, name):
        """Whether a letter gives or takes room, if its width calls for it."""
        char = self.char(name)
        letter = self.is_letter(name) and any(ord(char) in block for block in TRADING)
        return letter or char != "" and char in "%@"

    def group(self, name):
        """The part a letter plays in trading room, by its width in Inter."""
        width = self.fonts[DEFAULT.inter]["hmtx"][name][0] / DEFAULT.cell
        return "narrow" if width <= NARROW else "wide" if width >= WIDE else None

    def forms_of(self, name):
        """The forms to draw a glyph in, and the room it has in each."""
        group = self.groups[name]
        room = -ROOM if group == "narrow" else ROOM
        return {side: Room(left * room, right * room)
                for side, (left, right) in SIDES.items() if group or not side}

    def put(self, m, name, glyph, advance=None, form=""):
        name = self.swap.get(name, name) + form
        self.glyphs[m][name] = glyph
        self.advances[m][name] = m.cell if advance is None else advance

    # -- reading ----------------------------------------------------------
    def original(self, cut, name):
        """Unslanted (points, contour ends, flags) with composites resolved."""
        key = (cut, name)
        if key not in self.originals:
            glyf = self.fonts[cut]["glyf"]
            c, ends, flags = glyf[name].getCoordinates(glyf)
            p = np.array(c, float).reshape(-1, 2)
            p[:, 0] -= (p[:, 1] - PIVOT) * self.shear
            self.originals[key] = p, list(ends), list(flags)
        return self.originals[key]

    def outline(self, cut, name):
        """The same, with signs at the height and size that code asks for."""
        key = (cut, name)
        if key not in self.outlines:
            p, ends, flags = self.original(cut, name)
            char = self.char(name)
            grow, bolder = signs.GROW.get(char, 1), signs.BOLDER.get(char, 1)
            if grow != 1 or bolder != 1:
                t = self.weight_for_stem(cut[0], self.stem[cut] * bolder / grow)
                p = self.at_weight(cut[0], name, t, self.original) * grow
            else:
                p = p.copy()
            signs.place(char, p, contours(ends), cut[1])
            self.outlines[key] = p, ends, flags
        return self.outlines[key]

    def dots(self, name):
        """The contours of a glyph that keep their shape: dots and commas."""
        if name not in self.dotted:
            p, ends, _ = self.outline(DEFAULT.inter, name)
            comma = self.char(name) in signs.COMMAS
            self.dotted[name] = contours(ends) if comma else find_dots(p, ends)
        return self.dotted[name]

    def natural(self, m, name, wght=None):
        """Advance and left/right ink edges in Inter, at this weight or another."""
        rows = []
        for w in WGHT:
            x = self.outline((m.opsz, w), name)[0][:, 0]
            rows.append((self.fonts[m.opsz, w]["hmtx"][name][0], x.min(), x.max()))
        return [np.interp(wght or m.wght, WGHT, column) for column in zip(*rows)]

    def at_weight(self, o, name, t, read=None):
        """Points at weight t, where -1, 0 and 1 are Thin, Regular and Black."""
        thin, reg, black = ((read or self.outline)((o, w), name)[0] for w in WGHT)
        return reg + t * (black - reg) if t >= 0 else reg + t * (reg - thin)

    def weight_for_stem(self, o, stem):
        """The t whose stems are this thick; goes a little past both ends."""
        thin, reg, black = (self.stem[o, w] for w in WGHT)
        t = (stem - reg) / (black - reg if stem >= reg else reg - thin)
        return min(max(t, -1.25), 1.3)

    # -- kinds of glyph ---------------------------------------------------
    def char(self, name):
        """The character a glyph stands for. Small and boxed ones count as none."""
        root, *suffixes = name.split(".")
        if not NO_FULL_SIZE.isdisjoint(suffixes):
            return ""
        code = self.code.get(name) or self.code.get(root)
        return chr(code) if code else ""

    def is_letter(self, name):
        char = self.char(name)
        return char != "" and unicodedata.category(char) in ("Lu", "Ll", "Lt")

    def is_oval(self, name):
        """Whether OVAL applies: to small letters with some room in the cell."""
        width = self.fonts[DEFAULT.inter]["hmtx"][name][0] / DEFAULT.cell
        char = self.char(name)
        return NARROW < width <= 1 and char != "" and unicodedata.category(char) == "Ll"

    def is_symbol(self, name):
        if "circled" in name or "squared" in name or name in SHAPE_NAMES:
            return True
        char = self.char(name)
        return char != "" and (
            char in SHAPES or "\u2460" <= char <= "\u24ff" or signs.is_arrow(char)
            or char > "\u2000" and unicodedata.category(char) == "So"
        )

    def is_flat(self, name):
        """Wider than high, like the tilde but not the dot or the ring."""
        p = self.outline(DEFAULT.inter, name)[0]
        return len(p) > 0 and np.ptp(p[:, 0]) > 1.15 * np.ptp(p[:, 1])

    def accented_base(self, name):
        """The letter an accented glyph is built on, if this is one."""
        font = self.fonts[DEFAULT.inter]
        glyph, width = font["glyf"][name], font["hmtx"]
        if not glyph.isComposite():
            return None
        first, *rest = glyph.components
        base = first.glyphName
        if first.y or any(hasattr(c, "transform") for c in glyph.components):
            return None
        if width[base][0] == 0 or base in self.marks:
            return None
        if base in BARE:
            # The slash of ł and the dot of ŀ are not marks in Inter, but they
            # belong to the l. The second half of ĳ or ⅳ is a letter of its own.
            return None if any(self.is_letter(c.glyphName) for c in rest) else base
        if first.x or abs(width[name][0] - width[base][0]) > 40:
            return None
        if any(c.glyphName not in self.marks and width[c.glyphName][0] for c in rest):
            return None
        return base

    # -- fitting ----------------------------------------------------------
    def fit(self, m, name, form, room):
        """One outline, refitted to the cell."""
        if self.is_symbol(name):
            return self.fit_symbol(m, name)
        if name in STEMMED:
            return self.fit_stemmed(m, name, form, room)
        a, k = ADVANCE[m.opsz] * room.width, m.stretch
        char, letter = self.char(name), self.is_letter(name)
        adv, x0, x1 = self.natural(m, name)
        start, own = x0, x1 - x0
        lone = own < 1.5 * self.stem[m.inter]
        text = not lone and (letter or char != "" and char in digits)
        if text:
            adv, x0, x1 = self.natural(m, name, WIDTH_FROM[m.wght])
        ink, lsb, rsb = x1 - x0, x0, adv - x1
        # Letters are fitted to a slightly smaller cell, and the difference goes
        # to both sides. That narrows n, o and e a little so their gaps come
        # closer to those of i, l and t. Wide letters (m, W) keep their width.
        loose = LOOSEN * min(1, a / adv) ** 4 if letter and char not in INK else 0
        cell = a - loose
        if char in INK and not (letter and lone):  # not the plain I
            target = self.grown(m, INK[char] * ADVANCE[m.opsz]) * room.width
            lsb = (a - target) / 2 + signs.LEAN.get(char, 0) * a
        elif adv > cell:
            r = (cell / adv) ** SIDEBEARING_POWER
            lsb, rsb = (max(b * r, 14 if b > 0 else -OVERHANG) for b in (lsb, rsb))
            target = cell - lsb - rsb
        else:
            # A lone stem (plain l, I) would only turn into a block, and a wide
            # letter that takes room needs no more than Inter gives it.
            share = WIDEN_SHARE if text and room.width <= 1 else 0
            target = ink + share * (cell - adv)
            # Punctuation, digits and signs sit in the middle of the cell;
            # letters keep the left/right balance Inter gave them.
            lsb = lsb + (cell - adv) * (1 - share) / 2 if letter else (a - target) / 2
        if self.is_oval(name):
            lsb += target * (1 - OVAL[m.wght]) / 2
            target *= OVAL[m.wght]
        # That was the normal width. The others scale it, except for the stems.
        middle = (lsb + (loose + target) / 2) * k
        squeeze = min(1, target / own * max(1, k))
        # The halves of « would run together if its strokes kept up at all.
        power = 1 if char and char in GUILLEMETS else STEM_POWER[m.wght]
        stem = self.stem[m.inter] * squeeze**power * m.slim
        target *= m.slim if lone else k
        lsb = middle - target / 2 - room.left * m.cell
        p = self.scaled(m, name, target, stem)
        p[:, 0] += lsb
        self.moves[m][name + form] = Move(start, target / own, lsb)
        return p

    def grown(self, m, ink):
        """The width at this weight of a glyph that is this wide in Regular."""
        return ink + GROWTH * (self.stem[m.inter] - self.stem[m.opsz, 400])

    def fit_stemmed(self, m, name, form, room):
        """i, l, j, r, f or 1, with the room its slabs need."""
        letter, cell = STEMMED[name], self.beside_stem(m, name, room)
        stem = self.stem[m.inter] * m.slim
        if letter.arch:
            p = self.arched(m, name, stem, cell)
        else:
            p = self.scaled(m, name, stem + (sum(letter.arms) - letter.tip) * cell, stem)
            x = self.outline(DEFAULT.inter, name)[0][:, 0]
            p[x < x.min() + 5, 0] -= letter.tip * cell  # rounded, so not all at the edge
        left, right = self.stem_edges(name, p)
        start, stop = left - letter.reach[0] * cell, right + letter.reach[1] * cell
        middle = (1 - room.left + room.right) / 2 + ASIDE.get(name, 0) * room.width
        shift = middle * m.cell - (start + stop) / 2
        p[:, 0] += shift
        # The accents of i, l and j stand over the stem, those of r in the middle.
        _, x0, x1 = self.natural(m, name)
        move = Move(x0, (stop - start) / (x1 - x0), start + shift)
        if name in BARE:
            edge = self.stem_edges(name, self.outline(m.inter, name)[0])[0]
            move = Move(edge, stem / self.stem[m.inter], left + shift)
        self.moves[m][name + form] = move
        return p

    def arched(self, m, name, stem, cell):
        """An f or r on a stem this thick, with an arch and a bar of its own."""
        letter, (p, ends, _) = STEMMED[name], self.outline(m.inter, name)
        p = p.copy()
        p[:, 0] = self.at_weight(m.opsz, name, self.weight_for_stem(m.opsz, stem))[:, 0]
        left, right = self.stem_edges(name, p)
        if len(ends) > 1:
            bar = p[contours(ends)[0]]
            sides = left - letter.arms[0] * cell, right + letter.arms[1] * cell
            bar[:, 0] = np.where(bar[:, 0] < left, *sides)
            bar[:, 1] -= letter.lower * EM
        for runs in RUNS[name, len(p)]:
            draw_arch(p, runs, letter.arch, cell)
        return p

    def beside_stem(self, m, name, room):
        """What a cell measures beside the stem, which itself keeps its width."""
        reach, regular = sum(STEMMED[name].reach), self.stem[m.opsz, 400]
        ink = self.grown(m, regular + reach * ADVANCE[m.opsz]) * room.width
        return (ink - self.stem[m.inter]) / reach * m.stretch

    def stem_edges(self, name, p):
        """Where the stem ends that a slab goes on, left and right."""
        if STEMMED[name].arch:
            return sorted(p[list(RUNS[name, len(p)][0].stem), 0])
        y = self.outline(DEFAULT.inter, name)[0][:, 1]
        end = p[y == (0 if any(STEMMED[name].foot) else y.max()), 0]
        return end.min(), end.max()

    def slabs(self, m, name, room, p):
        """The flag and the foot of a letter, as (left, bottom, right, top)."""
        letter, cell = STEMMED[name], self.beside_stem(m, name, room)
        left, right = self.stem_edges(name, p)
        x_height = self.outline(m.inter, "dotlessi")[0][:, 1].max()
        t = self.outline(m.inter, "t")[0][:, 1]
        bar = x_height - t[t < x_height].max()  # the thickness of its crossbar
        out = []
        if letter.flag:
            top = p[:, 1].max() if name == "l.ss02" else x_height
            out.append((left - letter.flag * cell, top - bar, right, top))
        if any(letter.foot):
            out.append((left - letter.foot[0] * cell, 0, right + letter.foot[1] * cell, bar))
        return out

    def fit_mark(self, m, name):
        """A flat accent narrows and widens with the letters, around its middle."""
        _, x0, x1 = self.natural(m, name)
        middle, ink = (x0 + x1) / 2, (x1 - x0) * m.stretch
        p = self.scaled(m, name, ink, self.stem[m.inter] * m.slim)
        p[:, 0] += middle - ink / 2
        self.moves[m][name] = Move(middle, m.stretch, middle)
        return p

    def scaled(self, m, name, ink, stem):
        """The outline from x = 0, with this ink width and stem thickness."""
        original, ends, flags = self.outline(m.inter, name)
        p = original.copy()
        p[:, 0] -= p[:, 0].min()
        if abs(ink / np.ptp(p[:, 0]) - 1) < 0.001:
            return p
        dots = self.dots(name)
        if len(dots) == len(ends) > 1 and np.ptp([p[c, 1].min() for c in dots]) < 3:
            close_up(p, dots, ink)
        else:
            p[:, 0] = self.fit_x(m, name, ink, stem)
            follow(original, p, ends, flags)
            keep_dots(original, p, dots)
        return p

    def fit_x(self, m, name, ink, stem):
        """x coordinates scaled to the ink width, stems compensated."""
        t = np.interp(m.wght, WGHT, (-1, 0, 1))
        for _ in range(12):
            x = self.at_weight(m.opsz, name, t)[:, 0]
            t = 0.5 * t + 0.5 * self.weight_for_stem(m.opsz, stem / (ink / np.ptp(x)))
        x = self.at_weight(m.opsz, name, t)[:, 0]
        return (x - x.min()) * ink / np.ptp(x)

    def fit_symbol(self, m, name):
        """Scale both ways, so that circles stay round and arrowheads keep
        their shape. Arrows give up part of their shaft first."""
        a = m.cell
        arrow = signs.is_arrow(self.char(name))
        width = a * 0.9 if arrow else a - 60
        right = self.beyond_shaft(name) if arrow else None

        def measure(p):
            ink = np.ptp(p[:, 0])
            if right is None or ink < width:
                return ink, min(1, width / ink)
            heads = ink - (p[right, 0].min() - p[~right, 0].max())
            shaft = SHAFT if heads < width else SHAFT_BETWEEN_HEADS
            return ink, min(1, (1 - shaft) * width / heads)

        p = self.outline(m.inter, name)[0]
        scale = measure(p)[1]
        if scale < 1:
            # Draw it from a heavier weight, to keep up the strokes.
            stem = self.stem[m.inter] * scale ** (STEM_POWER[m.wght] - 1)
            p = self.at_weight(m.opsz, name, min(self.weight_for_stem(m.opsz, stem), 1))
        p = p.copy()
        ink, scale = measure(p)
        if right is not None:
            p[right, 0] -= max(0, ink - width / scale)
        move = Move(p[:, 0].min(), scale, (a - np.ptp(p[:, 0]) * scale) / 2)
        self.moves[m][name] = move
        middle = (p[:, 1].min() + p[:, 1].max()) / 2
        return np.column_stack([move(p[:, 0]), (p[:, 1] - middle) * scale + middle])

    def beyond_shaft(self, name):
        """The points right of an arrow's shaft, if it has a level one."""
        p, ends, _ = self.outline(DEFAULT.inter, name)
        q = np.concatenate([np.roll(p[c], -1, axis=0) for c in contours(ends)])
        xs = np.unique(np.round(p[:, 0]))
        for i in np.argsort(-np.diff(xs)):
            x0, x1 = xs[i], xs[i + 1]
            if x1 - x0 < 300:
                break
            crossing = np.minimum(p[:, 0], q[:, 0]) < x0 + 1
            crossing &= np.maximum(p[:, 0], q[:, 0]) > x1 - 1
            if np.abs(p[crossing, 1] - q[crossing, 1]).max() < 1:
                return p[:, 0] > x1 - 1
        return None

    def accented(self, m, name, base, form, room):
        """An accented letter: the accents follow the refitted base."""
        glyph = copy.deepcopy(self.fonts[m.inter]["glyf"][name])
        first, *rest = glyph.components
        move = self.moves[m][base + form]
        move = self.moves[m][name + form] = move._replace(src=move.src + first.x)
        first.x = 0
        start, stop = -room.left * m.cell, (1 + room.right) * m.cell
        for c in rest:
            if c.glyphName in self.marks:
                # Inter has the round comma for ș and ķ, but not for ț or ļ.
                c.glyphName = max(c.glyphName, self.swap.get(c.glyphName, ""), key=len)
            p = self.outline(m.inter, c.glyphName)[0]
            # Flat accents, and anything but a mark, were refitted themselves.
            own = self.moves[m].get(c.glyphName, Move(0, 1, 0))
            middle = (p[:, 0].min() + p[:, 0].max()) / 2
            new = move(middle + c.x - c.y * self.shear)
            if p[:, 1].min() + c.y >= X_HEIGHT or c.glyphName not in self.marks:
                # One that is too wide for a narrowed letter stands out on the right,
                # over an m or w. On the left there may be a capital, as in "Nîmes".
                half = min(np.ptp(p[:, 0]) * own.scale, m.cell) / 2 - OVERHANG
                new = max(min(new, stop - half), start + half)
            c.x = round(new - own(middle) + c.y * self.shear)
        glyph = self.renamed(glyph)
        glyph.components[0].glyphName += form
        return glyph

    # -- writing ----------------------------------------------------------
    def renamed(self, glyph):
        glyph = copy.deepcopy(glyph)
        if glyph.isComposite():
            for c in glyph.components:
                c.glyphName = self.swap.get(c.glyphName, c.glyphName)
        return glyph

    def make(self, p, ends, flags, slabs=()):
        for left, bottom, right, top in slabs:
            p = np.vstack([p, [(left, bottom), (left, top), (right, top), (right, bottom)]])
            ends, flags = [*ends, ends[-1] + 4], [*flags, 1, 1, 1, 1]
        x, y = p[:, 0] + (p[:, 1] - PIVOT) * self.shear, p[:, 1]
        g = Glyph()
        g.numberOfContours = len(ends)
        g.coordinates = GlyphCoordinates([(round(u), round(v)) for u, v in zip(x, y)])
        g.endPtsOfContours = list(ends)
        g.flags = bytearray(f & 1 for f in flags)
        g.flags[0] |= 0x40  # overlapping contours
        g.program = ttProgram.Program()
        g.program.fromBytecode(b"")
        return g
