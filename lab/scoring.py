"""Points, ratings and plain-word advice. 1000 points = PowerScope's reference laptop, a mid-range machine."""

SINGLE = {"integer": 3, "float": 100, "matrix": 35, "compress": 20, "hash": 1000, "sort": 100, "text": 350}
MULTI = {"integer": 16, "float": 400, "matrix": 125, "compress": 95, "hash": 5000, "sort": 400, "text": 1400}
RAM = {"read": 18, "write": 30, "copy": 13}
DRIVE = {"seq_read": 2000, "seq_write": 1200, "rand_read": 10000, "rand_write": 15000}
GPU = {"webgpu": 300, "webgl": 520, "webgl2": 520}
WEIGHT = {"Single core": 3, "Multi core": 3, "Memory": 1.5, "Drive": 1.5, "Graphics": 1}
ABOUT = {"Single core": "How quick everyday apps feel", "Multi core": "Big jobs that use every core",
         "Memory": "Moving data in and out of memory", "Drive": "Opening, saving and copying files", "Graphics": "Games, 3D and effects"}
GRADES = ((1600, "A+", "Excellent"), (1250, "A", "Very good"), (950, "B", "Good"),
          (700, "C", "Fine for everyday work"), (450, "D", "Slow"), (0, "E", "Very slow"))
USES = (("Web and video calls", {"Single core": 600}, 8), ("Office and study", {"Single core": 650, "Drive": 400}, 8),
        ("Coding", {"Single core": 850, "Multi core": 800, "Drive": 600}, 8), ("Photo editing", {"Multi core": 900, "Memory": 800}, 8),
        ("Video editing", {"Multi core": 1200, "Memory": 900, "Graphics": 1500}, 16),
        ("Virtual machines", {"Multi core": 1100, "Memory": 900}, 16), ("Modern games", {"Single core": 900, "Graphics": 2000}, 16))


def points(values, reference):
    """Geometric mean, so one very fast result cannot hide a slow one."""
    total, count = 1.0, 0
    for name, usual in reference.items():
        if values.get(name):
            total, count = total * values[name] / usual, count + 1
    return round(total ** (1 / count) * 1000) if count else None


def score(results, all_cores):
    out = {}
    if "cpu" in results:
        work = results["cpu"]["kernels"]
        out["Single core"] = points({n: w["single"] for n, w in work.items()}, SINGLE)
        if results["cpu"]["threads"] >= all_cores:
            out["Multi core"] = points({n: w["multi"] for n, w in work.items()}, MULTI)
    if "ram" in results:
        out["Memory"] = points(results["ram"], RAM)
    if "disk" in results:
        out["Drive"] = points(results["disk"], DRIVE)
    gpu = results.get("gpu") or {}
    if gpu.get("valid") and gpu.get("gflops"):
        out["Graphics"] = round(gpu["gflops"] / GPU.get(gpu["api"], 300) * 1000)
    return {k: v for k, v in out.items() if v}


def overall(scores):
    if len(scores) < 3:
        return None
    return round(sum(v * WEIGHT[k] for k, v in scores.items()) / sum(WEIGHT[k] for k in scores))


def grade(value):
    return next(([letter, words] for floor, letter, words in GRADES if value >= floor), None) if value else None


def health(facts):
    """[[level, title, advice]] from facts alone, no test needed."""
    out, cell, ram = [], facts.get("battery"), facts.get("ram_gb", 0)
    add = lambda *note: out.append(list(note))
    if cell:
        h = cell["health"]
        add("good" if h >= 80 else "warn" if h >= 60 else "bad", f"Battery at {h}% of new",
            f"{cell['cycles']} charge cycles so far." if h >= 80 else "It runs out sooner than it used to. Plan a replacement.")
    for d in facts.get("drives", []):
        good = d["smart"] in ("Verified", None)
        add("good" if good else "bad", "Drive is healthy" if good else f"Drive reports {d['smart']}",
            "It passes its own SMART check." if good else "Back up your files today.")
    for v in facts.get("volumes", []):
        if v["free"] / max(1, v["total"]) < 0.12:
            add("warn", f"{v['name']} is nearly full", f"{v['free'] / 1e9:.0f} GB left. macOS slows down without spare room.")
    add("good" if ram >= 16 else "warn" if ram >= 8 else "bad", f"{ram} GB of memory",
        "Plenty for most work." if ram >= 16 else "Fine for the basics, tight for heavy work.")
    if facts.get("filevault") is not None:
        add("good" if facts["filevault"] else "warn", f"FileVault is {'on' if facts['filevault'] else 'off'}",
            "Your files are encrypted." if facts["filevault"] else "Turn it on in System Settings, Privacy & Security.")
    if facts.get("firewall") is not None:
        add("good" if facts["firewall"] else "warn", f"Firewall is {'on' if facts['firewall'] else 'off'}",
            "Incoming connections are filtered." if facts["firewall"] else "Turn it on in System Settings, Network, Firewall.")
    if facts.get("background", 0) > 10:
        add("warn", f"{facts['background']} programs start by themselves", "Trim them in System Settings, General, Login Items.")
    if facts.get("uptime_days", 0) > 7:
        add("warn", f"On for {facts['uptime_days']:.0f} days", "A restart clears out slowdowns.")
    return out


def health_points(notes):
    return max(0, 100 - sum({"bad": 20, "warn": 7}.get(n[0], 0) for n in notes))


