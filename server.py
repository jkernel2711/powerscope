"""PowerScope: see what your Mac is made of, how fast it is, and what it is doing right now.

    python3 server.py              opens http://127.0.0.1:7980
    python3 server.py --no-browser

Only this Mac can reach it: it listens on 127.0.0.1.
"""
import os

# every worker process uses one maths thread; this has to be set before numpy loads
for name in ("VECLIB_MAXIMUM_THREADS", "OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[name] = "1"

import json
import multiprocessing
import sys
import threading
import traceback
import urllib.parse
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import setup_env

if __name__ == "__main__":
    setup_env.ensure()

from lab import coderun, engine, mac, scoring, sensors, share

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("POWERSCOPE_PORT", 7980))
HOSTS = (f"127.0.0.1:{PORT}", f"localhost:{PORT}")
CHECKS = os.path.join(engine.FOLDER, "checks.txt")
PARTS = ("Screen", "Speakers", "Microphone", "Camera", "Keyboard", "Trackpad")


class Details:
    """Reading the Mac takes several seconds, so it happens in the background."""
    def __init__(self):
        self.data, self.done, self.lock = {}, threading.Event(), threading.Lock()
        self.refresh()

    def refresh(self):
        self.done.clear()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        with self.lock:
            try:
                data = mac.read()
                data["health"] = scoring.health(data["facts"])
                data["health_points"] = scoring.health_points(data["health"])
                self.data = data
            except Exception as exc:
                traceback.print_exc()
                self.data = {"error": f"The Mac details could not be read: {exc}"}
            self.done.set()

    def get(self):
        self.done.wait(120)
        return self.data


def checks(new=None):
    if new is not None:
        with open(CHECKS, "w", encoding="utf-8") as fh:
            json.dump({p: new[p] for p in PARTS if new.get(p) in ("Works", "Faulty")}, fh)
    try:
        with open(CHECKS, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


class Page(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=os.path.join(HERE, "web"), **kwargs)

    def log_message(self, *args):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def reply(self, body, status=200, kind="application/json", filename=None):
        data = body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body)).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(data)

    def report(self, run_id):
        run = engine.load(run_id)
        if not run:
            return None
        details = self.server.details.get()
        out = scoring.report(run, (details.get("facts") or {}).get("ram_gb", 0))
        out["chip"] = out["chip"] or details.get("chip", "")
        return out

    def do_GET(self):
        if self.headers.get("Host") not in HOSTS:
            return self.reply({"error": "Not allowed"}, 403)
        url = urllib.parse.urlsplit(self.path)
        run_id = dict(urllib.parse.parse_qsl(url.query)).get("run", "")
        app = self.server
        simple = {
            "/api/mac": lambda: app.details.get(), "/api/history": engine.history, "/api/checks": checks,
            "/api/tests": lambda: {"plans": engine.PLANS, "tests": engine.TESTS, "base": engine.BASE, "limits": engine.LIMITS},
            "/api/code": lambda: {"languages": {k: v[0] for k, v in app.code.languages.items()}, "heavy": coderun.heavy()},
        }
        try:
            if url.path in simple:
                return self.reply(simple[url.path]())
            if url.path == "/api/live":
                now, past, apps = app.sensors.view()
                return self.reply({"now": now, "past": past, "apps": apps, "run": app.engine.view()})
            if url.path in ("/api/report", "/api/pdf", "/api/share"):
                data = self.report(run_id)
                if not data:
                    return self.reply({"error": "That result no longer exists"}, 404)
                if url.path == "/api/report":
                    return self.reply(data)
                details = mac.public(app.details.get())
                if url.path == "/api/pdf":
                    return self.reply(share.pdf(data, details, checks()), kind="application/pdf", filename=f"PowerScope {run_id}.pdf")
                return self.reply(share.page(data, details), kind="text/html; charset=utf-8", filename=f"PowerScope {run_id}.html")
        except Exception as exc:
            traceback.print_exc()
            return self.reply({"error": f"Something went wrong: {exc}"}, 500)
        return super().do_GET()

    def do_POST(self):
        # other websites cannot send this header, so they cannot start tests or run code here
        if self.headers.get("Host") not in HOSTS or self.headers.get("X-PowerScope") != "1":
            return self.reply({"error": "Not allowed"}, 403)
        app = self.server
        try:
            size = int(self.headers.get("Content-Length") or 0)
            if not 0 <= size <= 300_000:
                return self.reply({"error": "That is too large"}, 413)
            data = json.loads(self.rfile.read(size) or b"{}")
            if not isinstance(data, dict):
                raise ValueError("Unexpected request")
            if self.path == "/api/start":
                if app.code.busy.locked():
                    raise ValueError("Wait for your program to finish first")
                app.engine.start(data.get("plan"), data.get("custom"))
            elif self.path == "/api/code":
                if app.engine.state["running"]:
                    raise ValueError("Wait for the test to finish first")
                return self.reply(app.code.run(data.get("lang"), data.get("code"), data.get("repeat", 3), data.get("limit", 20)))
            elif self.path == "/api/stop":
                app.engine.cancel.set()
            elif self.path == "/api/code/stop":
                app.code.cancel.set()
            elif self.path == "/api/gpu":
                app.engine.answer_gpu(data)
            elif self.path == "/api/delete":
                engine.delete(data.get("id"))
            elif self.path == "/api/checks":
                checks(data)
            elif self.path == "/api/refresh":
                app.details.refresh()
            else:
                return self.reply({"error": "Not found"}, 404)
            self.reply({"ok": True})
        except (ValueError, TypeError) as exc:
            self.reply({"error": str(exc)}, 400)
        except Exception as exc:
            traceback.print_exc()
            self.reply({"error": f"Something went wrong: {exc}"}, 500)


class App(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, address):
        if not isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError)):   # a closed tab is not an error
            super().handle_error(request, address)


def main():
    url = f"http://127.0.0.1:{PORT}"
    show = "--no-browser" not in sys.argv
    try:
        app = App(("127.0.0.1", PORT), Page)
    except OSError:
        print(f"Port {PORT} is in use. PowerScope is probably open already: {url}")
        if show:
            webbrowser.open(url)
        return
    app.sensors, app.details, app.code = sensors.Sensors(), Details(), coderun.Runner()
    app.sensors.start()
    app.engine = engine.Engine(app.sensors, app.details.get)
    print(f"PowerScope is open at {url}\nLeave this window open. Closing it quits PowerScope.", flush=True)
    if show:
        webbrowser.open(url)
    try:
        app.serve_forever()
    except KeyboardInterrupt:
        app.engine.cancel.set()
        app.code.cancel.set()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
