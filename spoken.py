"""Small, conservative spoken-language adapter. Never promotes partial matches to a quote."""

import re

from intent import Stop, merge, parse

UNITS = {
    w: i
    for i, w in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
    )
}
TENS = {
    k: i * 10
    for i, k in enumerate(
        "twenty thirty forty fifty sixty seventy eighty ninety".split(), 2
    )
}
DIGITS = "|".join(list(UNITS)[:10])
ORD = "first second third fourth fifth sixth seventh eighth ninth".split()
DAYS = {
    "nineteenth": 19,
    "twentieth": 20,
    "thirtieth": 30,
    "thirty first": 31,
    **{"twenty " + n: i for i, n in enumerate(ORD, 21)},
}
INDIC = {
    "ek": 1,
    "do": 2,
    "teen": 3,
    "chaar": 4,
    "paanch": 5,
    "chhe": 6,
    "saat": 7,
    "aath": 8,
    "nau": 9,
    "das": 10,
    "gyarah": 11,
    "baarah": 12,
    "barah": 12,
    "terah": 13,
    "chaudah": 14,
    "pandrah": 15,
    "solah": 16,
    "satrah": 17,
    "atharah": 18,
    "bees": 20,
    "dedh": 1.5,
    "dhai": 2.5,
    "dhaai": 2.5,
}
WORDS = {
    "पंद्रह": "pandrah",
    "बारह": "barah",
    "बीस": "bees",
    "अठारह": "atharah",
    "मुझे": "mujhe",
    "चाहिए": "chahiye",
    "काले": "black",
    "काला": "black",
    "नीले": "blue",
    "भूरे": "brown",
    "गोल": "round",
    "चौकोर": "square",
    "आयताकार": "rectangle",
    "चश्मे": "glasses",
    "चश्मा": "glasses",
    "मीडियम": "medium",
    "वाइड": "wide",
    "नैरो": "narrow",
    "फिट": "fit",
    "साइज": "size",
    "साइज़": "size",
    "क्लियर": "clear",
    "ब्लू": "blue",
    "कट": "cut",
    "लेंस": "lens",
    "पुणे": "pune",
    "मुंबई": "mumbai",
    "बेंगलुरु": "bengaluru",
    "दिल्ली": "delhi",
    "में": "mein",
    "तक": "tak",
    "से": "se",
    "कम": "kam",
    "एक": "ek",
    "दो": "do",
    "तीन": "teen",
    "चार": "chaar",
    "पांच": "paanch",
    "डेढ़": "dedh",
    "ढाई": "dhai",
    "हज़ार": "hazaar",
    "हजार": "hazaar",
    "सौ": "sau",
    "रुपये": "rupees",
    "रुपए": "rupees",
    "सोमवार": "monday",
    "मंगलवार": "tuesday",
    "बुधवार": "wednesday",
    "गुरुवार": "thursday",
    "शुक्रवार": "friday",
    "शनिवार": "saturday",
    "रविवार": "sunday",
    "somvar": "monday",
    "mangalwar": "tuesday",
    "budhwar": "wednesday",
    "guruvar": "thursday",
    "shukrawar": "friday",
    "shanivar": "saturday",
    "ravivar": "sunday",
    "hazar": "hazaar",
    "squares": "square",
    "hoops": "round",
}
PURPOSES = {
    "Travel": r"\b(?:for (?:my |a )?(?:trip|flight|holiday)|i(?:'m| am) travelling|i(?:'m| am) traveling)\b",
    "Screen time": r"\b(?:for (?:my |the )?(?:office|screen time|screens|computer work|long hours at (?:a |my )?screen|work|laptop)|i work (?:on a laptop|at a screen)(?: all day)?)\b",
    "Replacement": r"\b(?:i lost my glasses|i broke my glasses|my glasses (?:broke|are broken)|(?:a )?replacement(?: pair)?)\b",
    "Fit check": r"\b(?:my (?:last|old) (?:pair|frames|glasses) (?:felt|were|was) (?:too )?(?:tight|loose))\b",
}


def small(tokens):
    if len(tokens) == 1 and tokens[0] in UNITS:
        return UNITS[tokens[0]]
    if len(tokens) in (1, 2) and tokens[0] in TENS:
        if len(tokens) == 1:
            return TENS[tokens[0]]
        if 0 < UNITS.get(tokens[1], 0) < 10:
            return TENS[tokens[0]] + UNITS[tokens[1]]
    raise Stop("Could you write that amount in digits, including your limit?")


def number(words):
    tokens = words.split()
    if "thousand" in tokens:
        i = tokens.index("thousand")
        rest = tokens[i + 1 :]
        if rest[:1] == ["and"]:
            rest = rest[1:]
        high = small(tokens[:i])
        low = number(" ".join(rest)) if rest else 0
        if not high or low >= 1000 or "thousand" in rest:
            raise Stop("Please use one amount in digits.")
        return high * 1000 + low
    if "hundred" in tokens:
        i = tokens.index("hundred")
        rest = tokens[i + 1 :]
        if rest[:1] == ["and"]:
            rest = rest[1:]
        high = small(tokens[:i])
        if not high:
            raise Stop("Please use one amount in digits.")
        return high * 100 + (small(rest) if rest else 0)
    return small(tokens)


