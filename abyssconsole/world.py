"""World tools: Chunky pre-generation and BlueMap."""
import re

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
    return _run(server, [f"bluemap {action}"])