def notes(run, titles):
    r, s, out = run["results"], run["samples"], []
    add = lambda *note: out.append(list(note))
    if run["stopped"]:
        add("bad", run["stopped"], "These results are only part of the test.")
    heat = [x["heat"] for x in s if x.get("heat") is not None]
    if heat:
        hot = max(heat)
        add(*(("good", "Stayed cool", "macOS reported normal heat from start to finish.") if hot == 0 else
              ("good", "Warmed up, kept its speed", "macOS reported fair heat and no slowdown.") if hot == 1 else
              ("bad", "Got hot enough to slow down", "Use it on a hard surface with the vents clear, then test again.")))
    kept = (r.get("stress") or {}).get("kept")
    if kept is not None:
        add("good" if kept >= 85 else "warn" if kept >= 65 else "bad", f"Kept {kept:.0f}% of its speed under long load",
            "Long exports and builds will run at close to full speed." if kept >= 85 else "Long jobs run somewhat slower than short ones.")
    check = r.get("integrity")
    if check:
        if check["errors"]:
            add("bad", f"{check['errors']} memory errors", "Run Apple Diagnostics: hold the power button while starting up.")
        elif check["checked_gb"]:
            add("good", "Memory has no errors", f"{check['checked_gb']:.0f} GB written and read back.")
        else:
            add("warn", "Memory check skipped", "Too little free memory. Close some apps and try again.")
    if r.get("disk"):
        read = r["disk"]["seq_read"]
        add("good" if read >= 400 else "warn", f"Drive reads {read:,.0f} MB every second", "Fast storage." if read >= 1500 else "Usable, but not fast.")
    gpu = r.get("gpu") or {}
    if gpu and not gpu.get("valid"):
        why = gpu.get("invalid_reason") or "the test was disturbed"
        add("bad", "Graphics did not get a score", f"{why[:1].upper()}{why[1:]}. Keep the PowerScope tab in front and run it again.")
    elif gpu.get("estimated"):
        add("warn", "Graphics is an estimate", "This browser could not use WebGPU. Chrome, Edge and Safari 26 can.")
    if gpu.get("warning"):
        add("warn", "Graphics looks low", gpu["warning"])
    if any(x.get("plugged") is False for x in s):
        add("warn", "Ran on battery", "Plug in and test again to see its full speed.")
    for key, why in run["errors"].items():
        add("bad", f"{titles.get(key, key)} did not finish", why)
    return out


def uses(scores, ram):
    out = []
    for name, needs, want in USES:
        missing = [p for p in needs if p not in scores]
        if missing:
            out.append({"name": name, "level": "Not tested", "tone": "none", "why": f"Needs a {' and '.join(missing).lower()} score."})
            continue
        weakest = min(needs, key=lambda p: scores[p] / needs[p])
        ratio, why = scores[weakest] / needs[weakest], f"{weakest} matters most here."
        if ram and ram < want:
            ratio, why = min(ratio, ram / want + 0.2), f"{want} GB of memory is recommended. This Mac has {ram} GB."
        level, tone = (("Great", "good") if ratio >= 1.25 else ("Good", "good") if ratio >= 0.95 else
                       ("Okay", "warn") if ratio >= 0.65 else ("Struggles", "bad"))
        out.append({"name": name, "level": level, "tone": tone, "why": "More power than it needs." if ratio >= 1.25 else why})
    return out


def report(run, ram):
    """One saved run, ready to show. The page, the shared page and the PDF all use this."""
    r, scores, total = run["results"], run["scores"], run["overall"]
    times = lambda v: f"{v / 1000:.1f}x" if v >= 1000 else f"{v / 10:.0f}%"
    metrics = []

    def group(title, values, reference, labels, unit=None):
        metrics.append({"title": title, "rows": [
            {"name": labels[n][0], "value": values[n], "unit": unit or labels[n][1], "usual": usual, "points": round(values[n] / usual * 1000)}
            for n, usual in reference.items() if values.get(n)]})
    if "cpu" in r:
        work = r["cpu"]["kernels"]
        labels = {n: (w["label"], w["unit"]) for n, w in work.items()}
        group("One core", {n: w["single"] for n, w in work.items()}, SINGLE, labels)
        group(f"All {r['cpu']['threads']} cores", {n: w["multi"] for n, w in work.items()}, MULTI, labels)
    if "ram" in r:
        group("Memory", r["ram"], RAM, {"read": ("Read",), "write": ("Write",), "copy": ("Copy",)}, "GB/s")
    if "disk" in r:
        group("Drive", r["disk"], DRIVE, {"seq_read": ("Big file, read", "MB/s"), "seq_write": ("Big file, write", "MB/s"),
                                          "rand_read": ("Small files, read", "per s"), "rand_write": ("Small files, write", "per s")})
    parts = [{"name": n, "score": v, "about": ABOUT[n], "times": times(v)} for n, v in scores.items()]
    if total:
        best, worst = max(parts, key=lambda p: p["score"]), min(parts, key=lambda p: p["score"])
        headline = f"{run['grade'][1]}. {times(total)} the speed of our reference laptop."
        summary = f"{best['name']} is the strongest part at {best['times']}. {worst['name']} is the most modest at {worst['times']}."
    else:
        headline, summary = "Not enough tested for one overall score.", "Run a Quick or Full test to rate the whole Mac."
    return {"id": run["id"], "plan": run["plan"], "when": run["when"], "seconds": run["seconds"], "mac": run.get("laptop", ""),
            "chip": run.get("chip", ""), "overall": total, "grade": run["grade"], "headline": headline, "summary": summary,
            "parts": parts, "metrics": metrics, "uses": uses(scores, ram), "notes": run["notes"],
            "load": [s.get("cpu") for s in run["samples"]], "watts": [s.get("watts") for s in run["samples"]],
            "scaling": (r.get("scaling") or {}).get("points"), "delay": (r.get("latency") or {}).get("points"),
            "stress": (r.get("stress") or {}).get("timeline"), "kept": (r.get("stress") or {}).get("kept"),
            "integrity": r.get("integrity"), "internet": r.get("internet"), "gpu": r.get("gpu")}
