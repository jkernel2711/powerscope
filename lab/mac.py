"""Everything PowerScope knows about this Mac. Read with macOS's own tools, no password needed."""
import glob
import json
import os
import platform
import plistlib
import re
import shutil
import socket
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

import psutil

PROFILES = ("Hardware", "Software", "Memory", "Displays", "NVMe", "SerialATA", "Power", "AirPort", "Bluetooth",
            "USB", "Audio", "Camera", "Applications", "InstallHistory")


def ask(*args, timeout=30):
    try:
        return subprocess.run(args, capture_output=True, timeout=timeout).stdout
    except (OSError, subprocess.TimeoutExpired):
        return b""


def text(*args, timeout=30):
    return ask(*args, timeout=timeout).decode("utf-8", "replace").strip()


def plist(*args, timeout=5):
    try:
        return plistlib.loads(ask(*args, timeout=timeout))
    except Exception:
        return []


def _profile(name):
    kind = f"SP{name}DataType"
    try:
        return json.loads(text("system_profiler", kind, "-json", timeout=90)).get(kind) or []
    except ValueError:
        return []


def _int(value):
    found = re.match(r"\s*(-?\d+)", str(value or ""))
    return int(found[1]) if found else 0


def _sys(name):
    return text("sysctl", "-n", name)


def tidy(value):
    """system_profiler answers in codes such as spdisplays_metal4."""
    value = re.sub(r"^(sp[a-z0-9]*?_|attrib_|sppci_)", "", " ".join(str(value or "").split()))
    return value.replace("_", " ")


def tree(entries):
    for entry in entries or []:
        if isinstance(entry, dict):
            yield entry
            yield from tree(entry.get("_items"))


def rows(title, *pairs):
    """pairs: (label, value) or (label, value, 'private')."""
    return {"title": title, "rows": [{"k": p[0], "v": str(p[1]), "private": len(p) > 2}
                                     for p in pairs if p[1] not in (None, "", 0, "None")]}


def capacity(size):
    return f"{size / 1e12:.3g} TB" if size >= 0.9995e12 else f"{size / 1e9:,.0f} GB"


def grid(title, columns, data):
    return {"title": title, "columns": columns, "table": [[" ".join(str(c or "").split()) for c in r] for r in data]}


def core_groups():
    """Core types in the order macOS numbers them: [{name, count, first}]. Matches the live per-core readings."""
    total = os.cpu_count() or 1
    levels = _int(_sys("hw.nperflevels"))
    if levels < 2:
        return [{"name": "Cores", "count": total, "first": 0}]
    names = {i: (_sys(f"hw.perflevel{i}.name") or f"Type {i + 1}", _int(_sys(f"hw.perflevel{i}.logicalcpu")))
             for i in range(levels)}
    # level 0 is the fastest; the device tree marks those cores "P"
    kinds = re.findall(r'"cluster-type" = <"(\w)">', text("ioreg", "-p", "IODeviceTree", "-l", "-w0"))
    order = list(range(levels)) if kinds[:1] == ["P"] else list(range(levels))[::-1]
    groups, first = [], 0
    for i in order:
        groups.append({"name": names[i][0], "count": names[i][1], "first": first})
        first += names[i][1]
    return groups if first == total else [{"name": "Cores", "count": total, "first": 0}]


def battery(power):
    raw = plist("ioreg", "-r", "-n", "AppleSmartBattery", "-a")
    raw = raw[0] if raw else {}
    info = {}
    for entry in tree(power):
        info = entry.get("sppower_battery_health_info") or info
    design, volts = _int(raw.get("DesignCapacity")), _int(raw.get("Voltage")) / 1000
    if not design or not volts:
        return None
    apple = _int(info.get("sppower_battery_health_maximum_capacity"))
    now = _int(raw.get("AppleRawMaxCapacity")) or _int(raw.get("NominalChargeCapacity"))
    health = apple or (round(now / design * 100) if now else 0)
    if not health:
        return None
    return {"health": min(100, health), "cycles": _int(raw.get("CycleCount")), "condition": info.get("sppower_battery_health"),
            "design_mah": design, "full_mah": now or round(design * health / 100)}


