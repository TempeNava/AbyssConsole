"""What people without the password may see and do. Nothing is shared until the owner ticks it."""
import base64
import threading
import time

from . import config, discordlink, jobs, mods, players, servers, stats, worldstats
from .util import ApiError, tailscale_ip

KEYS = {"status": "Online or offline", "address": "Join address", "players": "Who is online", "note": "Note for players",
        "map": "Live map link", "playtime": "Time played per player", "stats": "The whole statistics screen",
        "perf": "Speed and uptime", "mods": "Mod or plugin list", "start": "Let visitors press Start",
        "restart": "Let visitors restart it when nobody is online", "stop": "Let visitors stop it when nobody is online"}
ACTION_GAP = 60  # seconds between two button presses by visitors
_lock = threading.Lock()
_last_action = 0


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


def _face(server):
    """Icon, loader and version: what Minecraft's own server list already shows a player."""
    face = {"kind": server.kind, "version": server.mc_version()}
    try:
        data = (server.data / "server-icon.png").read_bytes()
        if len(data) <= 100_000 and data.startswith(b"\x89PNG"):
            face["icon"] = "data:image/png;base64," + base64.b64encode(data).decode()
    except OSError:
        pass
    return face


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
            item.update(stats._cached(("public-face", name), 60, lambda: _face(server)))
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
        if "stats" in keys:
            item["stats"] = True
        if "perf" in keys and state == "active":
            live = stats._live(server)
            item["perf"] = {"tps": live.get("tps"), "uptime": live.get("uptime")}
        if "mods" in keys:
            item["mods"] = stats._cached(("public-mods", name), 120, lambda: [m["name"] for m in mods.listing(server) if m["enabled"]])
        if "mods" in keys:
            item["plugins"] = server.plugins
        if "start" in keys:
            item["can_start"] = state in ("inactive", "failed")
        for action in ("restart", "stop"):
            if action in keys:
                item[f"can_{action}"] = state == "active"
        result.append(item)
    return result


def statistics(name, days):
    if "stats" not in shared().get(name, []):
        raise ApiError(403, "Statistics are not shared for this server.")
    server = servers.get(name)
    days = days if days in (1, 7, 30, 0) else 7
    return stats._cached(("public-stats", name, days), 60, lambda: {
        "activity": discordlink.activity(name, days), "world": worldstats.leaderboard(server),
        "linked": discordlink.version() is not None})


def act(name, action):
    """A visitor's button. It never interrupts players and never replaces another server."""
    global _last_action
    with _lock:
        if action not in ("start", "stop", "restart") or action not in shared().get(name, []):
            raise ApiError(403, "That is not shared for this server.")
        server = servers.get(name)
        if action == "start":
            if any(jobs.is_busy(s.name) or s.state() in ("active", "activating", "deactivating") for s in servers.all_servers()):
                raise ApiError(409, "A server is already running or busy. Ask the owner.")
        else:
            online = players.online(server) if server.state() == "active" else None
            if jobs.is_busy(name) or online is None:
                raise ApiError(409, "The server is not ready for that right now.")
            if online["count"]:
                raise ApiError(409, "Someone is playing, so only the owner can do that.")
        if time.time() - _last_action < ACTION_GAP:
            raise ApiError(429, "A button was just used. Try again in a minute.")
        getattr(server, action)()
        _last_action = time.time()
