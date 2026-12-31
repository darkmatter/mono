"""The size and place of the signs in code.

In a text font brackets, dots and operators are small, to stay out of the way.
In code they carry the meaning. The numbers here come from measuring fonts made
for code: PT Mono, Source Code Pro, Monaspace Neon and Xenon, and Anonymous Pro.

Heights are in font units. Inter's x-height is 1118 and its capitals are 1490.
"""

import unicodedata

import numpy as np

# Widths in cells. A sign that is not listed keeps the width it has in Inter.
INK = {
    "(": 0.54, ")": 0.54, "[": 0.50, "]": 0.50, "{": 0.72, "}": 0.72,
    "/": 0.70, "\\": 0.70, "<": 0.72, ">": 0.72, "-": 0.60, "_": 0.84, "‗": 0.84,
    **dict.fromkeys("=≠≈≡≤≥", 0.74), '"': 0.53, "`": 0.36, "%": 0.87, "#": 0.89,
}
# Round and square brackets lean towards what they enclose, by this many cells.
LEAN = {"(": 0.05, "[": 0.05, ")": -0.05, "]": -0.05}
# How much larger they are than in Inter, with strokes as thick as before.
GROW = {"*": 1.28, "+": 1.09, "<": 1.15, ">": 1.15, "^": 1.35}
# How thick their strokes are, compared with Inter's. Many themes dim brackets.
BOLDER = dict.fromkeys("()[]{}", 1.1)

BRACKET = (-435, 1635)  # bottom and top
BAR = (-480, 1700)
AXIS = 725  # the middle of the operators, between that of small and of capital letters
CARET = 1560  # the top of ^
# Growth by weight of dots and commas, and of the dots on i and j and in ! and ?.
DOT = {100: 1.28, 400: 1.28, 900: 1.2}
SMALL_DOT = {100: 1.17, 400: 1.17, 900: 1}
COMMAS = frozenset(",;‚„‘’‛“”‟ʼˮ")  # with the codes that ’ and ” share
COLON = 65  # how far its upper dot moves up, to the x-height
UNDERSCORE = -220  # how far it moves down, clear of the letters
QUOTE = 1.25  # growth of ' and " in height
GRAVE = 1.4
ARROWS = (
    range(0x2190, 0x2200), range(0x27F0, 0x2800), range(0x2900, 0x2980), range(0x1F800, 0x1F900),
)


def is_arrow(char):
    return bool(char) and any(ord(char) in block for block in ARROWS)


def is_operator(char):
    return is_arrow(char) or bool(char) and unicodedata.category(char) in ("Sm", "Pd")


def place(char, p, parts, wght):
    """Set a sign to its height. Moves the points in place.

    `parts` are the contours, as slices of p.
    """
    if not char or not len(p):
        return
    x, y = p.T
    low, high = y.min(), y.max()
    middle = (low + high) / 2
    grown, small = (np.interp(wght, list(by), list(by.values())) for by in (DOT, SMALL_DOT))
    if char in "()|":
        y[:] = np.interp(y, (low, high), BAR if char == "|" else BRACKET)
    elif char in "[]{}":
        # Only the uprights get longer. The arms move along with the ends, and
        # the point of a brace stays halfway.
        part = np.round((y - middle) / (high - low) * 1.99).astype(int) + 1
        y += np.choose(part, [BRACKET[0] - low, sum(BRACKET) / 2 - middle, BRACKET[1] - high])
    elif char in ".:" or char in COMMAS:
        # They grow from the baseline, and the upper ones down from their top.
        for c in parts:
            line = y[c].max() if y[c].min() > 400 else 0
            y[c] = line + (y[c] - line) * grown + (COLON if line and char in ":;" else 0)
        x *= grown
    elif char in "!?¡¿\u0307":
        dot = p[min(parts, key=lambda c: np.ptp(y[c]))]
        (left, bottom), (right, top) = dot.min(0), dot.max(0)
        fixed = np.array([(left + right) / 2, top if char in "¡¿" else bottom])
        dot[:] = fixed + (dot - fixed) * small
    elif char in "_‗":
        y += UNDERSCORE
    elif char in "'\"":
        y[:] = high + (y - high) * QUOTE
    elif char == "`":
        x *= GRAVE
        y[:] = low + (y - low) * GRAVE
    elif char == "^":
        y += CARET - high
    elif char == "*" or is_operator(char) and 500 < middle < 700:
        y += AXIS - middle
