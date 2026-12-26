"""Keeps refitted outlines as smooth as the originals.

A refitted outline takes x from one weight and y from another. That can bend a
straight stroke, or a curve where the original runs smoothly on. The functions
here compare it with the original and correct it in place.

An outline is an array of points, with the contour ends and point flags of a
glyf table.
"""

import math

import numpy as np

DOT = 380  # in font units, wider than any dot
DOT_GAP = 0.22  # least space between two dots, as a part of their size


def contours(ends):
    """The contours of an outline, as slices of its points."""
    return [slice(s, e + 1) for s, e in zip([0] + [e + 1 for e in ends], ends)]


def follow(original, p, ends, flags):
    """Straighten the strokes and joins of p that were straight originally."""
    for c in contours(ends):
        keep_taper(original[c], p[c], flags[c])
    joins = smooth_joins(original, ends, flags)
    for _ in range(6):
        for a, b, c in joins:
            if flags[a] & 1 != flags[c] & 1:
                # line into curve: turn the handle, leave the line alone. A line so
                # short that refitting has turned it round has no direction to follow.
                line, handle = (a, c) if flags[a] & 1 else (c, a)
                length, way = math.dist(p[b], p[line]), p[b] - p[line]
                if length > 1 and way @ (original[b] - original[line]) > 0:
                    p[handle] = p[b] + way * math.dist(p[handle], p[b]) / length
            else:
                # inside a curve, or a point on a straight edge
                u, v = math.dist(p[a], p[b]), math.dist(p[b], p[c])
                if u + v > 1:
                    p[b] = p[a] + (p[c] - p[a]) * u / (u + v)


def settle(originals, drawn, neighbours, ends, flags):
    """Keep smooth joins smooth between the masters as well.

    If a join points another way in the next master, it has to divide the line
    through it in the same proportion, or the outline kinks in between.
    `originals` and `drawn` are {master: points}; `neighbours` lists the pairs
    of masters that are interpolated directly.
    """
    joins = sorted(set.intersection(
        *(set(smooth_joins(originals[m], ends, flags)) for m in drawn)))
    if not joins:
        return
    a, b, c = np.array(joins).T
    between = np.array([(drawn[m] + drawn[n]) / 2 for m, n in neighbours])
    u, v = between[:, b] - between[:, a], between[:, c] - between[:, b]
    bend = np.abs(np.arctan2(u[..., 0] * v[..., 1] - u[..., 1] * v[..., 0], (u * v).sum(-1)))
    for i in np.flatnonzero(bend.max(0) > 0.05):
        a, b, c = joins[i]
        sides = [(math.dist(p[a], p[b]), math.dist(p[b], p[c])) for p in drawn.values()]
        if min(map(min, sides)) < 12:
            continue  # points that fall together in one master have no direction
        share = sum(u / (u + v) for u, v in sides) / len(sides)
        for p in drawn.values():
            p[b] = p[a] + (p[c] - p[a]) * share


def smooth_joins(p, ends, flags):
    """(before, on, after) where an outline runs smoothly through a point."""
    found = []
    for c in contours(ends):
        at = range(c.start, c.stop)
        for i, b in enumerate(at):
            a, z = at[i - 1], at[(i + 1) % len(at)]
            if len(at) > 2 and flags[b] & 1 and aligned(p[b] - p[a], p[z] - p[b], 0.9975):
                found.append((a, b, z))
    return found


def keep_taper(original, p, flags):
    """Carry the slight taper of straight strokes (the diagonal of N) over.

    Between two corners of a contour, an almost straight edge is placed as
    originally drawn, relative to the line that joins the corners.
    """
    src, n = original, len(original)
    corners = [
        i for i in range(n)
        if flags[i] & 1 and (src[i] != src[i - 1]).any() and (src[i] != src[(i + 1) % n]).any()
        and not aligned(src[i] - src[i - 1], src[(i + 1) % n] - src[i], 0.96)
    ]
    for a, b in zip(corners, corners[1:] + corners[:1]):
        inner = [(a + k) % n for k in range(1, (b - a) % n)]
        d, e = src[b] - src[a], p[b] - p[a]
        if not inner or not d.any() or not e.any():
            continue
        rel = src[inner] - src[a]
        along = rel @ d / (d @ d)
        aside = (rel[:, 1] * d[0] - rel[:, 0] * d[1]) / (d @ d)
        if np.abs(aside).max() < 0.04 and along.min() > 0 and along.max() < 1:
            across = np.array([-e[1], e[0]])
            p[inner] = p[a] + along[:, None] * e + aside[:, None] * across


def find_dots(p, ends):
    """The contours that are dots: small, as wide as high, and on their own."""
    boxes = [(c, p[c].min(0), p[c].max(0)) for c in contours(ends)]
    return [
        c for c, low, high in boxes
        if high[0] - low[0] < DOT and abs(np.diff(high - low)[0]) < 0.06 * (high[1] - low[1])
        and all(other == c or (start > high).any() or (end < low).any()
                for other, start, end in boxes)
    ]


def keep_dots(original, p, dots):
    """Give dots their round shape back, smaller where they would touch."""
    middles = np.array([(p[c, 0].min() + p[c, 0].max()) / 2 for c in dots])
    floors = np.array([original[c, 1].min() for c in dots])
    for c, middle, floor in zip(dots, middles, floors):
        x, y = original[c].T
        beside = np.abs(middles[np.abs(floors - floor) < 3] - middle)
        scale = min([1, *beside[beside > 0] / (np.ptp(x) * (1 + DOT_GAP))])
        p[c, 0] = (x - (x.min() + x.max()) / 2) * scale + middle
        p[c, 1] = (y - floor) * scale + floor


def close_up(p, dots, ink):
    """Set a row of dots to the ink width: closer, and smaller if need be."""
    low = np.array([p[c].min(0) for c in dots])
    size = np.ptp(p[dots[0], 0])
    scale = min(1, ink / (size * (len(dots) + (len(dots) - 1) * DOT_GAP)))
    place = (low[:, 0] - low[:, 0].min()) / np.ptp(low[:, 0])
    for c, corner, at in zip(dots, low, place):
        p[c] = (p[c] - corner) * scale + [at * (ink - size * scale), corner[1]]


def aligned(u, v, cosine):
    size = math.hypot(*u) * math.hypot(*v)
    return size > 0 and u @ v > cosine * size
