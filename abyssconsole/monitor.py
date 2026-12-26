"""The panel's background loop: samples CPU and memory for the graph and runs scheduled tasks."""
import os
import re
import threading
import time
from collections import deque

from . import servers, tasks
from .util import sh

EVERY = 5
_history = {}  # server name -> deque of [epoch, cpu %, memory MB], 4 hours; gone when the panel restarts
_last_cpu = {}  # server name -> (monotonic time, CPU nanoseconds)
_states = {}  # server name -> "up" or "down", to notice a start or a stop
_UNITS = {"b": 1, "kb": 1e3, "mb": 1e6, "gb": 1e9, "tb": 1e12, "kib": 2**10, "mib": 2**20, "gib": 2**30}


def parse_stats(name, line, now):
    """`podman stats` line "cpu%|used / limit|cpu nanoseconds" -> (cpu % of the whole machine, MB) or None."""
    parts = line.strip().split("|")
    memory = re.match(r"([\d.]+)\s*([a-zA-Z]+)", parts[1]) if len(parts) > 1 else None
    if not memory or memory[2].lower() not in _UNITS:
        return None
    # podman's own percentage is an average since the container started, so work it out from the CPU time
    nano = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else None
    if nano is None:
        try:
            cpu = float(parts[0].rstrip("%"))
        except ValueError:
            return None
    else:
        before = _last_cpu.get(name)
        _last_cpu[name] = (now, nano)
        if not before or nano < before[1] or now <= before[0]:
            return None
        cpu = (nano - before[1]) / ((now - before[0]) * 1e9) * 100
    return round(cpu / (os.cpu_count() or 1), 1), round(float(memory[1]) * _UNITS[memory[2].lower()] / 2**20)


def history(name, since=0):
    return [p for p in list(_history.get(name, ())) if p[0] > since]


def sample(server):
    code, out = sh("podman", "stats", "--no-stream", "--format", "{{.CPUPerc}}|{{.MemUsage}}|{{.CPUNano}}", server.cname, timeout=10)
    if code != 0:  # an older podman without CPUNano
        code, out = sh("podman", "stats", "--no-stream", "--format", "{{.CPUPerc}}|{{.MemUsage}}", server.cname, timeout=10)
    if code == 0 and out.strip() and (found := parse_stats(server.name, out.strip().splitlines()[-1], time.monotonic())):
        _history.setdefault(server.name, deque(maxlen=4 * 3600 // EVERY)).append([int(time.time()), *found])


def tick():
    for server in servers.all_servers():
        try:
            shown = server.shown_state()
            if shown in ("active", "activating"):
                sample(server)
            before = _states.get(server.name)
            after = "up" if shown == "active" else "down" if shown in ("inactive", "failed") else before
            _states[server.name] = after
            event = {("down", "up"): "start", ("up", "down"): "stop"}.get((before, after))
            tasks.tick(server, event)
        except Exception as e:  # one broken server must not end the loop for the others
            print(f"monitor: {server.name}: {e}", flush=True)


def start():
    def loop():
        while True:
            began = time.monotonic()
            try:
                tick()
            except Exception as e:
                print(f"monitor: {e}", flush=True)
            time.sleep(max(1, EVERY - (time.monotonic() - began)))

    threading.Thread(target=loop, daemon=True).start()
