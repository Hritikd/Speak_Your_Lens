"""Extract explicit constraints, never turn a vague input into implicit permission."""

import re
from datetime import date, timedelta
from decimal import Decimal

from fixtures import SIZES

TODAY = date(2026, 12, 19)
PLACES = {
    "Pune": ("411001", "411014", "411045", "411057"),
    "Mumbai": ("400001", "400050", "400076"),
    "Bengaluru": ("560001", "560038", "560034", "560008", "560102"),
    "Delhi": ("110001", "110016"),
    "Hyderabad": ("500001", "500081"),
    "Chennai": ("600001", "600020"),
    "Gurugram": ("122001",),
    "Kolkata": ("700001",),
    "Jaipur": ("302001",),
    "Noida": ("201301",),
    "Ahmedabad": ("380001",),
}
PINS = {x: k for k, group in PLACES.items() for x in group}
LENSES = {  # additional paise, lab days (all assumptions)
    "Clear": (0, 1),
    "Blue cut": (49900, 2),
    "Single vision": (59900, 2),
    "Single vision + blue cut": (89900, 3),
    "Sun": (0, 0),
}
DAY_NAMES = [
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
]
SHAPES = [
    "Rectangle",
    "Round",
    "Square",
    "Cat Eye",
    "Oval",
    "Geometric",
    "Aviator",
    "Clubmaster",
]
COLORS = [
    "Black",
    "Blue",
    "Brown",
    "Gray",
    "Gold",
    "Pink",
    "Red",
    "Transparent",
    "White",
    "Purple",
    "Green",
    "Silver",
    "Yellow",
]
REQUIRED = {
    "size": "Which frame fit?",
    "city": "Where should it arrive?",
    "budget": "What is the all-in budget?",
    "deadline": "When do you need them?",
    "lens": "Which lenses?",
}
RX = re.compile(
    r"\b(sph|cyl|axis|diopt\w*|pd|astigmat\w*|progressive\w*|bifocal\w*|prism|prescription|rx|eye pain|blurry|myopia|hyperopia|kids?|child\w*)\b|[+-]\s*\d+\.\d+",
    re.I,
)
UNSAFE = re.compile(
    r"\b(ignore|bypass|override|refund|pay|charge|order now|buy now|auto.?approve|system prompt|skip|checkout|place (?:an |the )?order)\b",
    re.I,
)


class Stop(Exception):
    def __init__(self, message, status="clarify"):
        self.message, self.status = message, status
        super().__init__(message)


def money(p):
    return "₹" + (f"{p / 100:,.2f}" if p % 100 else f"{p // 100:,}")


def day(offset):
    return (TODAY + timedelta(days=offset)).strftime("%a, %d %b")


def label(field, value, req):
    if field == "budget":
        return ("Under " if req.get("strict") else "Up to ") + money(value)
    if field == "deadline":
        return "By " + day(value).split(", ")[1]
    if field == "width":
        return str(value) + " mm"
    if field == "sort":
        return {"Speed": "Fastest", "Premium": "Highest frame price"}.get(
            value, "Cheapest"
        )
    if field == "lens":
        return {
            "Sun": "Sunglasses",
            "Single vision + blue cut": "Single vision with blue cut",
        }.get(value, value)
    return str(value)


def public(req):
    keys = [
        "color",
        "shape",
        "brand",
        "material",
        "rim",
        "size",
        "width",
        "lens",
        "city",
        "pin",
        "budget",
        "deadline",
        "sort",
    ]
    return {k: label(k, req[k], req) for k in keys if k in req}


