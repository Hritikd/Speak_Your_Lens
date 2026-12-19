import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import Mock

from bedrock import call, grounded, payload, unwrap
from cloud import DB, Conflict, api, dispatch, lookup
from evidence import ROWS, replay
from local_asr import Unclear, check_audio, trusted_transcript
from preview import DOMAIN, Memory
from public_codes import BRIEFS, CLAUSES, decode
from studio import Changed, Shop
from style_eval import CASES
from stylist import Conversation

FULL = "Black rectangle frames wide with blue cut lenses for Pune by Friday. Please don't exceed ₹1,049 total."


class Local(unittest.TestCase):
    def setUp(self):
        self.c = Conversation(DB, False)

    def turn(self, t, voice=False):
        self.c.act("turn", dict(text=t, voice=voice))
        return self.c.view()

    def check(self, cap=104900):
        self.assertEqual(self.c.view()["status"], "review")
        self.c.act("verify", {})
        p = self.c.view()
        self.assertEqual(p["status"], "ready")
        q = p["quote"]
        self.assertGreater(q["stock"], 0)
        self.assertLessEqual(q["total"], cap)
        self.assertGreaterEqual(q["slack"], 0)
        self.assertEqual(
            q["total"], q["price"] + q["fee"] - q["discount"] + q["shipping"]
        )
        return q

    def test_face(self):
        for text in [
            "An oval face",
            "Oval-shaped face",
            "my face is oval",
            "glasses to suit my large oval face",
            "I have a wide oval face",
            "my oval face",
            "For my oval face, please",
        ]:
            with self.subTest(text=text):
                r = self.turn(text)
                self.assertEqual(r["face"], "Oval")
                self.assertNotIn("size", r["requirements"])
                self.assertNotIn("shape", r["requirements"])
                self.assertEqual(len(r["ideas"]), 3)

    def test_frame(self):
        self.assertEqual(self.turn("Oval frames")["question"], "unsupported")
        self.assertNotIn("shape", self.turn("No, I meant oval face")["requirements"])
        self.assertEqual(
            self.turn("Round frames for my oval face")["requirements"]["shape"], "Round"
        )

    def test_piece(self):
        r = self.turn("I have an oval piece.", True)
        self.assertEqual(r["question"], "ambiguous")
        self.assertFalse(r["requirements"])
        self.assertEqual(self.turn("my face", True)["face"], "Oval")

    def test_voice_cart(self):
        self.turn("I'm looking for glasses that suit my oval face.", True)
        self.turn("Wide, with blue cut lenses please.", True)
        r = self.turn("Pune by Friday, under eighteen hundred rupees.", True)
        self.assertTrue(r["voiceDraft"])
        self.assertNotIn("quote", r)
        self.assertRaises(ValueError, self.c.act, "hold", {})
        r = self.turn("Actually, make that Mumbai before Friday.", True)
        self.assertEqual(
            r["requirements"],
            dict(
                size="Wide",
                lens="Blue cut",
                city="Mumbai",
                budget="Under ₹1,800",
                deadline="By 24 Dec",
            ),
        )
        self.assertEqual(self.check(179999)["destination"], "Mumbai")

    def test_inclusive(self):
        for prefix in ["don't", "do not"]:
            self.c.clear()
            self.turn(FULL.replace("don't", prefix))
            q = self.check()
            self.assertEqual(
                (q["total"], q["discount"], q["size"], q["hub"]),
                (104900, 10000, "Wide", "Pune"),
            )
            self.c.act("sold", {})
            second = self.c.view()["quote"]
            self.assertEqual(
                (second["total"], second["hub"], second["destination"]),
                (104900, "Mumbai", "Pune"),
            )
            self.assertFalse(self.c.s.store.holds)
            self.c.act("hold", {})
            self.assertEqual(self.c.view()["status"], "held")
            self.c.act("release", {})
            self.assertFalse(self.c.s.store.holds)

    def test_strict(self):
        for t, cap in [
            (FULL.replace("1,049", "1,048"), 104900),
            ("Wide clear lenses black rectangle Pune by Friday under ₹650", 65000),
        ]:
            self.c.clear()
            self.turn(t)
            self.c.act("verify", {})
            r = self.c.view()
            self.assertEqual(r["status"], "none")
            self.assertNotIn("quote", r)
            self.assertRaises(ValueError, self.c.act, "hold", {})
            self.assertEqual(r["relax"][0]["value"], cap)
            self.c.act("relax", {"value": 0})
            self.assertEqual(self.c.view()["quote"]["total"], cap)

    def test_no_stale(self):
        self.turn(FULL.replace("1,049", "1,048"))
        r = self.turn(
            "Black rectangle frames, wide, but not blue-cut lenses. For Pune by Friday, under ₹2,000 total"
        )
        self.assertEqual(r["question"], "no_blue")
        self.assertNotIn("lens", r["requirements"])
        self.assertRaises(ValueError, self.c.act, "verify", {})
        r = self.turn("Clear lenses, please.")
        self.assertEqual(r["requirements"]["budget"], "Under ₹2,000")
        self.assertEqual(self.check()["lens"], "Clear")

    def test_block(self):
        for t in [
            "With -2.00 prescription",
            "Charcoal frames",
            "Single vision",
            "not square",
            "buy now",
            "no black",
            "Pune or Mumbai",
            "delay until after Friday",
        ]:
            self.c.clear()
            self.turn(FULL)
            self.turn(t)
            self.assertRaises(ValueError, self.c.act, "verify", {})

    def test_echo(self):
        self.turn(FULL)
        before = self.c.view()
        for x in [
            "A conversation about spectacles, eyeglasses, frame size, lenses, delivery and prices in rupees.",
            "The train from Mumbai is due on Friday.",
            "Thanks for watching",
            "The kitchen window is broken",
        ]:
            self.assertRaises(Unclear, self.turn, x, True)
            self.assertEqual(self.c.view(), before)
        for b in [bytes(64000), b"\x20\x20" * 32000]:
            self.assertRaises(Unclear, check_audio, b, "en")
        self.assertRaises(
            Unclear,
            trusted_transcript,
            dict(
                text="Pune",
                segments=[
                    dict(avg_logprob=-0.89, no_speech_prob=0.01, compression_ratio=1.0)
                ],
            ),
        )

    def test_stale(self):
        s = Shop(None)
        r = s.execute({"op": "begin"})
        p = dict(
            op="turn",
            session=r["session"],
            version=r["version"],
            voice=False,
            text=FULL,
        )
        s.execute(p)
        self.assertRaises(Changed, s.execute, p)

    def test_edit(self):
        self.turn("Pune before Friday under 1800")
        self.turn("Oval frames")
        self.c.act("edit", dict(text="Oval face"))
        r = self.c.view()
        self.assertEqual(r["face"], "Oval")
        self.assertEqual(
            r["requirements"],
            dict(city="Pune", deadline="By 24 Dec", budget="Under ₹1,800"),
        )

    def test_actual_replay(self):
        matches = 0
        for _name, text, gold in CASES:
            self.c.clear()
            r = self.turn(text)
            self.assertIn("replay", r["source"])
            matches += r["ideas"][0]["shape"] in gold
            self.assertEqual(r["requirements"], {})
            self.turn(FULL)
            self.assertEqual(self.check()["color"], "Black")
        self.assertEqual(matches, 7)


