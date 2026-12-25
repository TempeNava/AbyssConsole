"""Who is online, the whitelist, operators and bans."""
import json
import re

from .util import PLAYER_RE, ApiError

_ONLINE = re.compile(r"There are (\d+) of a max of (\d+) players online:?\s*(.*)", re.S)

# action -> command template. Every one needs the server to be running.
ACTIONS = {
    "whitelist_add": "whitelist add {name}",
    "whitelist_remove": "whitelist remove {name}",
    "op": "op {name}",
    "deop": "deop {name}",
    "kick": "kick {name} {reason}",
    "ban": "ban {name} {reason}",
    "pardon": "pardon {name}",
    "survival": "gamemode survival {name}",
    "creative": "gamemode creative {name}",
    "spectator": "gamemode spectator {name}",
    "heal": "effect give {name} minecraft:instant_health 1 10",
    "feed": "effect give {name} minecraft:saturation 1 10",
    "message": "tell {name} {reason}",
}


def _names(path):
    try:
        return sorted({e["name"] for e in json.loads(path.read_text())}, key=str.lower)
    except (OSError, ValueError, KeyError, TypeError):
        return []


def online(server):
    """{"count", "max", "names"} or None when the server does not answer."""
    code, out = server.rcon("list")
    m = _ONLINE.search(out) if code == 0 else None
    if not m:
        return None
    return {"count": int(m[1]), "max": int(m[2]), "names": [n.strip() for n in m[3].split(",") if n.strip()]}


def overview(server):
    return {"running": server.state() == "active", "online": online(server) if server.is_running() else None,
            "whitelist": _names(server.data / "whitelist.json"), "ops": _names(server.data / "ops.json"),
            "banned": _names(server.data / "banned-players.json")}


def act(server, action, name, reason=""):
    if action not in ACTIONS:
        raise ApiError(400, "Unknown action.")
    if not PLAYER_RE.match(name or ""):
        raise ApiError(400, "That is not a valid Minecraft name (3 to 16 letters, digits or _).")
    reason = re.sub(r"\s+", " ", str(reason)).strip()[:100]
    code, out = server.rcon(ACTIONS[action].format(name=name, reason=reason).strip())
    if code != 0:
        raise ApiError(409, "The server is not running or does not answer.")
    return out or "Done."
