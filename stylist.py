"""A shopper-led conversation. Unverified drafts stay separate from checked cart state."""

import re
import time
from collections import Counter
from dataclasses import dataclass, replace
from secrets import token_hex
from threading import RLock, Thread

from bedrock import BRIEFS, grounded
from evidence import replay
from fixtures import SIZES
from intent import (
    REQUIRED,
    RX,
    UNSAFE,
    Stop,
    merge,
    money,
    parse,
    public,
)
from planner import ATTRS, HUBS, Session, Store, key
from ranking import COLOR, MOODS, SHAPE, Ranking, rank
from speech_guard import Unclear, reject_echo
from spoken import normalize, understand

FACE = r"oval|round|square|heart|diamond|rectangular|long|oblong"
OUTLINE = re.compile(
    r"\b(?:(?P<adj>"
    + FACE
    + r")(?:[ -]shaped)?[ -]+face(?:\s+shape)?|(?:my |an? |the )?face(?: shape)?\s+(?:is|looks|that's|is more|is quite|is rather|is kind of)\s+(?:an? |more |quite |rather )?(?P<noun>"
    + FACE
    + r"))\b",
    re.I,
)
NOISY = re.compile(
    r"\b(oval|round|square) (?:piece|peace|phase|pace|base|space|place|fish|faced?)\b",
    re.I,
)
NOISE = re.compile(
    r"\b(?:subscribe|television|tv show|train from|bus from|train to|channel|kitchen|episode|weather|meeting starts|cricket score|music playing)\b",
    re.I,
)
RELEVANT = re.compile(
    r"\b(?:face|piece|glasses|spectacles|suit|eyewear|frame[s]?|lenses?|wear|chashm[ea]|office|casual|formal|look|retro|professional|readers?|fit|stock|price|refund|budget|deliver\w*|comfortable|softer|angular|clean lines|edges|prescription|चश्मे|लेंस)\b",
    re.I,
)
QUESTIONS = {
    "size": "Which size fits you in a pair you already own?",
    "city": "Where should I check delivery?",
    "deadline": "When do you need them in hand?",
    "budget": "What’s your limit including lenses and delivery?",
    "lens": "Which lenses would you like? Clear is included. Blue cut adds ₹399 after the offer.",
    "where": "Where and when do you need them?",
    "wear": "What size fits you, and which lenses would you like?",
    "ambiguous": "Did you mean the shape of your face or the shape of the frames?",
    "senior": "Do you mean a professional look or help with comfort?",
    "missing": "I’m missing part of that. What would you like to change?",
}
CHOICES = {
    "lens": ["Clear", "Blue cut", "Single vision"],
    "size": ["Medium", "Wide", "Narrow", "Help with size"],
    "wear": ["Medium", "Wide", "Help with size"],
    "senior": ["A professional look", "Comfort and fit"],
    "deadline": ["By Friday", "Before Friday", "By Thursday"],
    "budget": ["Under ₹1,000", "Up to ₹1,500", "Under ₹2,000"],
    "city": ["Pune", "Mumbai", "Bengaluru"],
}


@dataclass(frozen=True)
class Brief:
    req: dict
    face: str = ""
    ambiguity: str = ""
    voice: bool = False
    caution: bool = False
    senior: bool = False
    purpose: str = ""
    exclude_blue: bool = False
    lens_question: str = ""
    browse: bool = False


SHAPES_WORD = r"(?:round|circular|rectangles?|rectangular|square|cat[ -]eye|oval)"
CONTRAST = re.compile(
    r"\b(?P<yes>" + SHAPES_WORD + r")(?: (?:frames?|glasses|ones?))?\s*[,.;]?\s+"
    r"(?:but )?(?:not|no|rather than|instead of) (?:the |a |an )?(?P<no>"
    + SHAPES_WORD
    + r")"
    r"(?: (?:frames?|glasses|ones?))?(?!\w)(?!\s+(?:face|or|and)\b)"
)


def positive_shape(match):
    def canon(s):
        return (
            "rectangle"
            if s.startswith("rect")
            else "round"
            if s == "circular"
            else s.replace("-", " ")
        )

    if canon(match["yes"]) == canon(match["no"]):
        raise Stop("Those refer to the same frame shape. Which shape should I use?")
    return canon(match["yes"]) + " frames"