def volumes():
    found = []
    for part in psutil.disk_partitions():
        main = part.mountpoint == "/"
        if not main and (not part.mountpoint.startswith("/Volumes/") or "ro" in part.opts.split(",")):
            continue
        try:
            use = shutil.disk_usage(part.mountpoint)
        except OSError:
            continue
        found.append({"mount": part.mountpoint, "name": "Startup disk" if main else part.mountpoint[9:],
                      "format": part.fstype, "total": use.total, "free": use.free})
    return found


def screens(displays):
    found = []
    for gpu in displays:
        for d in gpu.get("spdisplays_ndrvs") or []:
            size = re.search(r"(\d+) x (\d+)", str(d.get("_spdisplays_pixels", "")))
            hz = re.search(r"@ ([\d.]+)", str(d.get("_spdisplays_resolution", "")))
            found.append({"name": d.get("_name"), "inside": d.get("spdisplays_connection_type") == "spdisplays_internal",
                          "size": f"{size[1]} x {size[2]}" if size else "", "hz": round(float(hz[1])) if hz else 0,
                          "kind": tidy(d.get("spdisplays_display_type")).replace("built-in-", "").replace("-", " ")})
    return sorted(found, key=lambda s: not s["inside"])


def security():
    def state(reply, on, off):
        reply = reply.lower()
        return True if on in reply else False if off in reply else None
    return {"filevault": state(text("fdesetup", "status"), "is on", "is off"),
            "firewall": state(text("/usr/libexec/ApplicationFirewall/socketfilterfw", "--getglobalstate"), "enabled", "disabled"),
            "gatekeeper": state(text("spctl", "--status"), "enabled", "disabled"),
            "sip": state(text("csrutil", "status"), "enabled", "disabled")}


def network(airport):
    ports = re.findall(r"Hardware Port: (.+)\nDevice: (\S+)", text("networksetup", "-listallhardwareports"))
    address, stats, out = psutil.net_if_addrs(), psutil.net_if_stats(), []
    for label, device in ports:
        if device not in stats:
            continue
        ip = ", ".join(a.address for a in address.get(device, []) if a.family == socket.AF_INET)
        mac = next((a.address for a in address.get(device, []) if a.family == psutil.AF_LINK), None)
        out.append(rows(label, ("Interface", device), ("Status", "Connected" if ip else "Not connected"),
                        ("IP address", ip, "private"), ("MAC address", mac, "private")))
    for entry in tree(airport):
        for card in entry.get("spairport_airport_interfaces") or []:
            now = card.get("spairport_current_network_information")
            if now:
                rate = now.get("spairport_network_rate")
                out.insert(0, rows("Wi-Fi connection", ("Network", now.get("_name"), "private"),
                                   ("Standard", now.get("spairport_network_phymode")), ("Channel", now.get("spairport_network_channel")),
                                   ("Signal / noise", now.get("spairport_signal_noise")), ("Link rate", rate and f"{rate} Mbps")))
                return out
    return out


