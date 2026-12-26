"""The web server: login, JSON API, uploads and the static page."""
import hashlib
import hmac
import json
import mimetypes
import secrets
import shutil
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, quote, urlparse

from . import api, config, files, monitor, public
from .util import ApiError, is_safe_filename

STATIC = Path(__file__).parent / "static"
SESSION_DAYS = 30
MAX_JSON = 1_000_000
CSP = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https://cdn.modrinth.com https://media.forgecdn.net; frame-ancestors 'none'"
_failures = {}  # client address -> times of recent wrong passwords


# ---------- sessions: a signed expiry time, so a restart does not log anyone out ----------

def _secret():
    conf = config.load()
    if not conf.get("secret"):
        config.save(secret=secrets.token_hex(32))
        conf = config.load()
    return conf["secret"].encode()


def make_token():
    expires = str(int(time.time()) + SESSION_DAYS * 86400)
    return expires + "." + hmac.new(_secret(), expires.encode(), hashlib.sha256).hexdigest()


def valid_token(token):
    expires, _, signature = (token or "").partition(".")
    good = hmac.new(_secret(), expires.encode(), hashlib.sha256).hexdigest()
    return expires.isdigit() and int(expires) > time.time() and hmac.compare_digest(signature, good)


def _locked(client):
    recent = [t for t in _failures.get(client, []) if time.time() - t < 300]
    _failures[client] = recent
    return len(recent) >= 10