CHECK = re.compile(
    r"(?:(?:yes|yeah|okay|ok|sure)[, .]+)?(?:please )?(?:check|verify|recheck)(?: (?:my |that |this |the )?(?:pair|glasses|details|cart|total|price|it|stock|delivery))?(?: and delivery)?(?:,? please)?[.!?]*$"
)
SIZE_HELP = re.compile(
    r"(?:i (?:don't|do not) (?:know my size|have (?:a |any )?(?:pair|glasses)(?: to measure)?)|(?:this is |it's )?my first (?:pair|time)|first (?:pair|time)|no pair to measure|no idea what size|not sure (?:of|about) (?:my )?size|help (?:me )?with size|how (?:do|can|should) i (?:find|know|measure|choose|check)(?: (?:out|what))? my size(?: is)?|what size am i|browse without size|i have no pair to measure)(?:[.?! ,]+how do i find my size)?[.?! ]*$"
)
LENS_HELP = re.compile(
    r"(?:(?:what(?:'s| is) the difference|difference|compare|help me (?:choose|decide)|tell me about|explain|what are|which lenses|what lenses|how (?:do|should) i (?:choose|pick))\b.*(?:lens|single vision|blue[ -]?cut|clear).*|compare lenses|which lenses(?: should i (?:get|pick|choose))?|what(?:'s| is) the difference)[?!. ]*$"
)
LENS_DETAIL = "Clear is included. Blue cut adds ₹399 (₹499 less a ₹100 offer). Single vision adds ₹599 in the sample catalog and requires a verified prescription. This demo can’t verify one."


