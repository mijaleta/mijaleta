"""Where each contribution day sits and how tall and bright its bar is.

Separate from render.py so it can be tested without Blender: render.py cannot be imported
without bpy, and this is the part that can be wrong while the picture still looks plausible.
post.py's guard only asks whether something rendered, not whether it rendered the truth.

Pure functions, stdlib only — so the tests run in the pre-install step with fetch.py's.
"""
import datetime as dt
import math

CELL, HALF = 0.34, 0.13           # grid pitch and half bar width
HMIN, HMAX, FLAT = 0.2, 3.3, 0.045
PLINTH = 0.2


def row(date):
    """GitHub's calendar puts Sunday in the top row."""
    return (date.weekday() + 1) % 7


def cells(days):
    """(week index, row, day) for each day, counting weeks from the Sunday on or before the first."""
    first = dt.date.fromisoformat(days[0]["date"])
    sunday0 = first - dt.timedelta(days=row(first))
    out = []
    for d in days:
        date = dt.date.fromisoformat(d["date"])
        out.append(((date - sunday0).days // 7, row(date), d))
    return out


def x_of(week, weeks):
    """Centre the grid on the origin so the camera does not have to be re-aimed per year."""
    return (week - (weeks - 1) / 2) * CELL


def y_of(r):
    """Sunday at the back, Saturday at the front."""
    return (3 - r) * CELL


def height(count, cmax):
    """Log scale: one 400-contribution day would otherwise flatten a year of single digits."""
    if count == 0:
        return FLAT
    return HMIN + HMAX * math.log1p(count) / math.log1p(max(1, cmax))


def quartiles(counts):
    """Cut points from this calendar's own active days.

    GitHub's own contributionLevel is computed against a distribution that a single outlier
    day squashes, which drops almost every bar into the lightest band.
    """
    active = sorted(c for c in counts if c) or [1]
    return tuple(active[min(len(active) - 1, int(p * len(active)))] for p in (0.25, 0.5, 0.75))


def shade(count, q):
    """0 for an empty day, then 1-4 by quartile."""
    q1, q2, q3 = q
    if count == 0:
        return 0
    if count <= q1:
        return 1
    if count <= q2:
        return 2
    if count <= q3:
        return 3
    return 4
