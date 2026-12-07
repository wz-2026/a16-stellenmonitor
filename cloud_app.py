"""A small WSGI server for personal, password-protected A16 hosting.

Run on Render with exactly one Gunicorn worker and multiple request threads.
The scanner runs in a separate subprocess; the browser polls short requests.
"""
from collections import deque
from http import HTTPStatus
from http.cookies import SimpleCookie, CookieError
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
import hashlib
import hmac
import html
import json
import os
import secrets
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parent
ASSETS = {
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json; charset=utf-8"),
    "/sw.js": ("sw.js", "application/javascript; charset=utf-8"),
    "/icon-192.png": ("icon-192.png", "image/png"),
    "/icon-512.png": ("icon-512.png", "image/png"),
}
RESULT_FILES = {"a16": "results.json", "keyword": "results-keyword.json"}
KEYWORD_RUNNER = (
    "import sys, scan; from pathlib import Path; "
    "scan.OUT = Path(sys.argv.pop(1)); sys.exit(scan.main())"
)
SESSION_AGE = 30 * 24 * 60 * 60
LOGIN_AGE = 10 * 60


class CloudApp:
    def __init__(self, password, secret, origin, data_dir, scan_runner=subprocess.run):
        if len(password) < 12 or len(secret) < 32:
            raise ValueError("Set A16_APP_PASSWORD (at least 12 characters) and A16_SECRET_KEY in Render.")
        self.password = password.encode("utf-8")
        self.key = hmac.new(secret.encode("utf-8"), self.password, hashlib.sha256).digest()
        self.origin = origin.rstrip("/")
        parsed = urlsplit(self.origin)
        if (parsed.scheme not in ("https", "http") or not parsed.hostname or parsed.username
                or parsed.password or parsed.path or parsed.query or parsed.fragment):
            raise ValueError("Invalid public origin.")
        self.secure = parsed.scheme == "https"
        if not self.secure and parsed.hostname not in ("localhost", "127.0.0.1"):
            raise ValueError("Use HTTPS for the hosted application.")
        self.hosts = {parsed.netloc.lower()}
        if self.secure and parsed.port in (None, 443):
            self.hosts.update({parsed.hostname.lower(), parsed.hostname.lower() + ":443"})
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.runner = scan_runner
        self.lock = threading.Lock()
        self.job = None
        self.failed_logins = deque()

    @classmethod
    def from_env(cls):
        origin = os.environ.get("RENDER_EXTERNAL_URL") or os.environ.get("A16_PUBLIC_ORIGIN") or "http://127.0.0.1:8000"
        data_dir = os.environ.get("A16_DATA_DIR") or str(Path(tempfile.gettempdir()) / "a16-stellenmonitor")
        return cls(os.environ.get("A16_APP_PASSWORD", ""), os.environ.get("A16_SECRET_KEY", ""), origin, data_dir)

    def _token(self, kind, duration):
        value = f"{kind}.{int(time.time()) + duration}.{secrets.token_urlsafe(24)}"
        signature = hmac.new(self.key, value.encode("ascii"), hashlib.sha256).hexdigest()
        return value + "." + signature

    def _valid_token(self, token, kind):
        try:
            if not token or len(token) > 200:
                return False
            purpose, expiration, nonce, signature = token.split(".")
            value = ".".join((purpose, expiration, nonce))
            wanted = hmac.new(self.key, value.encode("ascii"), hashlib.sha256).hexdigest()
            return purpose == kind and int(expiration) > time.time() and hmac.compare_digest(signature.encode("ascii"), wanted.encode("ascii"))
        except (ValueError, UnicodeError):
            return False

    def _cookie_value(self, env, name):
        try:
            raw = env.get("HTTP_COOKIE", "")
            if len(raw) > 8192:
                return ""
            cookie = SimpleCookie()
            cookie.load(raw)
            return cookie[name].value if name in cookie else ""
        except CookieError:
            return ""

    def _cookie(self, name, value, age):
        cookie = SimpleCookie()
        cookie[name] = value
        item = cookie[name]
        item["path"] = "/"
        item["httponly"] = True
        item["samesite"] = "Lax"
        item["max-age"] = age
        if self.secure:
            item["secure"] = True
        return ("Set-Cookie", item.OutputString())

    def _body(self, env, limit=4096):
        size = int(env.get("CONTENT_LENGTH") or "0")
        if not 0 <= size <= limit:
            raise ValueError("Invalid body length.")
        return env["wsgi.input"].read(size)

    def _response(self, start, status, body=b"", ctype="text/plain; charset=utf-8", headers=(), cache="no-store"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        result = [
            ("Content-Type", ctype), ("Content-Length", str(len(body))),
            ("Cache-Control", cache), ("X-Content-Type-Options", "nosniff"),
            ("X-Frame-Options", "DENY"), ("Referrer-Policy", "same-origin"),
            ("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; form-action 'self'; base-uri 'self'; object-src 'none'"),
        ]
        result.extend(headers)
        start(f"{status} {HTTPStatus(status).phrase}", result)
        return [body]

    def _json(self, start, status, payload):
        return self._response(start, status, json.dumps(payload, ensure_ascii=False), "application/json; charset=utf-8")

    def _redirect(self, start, location, headers=()):
        return self._response(start, 303, headers=[("Location", location), *headers])

    def _login_page(self, start, message="", status=200):
        token = self._token("login", LOGIN_AGE)
        page = """<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#123a35"><link rel="manifest" href="/manifest.webmanifest"><link rel="apple-touch-icon" href="/icon-192.png"><title>A16 Stellenmonitor</title><style>html{color-scheme:light dark}body{font:16px/1.5 system-ui;margin:0;background:#f4f6f3;color:#172e2a}header{background:#123a35;color:white;padding:26px 20px}header h1{margin:0}main{max-width:440px;margin:24px auto;padding:0 16px}form{background:white;border:1px solid #dce4df;border-radius:16px;padding:18px}label{font-weight:650;display:block}input,button{box-sizing:border-box;font:inherit;width:100%;padding:12px;margin:8px 0;border-radius:10px;border:1px solid #dce4df}button{background:#176353;color:white;font-weight:650}p{margin:0 0 12px}small{color:#60716c}@media(prefers-color-scheme:dark){body{background:#101b19;color:#e7f2ed}form{background:#1b2926;border-color:#354740}input{background:#101b19;color:#e7f2ed}}</style></head><body><header><h1>A16 Stellenmonitor</h1><p>Lörrach und Weil am Rhein</p></header><main><form method="post" action="/login"><h2>Anmelden</h2>"""
        page += ("<p role='alert'>" + html.escape(message) + "</p>") if message else ""
        page += '<input type="hidden" name="token" value="' + html.escape(token) + '"><label for="password">App-Passwort</label><input id="password" name="password" type="password" required autocomplete="current-password" maxlength="256"><button type="submit">Anmelden</button></form></main></body></html>'
        return self._response(start, status, page, "text/html; charset=utf-8", [self._cookie("a16_login", token, LOGIN_AGE)])

    def _same_origin(self, env):
        supplied = env.get("HTTP_ORIGIN")
        return supplied in (None, "", self.origin)

    def _login(self, env, start):
        # Safari may hide the Origin for a genuine form navigation. Accept a
        # hidden origin only here, with the existing signed token + cookie
        # validation below; never relax the scan API's origin checks.
        origin = env.get("HTTP_ORIGIN")
        fetch_site = env.get("HTTP_SEC_FETCH_SITE")
        if ((not self._same_origin(env) and origin != "null")
                or fetch_site not in (None, "", "same-origin", "none")):
            return self._login_page(start, "Anmeldung konnte nicht überprüft werden. Bitte erneut anmelden.", 403)
        try:
            form = parse_qs(self._body(env).decode("utf-8"), max_num_fields=4)
            token = form.get("token", [""])[0]
            candidate = form.get("password", [""])[0].encode("utf-8")
            if (not self._valid_token(token, "login") or
                    not hmac.compare_digest(token.encode("utf-8"), self._cookie_value(env, "a16_login").encode("utf-8"))):
                return self._login_page(start, "Bitte erneut anmelden.", 403)
        except (ValueError, UnicodeError):
            return self._login_page(start, "Ungültige Anfrage.", 400)
        with self.lock:
            now = time.monotonic()
            while self.failed_logins and self.failed_logins[0] < now - 120:
                self.failed_logins.popleft()
            if len(self.failed_logins) >= 12:
                return self._login_page(start, "Zu viele Anmeldeversuche. Bitte kurz warten.", 429)
            if len(candidate) > 1024 or not hmac.compare_digest(candidate, self.password):
                self.failed_logins.append(now)
                return self._login_page(start, "Falsches Passwort.", 401)
            self.failed_logins.clear()
        return self._redirect(start, "/", [
            self._cookie("a16_session", self._token("session", SESSION_AGE), SESSION_AGE),
            self._cookie("a16_login", "", 0),
        ])

    def _job_snapshot(self):
        with self.lock:
            return dict(self.job) if self.job else {"status": "idle"}

    def _start_scan(self, env, start):
        if env.get("HTTP_X_A16_SCAN") != "1" or not self._same_origin(env):
            return self._json(start, 403, {"error": "Zugriff verweigert."})
        try:
            if env.get("CONTENT_TYPE", "").split(";")[0].strip() != "application/json":
                raise ValueError("JSON required.")
            body = json.loads(self._body(env).decode("utf-8"))
            mode = body.get("mode") if isinstance(body, dict) else None
            if mode not in RESULT_FILES:
                raise ValueError("Invalid mode.")
            keyword = body.get("keyword", "") if mode == "keyword" else ""
            if mode == "keyword":
                if not isinstance(keyword, str):
                    raise ValueError("Invalid keyword.")
                keyword = keyword.strip()
                if not keyword or len(keyword) > 120 or any(ord(c) < 32 for c in keyword):
                    raise ValueError("Invalid keyword.")
        except (ValueError, UnicodeError):
            return self._json(start, 400, {"error": "Ungültiger Suchmodus oder ungültiges Stichwort."})
        with self.lock:
            if self.job and self.job["status"] == "running":
                active = dict(self.job)
                active["error"] = "Suchlauf läuft bereits."
                return self._json(start, 409, active)
            self.job = {
                "status": "running", "job_id": secrets.token_hex(16),
                "mode": mode, "keyword": keyword, "started_at": int(time.time()),
            }
            job = dict(self.job)
            try:
                threading.Thread(target=self._run_scan, args=(job,), daemon=True).start()
            except RuntimeError:
                self.job.update(status="error", error="Suchlauf konnte nicht gestartet werden.")
                return self._json(start, 500, dict(self.job))
        return self._json(start, 202, job)

    def _run_scan(self, job):
        # Write to a unique staging file so a failed scan never destroys earlier results.
        stage = self.data_dir / (".scan-" + job["job_id"] + ".json")
        result_path = self.data_dir / RESULT_FILES[job["mode"]]
        update = {"status": "error", "error": "Suchlauf fehlgeschlagen."}
        try:
            command = [sys.executable, "-B", "-u", "-c", KEYWORD_RUNNER, str(stage)]
            if job["mode"] == "keyword":
                command.append("--test-keyword=" + job["keyword"])
            completed = self.runner(command, cwd=ROOT, timeout=1800)
            if completed.returncode not in (0, 1) or not stage.is_file():
                raise RuntimeError("No scan output.")
            data = json.loads(stage.read_text(encoding="utf-8"))
            if (not isinstance(data, dict) or not data.get("scanned_at")
                    or not isinstance(data.get("jobs"), list) or not isinstance(data.get("sources"), list)
                    or (data.get("test_keyword") or "") != job["keyword"]):
                raise ValueError("Invalid scan output.")
            os.replace(stage, result_path)
            update = {"status": "finished"}
        except subprocess.TimeoutExpired:
            update["error"] = "Der Suchlauf hat zu lange gedauert. Bitte erneut versuchen."
        except Exception as exc:
            print("A16 search failed:", type(exc).__name__, flush=True)
        finally:
            for file in (stage, stage.with_suffix(".tmp")):
                try:
                    file.unlink(missing_ok=True)
                except OSError:
                    pass
            with self.lock:
                if self.job and self.job["job_id"] == job["job_id"]:
                    self.job.update(update, finished_at=int(time.time()))

    def __call__(self, env, start):
        path = env.get("PATH_INFO", "/")
        method = env.get("REQUEST_METHOD", "GET")
        if path == "/healthz" and method == "GET":
            return self._response(start, 200, "OK")
        if env.get("HTTP_HOST", "").lower() not in self.hosts:
            return self._response(start, 400, "Invalid host.")
        if path == "/robots.txt" and method == "GET":
            return self._response(start, 200, "User-agent: *\nDisallow: /\n")
        if path in ASSETS and method == "GET":
            name, content_type = ASSETS[path]
            try:
                return self._response(start, 200, (ROOT / "public" / name).read_bytes(), content_type)
            except OSError:
                return self._response(start, 404, "Not found.")
        if path == "/login":
            if method == "GET":
                if self._valid_token(self._cookie_value(env, "a16_session"), "session"):
                    return self._redirect(start, "/")
                return self._login_page(start)
            if method == "POST":
                return self._login(env, start)
            return self._login_page(start, "Bitte erneut anmelden.", 405)
        if not self._valid_token(self._cookie_value(env, "a16_session"), "session"):
            if method == "GET" and path in ("/", "/index.html"):
                return self._redirect(start, "/login")
            return self._json(start, 401, {"error": "Bitte anmelden."})
        if method == "GET" and path in ("/", "/index.html"):
            return self._response(start, 200, (ROOT / "public" / "index.html").read_bytes(), "text/html; charset=utf-8")
        if method == "GET" and path in ("/results.json", "/results-keyword.json"):
            try:
                body = (self.data_dir / path[1:]).read_bytes()
            except FileNotFoundError:
                return self._json(start, 404, {"error": "Noch keine Suchdaten vorhanden."})
            return self._response(start, 200, body, "application/json; charset=utf-8")
        if method == "GET" and path == "/api/scan/status":
            return self._json(start, 200, self._job_snapshot())
        if method == "POST" and path == "/api/scan":
            return self._start_scan(env, start)
        return self._json(start, 404, {"error": "Nicht gefunden."})


# Gunicorn imports this WSGI application. Missing secrets fail closed.
application = CloudApp.from_env()
