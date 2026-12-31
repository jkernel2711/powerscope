"""Internet speed against Cloudflare's public speed-test server. Runs only when picked.

Nothing about the Mac is sent: it downloads filler and uploads zeros.
"""
import http.client
import os
import ssl
import time

HOST = "speed.cloudflare.com"


def run(seconds, tick):
    context = ssl.create_default_context()
    if os.path.exists("/etc/ssl/cert.pem"):
        context.load_verify_locations("/etc/ssl/cert.pem")
    line = http.client.HTTPSConnection(HOST, timeout=15, context=context)

    def ask(path, body=None):
        line.request("GET" if body is None else "POST", path, body, {"User-Agent": "Mozilla/5.0 (speed test)"})
        reply = line.getresponse()
        if reply.status != 200:
            raise RuntimeError(f"The speed-test server said no ({reply.status}). Try again later.")
        return reply

    try:
        ask("/__down?bytes=0").read()
        pings = []
        for i in range(9):
            t = time.perf_counter()
            ask("/__down?bytes=0").read()
            pings.append((time.perf_counter() - t) * 1000)
            tick(0.015 * (i + 1))
        got, start = 0, time.perf_counter()
        spent = lambda: time.perf_counter() - start
        while spent() < seconds:
            reply = ask("/__down?bytes=10000000")
            while spent() < seconds:
                part = reply.read(65536)
                if not part:
                    break
                got += len(part)
                tick(0.15 + 0.55 * min(1, spent() / seconds))
            if not reply.isclosed():
                line.close()
        down = got * 8 / spent() / 1e6
        sent, start = 0, time.perf_counter()
        while spent() < seconds * 0.6:
            ask("/__up", bytes(1_000_000)).read()
            sent += 1_000_000
            tick(0.7 + 0.3 * min(1, spent() / seconds / 0.6))
        up = sent * 8 / spent() / 1e6
    except (OSError, http.client.HTTPException) as exc:
        raise RuntimeError(f"Could not reach the speed-test server ({exc})") from exc
    finally:
        line.close()
    return {"ping": sorted(pings)[4], "jitter": sum(abs(a - b) for a, b in zip(pings, pings[1:])) / 8,
            "down": down, "up": up}
