"""Runs the tests one after another, watches the heat, and saves the result."""
import json
import os
import re
import subprocess
import threading
import time
import traceback

from . import drive, graphics, internet, memory, processor, scoring

FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "results")
CORES = os.cpu_count() or 1
TESTS = {"cpu": ["Processor", "Seven kinds of work, on one core and then on all of them"],
         "scaling": ["Core scaling", "How much each extra core adds"], "ram": ["Memory speed", "Read, write and copy"],
         "latency": ["Memory delay", "Read time from the smallest cache out to main memory"],
         "integrity": ["Memory errors", "Fills free memory with patterns and reads them back"],
         "disk": ["Drive speed", "Big files and thousands of tiny ones"], "gpu": ["Graphics", "Matrix maths on the GPU, in this browser tab"],
         "stress": ["Heat stress", "Every core flat out, to see if speed drops"], "internet": ["Internet", "Download, upload and ping"]}
EVERYTHING = [t for t in TESTS if t != "internet"]
BASE = {"cpu_seconds": 4, "ram_seconds": 6, "integrity_percent": 40, "integrity_seconds": 20, "disk_mb": 1024,
        "disk_seconds": 4, "gpu_seconds": 12, "stress_seconds": 60, "threads": 0, "drive": "/"}
LIMITS = {"cpu_seconds": (2, 60), "ram_seconds": (4, 60), "integrity_percent": (10, 85), "integrity_seconds": (10, 600),
          "disk_mb": (256, 8192), "disk_seconds": (2, 60), "gpu_seconds": (5, 300), "stress_seconds": (30, 3600), "threads": (0, CORES)}
PLANS = {
    "quick": {"name": "Quick", "minutes": "1 to 2 min", "about": "A score for the main parts", "tests": ["cpu", "ram", "disk", "gpu"],
              "cpu_seconds": 2, "ram_seconds": 4, "disk_mb": 256, "disk_seconds": 2, "gpu_seconds": 8},
    "full": {"name": "Full", "minutes": "About 4 min", "about": "Everything, plus one minute of heat", "tests": EVERYTHING},
    "extreme": {"name": "Extreme", "minutes": "About 15 min", "about": "Longer runs and 8 minutes of heat", "tests": EVERYTHING, "cpu_seconds": 8,
                "ram_seconds": 12, "integrity_percent": 75, "integrity_seconds": 90, "disk_mb": 4096, "disk_seconds": 8,
                "gpu_seconds": 60, "stress_seconds": 480},
    "torture": {"name": "Torture", "minutes": "About 40 min", "about": "Half an hour flat out", "tests": EVERYTHING, "cpu_seconds": 10,
                "ram_seconds": 16, "integrity_percent": 85, "integrity_seconds": 180, "disk_mb": 8192, "disk_seconds": 15,
                "gpu_seconds": 180, "stress_seconds": 1800}}


class Stopped(Exception):
    pass


def plan_for(name, custom):
    if name in PLANS:
        return {**BASE, **PLANS[name]}
    if name != "custom" or not isinstance(custom, dict):
        raise ValueError("There is no test with that name")
    plan = {**BASE, "name": "Custom", "tests": [t for t in TESTS if t in (custom.get("tests") or [])]}
    if not plan["tests"]:
        raise ValueError("Pick at least one test")
    for key, (low, high) in LIMITS.items():
        if isinstance(custom.get(key), (int, float)):
            plan[key] = int(max(low, min(high, custom[key])))
    where = str(custom.get("drive") or "/")
    if where != "/" and not (where.startswith("/Volumes/") and os.path.ismount(where)):
        raise ValueError("That drive is not connected")
    plan["drive"] = where
    return plan


