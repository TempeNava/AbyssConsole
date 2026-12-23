"""Server settings: server.properties toggles, memory, startup flags and the nightly schedule."""
import re

from . import quadlet, schedule
from .util import ApiError, ctl

# server.properties key -> (label, kind, matching itzg environment variable, choices)
PROPS = {
    "online-mode": ("Only real Minecraft accounts can join", "bool", "ONLINE_MODE", None),
    "white-list": ("Whitelist", "bool", "ENABLE_WHITELIST", None),
    "enforce-whitelist": ("Kick players who are not on the whitelist", "bool", "ENFORCE_WHITELIST", None),
    "enforce-secure-profile": ("Secure chat (turn off if chat says 'missing profile public key')", "bool", "ENFORCE_SECURE_PROFILE", None),
    "pvp": ("Players can hurt each other", "bool", "PVP", None),
    "allow-flight": ("Allow flying", "bool", "ALLOW_FLIGHT", None),
    "enable-command-block": ("Command blocks", "bool", "ENABLE_COMMAND_BLOCK", None),
    "difficulty": ("Difficulty", "choice", "DIFFICULTY", ["peaceful", "easy", "normal", "hard"]),
    "gamemode": ("Default game mode", "choice", "MODE", ["survival", "creative", "adventure", "spectator"]),
    "max-players": ("Player limit", "int", "MAX_PLAYERS", None),
    "view-distance": ("View distance (chunks)", "int", "VIEW_DISTANCE", None),
    "simulation-distance": ("Simulation distance (chunks)", "int", "SIMULATION_DISTANCE", None),
    "motd": ("Message in the server list", "text", "MOTD", None),
}


def read_props(server):
    try:
        lines = (server.data / "server.properties").read_text(errors="replace").splitlines()
    except OSError:
        return None
    return {k.strip(): v for k, v in (l.split("=", 1) for l in lines if l and l[0] != "#" and "=" in l)}


def write_props(server, changes):
    path, done = server.data / "server.properties", set()
    lines = path.read_text(errors="replace").splitlines()
    for i, line in enumerate(lines):
        key = line.split("=", 1)[0].strip()
        if line and line[0] != "#" and "=" in line and key in changes:
            lines[i] = f"{key}={changes[key]}"
            done.add(key)
    path.write_text("\n".join(lines + [f"{k}={v}" for k, v in changes.items() if k not in done]) + "\n")


def normalise(key, value):
    kind, choices = PROPS[key][1], PROPS[key][3]
    if kind == "bool":
        return "true" if value in (True, "true", 1) else "false"
    if kind == "int":
        number = int(value)
        if not 0 <= number <= 100000:
            raise ApiError(400, f"{key}: number out of range.")
        return str(number)
    if kind == "choice":
        if value not in choices:
            raise ApiError(400, f"{key}: not a valid choice.")
        return value
    value = str(value)
    if "\n" in value or "\r" in value or len(value) > 200:
        raise ApiError(400, f"{key}: invalid text.")
    return value


def read(server):
    memory = re.sub(r"\D", "", server.env.get("MEMORY", "")) or "0"
    return {"props": read_props(server), "port": server.game, "info": server.info(), "memory": int(memory), "boot": server.boot, "kind": server.kind,
            "aikar": server.env.get("USE_AIKAR_FLAGS", "").lower() == "true",
            "nightly": schedule.read(server),
            "defs": [{"key": k, "label": v[0], "kind": v[1], "choices": v[3]} for k, v in PROPS.items()]}


def save(server, body):
    port = int(body.get("port") or 0)
    if port and port != server.game:  # checked before anything is written
        if not server.game or not 1024 <= port <= 65535 or port in {p for p, _ in server.ports}:
            raise ApiError(400, "Game port: 1024 to 65535, and not one this server already uses.")
    note = str(body.get("info", "")).replace("\r", "").strip()
    if len(note) > 500:
        raise ApiError(400, "Info for players: 500 characters at most.")
    changes = {k: normalise(k, v) for k, v in (body.get("props") or {}).items() if k in PROPS}
    if changes:
        if read_props(server) is None:
            raise ApiError(400, "Start the server once first, so it creates server.properties.")
        write_props(server, changes)
        for key, value in changes.items():  # the Quadlet may pin the same setting and would override the file
            server.edit_env(PROPS[key][2], value, create=False)
    if "info" in body:
        (server.base / "info.txt").write_text(note + "\n")
    if body.get("memory"):
        memory = int(body["memory"])
        if not 1 <= memory <= 64:
            raise ApiError(400, "Memory must be 1 to 64 GB.")
        server.edit_env("MEMORY", f"{memory}G")
    if "aikar" in body:
        server.edit_env("USE_AIKAR_FLAGS", "true" if body["aikar"] else "false")
    if port and port != server.game:
        quadlet.set_game_port(server.file, port)
    if "boot" in body:
        quadlet.set_boot(server.file, bool(body["boot"]))
        if body["boot"]:
            from . import servers
            servers.only_boot(server)
    ctl("daemon-reload")
    night = body.get("nightly")
    if night:
        from . import servers  # the Quadlet changed, so read the server again
        schedule.write(servers.get(server.name), bool(night.get("enabled")), str(night.get("time", "05:00")),
                       int(night.get("days", 2)))
