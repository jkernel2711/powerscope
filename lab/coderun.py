"""Runs the user's own programs and times them: wall time, processor time and peak memory."""
import glob
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

PROGRAMS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "programs")


def languages():
    works = lambda *cmd: shutil.which(cmd[0]) and subprocess.run(cmd, capture_output=True).returncode == 0
    found = {"python": ("Python", "main.py", None, [sys.executable, "main.py"])}
    if works("node", "--version"):
        found["javascript"] = ("JavaScript", "main.js", None, [shutil.which("node"), "main.js"])
    if works("xcode-select", "-p"):       # without it, clang only opens an install window
        flags = ["-O3", "-march=native", "-pthread", "-o", "main"]
        found["c"] = ("C", "main.c", ["clang", "main.c", *flags], ["./main"])
        found["cpp"] = ("C++", "main.cpp", ["clang++", "-std=c++17", "main.cpp", *flags], ["./main"])
    if works("javac", "-version"):
        found["java"] = ("Java", "Main.java", ["javac", "Main.java"], ["java", "-cp", ".", "Main"])
    return found


def heavy():
    out = []
    for path in sorted(glob.glob(os.path.join(PROGRAMS, "*.cpp"))):
        with open(path, encoding="utf-8") as fh:
            out.append({"name": os.path.basename(path)[3:-4].replace("_", " ").capitalize(), "lang": "cpp", "code": fh.read()})
    return out


class Runner:
    def __init__(self):
        self.languages, self.busy, self.cancel = languages(), threading.Lock(), threading.Event()

    def _go(self, command, folder, limit):
        log = os.path.join(folder, "output.txt")
        with open(log, "wb") as out:
            start = time.perf_counter()
            child = subprocess.Popen(command, cwd=folder, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
            why = None
            while True:
                pid, status, used = os.wait4(child.pid, os.WNOHANG)     # wait4 reports exactly this program's use
                if pid:
                    break
                why = ("Stopped." if self.cancel.is_set() else f"Stopped after {limit} seconds, the time limit." if time.perf_counter() - start > limit
                       else "Stopped: it printed more than 5 MB." if os.path.getsize(log) > 5e6 else None)
                if why:
                    os.killpg(child.pid, signal.SIGKILL)
                    _, status, used = os.wait4(child.pid, 0)
                    break
                time.sleep(0.002)
            wall = time.perf_counter() - start
        child.returncode = os.WEXITSTATUS(status) if os.WIFEXITED(status) else -os.WTERMSIG(status)
        with open(log, "rb") as fh:
            printed = fh.read(6000).decode("utf-8", "replace")
        if not why and child.returncode:
            why = f"It ended with an error (code {child.returncode})."
        return {"ms": round(wall * 1000, 1), "cpu_ms": round((used.ru_utime + used.ru_stime) * 1000, 1),
                "peak_mb": round(used.ru_maxrss / 2 ** 20, 1), "printed": printed, "why": why}

    def run(self, lang, code, repeat, limit):
        if lang not in self.languages:
            raise ValueError("That language is not installed on this Mac")
        if not isinstance(code, str) or not code.strip():
            raise ValueError("There is no code to run")
        repeat, limit = max(1, min(10, int(repeat))), max(1, min(600, int(limit)))
        if not self.busy.acquire(blocking=False):
            raise ValueError("Another program is still running")
        try:
            self.cancel.clear()
            _, name, build, command = self.languages[lang]
            with tempfile.TemporaryDirectory(prefix="powerscope-") as folder:
                with open(os.path.join(folder, name), "w", encoding="utf-8") as fh:
                    fh.write(code)
                out = {"ok": False, "times": [], "build_ms": None}
                if build:
                    made = self._go(build, folder, 60)
                    if made["why"]:
                        return {**out, "printed": made["printed"], "why": "It did not compile."}
                    out["build_ms"] = made["ms"]
                tries = []
                for _ in range(repeat):
                    tries.append(self._go([os.path.join(folder, "main")] if command == ["./main"] else command, folder, limit))
                    if tries[-1]["why"]:
                        return {**out, "printed": tries[-1]["printed"], "why": tries[-1]["why"]}
                best = min(tries, key=lambda t: t["ms"])
                return {**out, "ok": True, "times": [t["ms"] for t in tries], "best": best["ms"], "printed": best["printed"], "why": None,
                        "cores": round(best["cpu_ms"] / max(best["ms"], 0.1), 1), "peak_mb": max(t["peak_mb"] for t in tries)}
        finally:
            self.busy.release()
