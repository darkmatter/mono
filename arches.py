"""Draws the arches of f and r as wide as a cell needs them.

Inter's f and r are narrow, and the curve that leads from the stem into the arm
is small. Stretched to the width of a cell, it goes flat. Here it gets larger in
both directions instead, while the strokes stay as thick as they are.
"""

from typing import NamedTuple

import numpy as np


class Arch(NamedTuple):
    """The shape of an arch."""

    reach: float  # from the stem to the end, in cells
    crown: float  # where it is highest, as a part of that
    round: float  # 0: Inter's curve, stretched sideways only. 1: enlarged both ways
    drop: float  # how far the end comes down, as a part of its length


class Runs(NamedTuple):
    """The points of an arch, by index: out along it and back again."""

    stem: tuple  # a point on the side it turns to, and one on the other side
    outer: tuple  # from the stem to the crown
    end: tuple  # from the crown to where the stroke is cut
    back: tuple  # from the cut to the crown on the inside
    inner: tuple  # from there to the stem
    part: float = 1  # of the reach. Below 0: it hangs down and turns left


# By letter and number of points. The f of the italic has a tail as well. It is
# shorter, to stay clear of the letter before it.
RUNS = {
    ("r", 20): [
        Runs((18, 0), (4, 5, 6, 7), (7, 8, 9, 10), (11, 12, 13, 14), (14, 15, 16, 17, 18)),
    ],
    ("f", 21): [
        Runs((19, 5), (5, 6, 7, 8, 9), (9, 10, 11, 12), (13, 14, 15, 16), (16, 17, 18, 19)),
    ],
    ("f", 35): [
        Runs((30, 16), (16, 17, 18, 19, 20), (20, 21, 22, 23), (24, 25, 26, 27), (27, 28, 29, 30)),
        Runs((15, 31), (31, 32, 33, 34, 4), (4, 5, 6, 7, 8), (9, 10, 11, 12), (12, 13, 14, 15),
             part=-0.7),
    ],
}


def draw_arch(p, runs, arch, cell):
    """Draw an arch again on the stem that it has. Moves the points in place."""
    side = np.sign(runs.part)
    s = p * side
    near = s[runs.stem[0], 0]
    top, under = s[runs.outer[-1], 1], s[runs.back[-1], 1]
    thick = top - under
    reach = arch.reach * abs(runs.part) * cell
    crown = near + arch.crown * reach
    end = np.array([near + reach, top - arch.drop * (1 - arch.crown) * reach])
    # The cut is square to the stroke. A parabola is twice as steep at its end.
    slope = 2 * arch.drop
    cut = end - thick * np.array([slope, 1]) / np.hypot(1, slope)
    out = s.copy()
    curves = (runs.outer, crown, top), (runs.inner[::-1], crown - thick * arch.drop / 2, under)
    for run, tip, y in curves:
        first, last = s[run[0]], s[run[-1]]
        width = (tip - first[0]) / (last[0] - first[0])
        height = 1 + (width - 1) * arch.round
        out[list(run)] = [tip, y] - (last - s[list(run)]) * [width, height]
        if s[run[0] - 1, 1] == first[1]:
            out[run[0] - 1, 1] = out[run[0], 1]  # the bottom of the notch in r
    for run, stop in (runs.end, end), (runs.back[::-1], cut):
        start, n = out[run[0]].copy(), len(run) - 2
        for i, k in enumerate(run[1:-1], 1):
            # One parabola, cut into the pieces that the outline has points for.
            out[k] = start + (stop - start) * [(2 * i - 1) / (2 * n), (i - 1) * i / n**2]
        out[run[-1]] = stop
    p[:] = out * side
