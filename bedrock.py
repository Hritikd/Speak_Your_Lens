"""Mistral Large 3 ranking, direct in-region Converse. No credentials, retries or raw shopper input."""

import hashlib
import json
import time

from catalog_contract import STYLES, unique, validated
from ranking import Ranking, options
from style_eval import CASES

REGION = "us-east-1"
MODEL = "mistral.mistral-large-3-675b-instruct"
INSTRUCTION = 'Rank fictional eyewear for the implicit visual effect. Face shape is never a frame or size request. Return ONLY JSON {"ids":["0","1","2"],"mood":"soft"} with three distinct catalog IDs best first. Mood must be soft, graphic, tailored, expressive, everyday or contrast. Catalog: '
SYSTEM = INSTRUCTION + json.dumps({str(i): pair for i, pair in enumerate(STYLES)})
BRIEFS = {name: text for name, text, _ in CASES}


def payload(name):
    return dict(
        modelId=MODEL,
        system=[{"text": SYSTEM}],
        messages=[{"role": "user", "content": [{"text": BRIEFS[name]}]}],
        inferenceConfig=dict(maxTokens=128, temperature=0),
    )


def fingerprint():
    return hashlib.sha256(
        json.dumps([payload(name) for name in BRIEFS]).encode()
    ).hexdigest()


def runtime():
    import boto3
    from botocore.config import Config

    return boto3.client(
        "bedrock-runtime",
        region_name=REGION,
        endpoint_url="https://bedrock-runtime.us-east-1.amazonaws.com",
        config=Config(
            connect_timeout=3, read_timeout=12, retries={"total_max_attempts": 1}
        ),
    )


def unwrap(text):
    raw = text.strip()
    if raw.startswith("```json\n") and raw.endswith("\n```"):
        raw = raw[8:-4].strip()
    return validated(json.loads(raw, object_pairs_hook=unique))


def call(name, client):
    body = payload(name)
    if len(json.dumps(body).encode()) > 1750:
        raise ValueError
    start = time.monotonic()
    result = client.converse(**body)
    ms = round((time.monotonic() - start) * 1000)
    contents = result["output"]["message"]["content"]
    if (
        result["stopReason"] != "end_turn"
        or len(contents) != 1
        or set(contents[0]) != {"text"}
    ):
        raise ValueError
    value = unwrap(contents[0]["text"])
    a, b = result["usage"]["inputTokens"], result["usage"]["outputTokens"]
    if type(a) != int or type(b) != int or not 0 < a <= 2048 or not 0 < b <= 128:
        raise ValueError
    return dict(
        ranking=value, ms=ms, input=a, output=b, usd=(0.5 * a + 1.5 * b) / 1_000_000
    )


def grounded(db, value, source):
    checked = validated(value)
    if list(options(db).values()) != STYLES:
        raise ValueError
    return Ranking(
        tuple(STYLES[int(i)] for i in checked["ids"]), checked["mood"], source
    )


if __name__ == "__main__":
    print(MODEL, fingerprint(), max(len(json.dumps(payload(k))) for k in BRIEFS))
