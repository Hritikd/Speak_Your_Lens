"""Shared style-ID validation. No external dependencies."""

STYLES = [
    (s, c)
    for s in ["Cat Eye", "Rectangle", "Round", "Square"]
    for c in ["Black", "Blue", "Brown"]
]
MOODS = ["soft", "graphic", "tailored", "expressive", "everyday", "contrast"]
IDS = [str(i) for i in range(len(STYLES))]


def unique(items):
    if len(dict(items)) != len(items):
        raise ValueError
    return dict(items)


def validated(r):
    if set(r) != {"mood", "ids"} or r["mood"] not in MOODS:
        raise ValueError
    ids = r["ids"]
    if (
        type(ids) is not list
        or len(ids) != 3
        or not all(i in IDS for i in ids)
        or len(set(ids)) != 3
    ):
        raise ValueError
    return r
