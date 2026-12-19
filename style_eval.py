"""Independent fictional aesthetic preferences. Expected styles are subjective, specified before scoring."""

from time import perf_counter

from fixtures import Inventory
from ranking import rank

CASES = [
    (
        "Board",
        "I have to brief the board at nine. My suit does the talking. I want the frames to stay quiet.",
        ("Rectangle",),
    ),
    (
        "Angles",
        "The last pair made me look severe in photographs. Can we soften those edges?",
        ("Round",),
    ),
    (
        "Stage",
        "I'm hosting an art opening. Give me a little drama swept up at the temples.",
        ("Cat Eye",),
    ),
    (
        "Poster",
        "I want chunky geometry, four decisive corners like a poster from the sixties.",
        ("Square",),
    ),
    (
        "Gentle",
        "I teach little ones and I'd like a friendly outline without any sharp edges.",
        ("Round",),
    ),
    (
        "Work",
        "Just promoted. Something understated for client pitches that goes with a charcoal blazer.",
        ("Rectangle",),
    ),
    (
        "Vintage",
        "A kittenish vintage silhouette for a retro dance night, please.",
        ("Cat Eye",),
    ),
    (
        "Contrast",
        "The outline should stand out with strong corners against a softer face.",
        ("Square", "Rectangle"),
    ),
]
if __name__ == "__main__":
    db = Inventory()
    models = hits = base = 0
    for name, text, gold in CASES:
        t = perf_counter()
        result = rank(db, text)
        model = bool(result.pairs)
        models += model
        shape = result.pairs[0][0] if model else None
        hits += shape in gold
        base += next(iter(db.products.values())).shape in gold
        print(
            name,
            shape,
            result.mood,
            round((perf_counter() - t) * 1000),
            shape in gold,
            flush=True,
        )
    print("model used", models, "matches", hits, "catalog first", base)