class Engine:
    def __init__(self, sensors, mac):
        self.sensors, self.mac = sensors, mac        # mac: function returning the details of this Mac
        self.lock, self.cancel = threading.Lock(), threading.Event()
        self.state, self.gpu_ask, self.gpu_reply, self.hot_since = {"running": False}, None, None, None
        os.makedirs(FOLDER, exist_ok=True)

    def start(self, name, custom=None):
        plan = plan_for(name, custom)
        with self.lock:
            if self.state["running"]:
                raise ValueError("A test is already running")
            self.cancel.clear()
            self.state = {"running": True, "plan": plan["name"], "progress": 0, "message": "Getting ready", "readings": [],
                          "started": time.time(), "saved": None, "steps": [{"key": t, "title": TESTS[t][0], "status": "waiting"} for t in plan["tests"]]}
        threading.Thread(target=self._run, args=(plan,), daemon=True).start()

    def view(self):
        return {**self.state, "gpu": self.gpu_ask}

    def answer_gpu(self, reply):
        if self.gpu_ask and reply.get("id") == self.gpu_ask["id"]:
            self.gpu_reply = reply

    def _say(self, label, value):
        self.state["readings"] = (self.state["readings"] + [[label, value]])[-30:]

    def _tick(self, index, count, share, message):
        if self.cancel.is_set():
            raise Stopped("Stopped by you")
        if (self.sensors.now.get("heat") or 0) < 3:
            self.hot_since = None
        elif not self.hot_since:
            self.hot_since = time.time()
        elif time.time() - self.hot_since > 4:
            raise Stopped("Stopped for safety: macOS reported critical heat")
        self.state["progress"] = (index + max(0, min(1, share))) / count
        if message:
            self.state["message"] = message

    def _run(self, plan):
        began, results, errors, stopped = time.time(), {}, {}, None
        self.sensors.record()
        awake = subprocess.Popen(["caffeinate", "-dims", "-w", str(os.getpid())])
        steps = self.state["steps"]
        try:
            for i, step in enumerate(steps):
                step["status"] = "running"
                try:
                    tick = lambda share, message=None, i=i: self._tick(i, len(steps), share, message)
                    tick(0, step["title"])
                    results[step["key"]] = getattr(self, "_" + step["key"])(plan, tick)
                    step["status"] = "done"
                except Stopped:
                    step["status"] = "stopped"
                    raise
                except Exception as exc:
                    traceback.print_exc()
                    errors[step["key"]], step["status"] = str(exc) or type(exc).__name__, "failed"
        except Stopped as exc:
            stopped = str(exc)
        finally:
            awake.terminate()
            awake.wait()
            self.gpu_ask = None
            samples = self.sensors.finish()
        try:
            self.state["message"] = "Saving"
            self.state["saved"] = self._save(plan, began, results, errors, stopped, samples)
        except Exception as exc:
            traceback.print_exc()
            self.state["message"] = f"The result could not be saved: {exc}"
        self.state["running"] = False

    # ---- the tests ----
    def _cpu(self, plan, tick):
        workers, out = plan["threads"] or CORES, {}
        for i, name in enumerate(processor.SCORED):
            work = processor.WORK[name]
            entry = {"label": work.label, "unit": work.unit}
            for j, (mode, count) in enumerate((("single", 1), ("multi", workers))):
                where = "one core" if count == 1 else f"{count} cores"
                entry[mode], _ = processor.run(name, count, plan["cpu_seconds"], lambda f: tick(
                    (i * 2 + j + f) / len(processor.SCORED) / 2, f"{work.label} on {where}"))
                self._say(f"{work.label}, {where}", f"{entry[mode]:,.0f} {work.unit}")
            out[name] = entry
        return {"kernels": out, "threads": workers}

    def _scaling(self, plan, tick):
        counts, points = sorted({c for c in (1, 2, 4, 6, 8, 12, 16, 24, 32) if c < CORES} | {CORES}), []
        for i, count in enumerate(counts):
            rate, _ = processor.run("heat", count, max(2, plan["cpu_seconds"] / 2),
                                    lambda f: tick((i + f) / len(counts), f"Heavy work on {count} of {CORES} cores"))
            points.append([count, round(rate, 1)])
        gain = round(points[-1][1] / points[0][1], 1) if points[0][1] else 0
        self._say(f"{CORES} cores against one", f"{gain}x faster")
        return {"points": points, "speedup": gain}

    def _ram(self, plan, tick):
        out = memory.speed(plan["ram_seconds"], lambda f: tick(f, "Reading, writing and copying memory"))
        for name, rate in out.items():
            self._say(f"Memory {name}", f"{rate:,.0f} GB/s")
        return out

    def _latency(self, plan, tick):
        out = memory.delay(plan["ram_seconds"], lambda f: tick(f, "Timing single reads, from cache to main memory"))
        self._say("Memory delay", f"{out['points'][-1][1]:.1f} ns")
        return out

    def _integrity(self, plan, tick):
        out = memory.errors(plan["integrity_percent"], plan["integrity_seconds"], lambda f: tick(f, "Writing patterns and reading them back"))
        self._say("Memory checked", f"{out['checked_gb']:,.0f} GB, {out['errors']} errors")
        return out

    def _disk(self, plan, tick):
        out = drive.run(plan["drive"], plan["disk_mb"], plan["disk_seconds"], lambda f: tick(f, "Writing and reading test files"))
        self._say("Big file read", f"{out['seq_read']:,.0f} MB/s")
        self._say("Big file write", f"{out['seq_write']:,.0f} MB/s")
        return out

    def _stress(self, plan, tick):
        workers, seconds = plan["threads"] or CORES, plan["stress_seconds"]
        _, line = processor.run("heat", workers, seconds, lambda f: tick(f, f"All {workers} cores flat out, {int(seconds * (1 - f))} s to go"))
        kept = None
        if len(line) >= 12:
            n = max(3, len(line) // 8)
            early, late = sum(v for _, v in line[1:n + 1]) / n, sum(v for _, v in line[-n:]) / n
            kept = round(min(100, late / early * 100), 1) if early else None
            self._say("Speed kept under load", f"{kept:.0f}%")
        return {"seconds": seconds, "threads": workers, "kept": kept, "timeline": line}

    def _internet(self, plan, tick):
        out = internet.run(10, lambda f: tick(f, "Testing your connection"))
        self._say("Download", f"{out['down']:,.0f} Mbps")
        return out

    def _gpu(self, plan, tick):
        seconds, began = plan["gpu_seconds"], time.time()
        self.gpu_reply, self.gpu_ask = None, {"id": f"{began:.3f}", "seconds": seconds}
        while self.gpu_reply is None:
            waited = time.time() - began
            if waited > seconds + 75:
                raise RuntimeError("The browser did not answer. Keep the PowerScope tab open and in front.")
            tick(min(0.95, waited / (seconds + 2)), "Graphics test. Keep this tab in front.")
            time.sleep(0.2)
        reply, self.gpu_ask = self.gpu_reply, None
        if reply.get("error"):
            raise RuntimeError(str(reply["error"])[:200])
        out = {k: str(reply.get(k) or "")[:160] for k in ("api", "renderer", "browser", "timer", "invalid_reason", "fallback_reason")}
        out.update({k: float(reply[k]) if isinstance(reply.get(k), (int, float)) else None
                    for k in ("gflops", "gflops_fp16", "bandwidth", "batches", "batch_ms", "spread", "kept")})
        out.update(valid=bool(reply.get("valid")), estimated=bool(reply.get("estimated")), plugged=self.sensors.now.get("plugged"))
        chip = self.mac().get("gpu") or {}
        found = graphics.problem(out, chip.get("name"), chip.get("cores")) if out["valid"] else None
        if found and found[0] == "impossible":
            out.update(valid=False, invalid_reason=found[1])
        elif found:
            out["warning"] = found[1]
        tick(0.96, "Direct graphics test")
        out["native"] = graphics.native(4, self.cancel.is_set)
        if out["valid"]:
            self._say("Graphics", f"{out['gflops']:,.0f} GFLOPS")
        return out

    def _save(self, plan, began, results, errors, stopped, samples):
        mac, when = self.mac(), time.localtime(began)
        scores = scoring.score(results, CORES)
        total = scoring.overall(scores)
        run = {"id": time.strftime("%Y%m%d-%H%M%S", when), "plan": plan["name"], "when": time.strftime("%d %b %Y, %H:%M", when),
               "seconds": round(time.time() - began), "stopped": stopped, "laptop": mac.get("name", ""), "chip": mac.get("chip", ""),
               "results": results, "errors": errors, "scores": scores, "overall": total, "grade": scoring.grade(total),
               "samples": [{k: s.get(k) for k in ("cpu", "watts", "heat", "plugged")} for s in samples]}
        run["notes"] = scoring.notes(run, {k: v[0] for k, v in TESTS.items()})
        path = os.path.join(FOLDER, run["id"] + ".json")
        with open(path + ".part", "w", encoding="utf-8") as fh:
            json.dump(run, fh)
        os.replace(path + ".part", path)
        return run["id"]


def load(run_id):
    if not re.fullmatch(r"\d{8}-\d{6}", str(run_id)):
        return None
    try:
        with open(os.path.join(FOLDER, run_id + ".json"), encoding="utf-8") as fh:
            run = json.load(fh)
    except (OSError, ValueError):
        return None
    run["notes"] = scoring.notes(run, {k: v[0] for k, v in TESTS.items()})   # today's wording for old results too
    return run


def delete(run_id):
    if not load(run_id):
        raise ValueError("That result is already gone")
    os.remove(os.path.join(FOLDER, run_id + ".json"))


def history():
    runs = (load(f[:-5]) for f in sorted(os.listdir(FOLDER), reverse=True) if f.endswith(".json"))
    return [{k: r.get(k) for k in ("id", "plan", "when", "seconds", "scores", "overall", "grade", "stopped")} for r in runs if r]
