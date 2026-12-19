"""R5 private loopback experience. No remote model endpoint or asset imports."""

import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import BoundedSemaphore, Lock, Thread

from fictional import DEMO, fixture
from fixtures import Inventory
from local_asr import (
    MAX_BYTES,
    Unavailable,
    Unclear,
    WhisperBase,
    check_audio,
    checked_text,
    reject_echo,
)
from local_ranker import installed
from stylist import Conversation, Stop

STATIC = {
    "/": ("shop.html", "text/html"),
    "/shop.css": ("shop.css", "text/css"),
    "/NOTICE": ("NOTICE", "text/plain"),
}
for name in ("shop", "frames", "dialogue", "pcm-worklet"):
    STATIC["/" + name + ".js"] = (name + ".js", "text/javascript")


class Changed(Exception):
    pass


class Shop:
    def __init__(self, provider, models=False):
        self.db = Inventory()
        self.provider = provider
        self.gemma = models
        self.sessions = {}
        self.lock = Lock()
        self.sample = {}

    def get(self, tag):
        with self.lock:
            c = self.sessions.get(tag)
        if c is None or time.monotonic() - c.seen > 1800:
            raise Changed
        return c

    def speech(self, tag, version, data, lang):
        c = self.get(tag)
        if c.version != version or c.s.last.get("status") == "held":
            raise Changed
        check_audio(data, lang)
        start = time.perf_counter()
        text = checked_text(self.provider.transcribe(data, lang))
        reject_echo(text)
        if version != c.version:
            raise Changed
        return {"text": text, "decodeMs": round(1000 * (time.perf_counter() - start))}

    def execute(self, data):
        if not isinstance(data, dict):
            raise ValueError
        if data == {"op": "begin"}:
            with self.lock:
                now = time.monotonic()
                self.sessions = {
                    k: v for k, v in self.sessions.items() if now - v.seen < 1800
                }
                if len(self.sessions) >= 128:
                    raise Unavailable
                c = Conversation(self.db, self.gemma, getattr(self, "shortlist", None))
                self.sessions[c.s.owner] = c
                return dict(session=c.s.owner, **c.view())
        op = data.get("op")
        expect = {"op", "session", "version"}
        if op in ("turn", "edit"):
            expect.update(("text", "voice"))
            if type(data["voice"]) is not bool:
                raise ValueError
            data["text"] = checked_text(
                data["text"].replace("\n", " ")
                if isinstance(data["text"], str)
                else None
            )
        if op in ("relax", "select"):
            expect.add("value")
        if set(data) != expect:
            raise ValueError
        c = self.get(data["session"])
        with c.lock:
            if data["version"] != c.version:
                raise Changed
            c.seen = time.monotonic()
            if c.s.last.get("status") == "held":
                c.s.held()
                if c.s.last.get("status") != "held":
                    from secrets import token_hex

                    c.version = token_hex(10)
                    return dict(session=c.s.owner, **c.view())
                if op not in ("sync", "release"):
                    raise Changed
            if op != "sync":
                c.act(op, data)
            return dict(session=c.s.owner, **c.view())


