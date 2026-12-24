"""Numbers for the dashboard: server load, players, disk, and the laptop itself."""
import os
import re
import shutil
import time
from pathlib import Path

from . import config, logs, players
from .util import sh, tailscale_ip

_cache = {}


def _cached(key, seconds, compute):
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < seconds:
        return hit[1]
    value = compute()
    _cache[key] = (time.time(), value)
    return value


def _uptime(server):
    """Seconds since the service started, or None."""
    code, out = sh("systemctl", "--user", "show", "-p", "ActiveEnterTimestampMonotonic", "--value", server.name, timeout=10)
    try:
        started = int(out) / 1e6
        return int(float(Path("/proc/uptime").read_text().split()[0]) - started) if code == 0 and started else None
    except (ValueError, OSError):
        return None


def _container_usage(server):
    code, out = sh("podman", "stats", "--no-stream", "--format", "{{.CPUPerc}}|{{.MemUsage}}", server.cname, timeout=20)
    if code != 0 or "|" not in out:
        return {}
    cpu, memory = out.splitlines()[-1].split("|", 1)
    return {"cpu": cpu.strip(), "memory": memory.split("/")[0].strip()}


def _tps(server):
    code, out = server.rcon("forge tps")
    m = re.search(r"Overall:.*?Mean tick time: ([\d.,]+) ms.*?Mean TPS: ([\d.,]+)", out, re.S)
    return {"mspt": float(m[1].replace(",", ".")), "tps": float(m[2].replace(",", "."))} if code == 0 and m else {}


def _disk(server):
    """Sizes in bytes of the world, the backups and the whole server folder."""
    def compute():
        code, out = sh("du", "-sb", str(server.data / "world"), str(server.backups_dir), str(server.base), timeout=300)
        sizes = [int(l.split()[0]) for l in out.splitlines() if l.split() and l.split()[0].isdigit()]
        return dict(zip(("world", "backups", "total"), sizes)) if code == 0 and len(sizes) == 3 else {}
    return _cached(("disk", server.name), 300, compute)


def _live(server):
    """The costly numbers (RCON, podman stats). Shared for a few seconds between open browsers."""
    def compute():
        return {"uptime": _uptime(server), "usage": _container_usage(server), "online": players.online(server), **_tps(server)}
    return _cached(("live", server.name), 10, compute)


def server_overview(server):
    state = server.shown_state()  # never cached, so the header changes the moment a button is pressed
    ip = tailscale_ip()
    info = {"state": state, "address": server.address(), "game": server.game, "note": server.info(), "disk": _disk(server),
            "map": f"http://{ip}:8100" if (8100, "tcp") in server.ports and ip else ""}
    crash = logs.last_crash(server)
    info["crashed_at"] = int(crash[0]) if crash else None
    if state == "activating":
        info["starting"] = {"elapsed": _uptime(server) if server.state() == "active" else None,
                            "usual": _cached(("usual", server.name), 600, lambda: logs.usual_start(server))}
    if state == "active":
        info.update(_live(server))
    return info


def _sensors(root=Path("/sys/class")):
    """Battery and hottest temperature, when the laptop reports them."""
    found = {"battery": None, "temp": None}
    for bat in sorted((root / "power_supply").glob("BAT*")):
        try:
            found["battery"] = {"percent": int((bat / "capacity").read_text()), "status": (bat / "status").read_text().strip()}
            break
        except (OSError, ValueError):
            pass
    temps = []
    for zone in (root / "thermal").glob("thermal_zone*/temp"):
        try:
            temps.append(int(zone.read_text()) // 1000)
        except (OSError, ValueError):
            pass
    found["temp"] = max((t for t in temps if 0 < t < 150), default=None)
    return found


def system():
    memory = {}
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            key, value = line.split(":", 1)
            memory[key] = int(value.split()[0]) * 1024
    except (OSError, ValueError):
        pass
    disk = shutil.disk_usage(config.HOME)
    return {"mem_total": memory.get("MemTotal", 0), "mem_available": memory.get("MemAvailable", 0),
            "swap_total": memory.get("SwapTotal", 0), "swap_free": memory.get("SwapFree", 0),
            "disk_total": disk.total, "disk_free": disk.free, "load": os.getloadavg()[0], "cores": os.cpu_count() or 1,
            "ip": tailscale_ip(), **_sensors()}
