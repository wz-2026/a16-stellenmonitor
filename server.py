"""Local A16 Stellenmonitor server with independent A16 and keyword results."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading
import subprocess
import sys
import json
import os
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
SCAN_LOCK = threading.Lock()
# Use the existing scanner and its keyword-test behavior without changing scan.py.
KEYWORD_RUNNER = (
    "import sys, scan; "
    "from pathlib import Path; "
    "scan.OUT = Path(sys.argv.pop(1)); "
    "sys.exit(scan.main())"
)
HOSTS = {"localhost:8000", "127.0.0.1:8000"}
ORIGINS = {"http://localhost:8000", "http://127.0.0.1:8000"}


def configure_public_origin(value):
    """Allow one explicitly configured HTTPS origin for a private proxy."""
    value = value.strip().rstrip("/")
    if not value:
        return
    parsed = urlsplit(value)
    hostname = parsed.hostname
    if (parsed.scheme != "https" or not hostname or parsed.username or parsed.password
            or parsed.path or parsed.query or parsed.fragment
            or parsed.port not in (None, 443) or ":" in hostname
            or not all(ch.isalnum() or ch in ".-" for ch in hostname)):
        raise ValueError("A16_PUBLIC_ORIGIN muss eine genaue HTTPS-Adresse ohne Pfad sein.")
    HOSTS.update({hostname, hostname + ":443"})
    ORIGINS.add("https://" + hostname)


configure_public_origin(os.environ.get("A16_PUBLIC_ORIGIN", ""))


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT / "public"), **kwargs)

    def reply(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/api/scan":
            return self.reply(404, {"error": "Unbekannter Endpunkt."})
        if self.headers.get("X-A16-Scan") != "1" or self.headers.get("Host") not in HOSTS:
            return self.reply(403, {"error": "Zugriff verweigert."})
        origin = self.headers.get("Origin")
        if origin and origin not in ORIGINS:
            return self.reply(403, {"error": "Zugriff verweigert."})

        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 <= length <= 4096:
                raise ValueError("Invalid body length")
            body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
            if not isinstance(body, dict):
                raise ValueError("Invalid body")
            mode = body.get("mode", "a16")
            if mode not in ("a16", "keyword"):
                raise ValueError("Invalid mode")
            keyword = body.get("keyword", "")
            if mode == "keyword":
                if not isinstance(keyword, str):
                    raise ValueError("Invalid keyword")
                keyword = keyword.strip()
                if not keyword or len(keyword) > 120 or any(ord(ch) < 32 for ch in keyword):
                    raise ValueError("Invalid keyword")
        except (ValueError, UnicodeError):
            return self.reply(400, {"error": "Ungültiger Suchmodus oder ungültiges Stichwort."})

        if not SCAN_LOCK.acquire(blocking=False):
            return self.reply(409, {"error": "Suchlauf läuft bereits."})
        try:
            output = ROOT / "public" / ("results-keyword.json" if mode == "keyword" else "results.json")
            before = output.stat().st_mtime_ns if output.exists() else None
            if mode == "keyword":
                command = [sys.executable, "-B", "-u", "-c", KEYWORD_RUNNER,
                           str(output), "--test-keyword=" + keyword]
            else:
                command = [sys.executable, "-B", "-u", str(ROOT / "scan.py")]
            result = subprocess.run(command, cwd=ROOT)
            # The scanner returns 1 for an incomplete scan but still writes results.
            if result.returncode not in (0, 1) or not output.exists() or output.stat().st_mtime_ns == before:
                return self.reply(500, {"error": "Suchlauf fehlgeschlagen."})
            return self.reply(200, {"status": "finished", "mode": mode})
        except Exception as exc:
            print("Suchlauf fehlgeschlagen:", exc, flush=True)
            return self.reply(500, {"error": "Suchlauf fehlgeschlagen."})
        finally:
            SCAN_LOCK.release()


if __name__ == "__main__":
    print("A16 Stellenmonitor: http://127.0.0.1:8000", flush=True)
    ThreadingHTTPServer(("127.0.0.1", 8000), Handler).serve_forever()