class BoundedServer(ThreadingHTTPServer):
    request_queue_size = 64
    slots = BoundedSemaphore(16)

    def process_request(self, request, address):
        if not self.slots.acquire(timeout=0.3):
            return self.shutdown_request(request)
        try:
            super().process_request(request, address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()

    def handle_error(self, request, client_address):
        # Do not log visitor inputs, addresses, URLs or exception contents.
        print("Request failed", flush=True)


class Handler(BaseHTTPRequestHandler):
    timeout = 8

    def valid(self):
        return self.headers.get_all("Host") == [self.server.host]

    def log_message(self, *args):
        pass

    def send_error(self, code, *args):
        self.reply({}, code)

    def reply(self, body, code=200, kind="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body, allow_nan=False).encode()
        self.send_response(code)
        self.send_header(
            "Content-Type",
            kind if kind == "application/octet-stream" else kind + "; charset=utf-8",
        )
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'",
        )
        self.send_header(
            "Permissions-Policy", "microphone=(self), camera=(), geolocation=()"
        )
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self.valid():
            return self.reply({}, 403)
        app = self.server.app
        if self.path == "/healthz":
            return self.reply(
                dict(
                    synthetic=True,
                    asr=app.provider.status,
                    sample=len(app.sample) == 3,
                    gemma=app.gemma,
                )
            )
        if self.path in app.sample:
            return self.reply(app.sample[self.path], kind="application/octet-stream")
        if self.path not in STATIC:
            return self.reply({}, 404)
        name, kind = STATIC[self.path]
        self.reply(
            (Path(__file__).resolve().parent / "web" / name).read_bytes(), kind=kind
        )

    def do_POST(self):
        if (
            self.path not in ("/speech", "/api")
            or not self.valid()
            or self.headers.get_all("Origin") != ["http://" + self.server.host]
        ):
            return self.reply({}, 403)
        audio = self.path == "/speech"
        app = self.server.app
        try:
            if (
                self.headers.get_all("Transfer-Encoding")
                or len(self.headers.get_all("Content-Length", [])) != 1
                or len(self.headers.get_all("Content-Type", [])) != 1
                or self.headers.get_content_type()
                != ("application/octet-stream" if audio else "application/json")
            ):
                raise ValueError
            n = int(self.headers["Content-Length"])
            if not 1 <= n <= (MAX_BYTES if audio else 24576):
                raise ValueError
            data = self.rfile.read(n)
            if len(data) != n:
                raise ValueError
            if audio:
                if any(
                    len(self.headers.get_all(k, [])) != 1
                    for k in ("X-Session", "X-Version", "X-Language")
                ):
                    raise ValueError
                result = app.speech(
                    self.headers["X-Session"],
                    self.headers["X-Version"],
                    data,
                    self.headers["X-Language"],
                )
            else:
                result = app.execute(json.loads(data))
        except Changed:
            return self.reply(
                {"error": "The search changed. Check the current cart or start again."},
                409,
            )
        except Stop:
            return self.reply(
                {"error": "Please clarify the detail you want to change."},
                422,
            )
        except Unclear as error:
            reason = getattr(error, "reason", "uncertain" if audio else "context")
            hints = {
                "quiet": "I couldn’t separate a voice from the room. Move closer to the mic or type just the missing detail.",
                "background": "I heard background sound or a repeated prompt. Nothing was added. Try again in a quieter spot.",
                "uncertain": "I heard sound but couldn’t transcribe it reliably. Please repeat just that detail or type it.",
                "context": "I couldn’t match that to this question. Try just the detail you want to change.",
            }
            body = dict(error=hints[reason], reason=reason)
            if audio and getattr(error, "draft", None):
                body.update(
                    draft=error.draft,
                    error="I’m unsure of these words. Edit and send them or try speaking again. Nothing was applied.",
                )
            return self.reply(body, 422)
        except Unavailable:
            return self.reply(
                {
                    "error": "The local model is busy or unavailable. Please type instead."
                },
                503,
            )
        except (ValueError, TypeError, RecursionError):
            return self.reply({"error": "Check your input and try again."}, 400)
        except Exception:
            return self.reply(
                {"error": "Couldn’t complete this check. Please type or start over."},
                500,
            )
        self.reply(result)


def create(provider, port=4198, models=False):
    server = BoundedServer(("127.0.0.1", port), Handler)
    server.host = "127.0.0.1:" + str(server.server_port)
    server.app = Shop(provider, models)
    return server


def warm(app):
    app.provider.load()
    if app.provider.status == "ready":
        try:
            app.sample = {"/sample/" + str(i): fixture(k) for i, k in enumerate(DEMO)}
        except Exception:
            pass


if __name__ == "__main__":
    with create(WhisperBase(), models=installed()) as server:
        Thread(target=warm, args=(server.app,), daemon=True).start()
        print("Fictional shop · http://" + server.host, flush=True)
        server.serve_forever()
