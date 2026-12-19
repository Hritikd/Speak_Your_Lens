"""Run the Lambda handler on loopback with in-memory conditional writes. No AWS calls."""

import json
import time
from threading import Lock

from cloud import Conflict, dispatch
from studio import BoundedServer, Handler

DOMAIN = "fiction.lambda-url.us-east-1.on.aws"


class Memory:
    def __init__(self):
        self.rows = {}
        self.lock = Lock()

    def get(self, key):
        with self.lock:
            return json.loads(self.rows.get(key, "null"))

    def put(self, key, doc, expected=None):
        with self.lock:
            if json.loads(self.rows.get(key, "{}")).get("version") != expected:
                raise Conflict
            self.rows[key] = json.dumps(doc)


class Preview(Handler):
    def do_GET(self):
        if not self.valid():
            return self.reply({}, 403)
        self.render("")

    def do_POST(self):
        if (
            not self.valid()
            or self.headers.get("Origin") != "http://" + self.server.host
            or self.headers.get("Content-Type") != "application/json"
            or self.headers.get("Transfer-Encoding")
        ):
            return self.reply({}, 403)
        n = int(self.headers.get("Content-Length", "0"))
        if not 0 < n <= 512:
            return self.reply({}, 400)
        self.render(self.rfile.read(n).decode())

    def render(self, body):
        e = {
            "headers": {
                "host": DOMAIN,
                "origin": "https://" + DOMAIN,
                "content-type": "application/json",
            },
            "requestContext": {"domainName": DOMAIN, "http": {"method": self.command}},
            "body": body,
            "rawPath": self.path,
        }
        try:
            now = int(time.time())
            r = dispatch(e, self.server.store, now, now + 3600, False)
            self.reply(
                r["body"].encode(),
                r["statusCode"],
                r["headers"]["Content-Type"].split(";")[0],
            )
        except Conflict:
            self.reply({}, 409)
        except Exception:
            self.reply({}, 422)


if __name__ == "__main__":
    with BoundedServer(("127.0.0.1", 4199), Preview) as server:
        server.host = "127.0.0.1:4199"
        server.store = Memory()
        server.serve_forever()
