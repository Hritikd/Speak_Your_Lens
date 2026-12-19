"""Read, plan and reserve. Prices are integer paise. All operations except catalog lookup are simulated."""

from collections import Counter
from dataclasses import asdict
from secrets import token_hex
from threading import RLock
from time import monotonic
from zlib import crc32

from fixtures import SIZES
from intent import LENSES, REQUIRED, day, money, public

HUBS = ("Pune", "Mumbai", "Bengaluru")
# Standard transit days by source, before lens work. Express saves one day, minimum one.
TRANSIT = {
    "Pune": (1, 3, 6),
    "Mumbai": (3, 1, 5),
    "Bengaluru": (5, 4, 1),
    "Chennai": (5, 6, 2),
    "Delhi": (4, 3, 6),
    "Gurugram": (5, 3, 6),
    "Hyderabad": (3, 4, 2),
    "Kolkata": (5, 5, 4),
    "Jaipur": (4, 3, 6),
    "Noida": (4, 3, 5),
    "Ahmedabad": (3, 2, 5),
}
ATTRS = ("color", "shape", "size", "brand", "rim", "material", "width")
HOLD_SECONDS = 300


def key(q):
    return (q["id"], q["hub"])


def same(a, b):
    return (
        a
        and b
        and all(
            a[k] == b[k]
            for k in (
                "id",
                "name",
                "brand",
                "kind",
                "color",
                "material",
                "shape",
                "width",
                "size",
                "rim",
                "hub",
                "service",
                "eta",
                "total",
                "discount",
                "lens",
                "destination",
                "fee",
                "shipping",
                "price",
            )
        )
    )


class Store:
    """One process. Inventory holds shared across tabs. Failure injections scoped to a demo."""

    def __init__(self, db, clock=monotonic, levels=None):
        self.db, self.clock, self.levels = db, clock, levels
        self.holds, self.lock = {}, RLock()

    def sweep(self):
        for owner, hold in list(self.holds.items()):
            if hold["until"] <= self.clock():
                self.holds.pop(owner)

    def stock(self, session, sku, hub, reserved):
        if (sku, hub) in session.sold:
            return 0
        if self.levels is not None:
            qty = self.levels.get((sku, hub), 0)
        else:
            qty = int(crc32((sku + str(HUBS.index(hub))).encode()) % 5 != 4)
        return max(0, qty - reserved[sku, hub])

    def plan(self, session, req, preferred=None):
        missing = next((k for k in REQUIRED if req.get(k) is None), None)
        if missing:
            return dict(status="clarify", message=REQUIRED[missing], field=missing)
        if req["lens"].startswith("Single") and not session.verified:
            return dict(
                status="escalate",
                message="Single vision requires an optician-verified prescription. Use the verified demo profile to test this path.",
                field="rx",
            )
        self.sweep()
        attrs = {k: req[k] for k in ATTRS if req.get(k)}
        attrs["kind"] = "sunglasses" if req["lens"] == "Sun" else "eyeframe"
        products = self.db.shortlist(tuple(sorted(attrs.items())))
        reserved = Counter(key(h["quote"]) for h in self.holds.values())
        fee, lab = LENSES[req["lens"]]
        # A synthetic bundle, shown as its own line to avoid double counting catalog discounts.
        discount = 10000 if "blue cut" in req["lens"].lower() else 0
        cap = req["budget"] - int(req["strict"])
        due = req["deadline"] - session.buffer
        counts = dict(
            matched=len(products), routes=0, unavailable=0, late=0, expensive=0, valid=0
        )
        passing, trace = {}, []
        next_total, next_day = None, None
        for p in products:
            if p.size not in SIZES:
                continue
            for i, hub in enumerate(HUBS):
                stock = self.stock(session, p.id, hub, reserved)
                for express in (0, 1):
                    counts["routes"] += 1
                    ship = 14900 * express
                    delta = session.delays.get(hub, 0)
                    transit = max(1, TRANSIT[req["city"]][i] - express)
                    eta = lab + transit + delta
                    amount = p.price + fee - discount + ship
                    reason = None
                    if not stock:
                        reason = "unavailable"
                    elif eta > due:
                        reason = "late"
                        if amount <= cap:
                            next_day = min(next_day or 99, eta + session.buffer)
                    elif amount > cap:
                        reason = "expensive"
                        next_total = min(next_total or amount, amount)
                    if reason:
                        counts[reason] += 1
                        if len(trace) < 12 and self.db.source == "Synthetic fixtures":
                            trace.append(
                                dict(
                                    sku=p.name,
                                    hub=hub,
                                    service="Express" if express else "Standard",
                                    reason=reason,
                                    arrival=day(eta),
                                    amount=money(amount),
                                )
                            )
                        continue
                    counts["valid"] += 1
                    rank = (
                        (eta, amount) if req.get("sort") == "Speed" else (amount, eta)
                    )
                    score = (
                        preferred is not None and preferred != p.id,
                        -p.price if req.get("sort") == "Premium" else 0,
                        session.ranking.rank(p)
                        if getattr(session, "ranking", None) and not req.get("sort")
                        else 0,
                        *rank,
                        p.rim != "Full Rim",
                        p.id,
                        i,
                        express,
                    )
                    if p.id in passing and score >= passing[p.id][0]:
                        continue
                    frame = asdict(p)
                    frame["image"], frame["side"] = (
                        p.image in self.db.offline_views,
                        p.side in self.db.offline_views,
                    )
                    q = dict(
                        **frame,
                        hub=hub,
                        stock=stock,
                        service="Express" if express else "Standard",
                        eta=eta,
                        arrival=day(eta),
                        total=amount,
                        fee=fee,
                        lab=lab,
                        delay=delta,
                        transit=transit,
                        shipping=ship,
                        discount=discount,
                        lens=req["lens"],
                        destination=req.get("pin", req["city"]),
                        slack=req["deadline"] - eta,
                    )
                    passing[p.id] = (score, q)
        details = dict(counts=counts, trace=trace, choices=len(passing))
        if passing:
            options = [q for _, q in sorted(passing.values())]
            different = []
            seen = {(options[0]["shape"], options[0]["color"])}
            for other in options[1:]:
                variant = (other["shape"], other["color"])
                if variant not in seen:
                    seen.add(variant)
                    different.append(other)
            return dict(
                status="ready", quote=options[0], options=different[:6], **details
            )
        changes = []
        if next_total:
            changes.append(
                dict(
                    field="budget",
                    value=next_total,
                    title="Allow up to " + money(next_total),
                )
            )
        if next_day and next_day <= 12:
            changes.append(
                dict(
                    field="deadline",
                    value=next_day,
                    title="Allow delivery by " + day(next_day),
                )
            )
        msg = (
            "No matching product with all those attributes."
            if not products
            else "No in-stock route meets every limit."
        )
        return dict(status="none", message=msg, relax=changes, **details)


