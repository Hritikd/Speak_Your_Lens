"""Regression journeys from feedback, re-created using only fictional inventory."""

import unittest
from unittest.mock import patch

from cloud import DB, api
from companion import UNTIL, Companion, cart_codes
from local_asr import trusted_transcript
from planner import key
from preview import Memory
from public_codes import CLAUSES
from speech_guard import Unclear
from stylist import Conversation


class Recovery(unittest.TestCase):
    def setUp(self):
        self.c = Conversation(DB, False)

    def act(self, op, value=None):
        self.c.act(op, dict(value=value))
        return self.c.view()

    def say(self, t, voice=True):
        self.c.act("turn", dict(text=t, voice=voice))
        return self.c.view()

    def test_black(self):
        for words in [
            "A stylish black frame with good lenses for an oval face",
            "Smart black frames with decent lenses for my oval face",
            "For my oval face, can we try sleek black glasses with quality lenses?",
        ]:
            self.c.clear()
            r = self.say(words)
            self.assertEqual(
                (r["face"], r["requirements"], r["question"]),
                ("Oval", {"color": "Black"}, "lens"),
            )
            self.assertTrue(all(q["color"] == "Black" for q in r["ideas"]))
            self.assertEqual(len(r["ideas"]), 3)

    def test_size_context(self):
        for phrase in (
            "I run a small gallery and want a little lift at the outer edges",
            "I have a large oval face",
            "I need a bold look for a wide audience",
            "My face is on the generous side",
        ):
            self.assertNotIn("size", self.say(phrase, False)["requirements"])

    def test_panel(self):
        self.say("I have an oval face")
        r = self.say("Wide, clear lenses, Mumbai by Friday, under thousand rupees")
        self.assertEqual(r["requirements"]["budget"], "Under ₹1,000")
        for x in ["Yes, check the panel.", "Yes, check the valve.", "Yes."]:
            p = self.say(x)
            self.assertEqual(p["status"], "review")
            self.assertEqual(p["requirements"], r["requirements"])
            self.assertNotIn("quote", p)
        q = self.say("Yes, check the pair.")["quote"]
        self.assertEqual(q["destination"], "Mumbai")
        self.assertEqual(q["total"], 65000)
        self.assertEqual(self.say("Yes, hold it.")["status"], "paused")
        self.assertFalse(self.c.s.store.holds)

    def test_lenses(self):
        self.say("Medium")
        r = self.say(
            "What's the difference between clear, blue cut, and single vision?"
        )
        self.assertEqual(r["question"], "lens_help")
        self.assertEqual(r["requirements"], {"size": "Medium"})
        self.assertIn("₹599", r["detail"])
        self.assertEqual(self.say("Single vision")["status"], "paused")
        self.assertRaises(ValueError, self.act, "verify")
        self.assertEqual(
            self.say("Clear lenses instead")["requirements"],
            {"lens": "Clear", "size": "Medium"},
        )
        self.assertFalse(self.c.s.verified)

    def test_first_pair(self):
        self.say("A quiet look for the boardroom", False)
        self.say("Help with size")
        r = self.say("I don't have a pair to measure. How do I find my size?")
        self.assertEqual(r["question"], "size_help")
        self.assertNotIn("size", r["requirements"])
        self.assertTrue(r["ideas"])
        self.say("Continue without size")
        r = self.say("Clear lenses Pune by Friday under ₹1800")
        self.assertEqual(r["question"], "size")
        self.assertRaises(ValueError, self.act, "verify")
        self.assertEqual(self.say("Wide")["status"], "review")
        self.assertEqual(self.say("Check it.")["quote"]["total"], 65000)

    def test_misheard(self):
        for mis in ["boot cut lenses", "blue card", "blue cart"]:
            self.c.clear()
            self.say("Wide clear lenses Pune by Friday under ₹1,800")
            r = self.say(mis)
            self.assertEqual(r["question"], "heard_lens")
            self.assertNotIn("lens", r["requirements"])
            self.assertRaises(ValueError, self.act, "verify")
            self.say("Blue cut lenses")
            self.assertEqual(self.act("verify")["quote"]["total"], 104900)

    def test_released_and_expired(self):
        for event in ("release", "expire"):
            self.c.clear()
            self.say("Oval face wide clear lenses Pune by Friday under ₹1800")
            orig = self.act("verify")["quote"]
            moved = self.act("sold")["quote"]
            self.assertEqual((moved["id"], moved["hub"]), (orig["id"], "Mumbai"))
            self.act("hold")
            if event == "release":
                r = self.act("release")
            else:
                self.c.s.store.holds[self.c.s.owner]["until"] = 0
                self.c.s.held()
                r = self.c.view()
            self.assertEqual(key(r["quote"]), key(moved))
            self.assertIn(event, r["reply"].lower())
            self.assertFalse(self.c.s.store.holds)

    def proposal(self):
        self.say("Oval face wide clear lenses Pune by 25 Dec under ₹650")
        self.assertEqual(self.act("verify")["status"], "none")
        self.act("relax", 0)
        self.act("select", "practice-37")
        for op, hub, day in [("delay", "Mumbai", 23), ("sold", "Pune", 25)]:
            q = self.act(op)["quote"]
            self.assertEqual((q["shape"], q["hub"], q["total"]), ("Round", hub, 65000))
            self.assertIn(str(day), q["arrival"])
        p = self.act("sold")
        self.assertEqual(p["status"], "proposed")
        self.assertEqual(p["proposal"]["shape"], "Rectangle")
        self.assertNotIn("quote", p)
        self.assertRaises(ValueError, self.act, "hold")
        self.assertFalse(self.c.s.store.holds)

    def test_same_style_three_hubs(self):
        self.say("Black round frames, wide, clear lenses, Pune by Friday under ₹1800")
        for op, hub, price, eta in [
            ("verify", "Pune", 65000, 2),
            ("sold", "Mumbai", 65000, 4),
            ("sold", "Bengaluru", 79900, 6),
        ]:
            q = self.act(op)["quote"]
            self.assertEqual(
                (q["name"], q["hub"], q["total"], q["eta"]),
                ("Orbit No. 37", hub, price, eta),
            )
        self.assertEqual(q["shipping"], 14900)
        p = self.act("sold")
        self.assertEqual(p["status"], "proposed")
        self.assertNotIn("quote", p)
        alt = p["proposal"]
        self.assertEqual(
            (alt["name"], alt["total"], alt["hub"], alt["eta"]),
            ("Orbit No. 97", 85000, "Pune", 2),
        )
        self.assertEqual((alt["total"] - q["total"], alt["eta"] - q["eta"]), (5100, -4))
        self.assertEqual(alt["shipping"], 0)
        for k in ("shape", "color", "size", "width", "lens", "destination"):
            self.assertEqual(q[k], alt[k])
        self.assertRaises(ValueError, self.act, "hold")
        self.assertFalse(self.c.s.store.holds)
        self.assertEqual(self.act("accept")["quote"]["id"], alt["id"])
        self.assertFalse(self.c.s.store.holds)
        self.assertEqual(self.act("hold")["status"], "held")
        self.assertEqual(self.act("release")["quote"]["id"], alt["id"])

    def test_no_switch_above_strict_limit(self):
        self.say("Black round frames wide clear lenses Pune by Friday under ₹850")
        self.act("verify")
        for _ in range(3):
            r = self.act("sold")
        self.assertEqual(r["status"], "none")
        self.assertNotIn("proposal", r)
        self.assertRaises(ValueError, self.act, "accept")
        self.assertFalse(self.c.s.store.holds)

    def test_limit_is_not_switch(self):
        for route in ("button", "typed", "undo"):
            self.c.clear()
            self.say("Black round frames wide clear lenses Pune by Friday under ₹850")
            self.act("verify")
            for _ in range(3):
                result = self.act("sold")
            self.assertEqual(result["status"], "none")
            if route == "button":
                result = self.act("relax", 0)
            else:
                if route == "undo":
                    self.say("Blue cut lenses")
                    self.act("undo")
                self.say("Allow up to ₹850")
                result = self.act("verify")
            self.assertEqual(result["status"], "proposed")
            self.assertNotIn("quote", result)
            self.assertEqual(result["previous"]["name"], "Orbit No. 37")
            self.assertEqual(result["proposal"]["name"], "Orbit No. 97")
            self.assertEqual(result["proposal"]["total"], 85000)
            self.assertRaises(ValueError, self.act, "hold")
            self.assertEqual(self.act("accept")["status"], "ready")
            self.assertFalse(self.c.s.store.holds)

    def test_lens_contrast(self):
        for voice in (False, True):
            self.c.clear()
            old = self.say("Oval face wide blue cut lenses Pune by Friday under ₹1800")
            s = self.say("No, I want clear lenses instead, not blue cut.", voice)
            self.assertEqual(s["requirements"], dict(old["requirements"], lens="Clear"))
            self.assertEqual((s["face"], s["status"], s["changes"]), ("Oval", "review", ["Blue cut → Clear"]))
            self.assertNotIn("quote", s)
            for phrase in ("Clear lenses not clear", "Clear lenses not blue cut and not black"):
                self.assertEqual(self.say(phrase)["status"], "paused")
                self.assertRaises(ValueError, self.act, "verify")

    def test_explicit_switch(self):
        self.proposal()
        self.assertEqual(self.act("accept")["quote"]["shape"], "Rectangle")
        self.assertFalse(self.c.s.store.holds)
        self.assertEqual(self.act("hold")["status"], "held")
        self.assertEqual(self.act("release")["status"], "ready")

    def test_correct(self):
        for t in [
            "I only want round frames, not rectangle.",
            "Round instead of rectangular frames",
            "Stick to circular frames, not rectangles.",
            "Round frames rather than square",
        ]:
            self.c.clear()
            self.proposal()
            r = self.say(t)
            self.assertEqual(
                r["requirements"],
                dict(
                    size="Wide",
                    shape="Round",
                    lens="Clear",
                    budget="Up to ₹650",
                    city="Pune",
                    deadline="By 25 Dec",
                ),
            )
            change = self.act("verify")
            self.assertEqual(change["status"], "proposed")
            self.assertRaises(ValueError, self.act, "hold")
            q = self.act("accept")["quote"]
            self.assertEqual((q["shape"], q["total"]), ("Round", 65000))
            self.assertNotIn(key(q), self.c.s.sold)
            self.assertFalse(self.c.s.store.holds)

    def test_negative(self):
        for t in [
            "not rectangle",
            "avoid round",
            "round not round",
            "no black",
            "I want round frames not rectangle or square",
            "round frames instead of round",
            "a -2.00 prescription",
            "check the pair and buy now",
        ]:
            self.c.clear()
            self.say("Wide clear lenses Pune by Friday up to ₹650")
            r = self.say(t, False)
            self.assertEqual(r["status"], "paused", t)
            self.assertRaises(ValueError, self.act, "verify")

    def test_priciest(self):
        r = self.say("Can you get me the best and most expensive top 5 glasses?")
        self.assertEqual(len(r["ideas"]), 5)
        self.assertEqual({q["price"] for q in r["ideas"]}, {115000})
        self.say("Wide clear lenses Pune by Friday under ₹1,150")
        self.assertEqual(self.act("verify")["quote"]["price"], 85000)

    def test_private_recovery(self):
        for text, draft in [
            ("A black frame with good lenses", True),
            ("Subscribe to my channel", False),
            (
                "A conversation about spectacles, eyeglasses, frame size, lenses, delivery and prices in rupees.",
                False,
            ),
        ]:
            with self.assertRaises(Unclear) as caught:
                trusted_transcript(
                    dict(
                        text=text,
                        segments=[
                            dict(
                                avg_logprob=-0.84,
                                no_speech_prob=0.08,
                                compression_ratio=1.3,
                            )
                        ],
                    )
                )
            self.assertEqual(bool(caught.exception.draft), draft)
            self.assertNotIn(text, str(caught.exception))

    def test_egress(self):
        app = Companion(None, False, True)
        with (
            patch("time.time", return_value=UNTIL - 60),
            patch.object(app, "lookup", side_effect=TimeoutError) as call,
        ):
            s = app.execute({"op": "begin"})

            def run(s, op, **kw):
                return app.execute(
                    dict(op=op, session=s["session"], version=s["version"], **kw)
                )

            s = run(
                s,
                "turn",
                voice=True,
                text="A stylish black frame with good lenses for an oval face",
            )
            self.assertFalse(call.called)
            s = run(
                s,
                "turn",
                voice=True,
                text="Wide, clear lenses, Mumbai by Friday, under thousand rupees",
            )
            s = run(s, "verify")
            codes = call.call_args.args[0]
            self.assertTrue(all(type(x) == int and x >= 8 for x in codes))
            self.assertEqual(s["crosscheck"], "unavailable")
            self.assertEqual(s["quote"]["total"], 65000)
            self.assertIsNone(cart_codes({"pin": "n/a"}, s["quote"]))

    def test_public(self):
        table = Memory()

        def action(op, *clauses, **more):
            data = dict(op=op, **more)
            if op != "begin":
                data.update(session=p["session"], version=p["version"])
            if clauses:
                data.update(codes=[CLAUSES.index(x) for x in clauses], voice=True)
            return api(data, table, 100)

        p = action("begin")
        p = action("turn", "Black", "Good lenses", "Oval face")
        self.assertEqual(p["question"], "lens")
        p = action("turn", "My first pair")
        p = action("turn", "Continue without size")
        p = action("turn", "Wide", "Clear lenses", "Pune", "By Friday", "Under ₹650")
        p = action("turn", "Check the pair")
        self.assertEqual(p["status"], "none")
        p = action("relax", value=0)
        p = action("select", value="practice-37")
        for op in ["delay", "sold", "sold"]:
            p = action(op)
        self.assertEqual(p["status"], "proposed")
        self.assertRaises(ValueError, action, "hold")
        p = action("accept")
        p = action("hold")
        self.assertEqual(action("release")["quote"]["id"], p["quote"]["id"])
