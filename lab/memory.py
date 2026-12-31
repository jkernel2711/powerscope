"""Memory speed, access time by block size, and a write-then-verify error check."""
import time

import numpy as np
import psutil

RESERVE = int(1.2 * 2 ** 30)       # memory always left for macOS
SIZES_KB = [16 * 2 ** i for i in range(14)]   # 16 KB to 128 MB


def _fastest(action, size, seconds, tick):
    best, start = 0.0, time.perf_counter()
    while True:
        t = time.perf_counter()
        action()
        now = time.perf_counter()
        best = max(best, size / max(now - t, 1e-9) / 1e9)
        tick(min(1, (now - start) / seconds))
        if now - start >= seconds:
            return best


def speed(seconds, tick):
    size = 2 ** 28 if psutil.virtual_memory().available > 2 ** 30 + RESERVE else 2 ** 26
    a = np.ones(size // 8)
    b = np.zeros_like(a)
    jobs = {"read": lambda: a.view(np.uint8).max(), "write": lambda: b.fill(3.0), "copy": lambda: np.copyto(b, a)}
    return {name: _fastest(job, size, seconds / 3, lambda f, i=i: tick((i + f) / 3))
            for i, (name, job) in enumerate(jobs.items())}


def delay(seconds, tick, rounds=5):
    """Random reads in growing blocks. The time per read jumps each time a cache level runs out."""
    rng, best = np.random.default_rng(3), {}
    for r in range(rounds):
        for i, kb in enumerate(SIZES_KB):
            if kb * 1024 > psutil.virtual_memory().available // 3:
                break
            gap = np.empty(int(rng.integers(1, 64)) * 512, np.uint8)   # shifts where the block lands
            block = np.ones(kb * 128)
            where = rng.integers(0, block.size, 200_000)
            block[where]
            start = time.perf_counter()
            while True:
                t = time.perf_counter()
                block[where]
                now = time.perf_counter()
                best[kb] = min(best.get(kb, 1e9), (now - t) / where.size * 1e9)
                if now - start >= seconds / rounds / len(SIZES_KB):
                    break
            del gap, block
            tick((r * len(SIZES_KB) + i + 1) / (rounds * len(SIZES_KB)))
    return {"points": [[kb, round(ns, 2)] for kb, ns in sorted(best.items())]}


def errors(percent, seconds, tick):
    patterns = [np.uint64(p) for p in (0xAAAAAAAAAAAAAAAA, 0x5555555555555555, 0xFFFFFFFFFFFFFFFF, 0)]
    free, chunk = psutil.virtual_memory().available, 2 ** 27
    blocks, wrong, passes, checked = [], 0, 0, 0
    start = time.perf_counter()
    share = lambda: min(0.99, (time.perf_counter() - start) / seconds)
    for _ in range(max(0, int(min(free * percent / 100, free - RESERVE))) // chunk):
        if psutil.virtual_memory().available < RESERVE:
            break
        blocks.append(np.full(chunk // 8, patterns[0], np.uint64))
        tick(share())
    while blocks:
        expect, following = patterns[passes % 4], patterns[(passes + 1) % 4]
        for block in blocks:
            wrong += int(np.count_nonzero(block != expect))
            checked += block.nbytes
            block.fill(following)
            tick(share())
        passes += 1
        if time.perf_counter() - start >= seconds:
            break
    return {"allocated_gb": len(blocks) / 8, "checked_gb": checked / 2 ** 30, "passes": passes, "errors": wrong}
