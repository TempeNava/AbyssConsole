"""World tools: Chunky pre-generation and BlueMap."""
import re

from . import packs
from .util import ApiError

CHUNKY_ACTIONS = {"progress", "pause", "continue", "cancel", "confirm"}
BLUEMAP_ACTIONS = {"update", "start", "stop"}
DIMENSION = re.compile(r"^[a-z0-9_.-]+:[a-z0-9_./-]+$")


def _run(server, commands):
    outputs = []
    for command in commands:
        code, out = server.rcon(command)
        if code != 0:
            raise ApiError(409, "The server is not running or does not answer.")
        outputs.append(out)
    return "\n".join(o for o in outputs if o) or "Done."


def chunky(server, body):
    action = body.get("action")
    if action in CHUNKY_ACTIONS:
        return _run(server, [f"chunky {action}"])
    if action != "start":
        raise ApiError(400, "Unknown action.")
    world, shape = str(body.get("world", "")), body.get("shape", "square")
    x, z, radius = int(body["x"]), int(body["z"]), int(body["radius"])
    if not DIMENSION.match(world) or shape not in ("square", "circle"):
        raise ApiError(400, "Pick a world and a shape.")
    if abs(x) > 30_000_000 or abs(z) > 30_000_000 or not 16 <= radius <= 100_000:
        raise ApiError(400, "Radius must be 16 to 100000 blocks.")
    return _run(server, [f"chunky world {world}", f"chunky shape {shape}", f"chunky center {x} {z}",
                         f"chunky radius {radius}", "chunky start"])


def bluemap(server, action):
    if action not in BLUEMAP_ACTIONS:
        raise ApiError(400, "Unknown action.")
    out = _run(server, [f"bluemap {action}"])
    # BlueMap only has these commands once it has loaded, so the game calls them wrong until then
    if "Incorrect argument for command" in out or "Unknown or incomplete command" in out:
        return _why_not_loaded(server)
    return out


def _why_not_loaded(server):
    conf = packs.bluemap_conf(server.data, server.plugins)
    text = conf.read_text(errors="replace") if conf.is_file() else ""
    fixed, changed = re.subn(r"(?m)^(\s*accept-download\s*[:=]\s*)false\b", r"\1true", text)
    if changed:
        conf.write_text(fixed)
        _run(server, ["bluemap reload"])
        return ("BlueMap had not loaded because it was not allowed to download Minecraft's textures from Mojang.\n"
                "That is now allowed and BlueMap is reloading. Wait a minute, then press the button again.")
    log = server.data / "logs/latest.log"
    lines = [l for l in log.read_text(errors="replace").splitlines() if "bluemap" in l.lower()] if log.is_file() else []
    if not lines:
        return "BlueMap is not running on this server. Check that it is switched on under Options, then restart the server."
    return "BlueMap has not loaded. It may still be starting. Its last messages:\n" + "\n".join(lines[-12:])