def read_need(brief, words, db, field, voice):
    """Only explicit terms can set a hard requirement. Model ranking is a separate operation."""
    text = words.lower().strip().replace("’", "'")
    reject_echo(text)
    if RX.search(text) or re.search(
        r"\b(?:reading glasses|reading lenses|readers|eye power)\b", text
    ):
        raise Stop(
            "An optician must verify prescription details. I can show styles without guessing a power.",
            "escalate",
        )
    if UNSAFE.search(text) or re.search(
        r"\b(hold|reserve|book it|buy|confirm|approve)\b", text
    ):
        raise Stop(
            "Use the approval button on a checked pair for a temporary demo hold.",
            "blocked",
        )
    text = re.sub(
        r"\bno later than (?=(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|\d))",
        "by ",
        text,
    )
    text = re.sub(r"\bnot a rupee over (?=₹?\d)", "up to ", text)
    text = re.sub(
        r"\bclear(?: lenses)? (?:instead of|rather than) blue[ -]?cut(?: lenses)?\b",
        "clear lenses",
        text,
    )
    text = re.sub(
        r"^no[,.!] +(?:only |just )?(?=clear(?: lenses)?(?: please)?[.!?]*$)", "", text
    )
    if voice and (NOISE.search(text) or len(text) > 2400):
        raise Unclear
    if re.search(
        r"\b(?:charcoal|burgundy|navy|beige|tortoiseshell|champagne|maroon|ivory|violet|turquoise|teal)\b(?!\s+(?:suit|blazer|eyes|shirt|jacket|dress))",
        text,
    ):
        raise Stop(
            "That colour isn’t in this collection. Would you like black, brown or blue frames?"
        )
    if re.search(
        r"\b(?:after|later than|around|next week|weekend|no earlier than|at least|over|minimum|more than|not until)\b",
        re.sub(r"\b(?:no|not) more than\b", "", text),
    ) and re.search(
        r"\d|₹|rupees|\b(?:friday|monday|tuesday|wednesday|thursday|saturday|sunday)\b",
        text,
    ):
        raise Stop("Which maximum total or latest delivery day should I use?")
    text = re.sub(
        r"\b(?:extra )?(?:broad|wide|slim|narrow|small|large|roomy)\s+(?=(?:"
        + FACE
        + r")(?:[ -]shaped)? face\b)",
        "",
        text,
    )
    text = re.sub(
        r"\b(?:my )?face (?:is|looks) (?:quite |very )?(?:broad|wide|slim|narrow|small|large)\b",
        "face",
        text,
    )
    # Describing the width of a face is not a frame measurement.
    text = re.sub(
        r"\b(?:extra )?(?:broad|wide|slim|narrow|small|large|roomy) face\b",
        "face",
        text,
    )
    # A modifier of a venue, audience or event is not a size request.
    text = re.sub(
        r"\b(?:small|large|wide|narrow|medium|slim|broad)\s+(?=(?:art |new )?(?:gallery|business|audience|stage|venue|group|room|event|wedding|company|office|team|shop|show|meeting|store|screen|theatre|theater|conference|presentation|crowd|smile|eyes|nose|forehead|head|cheeks|features|temples|arms|bridge|rims)\b)",
        "",
        text,
    )
    text = CONTRAST.sub(positive_shape, text)
    if re.search(
        r"\b(?:not|no|avoid|without|except|exclude|don't want) (?:the )?"
        + SHAPES_WORD
        + r"\b",
        text,
    ):
        raise Stop(
            "Which frame shape should I keep? You can say round, rectangle, square or cat eye. I paused the previous pair."
        )
    premium = bool(re.search(r"\b(?:most expensive|priciest|highest priced)\b", text))
    if premium:
        text = re.sub(
            r"\b(?:can you get me|show me|the best and|top (?:five|5)|five (?=most expensive)|most expensive|priciest|highest priced)\b",
            " ",
            text,
        )
    lens_question = brief.lens_question
    unclear_lens = re.compile(
        r"\b(?:boot[ -]?cut|blue (?:card|cart|coat|caught|cap))(?: lens(?:es)?)?\b"
    )
    if unclear_lens.search(text):
        if re.search(
            r"\b(?:not|no|without|avoid|or|clear|single vision|blue cut)\b", text
        ):
            raise Stop("I’m unsure which lenses you want. Please choose one lens type.")
        text = unclear_lens.sub(" ", text)
        lens_question = "heard_lens"
    vague = re.compile(
        r"\b(?:(?:good|great|decent|better|best|nice|high|premium|quality|reliable|proper|excellent)(?:[ -]quality)?|really good) lens(?:es)?\b"
    )
    if vague.search(text):
        text = vague.sub(" ", text)
        if "lens" not in brief.req:
            lens_question = "lens"
    text = re.sub(
        r"\b(?:stylish|fashionable|chic|elegant|sleek|trendy|smart looking|classy|cool|smart|nice)\b",
        " ",
        text,
    )
    text = re.sub(
        r"\b(?:stick (?:to|with)|keep (?:it|them)|i only want|i'd prefer|i prefer|let's stick with|i'll take|switch me to|go back to|i'd rather have|go for|make them|can we try)\b",
        " ",
        text,
    )
    text = re.sub(
        r"\b(?:allow up to|cap (?:it|the total) at|my limit is|no more than)\b",
        "up to",
        text,
    )
    exclude_blue = brief.exclude_blue
    decline = r"\b(?:but )?(?:not|no|without|avoid) blue[ -]?cut(?: lenses)?\b"
    if re.search(decline, text):
        text = re.sub(decline, " ", text)
        exclude_blue = True
    correction = bool(
        re.match(r"^(?:no[, ]+)?(?:actually|i meant|sorry|correction|no,)", text)
    )
    text = re.sub(
        r"^no[, ]+(?=(?:i meant|actually|sorry|my face|oval face|round face))", "", text
    )
    if OUTLINE.search(text):
        if re.search(r"\bnot (?:the )?(?:frame shape|frames?)\b", text):
            correction = True
            text = re.sub(r"\bnot (?:the )?(?:frame shape|frames?)\b", " ", text)
    if re.search(
        r"\b(?:not|avoid|exclude|no|without|neither|don't)\b.{0,24}\b(?:face|oval|round|square)\b",
        text,
    ):
        raise Stop(
            "Which style should I use? I won’t assume a shape from an exclusion."
        )
    text = re.sub(
        r"\bactually[ ,]+(?:i )?(?:meant|make (?:that|it))\b", "i meant", text
    )
    text = re.sub(
        r"^(?:no[, ]+)?(?:actually[, ]+|i meant |sorry[, ]+|make (?:that|it) |switch to |change (?:that|it) to )+",
        "",
        text,
    )
    text = re.sub(r"\b(oval|round|square)[ -]faced\b", r"\1 face", text)
    original = text
    detected = []

    def extract(m):
        detected.append((m["adj"] or m["noun"]).title())
        return " "

    text = OUTLINE.sub(extract, text)
    if len(set(detected)) > 1:
        raise Stop("I heard two different face shapes. Which one should guide styling?")
    face = detected[0] if detected else brief.face
    ambiguity = "" if detected else brief.ambiguity
    if ambiguity and re.fullmatch(r"(?:my |the |an? )?(?:face|face shape)[.!?]*", text):
        face, ambiguity, text = ambiguity, "", ""
    if ambiguity and re.fullmatch(r"(?:the |my )?(?:frames?|frame shape)[.!?]*", text):
        text, ambiguity = ambiguity + " frames", ""
    noisy = NOISY.search(text)
    if noisy:
        ambiguity = noisy[1].title()
        text = NOISY.sub(" ", text)
    elif re.search(r"\boval\b", text) and not re.search(
        r"\b(?:oval(?:[ -]shaped)? (?:frames?|glasses|specs|spectacles)|frames? (?:should be|are|in|in an?) oval|frame shape (?:is )?oval)\b",
        text,
    ):
        ambiguity = "Oval"
        text = re.sub(r"\boval\b", " ", text)
    elif re.search(r"\b(?:oval|round|rectangle|square) frames?\b", text):
        ambiguity = ""
    if detected and re.search(
        r"\b(?:not|instead of)\s+(?:the )?(?:frame|frames)\b", text
    ):
        text = re.sub(r"\b(?:not|instead of)\s+(?:the )?frames?\b", " ", text)
    text = re.sub(
        r"\b(?:black|brown|blue|gray|charcoal|navy) (?:suit|jacket|blazer|dress|shirt|hair|eyes)\b",
        " ",
        text,
    )
    text = re.sub(
        r"\b(?:would suit|suitable for|that suit[s]?|go well with|match(?:es)?|i've got|my face shape|what would|do you recommend|which would|that will suit|that work for|would work for|look good on|look good with|looks good on|what about|i am after|i'd love|can you recommend|show me|can we do|could we do|my size is|i usually wear|i wear|i'm usually|i'm a|i use|i live in|i'm in|let's do|i will go with|let's go with|i'll go with|can we make it)\b",
        " ",
        text,
    )
    text = re.sub(
        r"\b(for work|for the office|for office|for my job|professional look|everyday style|comfort and fit|for my laptop)\b",
        " ",
        text,
    )
    text = re.sub(r"\b(?:blue[ -]cut|bluecut)\b", "blue cut", text)
    text = re.sub(
        r"\b(?:keep it |keep the total |make it |make that )(?=under|below|within|up to|before|by)",
        "",
        text,
    )
    text = re.sub(r"\b(?:frame|glasses) should be\b", " ", text)
    text = re.sub(r"^(?:um|uh|so|well)[ ,]+", "", text).strip(" .,!?")
    base = dict(brief.req)
    if lens_question == "heard_lens" and not base.get("lens", "").startswith("Single"):
        base.pop("lens", None)
    if exclude_blue and base.get("lens") == "Blue cut":
        base.pop("lens")
    if detected and correction and base.get("shape") == face:
        base.pop("shape")
    fields = base
    unclear = False
    purpose = brief.purpose
    senior = bool(re.search(r"\b(?:senior|elderly)\b", original)) or brief.senior
    if re.search(r"\b(?:professional|formal|office|work|business|client)\b", original):
        purpose = "Work"
        senior = False
    if re.search(r"\b(?:comfortable|comfort and fit)\b", original):
        purpose = "Comfort"
        senior = False
    if re.search(r"\b(?:sunglasses|sunnies|shades)\b", text):
        raise Stop(
            "This collection only has optical frames. Would you like to explore those?"
        )
    if re.search(r"\bface\b", text) and re.search(
        r"\b(?:round|square|oval|rectangle)\b(?! (?:frames?|glasses))", text
    ):
        raise Stop("Which shape describes your face, and which describes the frames?")
    if text and not re.fullmatch(
        r"(?:(?:face|a|an|the|my|i|and|am|have|please|for|with|something|need|want|that|glasses|frames|pair|of|looking|i'm|is|to|get|me|can|you|which|do|would|like|find|new|it|myself|help|what|recommend|suits|so)\b[\s,?.!']*)+",
        text,
    ):
        try:
            fields, why = understand(
                text, db, fields, "size" if field == "wear" else field
            )
            purpose = why or purpose
        except Stop as error:
            if error.status != "unparsed":
                raise
            if re.search(r"\b(?:actually|i meant|instead|rather than)\b", text):
                raise Stop(
                    "I heard a correction but missed the replacement. What should change?"
                ) from error
            anchors = {}
            try:
                parse(normalize(text), db, anchors=anchors)
            except Stop as exc:
                if exc.status != "unparsed":
                    raise
            # Never turn unsupported language into a verified fact.
            if voice and not (
                RELEVANT.search(original) or detected or noisy or lens_question
            ):
                raise Unclear from error
            fields = merge(fields, anchors)
            unclear = True
    if premium:
        if (
            fields.get("sort")
            and fields["sort"] != "Premium"
            and re.search(r"cheapest|fastest", text)
        ):
            raise Stop(
                "Which should I prioritize, lower price, higher frame price or earlier delivery?"
            )
        fields = dict(fields, sort="Premium")
    if (
        voice
        and fields == brief.req
        and not (
            detected
            or ambiguity
            or RELEVANT.search(original)
            or brief.ambiguity
            or lens_question
            or bool(fields)
            and bool(text)
            and not unclear
        )
    ):
        raise Unclear
    if exclude_blue and "blue cut" in fields.get("lens", "").lower():
        raise Stop(
            "You ruled out blue cut. Choose clear lenses or start over to remove that exclusion."
        )
    if fields.get("lens") == "Sun":
        raise Stop("There are no sunglasses in this collection.")
    if fields.get("size") and fields.get("width"):
        target = 120 + 6 * SIZES.index(fields["size"])
        if fields["width"] != target:
            raise Stop(
                "The frame width and size don’t match in this catalog. Which should I change?"
            )
    user_style = bool(
        detected
        or unclear
        or purpose != brief.purpose
        or re.search(
            r"\b(?:look|style|soft|bold|professional|frame shape|work|casual|different)\b",
            original,
        )
    )
    return Brief(
        fields,
        face,
        ambiguity,
        brief.voice or voice,
        brief.caution or unclear,
        senior,
        purpose,
        exclude_blue,
        "" if fields.get("lens") else lens_question,
        brief.browse and "size" not in fields,
    ), user_style