class Handler(BaseHTTPRequestHandler):
    server_version = "abyssconsole"

    def log_message(self, *args):
        pass

    # ----- entry points -----
    def do_GET(self):
        self.handle_request("GET")

    def do_POST(self):
        self.handle_request("POST")

    def handle_request(self, method):
        url = urlparse(self.path)
        try:
            if not url.path.startswith("/api/"):
                return self.static(url.path) if method == "GET" else self.send_json({"error": "Not found."}, 404)
            query = dict(parse_qsl(url.query))
            if method == "POST" and self.headers.get("X-Panel") != "1":
                raise ApiError(403, "Missing X-Panel header.")
            if url.path == "/api/session":
                return self.send_json({"auth": self.logged_in(), "setup": config.has_password()})
            if url.path == "/api/login" and method == "POST":
                return self.login()
            if url.path == "/api/public" and method == "GET":  # no password: only what the owner shared
                return self.send_json(public.view())
            if url.path == "/api/public/statistics" and method == "GET":
                days = query.get("days", "7")
                return self.send_json(public.statistics(query.get("name", ""), int(days) if days.isdigit() else 7))
            if url.path == "/api/public/action" and method == "POST":
                body = self.read_json()
                public.act(str(body.get("name", "")), str(body.get("action", "")))
                return self.send_json({"ok": True})
            if not self.logged_in():
                raise ApiError(401, "Please log in.")
            if url.path == "/api/logout" and method == "POST":
                return self.send_json({"ok": True}, cookie="mcp=; Max-Age=0; Path=/; HttpOnly; SameSite=Strict")
            if url.path == "/api/logout-others" and method == "POST":
                config.save(secret="")  # every signed session stops working, so this device gets a new one
                return self.send_json({"ok": True}, cookie=f"mcp={make_token()}; Max-Age={SESSION_DAYS * 86400}; Path=/; HttpOnly; SameSite=Strict")
            if url.path == "/api/password" and method == "POST":
                return self.password()
            if url.path == "/api/upload" and method == "POST":
                return self.upload(query)
            body = self.read_json() if method == "POST" else {}
            result = api.dispatch(method, url.path, body, query)
            if isinstance(result, api.FileResponse):
                return self.send_file(result)
            self.send_json(result)
        except ApiError as e:
            self.send_json({"error": str(e), **e.extra}, e.code)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:  # never show a traceback to the browser
            print(f"error in {method} {url.path}: {e!r}", file=sys.stderr)
            self.send_json({"error": "Something went wrong inside the panel. Details are in its log."}, 500)

    # ----- auth -----
    def logged_in(self):
        cookies = dict(p.strip().partition("=")[::2] for p in self.headers.get("Cookie", "").split(";"))
        return valid_token(cookies.get("mcp"))

    def login(self):
        client = self.client_address[0]
        if _locked(client):
            raise ApiError(429, "Too many wrong passwords. Try again in a few minutes.")
        if not config.check_password(str(self.read_json().get("password", ""))):
            _failures.setdefault(client, []).append(time.time())
            raise ApiError(401, "Wrong password.")
        cookie = f"mcp={make_token()}; Max-Age={SESSION_DAYS * 86400}; Path=/; HttpOnly; SameSite=Strict"
        self.send_json({"ok": True}, cookie=cookie)

    def password(self):
        client = self.client_address[0]
        if _locked(client):
            raise ApiError(429, "Too many wrong passwords. Try again in a few minutes.")
        body = self.read_json()
        if not config.check_password(str(body.get("old", ""))):
            _failures.setdefault(client, []).append(time.time())
            raise ApiError(403, "The current password is wrong.")
        new = str(body.get("new", ""))
        if len(new) < 8:
            raise ApiError(400, "The new password needs at least 8 characters.")
        config.set_password(new)
        config.save(secret="")  # signs out every other device
        self.send_json({"ok": True}, cookie=f"mcp={make_token()}; Max-Age={SESSION_DAYS * 86400}; Path=/; HttpOnly; SameSite=Strict")

    # ----- reading the request -----
    def read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_JSON:
            raise ApiError(413, "Request too large.")
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            raise ApiError(400, "Bad JSON.")
        if not isinstance(data, dict):
            raise ApiError(400, "Bad JSON.")
        return data

    def upload(self, query):
        """Stream a file from the browser into the Downloads folder. Needs a Content-Length."""
        name, kind = query.get("name", ""), query.get("kind", "")
        suffixes = api.UPLOAD_KINDS.get(kind)
        if kind == "file":  # file manager: any type, into the folder that is open
            folder, suffixes = files.upload_folder(query.get("path", "")), ""
        else:
            folder = config.DOWNLOADS
        if suffixes is None or not is_safe_filename(name) or not name.lower().endswith(suffixes):
            raise ApiError(400, "That file type is not accepted here.")
        size = int(self.headers.get("Content-Length") or 0)
        folder.mkdir(parents=True, exist_ok=True)
        if kind == "file" and (folder / name).exists():
            raise ApiError(409, f"{name} is already there. Rename or delete it first.")
        if size < 0 or size == 0 and kind != "file" or shutil.disk_usage(folder).free < size * 1.1:
            raise ApiError(413, "Empty upload or not enough free disk space.")
        tmp = folder / (name + ".part")
        try:
            with open(tmp, "wb") as out:
                left = size
                while left:
                    chunk = self.rfile.read(min(1 << 20, left))
                    if not chunk:
                        raise ApiError(400, "Upload was cut off.")
                    out.write(chunk)
                    left -= len(chunk)
            tmp.replace(folder / name)
        finally:
            tmp.unlink(missing_ok=True)
        self.send_json({"ok": True, "name": name})

    # ----- answering -----
    def headers_common(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", CSP)

    def send_json(self, data, code=200, cookie=None):
        raw = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.headers_common()
        self.end_headers()
        self.wfile.write(raw)

    def send_file(self, response):
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(response.path.stat().st_size))
        self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(response.name)}")
        self.headers_common()
        self.end_headers()
        try:
            with open(response.path, "rb") as f:
                shutil.copyfileobj(f, self.wfile, 1 << 20)
        finally:
            if response.temporary:
                response.path.unlink(missing_ok=True)

    def static(self, path):
        relative = "index.html" if path in ("/", "") else path.lstrip("/")
        target = (STATIC / relative).resolve()
        if STATIC.resolve() not in target.parents or not target.is_file():  # unknown paths get the app, so hash links work
            target = STATIC / "index.html"
        raw = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", (mimetypes.guess_type(target.name)[0] or "application/octet-stream")
                         + ("; charset=utf-8" if target.suffix in (".html", ".css", ".js", ".svg", ".json") else ""))
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-cache")
        self.headers_common()
        self.end_headers()
        self.wfile.write(raw)


def serve(host=None, port=None):
    conf = config.load()
    httpd = ThreadingHTTPServer((host or conf.get("host", "0.0.0.0"), port or conf["port"]), Handler)
    httpd.daemon_threads = True
    print(f"Panel running on http://{httpd.server_address[0]}:{httpd.server_address[1]}", flush=True)
    monitor.start()
    httpd.serve_forever()
