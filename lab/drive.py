"""Drive speed with the macOS file cache switched off, one request at a time."""
import fcntl
import os
import random
import shutil
import tempfile
import time

BIG, SMALL = 4 * 2 ** 20, 4096


def _flush(fd):
    try:
        fcntl.fcntl(fd, fcntl.F_FULLFSYNC)     # a plain fsync on macOS stops short of the drive
    except (OSError, AttributeError):
        os.fsync(fd)


def run(mount, size_mb, seconds, tick):
    folder = tempfile.gettempdir() if mount == "/" else mount
    room = shutil.disk_usage(folder).free - 2 * 2 ** 30
    size_mb = int(min(size_mb, max(0, room) // 2 ** 20)) // 4 * 4
    if size_mb < 64:
        raise RuntimeError("Not enough free space. 2 GB always stays free.")
    size, data = size_mb * 2 ** 20, os.urandom(BIG)     # random, so nothing can be compressed
    path = os.path.join(folder, f"powerscope-{os.getpid()}.tmp")
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)

    def whole(write, base):
        start = time.perf_counter()
        for i in range(size // BIG):
            moved = os.pwrite(fd, data, i * BIG) if write else len(os.pread(fd, BIG, i * BIG))
            if moved != BIG:
                raise RuntimeError("The drive did not finish a read or write")
            tick(base + i * BIG / size / 4)
        if write:
            _flush(fd)
        return size / (time.perf_counter() - start) / 1e6

    def scattered(write, base):
        count, start, look = 0, time.perf_counter(), 0
        while True:
            at = random.randrange(size // SMALL) * SMALL
            os.pwrite(fd, data[:SMALL], at) if write else os.pread(fd, SMALL, at)
            count += 1
            spent = time.perf_counter() - start
            if spent - look > 0.1:
                look = spent
                tick(base + min(1, spent / seconds) / 4)
            if spent >= seconds:
                if write:
                    _flush(fd)
                return count / (time.perf_counter() - start)

    try:
        fcntl.fcntl(fd, getattr(fcntl, "F_NOCACHE", 48), 1)
        return {"drive": mount, "size_mb": size_mb, "seq_write": whole(True, 0), "seq_read": whole(False, 0.25),
                "rand_read": scattered(False, 0.5), "rand_write": scattered(True, 0.75)}
    finally:
        os.close(fd)
        os.remove(path)