class Session:
    def __init__(self, store):
        self.store, self.owner = store, token_hex(16)
        self.reset()

    def reset(self):
        self.store.holds.pop(self.owner, None)
        self.sold, self.delays, self.log, self.req = set(), {}, [], {}
        self.last, self.buffer, self.verified = {}, 0, False
        self.pending = None
        self.version = token_hex(10)

    def record(self, action, detail):
        self.log = (self.log + [dict(action=action, detail=detail)])[-15:]

    def result(self, result):
        self.version = token_hex(10)
        self.last = result
        return self.view()

    def handoff(self):
        status = self.last.get("status")
        if status not in ("escalate", "blocked", "none", "unparsed", "clarify"):
            return None
        owner, reason, action = {
            "escalate": (
                "Optician",
                "clinical_review",
                "Check suitability outside this tool. Never infer a power or axis.",
            ),
            "blocked": (
                "Shopper",
                "outside_authority",
                "Request comparison only. Checkout is unavailable.",
            ),
            "none": (
                "Store associate",
                "no_feasible_quote",
                "Confirm stock, lab capacity and lane. Ask before changing a limit.",
            ),
            "unparsed": (
                "Shopper",
                "unverified_language",
                "Reword the request or check a local AI suggestion.",
            ),
            "clarify": (
                "Shopper",
                "missing_or_conflicting_field",
                "Supply one explicit value and recheck the cart.",
            ),
        }[status]
        return dict(
            owner=owner,
            code=reason,
            next=action,
            field=self.last.get("field"),
            constraints=public(self.req),
            hold=False,
            chargePaise=0,
        )

    def view(self):
        return dict(
            **self.last,
            requirements=public(self.req),
            handoff=self.handoff(),
            log=self.log,
            version=self.version,
            buffer=self.buffer,
            verified=self.verified,
        )

    def refresh(self, preferred=None, before=None, event=None):
        # A changed limit or revised brief never authorizes a different SKU.
        before = before or self.last.get("quote") or self.last.get("previous")
        if before and preferred is None:
            preferred = before["id"]
        plan = self.store.plan(self, self.req, preferred)
        if "counts" in plan:
            self.record(
                "Quote routes",
                "Checked fit, stock, price and arrival.",
            )
        q = plan.get("quote")
        if event:
            plan["event"] = event
        if before:
            plan["previous"] = before
            if q:
                plan["change"] = "reroute" if q["id"] == before["id"] else "replace"
                if plan["change"] == "replace" and not (
                    event in ("chosen", "accepted") and preferred == q["id"]
                ):
                    # A new SKU is an offer, never the active pair by default.
                    plan["status"] = "proposed"
                    plan["proposal"] = plan.pop("quote")
                self.record(
                    "Replan",
                    "Replacement requires approval."
                    if plan["status"] == "proposed"
                    else "Selection rechecked.",
                )
        return self.result(plan)

    def held(self):
        self.store.sweep()
        h = self.store.holds.get(self.owner)
        if h:
            self.last["remaining"] = max(
                0, int(h["until"] - self.store.clock() + 0.999)
            )
            return self.view()
        if self.last.get("status") == "held":
            self.record("Expired", "The unit returned to shared inventory.")
            previous = self.last["quote"]
            return self.refresh(previous["id"], previous, "expired")
        return None

    def act(self, op, value=None):
        # Caller holds store.lock across reading the previous packet, pricing and writing a hold.
        if op == "reset":
            self.reset()
            return None
        if op == "release" and self.store.holds.pop(self.owner, None):
            self.record("Released", "Unit returned to shared inventory.")
            previous = self.last["quote"]
            return self.refresh(previous["id"], previous, "released")
        active = self.held()
        if active:
            return active
        if self.last.get("status") == "proposed":
            if op != "accept":
                raise ValueError
            candidate = self.last["proposal"]
            plan = self.store.plan(self, self.req, candidate["id"])
            if not same(candidate, plan.get("quote")):
                # A second change needs another approval, including price/route changes.
                plan["previous"] = self.last["previous"]
                if plan.get("quote"):
                    plan.update(
                        status="proposed",
                        previous=self.last["previous"],
                        proposal=plan.pop("quote"),
                    )
                return self.result(plan)
            return self.refresh(candidate["id"], self.last["previous"], "accepted")
        old = self.last.get("quote")
        if op == "buffer" and type(value) is int and value in (0, 1, 2):
            self.buffer = value
            self.record("Policy change", f"Require {value} spare days before deadline.")
            return self.refresh()
        if op == "verified" and self.last.get("field") == "rx":
            self.verified = True
            self.record(
                "Test profile", "Fictional optician sign-off for single vision only."
            )
            return self.refresh()
        if (
            op == "relax"
            and type(value) is int
            and 0 <= value < len(self.last.get("relax", []))
        ):
            change = self.last["relax"][value]
            self.req[change["field"]] = change["value"]
            if change["field"] == "budget":
                self.req["strict"] = False
            self.record("Shopper approved", "Revised " + change["field"])
            return self.refresh()
        if (
            old
            and op == "select"
            and value in [q["id"] for q in self.last.get("options", [])]
        ):
            self.record("Shopper chose another frame", "Recheck price and arrival.")
            return self.refresh(value, old, "chosen")
        if old and op in ("sold", "delay", "hold"):
            if op == "sold":
                self.sold.add(key(old))
                self.record("Stock change", old["hub"] + " sold out of this frame.")
            if op == "delay":
                self.delays[old["hub"]] = self.delays.get(old["hub"], 0) + 4
                self.record("Courier update", old["hub"] + " delayed by four days.")
            plan = self.store.plan(self, self.req, old["id"])
            if not same(old, plan.get("quote")):
                self.record(
                    "Stale quote rejected",
                    "No reservation made. Fresh approval required.",
                )
                return self.refresh(old["id"], old)
            if op == "hold":
                self.store.holds[self.owner] = dict(
                    quote=old, until=self.store.clock() + HOLD_SECONDS
                )
                self.record(
                    "Held for 5 minutes",
                    "One unit reserved locally · no payment",
                )
                return self.result(
                    dict(self.last, status="held", remaining=HOLD_SECONDS, options=[])
                )
        return self.view()
