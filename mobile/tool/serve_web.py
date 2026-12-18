"""Serve the app's web build on the Wi-Fi so a phone can open it (and add it to the home screen).

Usage (from the project root, backend running on 127.0.0.1:5000):
    .venv\\Scripts\\python.exe mobile\\tool\\serve_web.py            # http://<laptop-ip>:5181
    .venv\\Scripts\\python.exe mobile\\tool\\serve_web.py --port 5181 --local-only

It serves mobile/build/web and forwards /api/... to the backend, so the page and the API share one
address: no CORS change and the backend can stay on 127.0.0.1. Build the app first:
    cd mobile; D:\\flutter\\bin\\flutter.bat build web --no-web-resources-cdn
"""
import argparse
import socket
import urllib.error
import urllib.request
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

WEB_ROOT = Path(__file__).resolve().parents[1] / "build" / "web"
HOP_HEADERS = {"connection", "transfer-encoding", "content-length", "keep-alive"}


def make_handler(backend: str):
    class Handler(SimpleHTTPRequestHandler):
        def _proxy(self):
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else None
            headers = {k: v for k, v in self.headers.items() if k.lower() not in ("host", *HOP_HEADERS)}
            request = urllib.request.Request(backend + self.path, data=body, headers=headers, method=self.command)
            try:
                response = urllib.request.urlopen(request, timeout=180)
            except urllib.error.HTTPError as error:
                response = error
            except OSError:
                data = b'{"error":{"code":"BACKEND_DOWN","message":"The backend is not running on the laptop. Start it with: flask run"}}'
                self.send_response(502)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            data = response.read()
            self.send_response(response.status if hasattr(response, "status") else response.code)
            for key, value in response.headers.items():
                if key.lower() not in HOP_HEADERS:
                    self.send_header(key, value)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path.startswith("/api/"):
                return self._proxy()
            return super().do_GET()

        def do_POST(self):
            return self._proxy()

        def do_PATCH(self):
            return self._proxy()

        def do_DELETE(self):
            return self._proxy()

        def log_message(self, fmt, *args):  # keep the window readable: API calls only
            if "/api/" in (args[0] if args else ""):
                super().log_message(fmt, *args)

    return Handler


def wifi_address() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))  # no packet is sent; picks the LAN interface
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, default=5181)
    parser.add_argument("--backend", default="http://127.0.0.1:5000")
    parser.add_argument("--local-only", action="store_true", help="only this laptop (127.0.0.1)")
    args = parser.parse_args()
    if not (WEB_ROOT / "index.html").exists():
        raise SystemExit(f"No web build in {WEB_ROOT}. Run: flutter build web --no-web-resources-cdn")
    host = "127.0.0.1" if args.local_only else "0.0.0.0"
    server = ThreadingHTTPServer((host, args.port), partial(make_handler(args.backend), directory=str(WEB_ROOT)))
    print(f"VastuNetra app on this laptop:  http://127.0.0.1:{args.port}")
    if not args.local_only:
        print(f"On your phone (same Wi-Fi):      http://{wifi_address()}:{args.port}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
