"""A small web server for Scrapbook's own page. It only listens on this computer. Adapted from offload.

Safety rule 11: it only answers its own page. Every request needs a secret made fresh each time the
app opens, so another website or program that finds the address still can't see or change anything.
"""

import hmac
import json
import mimetypes
import os
import re
import secrets
import sys
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import media, thumbs
from . import plan as planning

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
# Written here because Windows' own list can call .js plain text, which stops scripts from loading.
TYPES = {
    "html": "text/html; charset=utf-8", "css": "text/css; charset=utf-8", "js": "text/javascript; charset=utf-8",
    "svg": "image/svg+xml", "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp",
    "gif": "image/gif", "avif": "image/avif", "bmp": "image/bmp", "ico": "image/x-icon", "mp3": "audio/mpeg",
    "woff2": "font/woff2", "ttf": "font/ttf", "mp4": "video/mp4", "m4v": "video/mp4", "mov": "video/mp4",
    "webm": "video/webm", "mkv": "video/x-matroska",
}  # fmt: skip
_POLICY = "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
_BIGGEST = 60 * 1024 * 1024  # a page to print is sent as a picture


class Handler(BaseHTTPRequestHandler):
    app = secret = None
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    # ----- rule 11 ---------------------------------------------------------------------------------
    def _ours(self):
        port = self.server.server_port
        host = (self.headers.get("Host") or "").strip().lower()
        origin = self.headers.get("Origin")
        homes = (f"127.0.0.1:{port}", f"localhost:{port}")
        return host in homes and (origin is None or origin in [f"http://{home}" for home in homes])

    def _knows_secret(self, given=None):
        if given is None:
            try:
                jar = SimpleCookie(self.headers.get("Cookie") or "")
            except CookieError:
                return False
            name = f"scrapbook{self.server.server_port}"
            given = jar[name].value if name in jar else ""
        return hmac.compare_digest(given.encode(), self.secret.encode())

    # ----- answering ---------------------------------------------------------------------------------
    def _send(self, code, body, kind="text/plain; charset=utf-8", keep=False, **headers):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "private, max-age=31536000, immutable" if keep else "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, code=200):
        self._send(code, json.dumps(data, default=str), "application/json")

    def do_GET(self):
        url = urlparse(self.path)
        if not self._ours():
            return self._send(403, "Not allowed")
        if url.path == "/" and (given := parse_qs(url.query).get("k")):
            if not self._knows_secret(given[0]):
                return self._send(403, "Not allowed")
            cookie = f"scrapbook{self.server.server_port}={self.secret}; HttpOnly; SameSite=Strict; Path=/"
            return self._send(303, "", Location="/", Set_Cookie=cookie)
        if not self._knows_secret():
            return self._send(403, "Open Scrapbook from its icon to see your album.")
        if url.path == "/":
            return self._static("index.html")
        if url.path.startswith("/web/"):
            return self._static(url.path[5:])
        if match := re.fullmatch(r"/(small|big|file)/(s?[0-9a-f]{16})", url.path):
            return self._media(*match.groups())
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        answers = {
            "/api/state": self.app.state, "/api/history": self.app.runs,
            "/api/run": lambda: self.app.run_details(int(query["id"])),
            "/api/job": lambda: self.app.job.snapshot() if self.app.job else None,
        }  # fmt: skip
        if url.path == "/api/album":
            return self._send(200, self.app.album_data(), "application/json")
        self._answer(answers.get(url.path))

    def do_POST(self):
        # Read it all first, even when refusing: Windows cuts the connection when data is left unread.
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if not 0 <= length <= _BIGGEST:
            self.close_connection = True
            return self._json({"error": "That's too big."}, 413)
        raw = self.rfile.read(length)
        kind = (self.headers.get("Content-Type") or "").split(";")[0]
        if not self._ours() or not self._knows_secret() or kind != "application/json":
            return self._json({"error": "Not allowed"}, 403)
        try:
            body = json.loads(raw or b"{}")
            if not isinstance(body, dict):
                raise ValueError
        except ValueError:
            return self._json({"error": "Bad request"}, 400)
        app = self.app
        self._answer({
            "/api/open": lambda: app.run("open", lambda job: app.open_album(job, body.get("folder")), wait=0.2),
            "/api/plan": lambda: app.make_plan(body), "/api/sort": app.sort,
            "/api/stop": lambda: app.stop(body.get("job")), "/api/undo": lambda: app.undo(int(body["run"])),
            "/api/remove": lambda: app.remove_old(int(body["run"])),
            "/api/preview": lambda: app.preview(body), "/api/change": lambda: app.change(body),
            "/api/favorite": lambda: app.favorite(body.get("id"), body.get("on") is True),
            "/api/cover": lambda: app.cover(body.get("what"), body.get("id")),
            "/api/delete": lambda: app.delete(body.get("ids") or [], body.get("forever") is True),
            "/api/twins": app.find_twins, "/api/clean": lambda: app.clean(body.get("ids") or [], body.get("twins") is True),
            "/api/copyto": lambda: app.copy_out(body.get("ids") or [], body.get("place"), body.get("name")),
            "/api/page": lambda: app.save_page(body.get("picture"), body.get("name"), body.get("kind")),
            "/api/pick": lambda: app.pick(str(body.get("title") or "Choose a folder"), str(body.get("start") or "")),
            "/api/dropped": lambda: app.check_folder(body.get("path")),
            "/api/reveal": lambda: app.reveal(body), "/api/settings": lambda: app.set(body),
            "/api/forget-layout": lambda: app.settings.set(layout=None) or {},
        }.get(urlparse(self.path).path))  # fmt: skip

    def _answer(self, ask):
        if ask is None:
            return self._json({"error": "Not found"}, 404)
        try:
            answer = ask()
        except ValueError as problem:  # Refused and BadLayout are written for people
            known = isinstance(problem, planning.Refused) or type(problem).__name__ == "BadLayout"
            return self._json({"error": str(problem) if known else "Bad request"}, 400)
        except (KeyError, TypeError):
            return self._json({"error": "Not found"}, 404)
        except OSError as problem:
            return self._json({"error": problem.strerror or str(problem)}, 400)
        self._json(answer)

    # ----- files ----------------------------------------------------------------------------------------
    def _static(self, name):
        path = os.path.realpath(os.path.join(WEB, name))
        if not path.startswith(os.path.realpath(WEB) + os.sep) or not os.path.isfile(path):
            return self._send(404, "Not found")
        kind = TYPES.get(media.extension(path)) or mimetypes.guess_type(path)[0] or "application/octet-stream"
        with open(path, "rb") as file:
            self._send(200, file.read(), kind, **({"Content_Security_Policy": _POLICY} if name == "index.html" else {}))

    def _media(self, size, item):
        file = self.app.file(item)
        if file is None:
            return self._send(404, "Not found")
        path, ext = file.path, media.extension(file.path)
        if size == "big" and ext in thumbs.SHOWN_AS_IS:
            size = "file"
        if size != "file":
            path = thumbs.get(path, file.size, file.mtime_ns, thumbs.BIG if size == "big" else thumbs.SMALL)
            if not path:
                return self._send(404, "No preview")
            with open(path, "rb") as preview:
                return self._send(200, preview.read(), "image/jpeg", keep=True)
        try:
            with open(path, "rb") as source:
                self._stream(source, os.fstat(source.fileno()).st_size, TYPES.get(ext, "application/octet-stream"))
        except OSError:
            self.close_connection = True

    def _stream(self, source, total, kind):
        """Send a file, or the part a video player asks for when someone skips ahead."""
        start, end, code = 0, total - 1, 200
        if match := re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or ""):
            first, last = match.groups()
            if first:
                start, end = int(first), min(int(last), end) if last else end
            elif last:
                start = max(0, total - int(last))
            if start > end:
                return self._send(416, "", Content_Range=f"bytes */{total}")
            code = 206
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Cache-Control", "private, no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        if code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
        self.end_headers()
        source.seek(start)
        left = end - start + 1
        while left > 0 and (block := source.read(min(262_144, left))):
            self.wfile.write(block)
            left -= len(block)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128  # a page asks for many pictures at once

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], ConnectionError) and sys.stderr:
            super().handle_error(request, client_address)


def bind(app, port=0):
    """Return (server, the address to open). The address holds the secret, so it's only given to the window."""
    secret = secrets.token_urlsafe(32)
    server = Server(("127.0.0.1", port), type("Bound", (Handler,), {"app": app, "secret": secret}))
    return server, f"http://127.0.0.1:{server.server_port}/?k={secret}"
