"""Checks the browser's graphics result, and measures the GPU directly when MLX is installed."""
import platform
import re
import statistics
import time

# rough peak fp32 GFLOPS per graphics core, by chip generation
PER_CORE = {1: 325, 2: 360, 3: 410, 4: 450, 5: 700}


def problem(result, chip, cores):
    """Why a result cannot be right, or None. Peak speed is the hard ceiling."""
    found = re.search(r"\bM(\d)\b", chip or "")
    if not (found and cores and int(found[1]) in PER_CORE and result.get("gflops")):
        return None
    peak = PER_CORE[int(found[1])] * cores
    if result["gflops"] > peak * 1.5:
        return "impossible", (f"the browser reported {result['gflops']:,.0f} GFLOPS, but this chip peaks "
                              f"near {peak:,.0f}, so its timer was wrong")
    if result["gflops"] < peak * 0.12:
        return "low", (f"{result['gflops']:,.0f} GFLOPS is low for this chip. A background tab, battery power or "
                       "another app may have held it back.")
    return None


def native(seconds, cancelled):
    if platform.machine() != "arm64":
        return None
    try:
        import mlx.core as mx
    except Exception:
        return {"available": False}

    def rate(kind, n=4096):
        a, b = mx.random.normal((n, n)).astype(kind), mx.random.normal((n, n)).astype(kind)
        mx.eval(a, b)

        def go(k):
            t = time.perf_counter()
            mx.eval([a @ b + i for i in range(k)])
            return time.perf_counter() - t
        k = 1
        for _ in range(5):
            k = max(1, min(k * 8, round(k * 0.15 / max(go(k), 1e-4))))
        rates, end = [], time.time() + seconds
        while time.time() < end and not cancelled():
            rates.append(2 * n ** 3 * k / go(k) / 1e12)
        return statistics.median(rates) if rates else None
    try:
        return {"available": True, "tflops_fp32": rate(mx.float32), "tflops_fp16": rate(mx.float16)}
    except Exception as exc:
        return {"available": False, "note": str(exc)[:120]}