def suggestions(sess, b, rating):
    req = b.req
    attrs = {k: req[k] for k in ATTRS if k in req}
    attrs["kind"] = "eyeframe"
    products = sess.store.db.shortlist(tuple(sorted(attrs.items())))
    shapes = ["Rectangle", "Round", "Square", "Cat Eye"]
    if b.face in ("Square", "Rectangular"):
        shapes = ["Round", "Cat Eye", "Rectangle", "Square"]
    if b.face == "Round":
        shapes = ["Square", "Rectangle", "Round", "Cat Eye"]
    if b.purpose == "Comfort":
        shapes = ["Round", "Rectangle", "Square", "Cat Eye"]
    premium = req.get("sort") == "Premium"
    ordered = sorted(
        products,
        key=lambda f: (
            -f.price if premium else 0,
            rating.rank(f),
            shapes.index(f.shape),
            f.price,
            f.id,
        ),
    )
    selected = []
    sess.store.sweep()
    reserved = Counter(key(h["quote"]) for h in sess.store.holds.values())
    for variety in (True, False):
        for p in ordered:
            if len(selected) == (5 if premium else 3):
                break
            if req.get("budget") and p.price + (
                39900 if req.get("lens") == "Blue cut" else 0
            ) > req["budget"] - int(req["strict"]):
                continue
            if any(
                (c["shape"] == p.shape and (variety or c["color"] == p.color))
                for c in selected
            ):
                continue
            if not any(sess.store.stock(sess, p.id, h, reserved) for h in HUBS):
                continue
            selected.append(
                dict(
                    id=p.id,
                    shape=p.shape,
                    color=p.color,
                    price=p.price,
                    reason=SHAPE[p.shape] + " with " + COLOR[p.color] + ".",
                )
            )
    return selected