NUM = "|".join([*UNITS, *TENS, "hundred", "thousand"])


def normalize(text):
    t = (
        text.lower()
        .strip()
        .replace("’", "'")
        .replace("।", ".")
        .translate(str.maketrans("०१२३४५६७८९", "0123456789"))
    )
    # ASR may punctuate a plural frame shape as a possessive. No numeric corrections.
    t = re.sub(r"\b(square|rectangle|round)'s\b", r"\1", t)
    t = re.sub(r"[^\s,.;?!]+", lambda m: WORDS.get(m[0], m[0]), t)
    t = re.sub(r"\b(?:a )?face on the generous side\b", "face", t)
    t = re.sub(
        r"\b(under|below|up to|within|less than|at most) (?:a )?thousand\b",
        r"\1 one thousand",
        t,
    )
    t = re.sub(r"\b(?:cheaper|least expensive|most affordable)\b", "cheapest", t)
    t = re.sub(r"\b(?:earlier|faster)\b", "fastest", t)
    t = re.sub(
        r"\b(?:can i get|could i get|how about|what about|i'd like|i'm after|go with|let's try|i have|milne|a total of|can we do|i can spend|spend|all in|in total)\b",
        " ",
        t,
    )
    t = re.sub(r"\b(?:no later than|on or before)\b", "by", t)
    t = re.sub(
        r"\b(?:the )?(" + "|".join(DAYS) + r") (?:of )?dec(?:ember)?\b",
        lambda m: f"{DAYS[m[1]]} dec",
        t,
    )
    t = re.sub(
        r"\b(?:december|dec) (?:the )?(" + "|".join(DAYS) + r")\b",
        lambda m: f"{DAYS[m[1]]} dec",
        t,
    )
    t = re.sub(r"\b(?:the )?(\d{1,2})(?:st|nd|rd|th)? of dec(?:ember)?\b", r"\1 dec", t)
    t = re.sub(
        r"\b(?:to|pin(?: code)?|in) ((?:(?:" + DIGITS + r") ){5}(?:" + DIGITS + r"))\b",
        lambda m: "to " + "".join(str(UNITS[w]) for w in m[1].split()),
        t,
    )
    t = re.sub(
        r"\b(sawa |saadhe |sadhe )?(" + "|".join(INDIC) + r") (hazaar|sau)\b",
        lambda m: str(
            int(
                (
                    INDIC[m[2]]
                    + ({"sawa ": 0.25, "saadhe ": 0.5, "sadhe ": 0.5}.get(m[1], 0))
                )
                * (1000 if m[3] == "hazaar" else 100)
            )
        ),
        t,
    )
    t = re.sub(r"(?<=\w)-(?=(?:" + DIGITS + r")\b)", " ", t)
    t = re.sub(r"\b(?:zero|no)[ -]power\b", "0 power", t)

    def convert(m):
        if m[0] in UNITS and not re.match(r"\s+(?:days?|rupees|mm)\b", t[m.end() :]):
            return m[0]
        return str(number(m[0]))

    t = re.sub(r"\b(?:" + NUM + r")(?: (?:and )?(?:" + NUM + r"))*\b", convert, t)
    return " ".join(t.split())


def understand(text, db, previous=None, field=None):
    if not isinstance(text, str) or not 0 < len(text.strip()) <= 4000:
        raise Stop("Use one request of up to 4000 characters.")
    purpose = None
    data = dict(previous or {})
    parts = re.split(
        r"\b(?:actually[ ,]+(?:make (?:that|it)|change (?:that|it) to)|i meant|sorry[ ,]+make that)\b",
        text,
        flags=re.I,
    )
    if len(parts) > 1 and not parts[0].strip():
        parts = parts[1:]
    for part in parts:
        t = normalize(part)
        if re.search(r"\b(?:reading glasses|readers|reading lenses|for reading)\b", t):
            raise Stop(
                "An optician needs to check reading lenses first. I won’t guess a power.",
                "escalate",
            )
        t = re.sub(r"\b(?:new pair|new frames|something|anything|find me)\b", " ", t)
        if re.search(
            r"\b(?:i |we )?(?:fly|leave|travel|am flying|am leaving|have a flight) (?:on )?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
            t,
        ):
            purpose = "Travel"
            t = re.sub(
                r"\b(?:i |we )?(?:fly|leave|travel|am flying|am leaving|have a flight) (?:on )?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
                " ",
                t,
            )
        for reason, pat in PURPOSES.items():
            if re.search(pat, t):
                purpose = reason
                t = re.sub(pat, " ", t)
        if (
            re.fullmatch(
                r"(?:\b(?:and|i|want|need|a|an|some|pair|of|glasses|frames|specs|please|find|me|looking|for)\b|[\s.,!?])*",
                t,
            )
            and (purpose or not data)
            and len(parts) == 1
        ):
            continue
        if field == "budget" and re.fullmatch(r"\d+(?:\.\d{1,2})?[.!]?", t.strip()):
            t = "up to " + t
        # A naked number in another answer is ambiguous. Never reinterpret a width as a cap.
        changes = parse(t, db)
        data = merge(data, changes)
    return data, purpose
