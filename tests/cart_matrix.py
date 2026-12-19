"""Check all candidate routes for the fictional boundary matrix. No network."""

import sys
from collections import Counter
from itertools import product
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fixtures import SIZES, Inventory
from planner import HUBS, Session, Store

db = Inventory()
s = Session(Store(db))
reroutes = Counter()
rows = totals = empty = 0
for size, shape, color, city, lens, strict, due in product(
    SIZES,
    ("Round", "Rectangle", "Square", "Cat Eye"),
    ("Black", "Brown", "Blue"),
    ("Pune", "Mumbai", "Bengaluru"),
    ("Clear", "Blue cut"),
    (False, True),
    (2, 4, 6),
):
    minimum = 65000 + (39900 if lens == "Blue cut" else 0)
    for cap in [minimum - 1, minimum, minimum + 1, 180000]:
        req = dict(
            size=size,
            shape=shape,
            color=color,
            city=city,
            lens=lens,
            strict=strict,
            budget=cap,
            deadline=due,
        )
        plan = s.store.plan(s, req)
        rows += 1
        if plan["status"] == "none":
            assert "quote" not in plan and not plan["counts"]["valid"]
            empty += 1
            continue
        assert plan["status"] == "ready"
        first = plan["quote"]
        unavailable = (first["id"], first["hub"])
        s.sold.add(unavailable)
        try:
            retry = s.store.plan(s, req, first["id"])
            if retry["status"] == "none":
                assert "quote" not in retry
                reroutes["stop"] += 1
            else:
                alt = retry["quote"]
                assert alt["eta"] <= due and (alt["id"], alt["hub"]) != unavailable
                assert alt["total"] < cap if strict else alt["total"] <= cap
                assert all(alt[k] == first[k] for k in ("size", "shape", "lens", "destination", "color"))
                reroutes["same" if alt["id"] == first["id"] else "different"] += 1
        finally:
            s.sold.remove(unavailable)
        for q in [plan["quote"], *plan["options"]]:
            totals += 1
            assert (q["shape"], q["color"], q["size"], q["destination"], q["lens"]) == (
                shape,
                color,
                size,
                city,
                lens,
            )
            assert (
                q["hub"] in HUBS and s.store.stock(s, q["id"], q["hub"], Counter()) > 0
            )
            assert (
                q["stock"] > 0
                and q["eta"] <= due
                and q["eta"] == q["transit"] + q["lab"] + q["delay"]
            )
            assert q["total"] < cap if strict else q["total"] <= cap
            assert q["total"] == db.products[q["id"]].price + (
                39900 if lens == "Blue cut" else 0
            ) + (14900 if q["service"] == "Express" else 0)
            assert q["discount"] == (10000 if lens == "Blue cut" else 0)
print("fictional planner cases", rows, "no cart", empty, "quotes checked", totals)

assert sum(reroutes.values()) == rows - empty
print("One stock-out per quoted request", dict(reroutes))