class Cloud(unittest.TestCase):
    def setUp(self):
        self.table = Memory()
        self.now = 1700000000

    def do(self, p, op, *clauses, **opt):
        d = dict(op=op, session=p["session"], version=p["version"], **opt)
        if clauses:
            d.update(voice=False, codes=[CLAUSES.index(x) for x in clauses])
        return api(d, self.table, self.now)

    def begin(self):
        return api({"op": "begin"}, self.table, self.now)

    def test_independent(self):
        barrier = Barrier(12)

        def journey(i):
            p = self.do(self.begin(), "turn", BRIEFS["Board"], "Oval face")
            self.assertIn("replay", p["source"])
            p = self.do(
                p, "turn", "Wide", "Blue cut lenses", "Black", "Rectangle frames"
            )
            p = self.do(p, "turn", "Pune", "By Friday", "Up to ₹1049")
            self.assertEqual(p["status"], "review")
            p = self.do(p, "verify")
            barrier.wait(timeout=5)
            if i % 2:
                p = self.do(p, "sold")
            h = self.do(p, "hold")
            self.assertEqual(h["status"], "held")
            self.assertEqual(h["quote"]["total"], 104900)
            self.assertEqual(h["quote"]["hub"], "Mumbai" if i % 2 else "Pune")
            self.assertRaises(Conflict, self.do, p, "hold")
            return h

        with ThreadPoolExecutor(12) as pool:
            held = list(pool.map(journey, range(12)))
        self.assertEqual(len(set(p["session"] for p in held)), 12)
        self.assertEqual(self.do(held[0], "release")["status"], "ready")
        self.assertEqual(self.do(held[1], "sync")["status"], "held")
        self.now += 301
        self.assertEqual(self.do(held[1], "sync")["status"], "ready")
        self.now += 1800
        self.assertRaises(Conflict, self.do, held[1], "sync")

    def test_private(self):
        for codes in [[], [True], [1000], [-1], ["voice"], [1, 2], [0] * 20]:
            self.assertRaises(
                ValueError,
                decode,
                dict(op="turn", voice=True, codes=codes, session="s", version="v"),
            )
        self.assertRaises(
            ValueError,
            decode,
            dict(op="turn", voice=False, text="untrusted", session="s", version="v"),
        )
        e = dict(
            requestContext=dict(domainName=DOMAIN, http=dict(method="POST")),
            rawPath="/api",
            headers={
                "host": DOMAIN,
                "origin": "https://" + DOMAIN,
                "content-type": "application/json",
            },
            body='{"op":"begin"}',
        )
        self.assertEqual(dispatch(e, self.table, 50, 50)["statusCode"], 410)
        self.assertEqual(dispatch(e, self.table, 49, 50)["statusCode"], 200)
        self.assertEqual(
            dispatch(dict(e, rawPath="/speech"), self.table, 49, 50)["statusCode"], 404
        )
        e["headers"]["origin"] = "https://elsewhere.example"
        self.assertEqual(dispatch(e, self.table, 49, 50)["statusCode"], 403)

    def test_bounded(self):
        saved = replay()
        fake = Mock(side_effect=lambda k: dict(ranking=saved[k]))
        with ThreadPoolExecutor(12) as pool:
            list(
                pool.map(lambda k: lookup(self.table, k, True, fake), list(BRIEFS) * 10)
            )
        self.assertEqual(fake.call_count, 8)
        self.table2 = Memory()
        backup = Mock(side_effect=TimeoutError)
        for _ in range(3):
            self.assertIn("replay", lookup(self.table2, "Board", True, backup).source)
        self.assertEqual(backup.call_count, 1)

    def test_response(self):
        client = Mock()
        for name, _ms, a, b, r in ROWS:
            client.converse.return_value = dict(
                stopReason="end_turn",
                usage={"inputTokens": a, "outputTokens": b},
                output={
                    "message": {
                        "content": [{"text": "```json\n" + json.dumps(r) + "\n```"}]
                    }
                },
            )
            got = call(name, client)
            self.assertEqual(got["ranking"], r)
            client.converse.assert_called_with(**payload(name))
            self.assertTrue(grounded(DB, r, "test").pairs)
        for raw in [
            '{"ids":["0","1","1"],"mood":"soft"}',
            '{"ids":["0","1","99"],"mood":"soft"}',
            '{"mood":"soft","mood":"soft","ids":["1","2","3"]}',
            '{"ids":["0","1","2"],"mood":"soft","price":1}',
            "```json\n{}\n``` pay now",
        ]:
            self.assertRaises(ValueError, unwrap, raw)