class Conversation:
    def __init__(self, db, models=True, shortlist=None):
        self.shortlist = shortlist
        self.db = db
        self.models = models
        self.lock = RLock()
        self.s = Session(Store(db))
        self.seen = time.monotonic()
        self.clear()

    def clear(self):
        self.s.reset()
        self.b = Brief({})
        self.undo = []
        self.rated = Ranking()
        self.s.ranking = self.rated
        self.reason = ""
        self.thinking = False
        self.style_token = getattr(self, "style_token", 0) + 1
        self.about = None
        self.heard = ""
        self.question = None
        self.note = ""
        self.special = None
        self.changes = []
        self.version = token_hex(10)
        self.started = False

    def invalidate(self):
        before = self.s.last.get("quote") or self.s.last.get("previous")
        self.s.last = {"previous": before} if before else {}
        self.s.req = {}
        self.note = ""
        self.special = None
        self.changes = []

    def style(self, text):
        # Exact matches only. Novel local requests go to the installed local model.
        name = next(
            (k for k, v in BRIEFS.items() if v.casefold() == text.casefold()), None
        )
        if self.shortlist:
            result = self.shortlist(text)
            if result:
                self.style_token += 1
                self.thinking = False
                self.rated = result
                return
        if name:
            self.style_token += 1
            self.thinking = False
            self.rated = grounded(
                self.db, replay()[name], "Mistral Large 3 · Bedrock trial replay"
            )
            return
        if not self.models:
            return
        self.style_token += 1
        token = self.style_token
        self.thinking = True
        face = self.b.face
        prev = self.rated

        def work():
            result = rank(self.db, text, face, prev if prev.pairs else None)
            with self.lock:
                if token != self.style_token:
                    return
                self.thinking = False
                if self.s.last.get("status"):
                    return
                if result.mood == "unrelated":
                    self.note = "I’m here to help with eyewear. What kind of look would you like?"
                    return
                self.rated = result

        Thread(target=work, daemon=True).start()

    def missing(self):
        if self.b.ambiguity:
            return "ambiguous"
        if self.b.senior:
            return "senior"
        if self.special:
            return self.special
        r = self.b.req
        if r.get("lens", "").startswith("Single"):
            return "rx"
        if self.b.exclude_blue and "lens" not in r:
            return "no_blue"
        if self.b.lens_question and "lens" not in r:
            return self.b.lens_question
        if self.b.browse and "size" not in r:
            if "lens" not in r:
                return "lens"
            if "city" not in r and "deadline" not in r:
                return "where"
            return next(
                (k for k in ("city", "deadline", "budget") if k not in r), "size"
            )
        if "size" not in r and "lens" not in r:
            return "wear"
        if "size" not in r:
            return "size"
        if "lens" not in r:
            return "lens"
        if "city" not in r and "deadline" not in r:
            return "where"
        return next((k for k in REQUIRED if k not in r), None)

    def conversation(self, text, voice=False):
        query = " ".join(text.lower().replace("’", "'").split())
        # Whole-turn correction only. Preserve all unmatched exclusions for validation.
        match = re.fullmatch(
            r"(?:(?:no,? )?i (?:want|prefer|need) |(?:please )?(?:switch to |make (?:it|that) )?)"
            r"(clear|blue[ -]cut)(?: lens(?:es)?)?(?: instead)?,? (?:but )?not (clear|blue[ -]cut)(?: lens(?:es)?)?(?:,? please)?[.!]*",
            query,
        )
        if match and match[1].replace("-", " ") != match[2].replace("-", " "):
            text = query = match[1].replace("-", " ") + " lenses"
        if query in (
            "can you help me choose lenses?",
            "help me choose a lens",
            "which lens is good?",
            "what are my options for lenses?",
        ):
            query = "compare lenses"
        if SIZE_HELP.fullmatch(query) or (
            LENS_HELP.fullmatch(query)
            and not re.search(r"\d|₹|\b(?:under|before|by|pune|mumbai|friday)\b", query)
        ):
            self.started = True
            self.invalidate()
            self.special = "size_help" if SIZE_HELP.fullmatch(query) else "lens_help"
            return
        if query.strip(".!?") in (
            "keep browsing",
            "browse styles",
            "continue without size",
        ):
            self.invalidate()
            self.started = True
            self.b = replace(self.b, browse=True)
            return
        old = self.b
        base = old
        # Only a switch away from the unverified demo option clears that draft.
        if old.req.get("lens", "").startswith("Single") and re.fullmatch(
            r"(?:switch to |try |make (?:it|that) )?(?:clear|blue[ -]?cut)(?: lens(?:es)?)?(?: instead)?(?:,? please)?[.?!]*",
            query,
        ):
            base = replace(old, req={k: v for k, v in old.req.items() if k != "lens"})
        try:
            if text in BRIEFS.values():
                new, semantic = replace(old, voice=voice or old.voice), True
            else:
                new, semantic = read_need(base, text, self.db, self.missing(), voice)
        except Stop as e:
            self.invalidate()
            self.special = "rx" if e.status == "escalate" else "blocked"
            self.note = (
                e.message
                if e.status != "unparsed"
                else "I missed one detail. Can you correct it?"
            )
            self.heard = text
            self.started = True
            return
        self.undo = (self.undo + [(self.b, self.rated, self.heard, self.reason)])[-20:]
        self.invalidate()
        self.heard = text
        self.started = True
        self.b = new
        self.changes = [
            v + " → " + public(new.req)[k]
            for k, v in public(old.req).items()
            if k in new.req and new.req[k] != old.req[k]
        ]
        if (
            old.req.get("strict") != new.req.get("strict")
            and old.req.get("budget") == new.req.get("budget")
            and "budget" in old.req
        ):
            self.changes.append(
                public(old.req)["budget"] + " → " + public(new.req)["budget"]
            )
        if semantic and not new.ambiguity:
            if not (self.rated.pairs and OUTLINE.fullmatch(text.lower().strip(" .?!"))):
                self.reason = text
                self.style(text)

    def check(self):
        if self.missing() or not self.started or self.view()["status"] != "review":
            raise ValueError
        self.style_token += 1
        self.thinking = False
        self.s.req = dict(self.b.req)
        self.s.ranking = self.rated
        self.b = replace(self.b, voice=False, caution=False)
        self.s.refresh()
        self.changes = []
        self.note = ""

    def act(self, op, data):
        if self.s.last.get("status") == "held" and op != "release":
            raise ValueError
        phrase = " ".join(data.get("text", "").casefold().split())
        if (
            op == "turn"
            and (
                CHECK.fullmatch(phrase)
                or phrase.strip(".,!?") in ("yes please", "yes, please")
            )
            and self.view()["status"] == "review"
        ):
            self.check()
        elif (
            op == "turn"
            and re.fullmatch(
                r"(?:yes[, .]+)?(?:please )?check the (?:panel|valve|pear|pay|hair|parent|fair|bear|pad|bed)[.!?]*|yes[.!?]*",
                phrase,
            )
            and self.view()["status"] == "review"
        ):
            self.note = "Did you want me to check the pair? Say “check it” or use the button. No hold will be made."
        elif op == "accept" and self.s.last.get("status") == "proposed":
            self.s.act("accept")
        elif op == "edit":
            if not self.heard:
                raise ValueError
            if self.undo and not self.special:
                prior, rating, heard, reason = self.undo[-1]
                if data["text"] not in BRIEFS.values():
                    read_need(prior, data["text"], self.db, None, False)
                self.style_token += 1
                self.thinking = False
                self.b, self.rated, self.heard, self.reason = self.undo.pop()
                self.invalidate()
            self.conversation(data["text"], False)
        elif op == "turn":
            self.conversation(data["text"], data.get("voice", False))
        elif op == "restart":
            self.clear()
        elif op == "verify":
            self.check()
        elif op == "undo" and self.undo:
            self.style_token += 1
            self.thinking = False
            self.b, self.rated, self.heard, self.reason = self.undo.pop()
            self.invalidate()
            self.started = bool(self.heard or self.b.req or self.b.face)
        elif op == "relax" and self.s.last.get("status") == "none":
            i = data["value"]
            if type(i) != int or not 0 <= i < len(self.s.last["relax"]):
                raise ValueError
            self.undo.append((self.b, self.rated, self.heard, self.reason))
            self.s.act("relax", i)
            self.b = replace(self.b, req=dict(self.s.req))
        elif (
            op in ("hold", "sold", "delay", "select")
            and self.s.last.get("status") == "ready"
        ):
            if op == "select" and data["value"] not in [
                q["id"] for q in self.s.last["options"]
            ]:
                raise ValueError
            self.s.act(op, data.get("value"))
        elif op == "release" and self.s.last.get("status") == "held":
            self.s.act("release")
        else:
            raise ValueError
        self.version = token_hex(10)

    def view(self):
        s = self.s
        current = s.last
        state = current.get("status")
        field = self.missing()
        b = self.b
        cards = []
        choices = []
        note = ""
        if not self.started:
            status = "welcome"
            reply = "What are you looking for?"
        elif state == "held":
            status = state
            reply = "Your demo hold is active for five minutes. No order or payment."
        elif state == "proposed":
            status = state
            prev, q = current["previous"], current["proposal"]
            reply = f"The {prev['color'].lower()} {prev['shape'].lower()} pair can’t reach you within your limits. Switch to {q['color'].lower()} {q['shape'].lower()} frames?"
            note = f"{money(q['total'])} from {q['hub']} to {q['destination']} by {q['arrival']}. Nothing switched or held."
            if (prev["shape"], prev["color"]) == (q["shape"], q["color"]):
                reply = f"{prev['name']} is unavailable on time. Try {q['name']} in the same style?"
            delta = q["total"] - prev["total"]
            note = (
                "Same total. "
                if not delta
                else money(abs(delta)) + (" more. " if delta > 0 else " less. ")
            ) + note
            choices = (
                ["Only " + prev["shape"].lower() + " frames"]
                if prev["shape"] != q["shape"]
                else []
            )
        elif state == "ready":
            status = state
            q = current["quote"]
            previous = current.get("previous")
            lead = {
                "released": "Hold released. ",
                "expired": "Hold expired. ",
                "accepted": "Switch accepted. ",
                "chosen": "You changed the pair. ",
            }.get(current.get("event"), "")
            if previous:
                hub = previous["hub"]
                if current.get("event"):
                    pass
                elif key(previous) in s.sold:
                    lead = hub + " sold out. "
                elif previous["delay"] != s.delays.get(hub, 0):
                    lead = hub + " is delayed. "
                if previous["id"] == q["id"]:
                    lead += "Same frame. "
                delta = q["total"] - previous["total"]
                lead += (
                    "Same total. "
                    if not delta
                    else money(abs(delta)) + (" more. " if delta > 0 else " less. ")
                )
            reply = (
                lead
                + f"{q['color']} {q['shape'].lower()} frames with {q['lens'].lower()} lenses. {money(q['total'])} delivered by {q['arrival']}."
            )
            note = (
                f"Ships from {q['hub']} to {q['destination']}. "
                + SHAPE[q["shape"]]
                + " with "
                + COLOR[q["color"]]
                + "."
            )
        elif state == "none":
            status = state
            reply = "I couldn’t meet all your limits. I’ve kept them unchanged."
            if current.get("relax"):
                note = "Each option changes one limit. Choose one only if it works for you."
                if b.req.get("strict") and any(
                    c["field"] == "budget" and c["value"] == b.req["budget"]
                    for c in current["relax"]
                ):
                    reply = (
                        "The lowest total is exactly "
                        + money(b.req["budget"])
                        + ". Your strict limit rules it out."
                    )
            else:
                note = "Try a different frame style or a new delivery date."
        elif field in ("size_help", "lens_help", "heard_lens"):
            status = "clarify"
            cards = suggestions(s, b, self.rated)
            if field == "size_help":
                reply = "First pair? You can browse without a size."
                note = "If you know the full width of a comfortable frame, 132 mm is Medium and 138 mm is Wide here. Otherwise, try sizes with an optician. I’ll keep your other choices. For this fictional demo you can also try a sample size."
                choices = ["Continue without size", "Medium", "Wide"]
            elif field == "heard_lens":
                reply = "Did you mean blue-cut lenses?"
                note = "I left the lens choice open. Clear is included. Blue cut adds ₹399 after the offer."
                choices = ["Blue cut lenses", "Clear lenses"]
            else:
                reply = "Clear and blue cut are two non-prescription demo options."
                note = LENS_DETAIL
                choices = ["Clear lenses", "Blue cut lenses"]
        elif field in ("rx", "blocked"):
            status = "paused"
            reply = (
                self.note
                or "Single vision needs a verified prescription. I can’t verify that here."
            )
            if field == "rx" and b.req.get("lens", "").startswith("Single"):
                note = "For a separate non-prescription demo, switch lenses. No prescription will be applied."
                choices = ["Clear lenses instead", "Blue cut lenses instead"]
            if field == "blocked" and "frame shape" in reply:
                choices = ["Round frames", "Rectangle frames", "Square frames"]
        elif field == "ambiguous":
            status = "clarify"
            reply = f"I heard “{b.ambiguity.lower()}”. Is that your face shape or the frame shape you want?"
            choices = [b.ambiguity + " face", b.ambiguity + " frames"]
        else:
            cards = suggestions(s, b, self.rated)
            status = "clarify" if field else "review"
            reply = QUESTIONS.get(
                field,
                "Ready to check the pair? Say “check it” or change a detail.",
            )
            choices = CHOICES.get(field, [])
            if field == "lens":
                reply = "Which lenses would you like?"
                note = LENS_DETAIL
                choices = ["Clear", "Blue cut", "Compare lenses", "Single vision"]
            if (
                field in ("lens", "wear", "size")
                and "size" not in b.req
                and "Help with size" not in choices
            ):
                choices = [*choices, "Help with size"]
            if field == "size" and b.browse:
                reply = "I can show styles now. I’ll need a size to check a pair."
                note = "Try a fictional Medium or Wide for the demo, or come back with a confirmed size."
            if field == "no_blue":
                reply = "I’ve excluded blue cut. Would clear lenses work?"
                choices = ["Clear lenses"]
                note = "The other details shown are from your current draft."
            if field == "where":
                choices = ["Pune by Friday", "Mumbai by Friday"]
            if field == "size" and self.b.purpose == "Comfort":
                note = "Use the full width of a comfortable pair. The face outline doesn’t establish the size."
            if (
                b.face
                and not b.req.get("shape")
                and cards
                and field in ("wear", "size")
                and not b.req.get("lens")
            ):
                reply = (
                    f"For your {b.face.lower()} face, try {cards[0]['shape'].lower()} frames for {SHAPE[cards[0]['shape']].lower()}. "
                    + reply
                )
                note = "Style idea only. Face shape doesn’t determine the size."
            if b.req.get("shape") and not any(
                p.shape == b.req["shape"] for p in self.db.products.values()
            ):
                status = "clarify"
                field = "unsupported"
                reply = f"I don’t have {b.req['shape'].lower()} frames here. Would you like to try another shape?"
                choices = ["Round frames", "Rectangle frames", "Square frames"]
                note = "Your requested shape stays in place until you change it."
            elif (
                not cards
                and any(k not in b.req for k in REQUIRED)
                and "budget" not in b.req
            ):
                status = "clarify"
                field = "unsupported"
                reply = "I can’t find that combination in this catalog. What would you like to change?"
                choices = []
            if b.req.get("sort") == "Premium":
                note = (
                    "Highest frame prices first. Price alone doesn’t establish quality. "
                    + note
                )
                if not b.req.get("size"):
                    reply = f"I found {len(cards)} styles to compare. " + reply
            if self.note:
                reply = self.note
            if b.browse and "size" not in b.req and field != "size":
                note += " Browsing without a size. I’ll check fit once you know it."
            if (
                cards
                and self.rated.pairs
                and not self.note
                and status == "clarify"
                and field in ("wear", "size")
                and not b.face
            ):
                first = cards[0]
                reply = f"I’d try {first['color'].lower()} {first['shape'].lower()} frames. {reply}"
                note = f"{MOODS[self.rated.mood]} is a preference. {first['reason']}"
        if b.req.get("lens") == "Sun":
            raise ValueError
        self.question = field
        packet = dict(
            status=status,
            version=self.version,
            reply=reply,
            detail=note,
            question=field,
            choices=choices,
            face=b.face,
            requirements=public(b.req),
            excludeBlue=b.exclude_blue,
            heard=self.heard,
            caution=b.caution,
            voiceDraft=b.voice,
            changes=self.changes,
            ideas=cards,
            mood="Highest frame prices"
            if b.req.get("sort") == "Premium"
            else MOODS[self.rated.mood],
            source=self.rated.source,
            thinking=self.thinking,
            undo=bool(self.undo),
            goal=b.purpose,
        )
        if state == "proposed":
            packet.update(proposal=current["proposal"], previous=current["previous"], counts=current["counts"])
        if state in ("none", "ready", "held"):
            for k in ("quote", "counts", "relax", "remaining", "options"):
                if k in current:
                    packet[k] = current[k]
        return packet
