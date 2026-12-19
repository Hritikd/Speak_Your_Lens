"""Independent fictional inventory and index. No file or network access."""

from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

SIZES = ["Extra Narrow", "Narrow", "Medium", "Wide", "Extra Wide"]


@dataclass(frozen=True)
class Frame:
    id: str
    name: str
    brand: str
    shape: str
    color: str
    size: str
    rim: str
    material: str
    price: int
    kind: str = "eyeframe"
    width: int = 0
    image: str = ""
    side: str = ""


def samples():
    # Original synthetic fixtures, no event identifiers, prices or images.
    for i in range(180):
        shape = ["Rectangle", "Round", "Square", "Cat Eye"][i % 4]
        color = ["Black", "Blue", "Brown"][i // 4 % 3]
        size = SIZES[i // 12 % 5]
        yield Frame(
            f"practice-{i}",
            f"Orbit No. {i}",
            "Orbit",
            shape,
            color,
            size,
            "Full Rim",
            "Acetate",
            [65000, 85000, 115000][i // 60],
            width=120 + SIZES.index(size) * 6,
        )


class Inventory:
    def __init__(self, frames=None, source="Synthetic fixtures", cached=lambda _: None):
        self.source = source
        self.products = {}
        purchases = Counter()
        for p in frames if frames is not None else samples():
            if self.products.setdefault(p.id, p) != p:
                raise ValueError(
                    "Conflicting data for one SKU. Resolve source conflicts before quoting."
                )
            purchases[p.id] += 1
        if not self.products:
            raise ValueError("Empty catalog")
        items = list(self.products.values())
        # Only advertise views that already exist outside the checkout. No network fallback.
        self.offline_views = {
            url
            for p in items
            for url in (p.image, p.side)
            if url and cached(url) is not None
        }
        self.stats = dict(
            source=self.source,
            rows=sum(purchases.values()),
            unique=len(items),
            missingFit=sum(p.size not in SIZES for p in items),
            missingWidth=sum(not p.width for p in items),
            missingColor=sum(not p.color for p in items),
            eyeglasses=sum(p.kind == "eyeframe" for p in items),
            repeats=sum(n - 1 for n in purchases.values()),
            sizes=dict(Counter(p.size or "Unknown" for p in items)),
        )
        self.brands = sorted(
            {p.brand for p in items if len(p.brand) > 2}, key=len, reverse=True
        )
        self.colors = sorted({p.color for p in items if p.color}, key=len, reverse=True)

        # Per-catalog cache. Repeated scale evaluations must not retain past inventories.
        self.shortlist = lru_cache(maxsize=512)(self._filter)

    def _filter(self, attrs):
        return tuple(
            p
            for p in self.products.values()
            if all(getattr(p, k) == v for k, v in attrs)
        )
