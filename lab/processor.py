"""Processor workloads. Each runs in its own processes, so Python's lock never limits a core.

The amount of work in a step matches the first PowerScope, so old and new scores can be compared.
"""
import hashlib
import json
import multiprocessing as mp
import os
import time
import zlib
from collections import namedtuple

import numpy as np

Work = namedtuple("Work", "label unit amount build")   # amount: units finished by one step


def integers():
    def step():
        total = 0
        for i in range(1, 20000):
            total = (total + i * i % 7919) ^ (i << 3)
        return total
    return step


def decimals():
    x = np.linspace(0.1, 10, 65536)
    return lambda: np.sqrt(np.sin(x) ** 2 + np.cos(x) ** 2) * np.log(x)


def matrices():
    rng = np.random.default_rng(1)
    a, b = rng.random((256, 256)), rng.random((256, 256))
    return lambda: a.dot(b)


def compression():
    data = np.random.default_rng(2).integers(97, 113, 256 * 1024, dtype=np.uint8).tobytes()
    return lambda: zlib.compress(data, 6)


def hashing():
    data = os.urandom(2 ** 20)
    return lambda: hashlib.sha256(data).digest()


def sorting():
    data = np.random.default_rng(4).random(100_000)
    return lambda: np.sort(data)


def parsing():
    rows = [{"id": i, "name": f"item-{i}", "tags": ["a", "b", "c"], "price": i * 1.25} for i in range(500)]
    return lambda: json.loads(json.dumps(rows))


def furnace():
    multiply, digest = matrices(), hashing()

    def step():
        for _ in range(8):
            multiply()
        digest()
    return step


WORK = {
    "integer": Work("Whole-number maths", "M loops/s", 19999 / 1e6, integers),
    "float": Work("Decimal maths", "M ops/s", 65536 * 4 / 1e6, decimals),
    "matrix": Work("Matrix maths", "GFLOPS", 2 * 256 ** 3 / 1e9, matrices),
    "compress": Work("Compression", "MB/s", 256 * 1024 / 1e6, compression),
    "hash": Work("Encryption hash", "MB/s", 2 ** 20 / 1e6, hashing),
    "sort": Work("Sorting", "M items/s", 0.1, sorting),
    "text": Work("Data parsing", "K records/s", 0.5, parsing),
    "heat": Work("Heat load", "blocks/s", 1, furnace),
}
SCORED = [name for name in WORK if name != "heat"]


def _loop(name, slot, done, ready, go, stop):
    parent = os.getppid()
    os.nice(5)                       # keeps the page smooth while every core is busy
    step = WORK[name].build()
    step()
    with ready.get_lock():
        ready.value += 1
    go.wait(60)
    look = time.monotonic()
    while not stop.is_set():
        step()
        done[slot] += 1
        if time.monotonic() - look > 2:
            look = time.monotonic()
            if os.getppid() != parent:   # PowerScope was closed: do not keep heating the Mac
                return


def run(name, workers, seconds, tick):
    """Returns (rate, [[second, rate], ...]). tick(share) may raise to stop early."""
    amount = WORK[name].amount
    done, ready = mp.Array("d", workers, lock=False), mp.Value("i", 0)
    go, stop = mp.Event(), mp.Event()
    team = [mp.Process(target=_loop, args=(name, i, done, ready, go, stop), daemon=True) for i in range(workers)]
    try:
        for p in team:
            p.start()
        give_up = time.monotonic() + 60
        while ready.value < workers:
            if time.monotonic() > give_up or any(p.exitcode is not None for p in team):
                raise RuntimeError("The processor test could not start")
            tick(0)
            time.sleep(0.03)
        go.set()
        start = mark = time.perf_counter()
        before, line = 0.0, []
        while True:
            time.sleep(0.1)
            now = time.perf_counter()
            tick(min(1, (now - start) / seconds))
            if now - mark >= 1:
                total = sum(done)
                line.append([round(now - start, 1), round((total - before) * amount / (now - mark), 1)])
                before, mark = total, now
            if now - start >= seconds:
                return sum(done) * amount / (now - start), line
    finally:
        stop.set()
        go.set()
        for p in team:
            if p.pid:
                p.join(3)
                if p.is_alive():
                    p.terminate()
