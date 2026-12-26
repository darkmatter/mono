#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["fonttools==4.69.1", "brotli==1.2.1", "numpy==2.5.5"]
# ///
"""Build test fonts in which the r has a foot, or a stronger arm.

In a cell of its own the r of Darkmatter Mono can look weak: one stem, a long
level arm, and nothing below it. Each version here is the released font with
another r. The proportions come from measuring other monospaced fonts; the
outlines are still Inter's, drawn by fitter.py and arches.py.

Reads sources/ and writes upright fonts to experiments/out/, which git ignores.
The released files in fonts/ stay as they are. Every version has its own family
name, so all of them can be installed next to the released font.
"""

import sys
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path
from typing import NamedTuple

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))

import build
import fitter
from arches import Arch
from fitter import OPSZ, STEMMED, WGHT, Stemmed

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


def build_version(masters, name, f_too):
    """One upright variable font, under a family name of its own."""
    version = VERSIONS[name]
    fitter.STEMMED["r"] = version.r
    fitter.ASIDE["r"] = version.aside
    if f_too:
        fitter.STEMMED["f"] = STEMMED["f"]._replace(foot=version.f_foot)
    build.FAMILY = f"Darkmatter Mono Test {name}{' F' if f_too else ''}"
    build.FILE_NAME = build.FAMILY.replace(" ", "")
    build.OUTPUT = OUTPUT
    return build.build(build.INTER[0], masters)


def main():
    OUTPUT.mkdir(exist_ok=True)
    data = build.grid_safe(build.INTER[0])
    cuts = [(data, o, w) for o in OPSZ for w in WGHT]
    # A new process for each font, because a version changes the fitter's tables.
    with ProcessPoolExecutor(max_tasks_per_child=1) as pool:
        masters = {(o, w): cut for (_, o, w), cut in
                   zip(cuts, pool.map(build.cut_master, *zip(*cuts)))}
        fonts = [pool.submit(build_version, masters, name, f_too)
                 for name, f_too in product(VERSIONS, (False, True))
                 if not f_too or any(VERSIONS[name].f_foot)]
        for font in fonts:
            print(font.result().relative_to(HERE.parent))


if __name__ == "__main__":
    main()
