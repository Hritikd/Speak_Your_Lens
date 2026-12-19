"""Normalized CloudShell trial. No user text, audio, credentials or account identifiers."""

import hashlib
import json

from bedrock import fingerprint, grounded
from fixtures import Inventory
from style_eval import CASES

DIGEST = "82dcac61cc50f96a13b412d485b9aefb747045b94a2d4596f2edf350c73893fb"
REQUESTS = "c12e3661ae075ee1e20213cdbbb5ab1c58e430eb5af40739c7196e4b1e9372da"
ROWS = [
    ["Board", 437, 206, 29, {"ids": ["3", "5", "0"], "mood": "tailored"}],
    ["Angles", 416, 200, 28, {"ids": ["8", "2", "1"], "mood": "soft"}],
    ["Stage", 605, 201, 22, {"ids": ["1", "0", "2"], "mood": "graphic"}],
    ["Poster", 435, 201, 30, {"ids": ["9", "3", "11"], "mood": "graphic"}],
    ["Gentle", 387, 199, 28, {"ids": ["8", "7", "6"], "mood": "soft"}],
    ["Work", 406, 200, 22, {"ids": ["6", "8", "2"], "mood": "tailored"}],
    ["Vintage", 415, 197, 29, {"ids": ["1", "0", "2"], "mood": "graphic"}],
    ["Contrast", 390, 196, 28, {"ids": ["9", "3", "0"], "mood": "contrast"}],
]


def replay():
    if (
        hashlib.sha256(json.dumps(ROWS, sort_keys=True).encode()).hexdigest() != DIGEST
        or fingerprint() != REQUESTS
    ):
        raise ValueError
    return {row[0]: row[4] for row in ROWS}


if __name__ == "__main__":
    db = Inventory()
    ranked = replay()
    for name, _text, gold in CASES:
        shape = grounded(db, ranked[name], "trial").pairs[0][0]
        print(name, shape, shape in gold)
    print("USD", sum(0.5 * a + 1.5 * b for _, _, a, b, _ in ROWS) / 1e6)
