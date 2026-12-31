"""Live readings, once a second."""
import collections
import re
import threading
import time

import psutil

from .mac import plist, text

HEAT = ("Normal", "Fair", "Serious", "Critical")


def heat_level():
    """macOS keeps the temperature itself behind the administrator password, but shares its own heat state."""
    found = re.search(r"(\d+)\s*$", text("notifyutil", "-g", "com.apple.system.thermalpressurelevel", timeout=3))
    return min(3, int(found[1])) if found else None


def power():
    """(watts the Mac is using, watts going into the battery). Worked out from the battery's own meter."""
    raw = plist("ioreg", "-r", "-n", "AppleSmartBattery", "-a", timeout=3)
    if not raw:
        return None, None
    amps = raw[0].get("InstantAmperage", 0)
    amps -= 2 ** 64 if amps >= 2 ** 63 else 0
    battery = amps * raw[0].get("Voltage", 0) / 1e6
    if not raw[0].get("ExternalConnected"):
        return (round(-battery, 1) if battery < 0 else None), round(battery, 1)
    supply = (raw[0].get("PowerTelemetryData") or {}).get("SystemPowerIn", 0) / 1000
    used = supply - battery
    return (round(used, 1) if supply and used > 0.5 else None), round(battery, 1)


def graphics_load():
    loads = [e.get("PerformanceStatistics", {}).get("Device Utilization %")
             for e in plist("ioreg", "-r", "-d", "1", "-c", "IOAccelerator", "-a", timeout=3)]
    return max((v for v in loads if v is not None), default=None)


class Sensors(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.now, self.apps, self.past = {}, [], collections.deque(maxlen=180)
        self.lock, self.recording = threading.Lock(), None

    def run(self):
        psutil.cpu_percent(percpu=True)
        slow, disk, net, before, beat = {}, psutil.disk_io_counters(), psutil.net_io_counters(), time.time(), 0
        while True:
            time.sleep(1)
            try:
                if beat % 2 == 0:
                    watts, charge = power()
                    heat = heat_level()
                    slow = {"heat": heat, "heat_name": None if heat is None else HEAT[heat], "gpu": graphics_load(),
                            "watts": watts, "charging_watts": charge}
                if beat % 3 == 0:
                    self.apps = self._busiest()
                beat += 1
                now, d, n = time.time(), psutil.disk_io_counters(), psutil.net_io_counters()
                gap, cores = max(now - before, 0.001), psutil.cpu_percent(percpu=True)
                memory, cell = psutil.virtual_memory(), psutil.sensors_battery()
                sample = {"t": round(now, 1), "cpu": round(sum(cores) / len(cores), 1), "cores": cores, **slow,
                          "ram": memory.percent, "ram_used": round((memory.total - memory.available) / 2 ** 30, 1),
                          "ram_total": round(memory.total / 2 ** 30),
                          "disk_read": round((d.read_bytes - disk.read_bytes) / gap / 1e6, 1),
                          "disk_write": round((d.write_bytes - disk.write_bytes) / gap / 1e6, 1),
                          "net_down": round((n.bytes_recv - net.bytes_recv) * 8 / gap / 1e6, 2),
                          "net_up": round((n.bytes_sent - net.bytes_sent) * 8 / gap / 1e6, 2),
                          "battery": round(cell.percent) if cell else None, "plugged": bool(cell.power_plugged) if cell else None}
                disk, net, before = d, n, now
                with self.lock:
                    self.now = sample
                    self.past.append(sample)
                    if self.recording is not None:
                        self.recording.append(sample)
            except Exception as exc:
                print("A live reading failed:", exc)

    @staticmethod
    def _busiest():
        found, cores = {}, psutil.cpu_count() or 1
        for p in psutil.process_iter(["name", "cpu_percent", "memory_info"]):
            if not p.pid or not p.info["name"]:
                continue
            app = found.setdefault(p.info["name"], {"name": p.info["name"], "cpu": 0, "mb": 0, "count": 0})
            app["cpu"] += (p.info["cpu_percent"] or 0) / cores
            app["mb"] += p.info["memory_info"].rss / 2 ** 20 if p.info["memory_info"] else 0
            app["count"] += 1
        top = sorted(found.values(), key=lambda a: (a["cpu"], a["mb"]), reverse=True)[:8]
        return [{**a, "cpu": round(a["cpu"], 1), "mb": round(a["mb"])} for a in top]

    def record(self):
        with self.lock:
            self.recording = []

    def finish(self):
        with self.lock:
            taken, self.recording = self.recording or [], None
        return taken

    def view(self):
        keys = ("cpu", "gpu", "ram", "watts", "disk_read", "disk_write", "net_down", "net_up")
        with self.lock:
            return self.now, {k: [s.get(k) for s in self.past] for k in keys}, self.apps
