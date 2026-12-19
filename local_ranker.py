import json
from http.client import HTTPConnection

MODEL = "gemma4:latest"


def loopback(path, data=None):
    # No proxy, redirects, cloud model, pulls, environment-based endpoint or caller-supplied URL.
    c = HTTPConnection("127.0.0.1", 11434, timeout=12 if data else 1)
    try:
        c.request(
            "POST" if data else "GET",
            path,
            json.dumps(data).encode() if data else None,
            {"Content-Type": "application/json"},
        )
        reply = c.getresponse()
        if reply.status != 200:
            raise ValueError
        return json.loads(reply.read(65536))
    finally:
        c.close()


def installed():
    try:
        return any(
            m["name"] == MODEL and m["digest"].startswith("c6eb396dbd59")
            for m in loopback("/api/tags")["models"]
        )
    except Exception:
        return False
