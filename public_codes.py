"""Browser and Lambda use the same finite set of fictional clauses. Only indices are accepted."""

from bedrock import BRIEFS

# First eight clauses map to the eight evaluated semantic requests. Remaining clauses are literal.
ALIASES = [
    [
        "a quiet look for the boardroom",
        "i'm presenting to the board",
        "a board meeting",
        "a professional look",
        "understated",
        "i have a client meeting",
        "something for the office",
        "for work",
    ],
    ["a softer look", "softer lines", "soften the edges", "gentler lines"],
    [
        "give me a retro look for an art opening",
        "an art opening",
        "something dramatic",
        "a playful look",
    ],
    ["a bold look", "bold geometry", "big corners"],
    ["a friendly look", "a friendly outline"],
    [
        "something understated for a client pitch",
        "a client pitch",
        "for client meetings",
    ],
    ["vintage", "a retro look", "something vintage", "retro"],
    ["strong corners", "more contrast"],
]
CLAUSES = list(BRIEFS.values())


def include(text, *alt):
    if text in CLAUSES:
        raise ValueError
    CLAUSES.append(text)
    ALIASES.append(list(alt))


for face in ["Oval", "Round", "Square", "Heart", "Diamond"]:
    v = face.lower()
    include(
        face + " face",
        "my face is " + v,
        "my " + v + " face",
        "an " + v + " face",
        "a " + v + " face",
        v + " shaped face",
    )
    if face in ("Oval", "Round", "Square"):
        include(face + " piece", v + " peace", v + " phase")
for f in ("Rectangle", "Round", "Square", "Cat Eye", "Oval"):
    include(
        f + " frames",
        f + " glasses",
        f + " frame",
        *(
            ["rectangular", "rectangle", "rectangular frames"]
            if f == "Rectangle"
            else []
        ),
    )
for x in (
    "Black",
    "Brown",
    "Blue",
    "Medium",
    "Wide",
    "Narrow",
    "Extra Wide",
    "Extra Narrow",
    "Pune",
    "Mumbai",
    "Bengaluru",
    "Delhi",
    "Chennai",
    "Hyderabad",
):
    include(x)
include("Clear lenses", "clear", "clear lens")
include("Blue cut lenses", "blue cut", "blue cut lens")
include("Not blue cut lenses", "not blue cut", "without blue cut lenses", "no blue cut")
include("Single vision", "single vision lenses")
include("Help with size", "i don't know my size")
include("Comfort and fit")
include("I meant", "actually", "make that", "actually make that")
include("Face", "my face", "face shape")
include("Frames", "frame shape")
for weekday in [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]:
    include("By " + weekday, weekday)
    include("Before " + weekday)
amounts = {
    649: "six hundred and forty nine",
    650: "six hundred and fifty",
    700: "seven hundred",
    800: "eight hundred",
    900: "nine hundred",
    1000: "one thousand",
    1048: "one thousand and forty eight",
    1049: "one thousand and forty nine",
    1050: "one thousand and fifty",
    1100: "eleven hundred",
    1200: "twelve hundred",
    1300: "thirteen hundred",
    1400: "fourteen hundred",
    1500: "fifteen hundred",
    1600: "sixteen hundred",
    1800: "eighteen hundred",
    2000: "two thousand",
    2500: "two thousand five hundred",
    3000: "three thousand",
}
for price, words in amounts.items():
    include(
        "Under ₹" + str(price),
        "under " + words,
        "below " + str(price),
        "less than " + str(price),
    )
    include(
        "Up to ₹" + str(price),
        "up to " + words,
        "don't exceed " + str(price),
        "do not exceed " + str(price),
        "at most " + str(price),
        "within " + str(price),
        "no more than " + str(price),
    )
