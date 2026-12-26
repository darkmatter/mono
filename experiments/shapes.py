#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["fonttools==4.69.1", "brotli==1.2.1", "numpy==2.5.5"]
# ///
"""Build test fonts with other shapes of r, f and o.

The r of Darkmatter Mono has one stem, a long level arm and nothing below it, so
it can look weak in its cell. The o is as wide as it is high, where Inter's is
narrower. Each font here is the released one with another r, and as options a
footed f and an o with flatter sides. The proportions of r come from measuring
other monospaced fonts; the outlines are still Inter's, drawn by fitter.py and
arches.py.

Reads sources/ and writes upright fonts to experiments/out/, which git ignores.
The released files in fonts/ stay as they are. Every font has its own family
name, so all of them can be installed next to the released one.
"""

import sys
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path
from typing import NamedTuple

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))

import numpy as np

import build
import fitter
from arches import Arch
from fitter import OPSZ, STEMMED, WGHT, Fitter, Stemmed

OUTPUT = HERE / "out"


class Version(NamedTuple):
    """Another r, and the f that goes with it."""

    r: Stemmed
    aside: float  # see fitter.ASIDE
    f_foot: tuple = (0, 0)  # drawn in a second font, as most fonts give f no foot


VERSIONS = {
    # A flag and a foot, the foot a little longer on the right, as in Sono.
    "Soft": Version(
        Stemmed((0, 0), foot=(0.19, 0.22), flag=0.19,
                arch=Arch(reach=0.43, crown=0.70, round=0.8, drop=0.08)),
        aside=0, f_foot=(0.19, 0.19)),
    # A small flag and foot under an arm that hooks down, as in Necto Mono.
    "Hook": Version(
        Stemmed((0, 0), foot=(0.17, 0.18), flag=0.15,
                arch=Arch(reach=0.47, crown=0.50, round=0.8, drop=0.6)),
        aside=0, f_foot=(0.17, 0.17)),
    # Inter's own r and its level arm, on a short foot. No flag.
    "Short": Version(
        Stemmed((0, 0), foot=(0.15, 0.15),
                arch=Arch(reach=0.47, crown=0.72, round=0.8, drop=0)),
        aside=0.02, f_foot=(0.15, 0.15)),
    # No foot. A shorter arm that bends sooner and comes down, as in Cousine.
    "Bare": Version(
        Stemmed((0, 0), arch=Arch(reach=0.47, crown=0.62, round=0.9, drop=0.12)),
        aside=0.05),
}


# In Inter the o is 0.88 times as wide as high, and in the released font 0.98.
# This width makes it 0.91. Straighter sides make up for some of the lost ink, so
# the gaps beside it stay small. Much straighter, and it looks square next to c and e.
O_INK = 0.76  # in cells, see fitter.INK
SIDE, CORNER = 0.05, 0.018  # how far those points move out, in half widths and heights


class FlatO(Fitter):
    """Draws the o narrower, with flatter sides."""

    def fit(self, m, name, form, room):
        p = super().fit(m, name, form, room)
        return flatten(p) if name == "o" else p


def flatten(p):
    """Straighten the sides of an o: two contours of 16 points, the first at the bottom."""
    if len(p) != 32:
        raise ValueError(f"an o has 32 points, not {len(p)}")
    out = p.copy()
    for ring in (out[:16], out[16:]):
        low, high = ring.min(0), ring.max(0)
        middle, half = (low + high) / 2, (high - low) / 2
        at = (ring - middle) / half
        step = np.arange(16) % 8
        beside, corner = np.isin(step, (3, 5)), np.isin(step, (2, 6))
        at[beside, 1] += SIDE * np.sign(at[beside, 1])
        at[corner] += CORNER * np.sign(at[corner])
        ring[:] = middle + at * half
    return out


def build_version(masters, name, f_foot, flat_o):
    """One upright variable font, under a family name of its own."""
    if name in VERSIONS:
        fitter.STEMMED["r"] = VERSIONS[name].r
        fitter.ASIDE["r"] = VERSIONS[name].aside
    if f_foot:
        fitter.STEMMED["f"] = STEMMED["f"]._replace(foot=VERSIONS[name].f_foot)
    if flat_o:
        fitter.INK["o"] = O_INK
        build.Fitter = FlatO
    build.FAMILY = f"Darkmatter Mono Test {name}{' F' * f_foot}{' O' * flat_o}"
    build.FILE_NAME = build.FAMILY.replace(" ", "")
    build.OUTPUT = OUTPUT
    return build.build(build.INTER[0], masters)


def fonts_to_build():
    """(r, whether f has a foot, whether o is flatter). "Today" is the released r."""
    yield "Today", False, True
    for name, f_foot, flat_o in product(VERSIONS, (False, True), (False, True)):
        if not f_foot or any(VERSIONS[name].f_foot):
            yield name, f_foot, flat_o


def main():
    OUTPUT.mkdir(exist_ok=True)
    data = build.grid_safe(build.INTER[0])
    cuts = [(data, o, w) for o in OPSZ for w in WGHT]
    # A new process for each font, because a version changes the fitter's tables.
    with ProcessPoolExecutor(max_tasks_per_child=1) as pool:
        masters = {(o, w): cut for (_, o, w), cut in
                   zip(cuts, pool.map(build.cut_master, *zip(*cuts)))}
        fonts = [pool.submit(build_version, masters, *font) for font in fonts_to_build()]
        for font in fonts:
            print(font.result().relative_to(HERE.parent))


if __name__ == "__main__":
    main()
