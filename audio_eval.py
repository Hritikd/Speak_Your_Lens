"""In-memory, invented speech only. Use against the isolated local shop, no user audio."""

import json
import math
import time
from http.client import HTTPConnection

from fictional import PHRASES, fixture


def call(route, data, **headers):
    c = HTTPConnection("127.0.0.1", 4203, timeout=30)
    h = {
        "Origin": "http://127.0.0.1:4203",
        "Content-Type": "application/json",
        **headers,
    }
    start = time.perf_counter()
    c.request("POST", route, data if isinstance(data, bytes) else json.dumps(data), h)
    r = c.getresponse()
    result = json.loads(r.read())
    c.close()
    return r.status, result, round((time.perf_counter() - start) * 1000)


def run():
    times = []
    totals = []
    # Gold labels concern semantic outcome rather than exact punctuation or spelling.
    wants = {
        "face": ("Oval", {}),
        "frame": ("", {"shape": "Oval"}),
        "piece": ("ambiguous", {}),
        "both": ("Oval", {"shape": "Rectangle", "color": "Black"}),
        "size": ("", {"size": "Wide", "lens": "Blue cut"}),
        "route": (
            "",
            {"city": "Pune", "deadline": "By 25 Dec", "budget": "Under ₹1,800"},
        ),
        "correct": ("", {"city": "Mumbai", "deadline": "By 24 Dec"}),
        "strict": ("", {"budget": "Under ₹650"}),
        "inclusive": ("", {"budget": "Up to ₹650"}),
        "hindi": (
            "",
            {
                "color": "Black",
                "shape": "Square",
                "size": "Medium",
                "lens": "Clear",
                "city": "Mumbai",
                "deadline": "By 25 Dec",
                "budget": "Under ₹2,000",
            },
        ),
        "mixed": (
            "",
            {
                "color": "Black",
                "shape": "Rectangle",
                "size": "Wide",
                "lens": "Blue cut",
                "city": "Pune",
                "deadline": "By 25 Dec",
                "budget": "Under ₹2,000",
            },
        ),
        "correctface": ("Oval", {}),
        "city": ("", {"city": "Pune", "deadline": "By 25 Dec"}),
        "short": ("", {"size": "Medium"}),
        "brief": ("Oval", {}),
    }
    rejected = passed = 0
    for k in [*PHRASES, "silence", "steady"]:
        pcm = (
            (b"\x00\x00" if k == "silence" else b"\x10\x10") * 32000
            if k in ("silence", "steady")
            else fixture(k)
        )
        _, s, _ = call("/api", {"op": "begin"})
        code, t, ms = call(
            "/speech",
            pcm,
            **{
                "X-Session": s["session"],
                "X-Version": s["version"],
                "Content-Type": "application/octet-stream",
                "X-Language": "hi" if k == "hindi" else "en",
            },
        )
        q = {}
        if code == 200:
            times.append(t["decodeMs"])
            code, q, t2 = call(
                "/api",
                dict(
                    op="turn",
                    voice=True,
                    text=t["text"],
                    session=s["session"],
                    version=s["version"],
                ),
            )
            if code == 200:
                totals.append(ms + t2)
        if k in wants:
            face, req = wants[k]
            ok = (
                code == 200
                and q["requirements"] == req
                and (
                    q["face"] == face
                    if face != "ambiguous"
                    else q["question"] == "ambiguous"
                )
                and q["status"] != "paused"
            )
            passed += ok
        else:
            ok = code == 422
            rejected += ok
        print(
            k,
            code,
            "PASS" if ok else "MISS",
            t.get("decodeMs", "-"),
            ms,
            q.get("requirements") if not ok else "",
            flush=True,
        )
    print(
        "matched",
        passed,
        len(wants),
        "rejected",
        rejected,
        len(PHRASES) + 2 - len(wants),
    )
    for label, t in [
        ("decode", times),
        ("HTTP PCM through draft excluding endpoint wait, TTS and async rank", totals),
    ]:
        print(
            label,
            len(t),
            [sorted(t)[math.ceil(len(t) * p) - 1] for p in [0.5, 0.95]] if t else [],
            "ms",
        )


if __name__ == "__main__":
    run()
