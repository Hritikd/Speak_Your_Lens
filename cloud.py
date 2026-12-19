"""Lambda Function URL for the fictional shop. No arbitrary message or audio endpoint."""

import json
import os
import re
import time
from pathlib import Path

from bedrock import call, grounded, runtime
from catalog_contract import unique
from evidence import replay
from fixtures import Inventory
from intent import Stop
from planner import Store
from public_codes import BOOK, BRIEFS, decode
from ranking import Ranking
from speech_guard import Unclear
from stylist import Brief, Conversation

FILES = {
    "/": ("shop.html", "text/html"),
    "/shop.css": ("shop.css", "text/css"),
    "/NOTICE": ("NOTICE", "text/plain"),
}
for name in ("shop", "frames", "dialogue", "fiction"):
    FILES["/" + name + ".js"] = (name + ".js", "text/javascript")
DB = Inventory()
NAME = "byfriday-r5"
DURATION = 3600


class Conflict(Exception):
    pass


class Table:
    def __init__(self):
        import boto3

        self.client = boto3.client("dynamodb", region_name="us-east-1")
        self.name = NAME

    def get(self, key):
        value = self.client.get_item(
            TableName=self.name, Key={"pk": {"S": key}}, ConsistentRead=True
        ).get("Item")
        return json.loads(value["doc"]["S"]) if value else None

    def put(self, key, doc, expected=None):
        params = dict(
            TableName=self.name,
            Item={
                "pk": {"S": key},
                "ver": {"S": doc["version"]},
                "doc": {"S": json.dumps(doc, separators=(",", ":"))},
            },
            ConditionExpression="attribute_not_exists(pk)",
        )
        if "expires" in doc:
            params["Item"]["expires"] = {"N": str(doc["expires"])}
        if expected:
            params.update(
                ConditionExpression="ver = :v",
                ExpressionAttributeValues={":v": {"S": expected}},
            )
        try:
            self.client.put_item(**params)
        except self.client.exceptions.ConditionalCheckFailedException as e:
            raise Conflict from e


def lookup(store, key, live, invoke):
    # Exactly one reservation per fixed, server-owned scenario across all warm/cold workers.
    # Timeouts, failures and crashes spend that slot. Never retry a paid operation.
    if key not in BRIEFS:
        raise ValueError
    pk = "rank/" + key
    try:
        saved = store.get(pk)
        if saved and saved["version"] == "ready":
            return grounded(DB, saved["rank"], "Mistral Large 3 · session cache")
        if not saved and live:
            store.put(pk, {"version": "spent"})
            result = invoke(key)
            checked = grounded(DB, result["ranking"], "Mistral Large 3 · live Bedrock")
            store.put(pk, {"version": "ready", "rank": result["ranking"]}, "spent")
            return checked
    except Exception:
        pass
    return grounded(DB, replay()[key], "Mistral Large 3 · Bedrock trial replay")


def pack(c, now):
    # Only fixed canonical strings and synthetic data are persisted. Never pickle input.
    s = c.s
    return dict(
        version=c.version,
        expires=now + 1800,
        brief=vars(c.b),
        rank=vars(c.rated),
        started=c.started,
        note=c.note,
        special=c.special,
        heard=c.heard,
        changes=c.changes,
        req=s.req,
        last=s.last,
        sold=list(s.sold),
        delays=s.delays,
        hold=s.store.holds.get(s.owner),
        undo=[[vars(b), vars(r), h] for b, r, h, _ in c.undo[-12:]],
    )


def unpack(doc, tag, now):
    def ranking(r):
        return Ranking(tuple(tuple(v) for v in r["pairs"]), r["mood"], r["source"])

    c = Conversation(DB, False)
    c.s.owner = tag
    c.s.store = Store(DB, clock=lambda: now)
    c.b = Brief(**doc["brief"])
    c.rated = c.s.ranking = ranking(doc["rank"])
    for field in ("version", "started", "note", "special", "heard", "changes"):
        setattr(c, field, doc[field])
    c.undo = [(Brief(**b), ranking(r), h, "") for b, r, h in doc["undo"]]
    c.s.req = doc["req"]
    c.s.last = doc["last"]
    c.s.sold = set(map(tuple, doc["sold"]))
    c.s.delays = doc["delays"]
    if doc["hold"]:
        c.s.store.holds[tag] = doc["hold"]
    return c