def read():
    with ThreadPoolExecutor(8) as pool:
        raw = dict(zip(PROFILES, pool.map(_profile, PROFILES)))
        guard, groups = pool.submit(security), pool.submit(core_groups)
        guard, groups = guard.result(), groups.result()
    hard, soft = (raw["Hardware"] or [{}])[0], (raw["Software"] or [{}])[0]
    apple = _sys("hw.optional.arm64") == "1"
    ram, name = psutil.virtual_memory().total, hard.get("machine_name") or "Mac"
    chip = hard.get("chip_type") or _sys("machdep.cpu.brand_string") or "Processor"
    cores = _int(_sys("hw.physicalcpu")) or os.cpu_count()
    split = " + ".join(f"{g['count']} {g['name']}" for g in sorted(groups, key=lambda g: -g["first"])) if len(groups) > 1 else ""
    gpu = (raw["Displays"] or [{}])[0]
    gpu_name, gpu_cores = gpu.get("sppci_model") or gpu.get("_name") or "Graphics", _int(gpu.get("sppci_cores"))
    memory_kinds = sorted({e["dimm_type"] for e in tree(raw["Memory"]) if e.get("dimm_type") not in (None, "empty")})
    drives = [d for key in ("NVMe", "SerialATA") for d in tree(raw[key]) if d.get("size_in_bytes") and d.get("device_model")]
    panels, disks, cell = screens(raw["Displays"]), volumes(), battery(raw["Power"])
    uptime, version = time.time() - psutil.boot_time(), soft.get("os_version") or f"macOS {platform.mac_ver()[0]}"
    onoff = {True: "On", False: "Off", None: None}

    caches = []
    for i, level in enumerate(sorted(range(max(1, _int(_sys("hw.nperflevels")))))):
        prefix = f"hw.perflevel{level}." if len(groups) > 1 else "hw."
        label = _sys(prefix + "name") if len(groups) > 1 else ""
        for title, key in (("L1 instruction", "l1icachesize"), ("L1 data", "l1dcachesize"), ("L2", "l2cachesize")):
            size = _int(_sys(prefix + key))
            caches.append((f"{label} {title}".strip(), size and (f"{size / 2 ** 20:g} MB" if size >= 2 ** 20 else f"{size // 1024} KB")))
    features = [n for n, key in (("NEON", "AdvSIMD"), ("Half precision", "arm.FEAT_FP16"), ("BF16", "arm.FEAT_BF16"),
                                 ("Int8 matrix", "arm.FEAT_I8MM"), ("SME", "arm.FEAT_SME"), ("SME2", "arm.FEAT_SME2"))
                if _sys("hw.optional." + key) == "1"] if apple else []

    def listing(key):
        return sorted({(e["_name"], e.get("manufacturer") or e.get("coreaudio_device_manufacturer") or "")
                       for e in tree(raw[key]) if e.get("_name") and not e.get("_items")})
    paired = [[n, state] for e in raw["Bluetooth"] for key, state in (("device_connected", "Connected"), ("device_not_connected", "Not connected"))
              for d in e.get(key) or [] for n in d]
    background = [[os.path.basename(p)[:-6], folder] for folder in ("~/Library/LaunchAgents", "/Library/LaunchAgents", "/Library/LaunchDaemons")
                  for p in sorted(glob.glob(os.path.expanduser(folder) + "/*.plist"))]
    apps = sorted(raw["Applications"], key=lambda a: str(a.get("_name")).lower())
    updates = sorted((u for u in raw["InstallHistory"] if "apple" in str(u.get("package_source"))),
                     key=lambda u: str(u.get("install_date")), reverse=True)[:60]

    sections = [
        ("Chip", [rows(chip, ("Cores", cores), ("Core types", split), ("Architecture", "ARM64, Apple silicon" if apple else "x86-64, Intel"),
                       ("Clock", hard.get("current_processor_speed")), ("Special instructions", ", ".join(features))),
                  rows("Cache", *caches),
                  rows("Graphics", ("Chip", gpu_name), ("Cores", gpu_cores), ("Metal", tidy(gpu.get("spdisplays_mtlgpufamilysupport"))),
                       ("Memory", gpu.get("spdisplays_vram") or ("Shared with the system" if apple else None)))]),
        ("Memory and storage", [rows("Memory", ("Installed", f"{ram / 2 ** 30:.0f} GB"), ("Type", ", ".join(memory_kinds)),
                                     ("Layout", "Unified: processor and graphics share it" if apple else None), ("Upgradeable", "No, built in" if apple else None))]
         + [rows(d["device_model"], ("Capacity", capacity(d["size_in_bytes"])), ("SMART check", d.get("smart_status")),
                 ("Firmware", d.get("device_revision")), ("Serial number", d.get("device_serial"), "private")) for d in drives]
         + [grid("Volumes", ["Name", "Format", "Size", "Free"], [[v["name"], v["format"], f"{v['total'] / 1e9:,.0f} GB", f"{v['free'] / 1e9:,.0f} GB"] for v in disks])]),
        ("Screen and battery", [rows("Built-in screen" if s["inside"] else s["name"], ("Type", s["kind"]), ("Pixels", s["size"]),
                                     ("Refresh rate", s["hz"] and f"{s['hz']} Hz")) for s in panels]
         + ([rows("Battery", ("Health", f"{cell['health']}% of new"), ("Condition", cell["condition"]), ("Charge cycles", cell["cycles"]),
                  ("Designed to hold", f"{cell['design_mah']:,} mAh"), ("Holds now", f"{cell['full_mah']:,} mAh"))] if cell else [])),
        ("macOS and security", [rows("This Mac", ("Model", name), ("Identifier", hard.get("machine_model")), ("Model number", hard.get("model_number")),
                                     ("Serial number", hard.get("serial_number"), "private"), ("Computer name", soft.get("local_host_name"), "private")),
                                rows("macOS", ("Version", version), ("Kernel", soft.get("kernel_version")),
                                     ("Running for", f"{int(uptime // 86400)} d {int(uptime % 86400 // 3600)} h {int(uptime % 3600 // 60)} min")),
                                rows("Security", ("FileVault", onoff[guard["filevault"]]), ("Firewall", onoff[guard["firewall"]]),
                                     ("Gatekeeper", onoff[guard["gatekeeper"]]), ("System Integrity Protection", onoff[guard["sip"]]))]),
        ("Network", network(raw["AirPort"])),
        ("Devices", [grid("Cameras", ["Name", "Maker"], listing("Camera")), grid("Sound", ["Name", "Maker"], listing("Audio")),
                     grid("USB", ["Name", "Maker"], listing("USB")), dict(grid("Bluetooth", ["Name", "State"], paired), private=True)]),
        ("Software", [grid(f"Apps ({len(apps)})", ["Name", "Version", "From"], [[a.get("_name"), a.get("version"), tidy(a.get("obtained_from"))] for a in apps]),
                      grid("Starts by itself", ["Name", "Folder"], background),
                      grid("Apple updates", ["Name", "Version", "Date"], [[u.get("_name"), u.get("install_version"), str(u.get("install_date"))[:10]] for u in updates])]),
    ]
    screen = panels[0] if panels else {}
    facts = {"ram_gb": round(ram / 2 ** 30), "battery": cell, "volumes": disks, "background": len(background), "uptime_days": uptime / 86400,
             "drives": [{"name": d["device_model"], "smart": d.get("smart_status")} for d in drives], **guard}
    return {
        "name": name, "chip": chip, "groups": groups, "gpu": {"name": gpu_name, "cores": gpu_cores}, "facts": facts,
        "summary": [["Chip", chip, split or f"{cores} cores"], ["Graphics", f"{gpu_cores} cores" if gpu_cores else gpu_name, gpu_name if gpu_cores else ""],
                    ["Memory", f"{ram / 2 ** 30:.0f} GB", ", ".join(memory_kinds)],
                    ["Storage", capacity(sum(d["size_in_bytes"] for d in drives)) if drives else "", f"{disks[0]['free'] / 1e9:,.0f} GB free" if disks else ""],
                    ["Screen", screen.get("size", ""), f"{screen['hz']} Hz" if screen.get("hz") else ""],
                    ["System", version.split(" (")[0], ""]],
        "sections": [{"title": t, "blocks": [b for b in blocks if b.get("rows") or b.get("table")]} for t, blocks in sections]}


def public(mac):
    """A copy that is safe to share: no serial numbers, addresses, device names or app lists."""
    mac = json.loads(json.dumps(mac))
    mac["sections"] = [s for s in mac.get("sections", []) if s["title"] not in ("Software", "Network", "Devices")]
    for s in mac["sections"]:
        for b in s["blocks"]:
            if "rows" in b:
                b["rows"] = [r for r in b["rows"] if not r["private"]]
    return mac