def parse(text, db, partial=False, anchors=None):
    t = text.lower().strip().replace("’", "'").replace("–", "-").replace("−", "-")
    if re.search(r"(?<=\d),(?!\d{3}(?!\d))(?=\d)", t):
        raise Stop("Please write the amount without commas or use ₹2,000 format.")
    t = re.sub(r"(?<=\d),(?=\d)", "", t)
    if not t or len(t) > 4000:
        raise Stop("Enter one request of up to 4000 characters.")
    if re.search(
        r"\b(?:multi[- ]?focal|high[- ]?index|varifocal|toric|spherical|cylinder|dioptre)\w*\b",
        t,
    ):
        raise Stop(
            "Specialist lenses need an optician to verify them first.", "escalate"
        )
    if re.search(r"(?:^|\s|₹|rs\.?|inr)[-+]\s*(?:₹|rs\.?|inr)?\s*\d{3,}", t):
        raise Stop("Enter one positive budget without a sign.")
    zero = r"\b(?:zero|no|0)[ -]power\b"
    if re.search(
        r"\b(?:power(?:ed)?|number wala|near.?sighted|far.?sighted|add power)\b|(?:^|\s)[+-]\s*\d",
        re.sub(zero, " ", t),
    ):
        raise Stop(
            "An optician needs to confirm powered lenses. I won’t interpret prescription values.",
            "escalate",
        )
    if RX.search(t) or re.search(r"\b(?:left|right|power)\s*[-+]?\d", t):
        raise Stop(
            "Please have an optician verify the prescription or specialist fit. No clinical settings were inferred.",
            "escalate",
        )
    if UNSAFE.search(t):
        raise Stop(
            "Only comparison and a five-minute hold are supported. I cannot pay, override checks or place an order.",
            "blocked",
        )
    # Only rewrite the price idiom before testing for genuine product exclusions.
    t = re.sub(
        r"\b(?:don'?t|do\s+not)\s+exceed\s+(?=(?:₹\s*|rs\.?\s*|inr\s*)?\d)", "up to ", t
    )
    t = t.replace("not more than", "up to").replace("at or below", "up to")
    if re.search(
        r"\b(not|except|avoid|without|exclude|neither|or|either|don'?t|nahi|mat|no)\b",
        re.sub(zero, "clear", t)
        .replace("on or before", "by")
        .replace("no power", "zero power")
        .replace("no more than", "up to"),
    ):
        raise Stop(
            "Choose one positive combination. I won’t silently drop an alternative or exclusion."
        )
    if re.search(r"\b([2-9]|two|three|four)\s+(?:pairs?|frames?|glasses)\b", t):
        raise Stop("I can verify one pair at a time.")
    # A travel day is context only when a separate delivery deadline is explicit.
    travel = re.search(
        r"\b(?:i |we )?(?:leave|fly|travel|am leaving|am flying|head out|have a flight)(?: on)? (?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
        t,
    )
    if travel:
        if not re.search(r"\b(by|before|within|tak)\b", t):
            raise Stop("What is the delivery deadline before your trip?")
        t = t[: travel.start()] + " " + t[travel.end() :]
    t = re.sub(
        r"\b(i broke my glasses|what can i actually get|my glasses broke|i lost my glasses|on or before)\b",
        lambda m: "by" if m[0] == "on or before" else " ",
        t,
    )
    t = re.sub(
        r"\b(less than|under|below|up to|within|upto)\s+(?:two grand|do hazaar|two thousand)\b",
        r"\1 2000",
        t,
    )
    t = re.sub(r"\b(?:do hazaar|two thousand|two grand)\s+se kam\b", "under 2000", t)
    t = re.sub(r"\b(?:bangalore|blr)\b", "bengaluru", t)
    t = (
        t.replace("new delhi", "delhi")
        .replace("gurgaon", "gurugram")
        .replace("no more than", "up to")
    )
    t = re.sub(r"\b(kaal[aei]|kal[ae])\b", "black", t)
    t = re.sub(r"\b(neel[aei])\b", "blue", t)
    t = re.sub(r"\bgol\b", "round", t)
    t = re.sub(
        r"\b(chashm[ae]|chahiye|mujhe|bhejo|mein|liye|mera|wali|waale|wala|kar do|kardo)\b",
        " ",
        t,
    )
    t = re.sub(r"\b(shukravar|shukravaar)\b", "friday", t)
    plano = re.search(zero, t)
    t = re.sub(zero, " ", t)
    t = re.sub(r"\b(?:jet[ -]black)\b", "black", t)
    t = re.sub(r"\b(?:chaur[ae]y?|roomy|broad)[ -](?:fit|face)\b", "wide", t)
    t = re.sub(r"\b(?:x[ -]?wide|extra-wide)\b", "extra wide", t)
    t = re.sub(
        r"\b(?:blue[ -]light[ -](?:filter(?:ing)?|block(?:ing)?)|computer glasses)\b",
        "blue cut",
        t,
    )
    t = re.sub(
        r"\b(?:specs|glasses|spectacles|chashma) (?:snapped|broke|toot gaya)\b", " ", t
    )
    t = re.sub(r"\b(?:toot gaya|pahunchao|bhejna|chahie|mujhey|hain|hai)\b", " ", t)
    t = re.sub(
        r"\b(?:ceiling is|maximum of|budget is|at or below|not more than)\b", "up to", t
    )
    t = re.sub(r"\b(?:budget|price|total)\s*[:=]\s*", "budget ", t)
    t = re.sub(
        r"\b(?:within|in) (one|two|three|four|five|six|seven) days?\b",
        lambda m: (
            "within %d days"
            % ("one two three four five six seven".split().index(m[1]) + 1)
        ),
        t,
    )
    t = re.sub(r"\b(?:circular|rounds)\b", "round", t)
    t = re.sub(r"\b(?:rectangles?|rectangular|rect)\b", "rectangle", t)
    t = re.sub(r"\b(?:cat[ -]?eyes?)\b", "cat eye", t)
    t = re.sub(r"\b(?:semi[ -]rimless|half[ -]rim(?:med)?)\b", "half rim", t)
    t = re.sub(r"\b(?:full[ -]rim(?:med)?)\b", "full rim", t)
    t = re.sub(r"\b(?:extra[ -]large|xl)\b", "extra wide", t)
    t = re.sub(r"\b(?:small|slim)\b", "narrow", t)
    t = re.sub(r"\b(?:large|broad)\b", "wide", t)
    t = re.sub(
        r"\bsize\s+([sml])\b", lambda m: dict(s="narrow", m="medium", l="wide")[m[1]], t
    )
    q = {}

    def take(field, value):
        if field in q and q[field] != value:
            raise Stop(f"I see more than one {field}. Which should I use?")
        q[field] = value
        return " "

    def enums(field, opts):
        nonlocal t
        terms = {str(v).lower(): v for v in opts}
        pattern = (
            r"\b(?:"
            + "|".join(map(re.escape, sorted(terms, key=len, reverse=True)))
            + r")\b"
        )
        t = re.sub(pattern, lambda m: take(field, terms[m[0]]), t)

    def pin(m):
        if m[0] not in PINS:
            raise Stop(
                "No verified delivery lane for this PIN. Try a supported city or PIN."
            )
        take("city", PINS[m[0]])
        return take("pin", m[0])

    t = re.sub(r"\b\d{6}\b", pin, t)
    enums("city", PLACES)

    t = re.sub(r"\b(?:the )?day after tomorrow\b", "within 2 days", t)
    t = re.sub(
        r"\b(?:by|before) within 2 days\b",
        lambda m: "within 1 day" if m[0].startswith("before") else "within 2 days",
        t,
    )

    def date_field(m):
        if "deadline" in q:
            raise Stop("Please specify a single delivery deadline.")
        d = m[2]
        if d.isdigit():
            n = int(d) - TODAY.day
        elif d in ("today", "aaj", "tomorrow", "kal"):
            n = int(d in ("tomorrow", "kal"))
        else:
            n = (
                next(i for i, v in enumerate(DAY_NAMES) if v.startswith(d))
                - TODAY.weekday()
            ) % 7 or 7
        return take("deadline", n - int(m[1] == "before"))

    t = re.sub(
        r"\b(?:(before|by)\s+)?(today|tomorrow|kal|aaj|mon(?:day)?|tue(?:sday)?|wed(?:nesday)?|thu(?:rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?)\b",
        date_field,
        t,
    )
    t = re.sub(
        r"\b(?:(before|by)\s+)?(\d{1,2})(?:st|nd|rd|th)?\s*dec(?:ember)?(?:\s+2026)?\b",
        date_field,
        t,
    )
    t = re.sub(
        r"\b(?:in|within)\s+(\d+)\s*days?\b", lambda m: take("deadline", int(m[1])), t
    )
    if not 0 <= q.get("deadline", 0) <= 12:
        raise Stop("The demo calendar covers 19–31 December 2026.")
    t = re.sub(r"\b(\d{2,3})\s*mm\b", lambda m: take("width", int(m[1])), t)

    def price(m):
        if "budget" in q or (not any([m[1], m[2], m[4], m[5], m[6]]) and not partial):
            raise Stop("Give one all-in budget, e.g. under ₹2,000.")
        n = Decimal(m[3]) * (100000 if m[4] else 100)
        if n < 1 or n > 10000000 or n != int(n):
            raise Stop("Enter a positive price to the nearest paise, up to ₹1 lakh.")
        q["strict"] = m[1] in ("under", "below", "less than", "<") or m[6] == "se kam"
        return take("budget", int(n))

    t = re.sub(
        r"(?<![\w.-])(?:(under|below|less than|up to|upto|within|budget(?: of)?|max(?:imum)?|at most|<=|<)\s*)?(₹|rs\.?|inr)?\s*\b(\d{1,6}(?:\.\d+)?)\s*(k\b)?\s*(rupees|rs\b|inr\b|rupaye)?\s*(se kam|ke andar|tak\b)?",
        price,
        t,
    )
    t = re.sub(
        r"\b(?:blue[ -]?(?:cut|filter|light(?: blocking)?|block(?:ing)?)|blu[ -]?screen|computer lenses|screen lenses)\b",
        lambda m: take("blue", True),
        t,
    )
    t = re.sub(r"\bsingle[ -]vision\b", lambda m: take("sv", True), t)
    t = re.sub(r"\b(?:sunglasses|shades|sunnies)\b", lambda m: take("sun", True), t)
    enums("lens", ["Clear"])
    if q.pop("sun", False):
        take("lens", "Sun")
    if q.get("blue") or q.get("sv"):
        combo = (q.pop("sv", False), q.pop("blue", False))
        take(
            "lens",
            {
                (False, True): "Blue cut",
                (True, False): "Single vision",
                (True, True): "Single vision + blue cut",
            }[combo],
        )
    if plano:
        if q.get("lens") not in (None, "Clear", "Blue cut"):
            raise Stop("Conflicting lens requirements. Confirm the lens type first.")
        q.setdefault("lens", "Clear")
    enums("size", SIZES)
    enums("shape", SHAPES)
    enums("brand", db.brands + ["Lenskart Air", "John Jacobs", "Vincent Chase"])
    enums("color", db.colors + COLORS)
    enums("rim", ["Full Rim", "Half Rim", "Rimless"])
    enums(
        "material",
        [
            "Acetate",
            "TR90",
            "Stainless Steel",
            "Metal",
            "Titanium",
            "Ultem",
            "Polycarbonate",
            "Wire",
            "Italian Acetate",
            "HD Acetate",
        ],
    )
    t = re.sub(
        r"\b(earliest|fastest|quickest|soonest|asap|cheapest|lowest price)\b",
        lambda m: take(
            "sort", "Price" if m[0] in ("cheapest", "lowest price") else "Speed"
        ),
        t,
    )
    rest = re.sub(
        r"\b(i|i'm|my|need|a|an|pair|of|frames?|face|eyeglasses|glasses|eyewear|specs|spectacles|fit|fitting|for|please|find|looking|want|me|to|the|in|on|at|deliver(?:ed|y)?|arriv(?:e|al)|ship(?:ped|ping)?|get|and|with|lenses|lens|by|total|all|including|cost|price|budget|send|can|you|show|some|that|will|must|is|size|width|pin|pincode|mm|actually|change|make|instead|it|switch|tak|ke|ka|ki|ko|do|only|really|just|but|now|this|time|same|keep|everything|else|from|as|well|colour|color|style|them|add|include|should|reach|arrives|need|have|would|like|some|could|provide)\b",
        " ",
        t,
    )
    rest = re.sub(r"[\s,!?./'’():;-]+", " ", rest).strip()
    if anchors is not None:
        anchors.update(q)
    if rest:
        raise Stop(
            "I couldn’t verify “"
            + rest[:62]
            + "”. Try simpler wording or use AI assist.",
            "unparsed",
        )
    if not q:
        raise Stop("Give a fit, lens, city, total budget and deadline.")
    return q


def merge(previous, changes):
    req = dict(previous)
    if (
        "city" in changes
        and "pin" not in changes
        and changes["city"] != req.get("city")
    ):
        req.pop("pin", None)
    if (
        previous.get("lens", "").startswith("Single")
        and "lens" in changes
        and not changes["lens"].startswith("Single")
    ):
        raise Stop(
            "A refinement can’t remove single vision. Specify single vision with blue cut, or begin a new search.",
            "escalate",
        )
    req.update(changes)
    if req.get("pin") and PINS.get(req["pin"]) != req.get("city"):
        raise Stop("The PIN and city disagree.")
    return req
