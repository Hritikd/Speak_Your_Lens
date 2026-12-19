"""Local-only voice bridge for the approved R5 window. No AWS user credentials.
The only outbound application data are strictly typed request codes to the public shop.
"""

import json
import re
import time
from datetime import timedelta
from http.client import HTTPSConnection
from threading import Lock, Thread

from fictional import PHRASES, fixture
from intent import TODAY, public
from local_asr import WhisperBase
from local_ranker import installed
from planner import same
from public_codes import BRIEFS, CLAUSES, decode
from ranking import MOODS, Ranking, options
from studio import STATIC, BoundedServer, Changed, Handler, Shop

HOST = "expired-demo.invalid"
UNTIL = 1797676020
STATIC["/fiction.js"] = ("fiction.js", "text/javascript")
STATIC["/playback.js"] = ("playback.js", "text/javascript")
REPLIES = {
    "wear": "What size fits you, and which lenses would you like?",
    "round": "Try round frames for a softer outline. What size and lenses do you need?",
    "cat": "Try cat eye frames for a lifted shape. What size and lenses do you need?",
    "square": "Try square frames for strong corners. What size and lenses do you need?",
    "rectangle": "Try rectangular frames for straight lines. What size and lenses do you need?",
    "where": "Where and when do you need them?",
    "review": "Does that look right? Say check it, or tell me what to change.",
    "heard_lens": "Did you mean blue cut lenses, or would you like clear lenses?",
    "lens_help": "Clear is included. Blue cut adds three hundred ninety nine rupees. Single vision requires a verified prescription, which this demo cannot check.",
    "size_help": "For a first pair, you can say continue without size to browse. Try sizes with an optician before choosing.",
    "ambiguous": "Do you mean your face shape or the shape of the frames?",
    "lens": "Clear is included. Blue cut adds three hundred ninety nine rupees. Which would you like?",
    "size": "What size fits you in a pair you already own?",
    "city": "Where do you need them?",
    "deadline": "When do you need them?",
    "budget": "What is your limit including lenses and delivery?",
}


def safe_packet(data):
    if data == {"op": "begin"}:
        return {"op": "begin"}
    parsed, _ = decode(data)
    op = parsed["op"]
    fields = {"op", "version", "session"}
    if not re.fullmatch("[0-9a-f]{32}", data["session"]) or not re.fullmatch(
        "[0-9a-f]{20}", data["version"]
    ):
        raise ValueError
    if op in ("turn", "edit"):
        fields.update(("voice", "codes"))
    elif op in ("select", "relax"):
        fields.add("value")
        x = data["value"]
        if op == "select":
            if not re.fullmatch(r"practice-(?:[0-9]|[1-9][0-9]|1[0-7][0-9])", x):
                raise ValueError
        elif type(x) != int or x not in (0, 1):
            raise ValueError
    elif op not in (
        "verify",
        "undo",
        "hold",
        "release",
        "sync",
        "sold",
        "delay",
        "restart",
    ):
        raise ValueError
    if set(data) != fields:
        raise ValueError
    return data


class Bridge(Shop):
    timeout = 19

    def __init__(self):
        super().__init__(WhisperBase())
        self.line = None
        self.mutex = Lock()

    def send(self, packet):
        if time.time() >= UNTIL:
            raise Changed
        body = json.dumps(safe_packet(packet))
        if len(body) > 512:
            raise ValueError
        if self.line is None:
            self.line = HTTPSConnection(HOST, timeout=self.timeout)
        try:
            self.line.request(
                "POST",
                "/api",
                body,
                headers={
                    "Origin": "https://" + HOST,
                    "Content-Type": "application/json",
                },
            )
            response = self.line.getresponse()
            obj = json.loads(response.read(80000))
            if response.status == 422:
                raise ValueError
            if response.status != 200:
                raise Changed
            return obj
        except Exception:
            self.line.close()
            self.line = None
            raise

    def execute(self, packet):
        with self.mutex:
            if packet != {"op": "begin"} and self.sessions.get(
                packet.get("session")
            ) != packet.get("version"):
                raise Changed
            result = self.send(packet)
            self.sessions[result["session"]] = result["version"]
            return result


# These three brief IDs already yielded rankings in the approved R5 window.
# No arbitrary text, audio, or browser-supplied AWS session is accepted here.
def scenario(text):
    clean = " ".join(text.lower().strip(" .!?").split())
    for name, phrases in {
        "Board": ("a quiet look for the boardroom", "i have a board meeting"),
        "Angles": ("a softer look for my oval face", "a softer look"),
        "Vintage": ("i want a retro look for my oval face", "a retro look", "retro"),
    }.items():
        if clean in phrases or text == BRIEFS[name]:
            return name
    return None


