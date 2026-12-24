"""What people without the password may see and do. Nothing is shared until the owner ticks it."""
import threading
import time

from . import config, jobs, players, servers, stats, worldstats
from .util import ApiError, tailscale_ip

KEYS = {"status": "Online or offline", "address": "Join address", "players": "Who is online", "note": "Note for players",
        "map": "Live map link", "playtime": "Time played per player", "start": "Let visitors press Start"}
START_GAP = 60  # seconds between two Starts by visitors
_lock = threading.Lock()
_last_start = 0


def shared():
    return config.load().get("public", {})


def settings():
    return {"keys": KEYS, "shared": shared(), "servers": [s.name for s in servers.all_servers()]}


def save(body):
    wanted = body.get("shared")
    if not isinstance(wanted, dict):
        raise ApiError(400, "Bad request.")
    names = {s.name for s in servers.all_servers()}
    config.save(public={name: [k for k in KEYS if k in keys] for name, keys in wanted.items()
                        if name in names and isinstance(keys, list) and keys})


def forget(name):
    """A deleted server must not leave its sharing behind for a new one with the same name."""
    config.save(public={k: v for k, v in shared().items() if k != name})


def view():
    """Only the ticked things. Costly answers are cached, because anyone who has the link can ask."""
    result = []
    for name, keys in shared().items():
        try:
            server = servers.get(name)
        except ApiError:
            continue
        state = stats._cached(("public-state", name), 5, server.shown_state)
        item = {"name": name}
        if "status" in keys:
            item["state"] = state
        if "address" in keys:
            item["address"] = server.address()
        if "players" in keys and state == "active":
            online = stats._cached(("public-online", name), 10, lambda: players.online(server))
            item["players"] = online["names"] if online else []
        if "note" in keys:
            item["note"] = server.info()
        if "map" in keys and (8100, "tcp") in server.ports and tailscale_ip():
            item["map"] = f"http://{tailscale_ip()}:8100"
        if "playtime" in keys:
            board = stats._cached(("public-board", name), 60, lambda: worldstats.leaderboard(server))
            item["playtime"] = [[p["name"], p["play"]] for p in board["players"][:10]]
        if "start" in keys:
            item["can_start"] = state in ("inactive", "failed")
        result.append(item)
    return result


def start(name):
    """A visitor's Start. It never stops or replaces another server."""
    global _last_start
    with _lock:
        if "start" not in shared().get(name, []):
            raise ApiError(403, "Starting is not shared for this server.")
        server = servers.get(name)
        if any(jobs.is_busy(s.name) or s.state() in ("active", "activating", "deactivating") for s in servers.all_servers()):
            raise ApiError(409, "A server is already running or busy. Ask the owner.")
        if time.time() - _last_start < START_GAP:
            raise ApiError(429, "A server was just started. Try again in a minute.")
        server.start()
        _last_start = time.time()
