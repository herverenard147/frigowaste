"""Local web server: python3 -m frigowaste.serve

Serves the interface in frigowaste/web and a small JSON API. It also runs the self-watch heartbeat
(see store.py) so a cut of the machine's own power is detected after the restart.
Binds to 127.0.0.1 by default. To reach it from a phone on the same network use --host 0.0.0.0,
which requires --token; every POST must then carry the header X-Token.
"""
import argparse
import json
import mimetypes
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .app import App, BadRequest
from .store import Store

WEB = Path(__file__).parent / "web"
STATIC = {"/": "index.html", "/index.html": "index.html", "/app.js": "app.js", "/style.css": "style.css",
          "/phone.html": "phone.html"}
MAX_BODY = 1_000_000


def make_handler(app, token):
    class Handler(BaseHandler):
        pass
    Handler.app, Handler.token = app, token
    return Handler


class BaseHandler(BaseHTTPRequestHandler):
    app = None
    token = None

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body)).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8" if ctype.startswith("text") or ctype == "application/json" else ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/state":
            return self._send(200, self.app.state())
        if path == "/api/config":
            return self._send(200, self.app.get_config())
        if path == "/api/outages.csv":
            return self._send(200, self.app.export_csv(), "text/csv")
        if path in STATIC:
            f = WEB / STATIC[path]
            ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
            return self._send(200, f.read_bytes(), ctype)
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.token and self.headers.get("X-Token") != self.token:
            return self._send(401, {"error": "token required"})
        if "application/json" not in (self.headers.get("Content-Type") or ""):
            return self._send(415, {"error": "send application/json"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self._send(400, {"error": "bad length"})
        if n > MAX_BODY:
            return self._send(413, {"error": "body too large"})
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
            if not isinstance(body, dict):
                raise ValueError("body must be an object")
            path = self.path.split("?")[0]
            if path == "/api/plan":
                return self._send(200, self.app.plan(body))
            if path == "/api/cold":
                return self._send(200, self.app.cold(body))
            if path == "/api/config":
                return self._send(200, self.app.put_config(body))
            if path == "/api/outage":
                return self._send(200, {"id": self.app.add_outage(body)})
            if path == "/api/outage/delete":
                return self._send(200, self.app.delete_outage(body))
            if path == "/api/import":
                return self._send(200, self.app.import_csv(body))
            if path == "/api/measure":
                return self._send(200, self.app.measure(body))
            if path == "/api/mains":
                if not isinstance(body.get("ok"), bool):
                    raise BadRequest("ok must be true or false")
                now = self.app.clock()
                ts = body.get("ts", now)
                if not isinstance(ts, (int, float)) or isinstance(ts, bool) or ts > now + 60 or ts < now - 7 * 86400:
                    raise BadRequest("ts must be a recent epoch time in seconds")
                return self._send(200, {"id": self.app.store.mains(body["ok"], ts)})
            return self._send(404, {"error": "not found"})
        except (BadRequest, ValueError) as e:
            return self._send(400, {"error": str(e)})
        except json.JSONDecodeError:
            return self._send(400, {"error": "invalid JSON"})


def serve(host="127.0.0.1", port=8765, db="frigowaste.db", token=None, tz=0.0,
          products="data/products.json", rooms="data/rooms.json"):
    if host not in ("127.0.0.1", "localhost", "::1") and not token:
        raise SystemExit("refusing to listen on a network address without --token")
    store = Store(db, tz)
    found = store.startup()
    app = App(store, products, rooms)
    httpd = ThreadingHTTPServer((host, port), make_handler(app, token))
    stop = threading.Event()

    def beater():
        while not stop.wait(60):
            store.beat()
    threading.Thread(target=beater, daemon=True).start()
    print(f"http://{host}:{port}/  (base {db})" + ("  coupure detectee au demarrage" if found else ""))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        store.shutdown()
        httpd.server_close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(prog="frigowaste.serve")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--db", default="frigowaste.db")
    ap.add_argument("--token", default=None)
    ap.add_argument("--tz", type=float, default=0.0, help="hours from UTC (Cote d'Ivoire: 0)")
    ap.add_argument("--products", default="data/products.json")
    ap.add_argument("--rooms", default="data/rooms.json")
    a = ap.parse_args()
    serve(a.host, a.port, a.db, a.token, a.tz, a.products, a.rooms)