def cart_codes(req, q):
    # Only compare an exactly representable initial quote. No custom PINs,
    # unrecognized dates, free-form strings, new style inference or side effects.
    if not set(req) <= set("city size shape color lens deadline budget strict".split()):
        return None
    if not 1 <= req["deadline"] <= 7 or req["budget"] % 100:
        return None
    clauses = [
        q["color"],
        q["shape"] + " frames",
        req["size"],
        req["lens"] + " lenses",
        req["city"],
        "By " + (TODAY + timedelta(days=req["deadline"])).strftime("%A"),
        public(req)["budget"].replace(",", ""),
    ]

    return (
        [CLAUSES.index(x) for x in clauses]
        if all(x in CLAUSES[len(BRIEFS) :] for x in clauses)
        else None
    )


class Companion(Shop):
    def __init__(self, provider, models=True, online=False):
        super().__init__(provider, models)
        self.remote = Bridge() if online else None
        self.recent = {}
        if self.remote:
            self.remote.timeout = 3

    @property
    def live(self):
        return self.remote is not None and UNTIL - 3600 <= time.time() < UNTIL

    def lookup(self, codes, verify=False):
        # Only server-constructed requests can reach the original bridge.
        with self.remote.mutex:
            r = self.remote.send({"op": "begin"})
            r = self.remote.send(
                dict(
                    op="turn",
                    version=r["version"],
                    session=r["session"],
                    voice=False,
                    codes=codes,
                )
            )
            if verify and r.get("status") == "review":
                r = self.remote.send(
                    dict(op="verify", version=r["version"], session=r["session"])
                )
            return r

    def shortlist(self, text):
        key = scenario(text)
        if not key or not self.live:
            return None
        try:
            if key in self.recent:
                return self.recent[key]
            r = self.lookup([list(BRIEFS).index(key)])
            source = {
                "Mistral Large 3 · session cache": "AWS · Mistral Large 3 cached shortlist",
                "Mistral Large 3 · live Bedrock": "AWS · Mistral Large 3 live shortlist",
                "Mistral Large 3 · Bedrock trial replay": "AWS · Mistral trial replay",
            }[r["source"]]
            pairs = tuple((p["shape"], p["color"]) for p in r["ideas"])
            mood = next(k for k, v in MOODS.items() if v == r["mood"])
            if len(pairs) == len(set(pairs)) == 3 and set(pairs) <= set(
                options(self.db).values()
            ):
                self.recent[key] = Ranking(
                    pairs,
                    mood,
                    "Mac cache · " + source.replace("live shortlist", "shortlist"),
                )
                return Ranking(pairs, mood, source)
        except Exception:
            pass
        return None

    def execute(self, packet):
        result = super().execute(packet)
        result["online"] = self.live
        c = self.get(result["session"])
        if (
            self.live
            and packet["op"] in ("turn", "verify")
            and result["status"] == "ready"
            and not (c.s.sold or c.s.delays)
        ):
            q = result["quote"]
            try:
                codes = cart_codes(dict(c.s.req), q)
                if codes:
                    remote = self.lookup(codes, True)
                    result["crosscheck"] = (
                        "matched"
                        if remote.get("status") == "ready"
                        and same(q, remote.get("quote"))
                        else "different"
                    )
            except Exception:
                result["crosscheck"] = "unavailable"
        return result


class Local(Handler):
    def do_GET(self):
        if self.path == "/healthz" and self.valid():
            app = self.server.app
            return self.reply(
                dict(
                    synthetic=True,
                    revision="5.1",
                    online=app.live,
                    gemma=app.gemma,
                    asr=app.provider.status,
                    sample="/sample/2" in app.sample,
                )
            )
        super().do_GET()


def warm(app):
    app.provider.load()
    PHRASES["retro"] = "I want a retro look for my oval face."
    for key, text in REPLIES.items():
        PHRASES["reply_" + key] = text
        app.sample["/sample/voice-" + key] = fixture("reply_" + key)
    for i, k in enumerate(("retro", "size", "route")):
        app.sample["/sample/" + str(i)] = fixture(k)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=4201)
    parser.add_argument("--r5-window", action="store_true")
    args = parser.parse_args()
    with BoundedServer(("127.0.0.1", args.port), Local) as server:
        server.host = "127.0.0.1:" + str(args.port)
        server.app = Companion(WhisperBase(), installed(), args.r5_window)
        Thread(target=warm, args=(server.app,), daemon=True).start()
        print("This Mac only · http://" + server.host, flush=True)
        server.serve_forever()