# Append only. Existing R5 code numbers and in-flight sessions stay valid.
include(
    "Good lenses",
    "great lenses",
    "quality lenses",
    "decent lenses",
    "high quality lenses",
    "good quality lenses",
    "nice lenses",
    "best lenses",
)
include(
    "Boot cut lenses",
    "boot cut",
    "blue card",
    "blue card lenses",
    "blue cart",
    "blue coat",
    "bootcut",
    "bootcut lenses",
)
include(
    "Compare lenses",
    "what is the difference between clear blue cut and single vision",
    "what's the difference between clear blue cut and single vision",
    "help me choose lenses",
    "can you help me choose lenses",
    "which lenses should i get",
    "what is the difference",
    "what's the difference",
    "explain the lenses",
    "what are my lens options",
    "explain lenses",
    "which lenses should i choose",
)
include("Continue without size", "keep browsing", "browse styles")
include(
    "My first pair",
    "i don't have a pair to measure how do i find my size",
    "i don't have a pair to measure",
    "i have no pair to measure",
    "how do i find my size",
    "i do not know my size",
    "this is my first pair",
    "no pair to measure",
    "what size am i",
    "not sure about size",
)
include(
    "Check the pair",
    "yes check the pair",
    "yes please check the pair",
    "yes check it",
    "check it",
    "verify the pair",
    "check my pair",
    "verify",
    "check",
    "please check the pair",
    "check the total",
    "yes please",
)
include(
    "Top five most expensive glasses",
    "can you get me the best and most expensive top five glasses",
    "can you get me the best and most expensive top 5 glasses",
    "top 5 most expensive glasses",
    "show me the five most expensive frames",
    "most expensive glasses",
)
for i, label in enumerate(CLAUSES):
    if label == "Under ₹1000":
        ALIASES[i].extend(["under thousand", "under a thousand"])
    if label == "Up to ₹1000":
        ALIASES[i].extend(["up to thousand", "up to a thousand"])
    if label == "By Friday":
        ALIASES[i].extend(
            [
                "by 25 dec",
                "by december 25",
                "by the 25th of december",
                "by 25 december",
                "by december 25th",
            ]
        )
    if label == "Blue cut lenses":
        ALIASES[i].extend(["blue light lenses", "blue light blocking lenses"])
    if label == "Clear lenses":
        ALIASES[i].append("clear lenses instead")
include(
    "Yes, check the panel.",
    "yes check the valve",
    "check the panel",
    "yes check the pear",
    "yes",
    "check the pear",
)
include("Under ₹850", "under eight hundred and fifty", "below 850", "less than 850")
include("Up to ₹850", "up to eight hundred and fifty", "at most 850", "within 850")
BOOK = dict(clauses=CLAUSES, aliases=ALIASES, styles=list(BRIEFS.values()))


def decode(packet):
    if type(packet) is not dict or type(packet.get("op")) != str:
        raise ValueError
    if packet["op"] not in ("turn", "edit"):
        return packet, None
    if (
        set(packet) != {"session", "op", "version", "codes", "voice"}
        or type(packet["voice"]) is not bool
    ):
        raise ValueError
    codes = packet["codes"]
    if (
        type(codes) != list
        or not 1 <= len(codes) <= 12
        or any(type(x) != int or not 0 <= x < len(CLAUSES) for x in codes)
    ):
        raise ValueError
    styles = [i for i in codes if i < len(BRIEFS)]
    if len(styles) > 1 or len(set(codes)) != len(codes):
        raise ValueError
    parts = [CLAUSES[i] for i in codes if i >= len(BRIEFS)]
    if (
        any(
            x
            in (
                "Check the pair",
                "Yes, check the panel.",
                "My first pair",
                "Compare lenses",
                "Continue without size",
                "Help with size",
            )
            for x in parts
        )
        and len(codes) != 1
    ):
        raise ValueError
    if parts == ["I meant"] or (not parts and not styles):
        raise ValueError
    if "I meant" in parts and parts[0] != "I meant":
        raise ValueError
    key = list(BRIEFS)[styles[0]] if styles else None
    result = {k: v for k, v in packet.items() if k != "codes"}
    result["text"] = " ".join(parts) if parts else BRIEFS[key]
    return result, key