def api(packet, store, now, live=False, invoke=None):
    invoke = invoke or (lambda name: call(name, runtime()))
    if packet == {"op": "begin"}:
        c = Conversation(DB, False)
        store.put("session/" + c.s.owner, pack(c, now))
        return dict(session=c.s.owner, **c.view())
    data, style = decode(packet)
    op = data["op"]
    fields = {"session", "version", "op"}
    if op in ("select", "relax"):
        fields.add("value")
    if op in ("turn", "edit"):
        fields.update(("text", "voice"))
    if set(data) != fields or op not in (
        "select",
        "accept",
        "relax",
        "turn",
        "edit",
        "sync",
        "restart",
        "hold",
        "verify",
        "sold",
        "delay",
        "release",
        "undo",
    ):
        raise ValueError
    tag = data["session"]
    if not re.fullmatch("[a-f0-9]{32}", tag) or not re.fullmatch(
        "[a-f0-9]{20}", data["version"]
    ):
        raise ValueError
    pk = "session/" + tag
    doc = store.get(pk)
    if not doc or doc["version"] != data["version"] or doc["expires"] <= now:
        raise Conflict
    c = unpack(doc, tag, now)
    if c.s.last.get("status") == "held":
        c.s.held()
        if c.s.last.get("status") != "held":
            from secrets import token_hex

            c.version = token_hex(10)
            store.put(pk, pack(c, now), doc["version"])
            return dict(session=tag, **c.view())
        if op not in ("sync", "release"):
            raise Conflict
    if op != "sync":
        c.act(op, data)
        if style and not c.special and not c.b.ambiguity:
            c.rated = lookup(store, style, live, invoke)
            if c.heard != BRIEFS[style]:
                c.heard = BRIEFS[style] + " " + c.heard
        store.put(pk, pack(c, now), doc["version"])
    return dict(session=tag, **c.view())


def response(code, result, kind="application/json"):
    return dict(
        statusCode=code,
        headers={
            "Content-Type": kind + "; charset=utf-8",
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Permissions-Policy": "camera=(), geolocation=(), microphone=(self)",
        },
        body=json.dumps(result) if kind == "application/json" else result,
    )


def dispatch(event, store, now, until, live=False):
    if not until - DURATION <= now < until:
        return response(410, {"error": "The demo window is closed."})
    ctx = event["requestContext"]
    host = ctx["domainName"]
    if not re.fullmatch(r"[a-z0-9]+\.lambda-url\.us-east-1\.on\.aws", host):
        return response(403, {})
    method = ctx["http"]["method"]
    path = event["rawPath"]
    headers = event["headers"]
    if headers.get("host") != host or event.get("rawQueryString"):
        return response(403, {})
    if method == "GET" and path in FILES:
        name, kind = FILES[path]
        return response(200, (Path(__file__).parent / "web" / name).read_text(), kind)
    if method == "GET" and path == "/healthz":
        return response(
            200,
            dict(
                revision="5.1",
                hosted=True,
                book=BOOK,
                synthetic=True,
                sample=False,
                liveEnabled=live,
            ),
        )
    if method != "POST" or path != "/api":
        return response(404, {})
    if (
        headers.get("origin") != "https://" + host
        or headers.get("content-type") != "application/json"
        or event.get("isBase64Encoded")
    ):
        return response(403, {})
    if len(event["body"]) > 512:
        raise ValueError
    packet = json.loads(event["body"], object_pairs_hook=unique)
    return response(200, api(packet, store, now, live))


def handler(event, context):
    try:
        now = int(time.time())
        until = int(os.environ.get("DEMO_END", "0"))
        if event == {"closeWindow": "byfriday-r5"} and now >= until > 0:
            import boto3

            boto3.client("lambda", region_name="us-east-1").delete_function_url_config(
                FunctionName=NAME
            )
            return {"closed": True}
        if os.environ.get("AWS_REGION") != "us-east-1":
            return response(403, {})
        return dispatch(
            event,
            Table() if event.get("rawPath") == "/api" else None,
            now,
            until,
            os.environ.get("RANK_MODE") == "bounded",
        )
    except Conflict:
        return response(409, dict(error="That draft changed or expired. Start over."))
    except (KeyError, IndexError, TypeError, ValueError, Unclear, Stop, RecursionError):
        return response(
            422,
            dict(error="Please use a supported fictional example. Nothing changed."),
        )
    except Exception:
        return response(
            503,
            dict(error="The demo is busy. Review your last action before retrying."),
        )
