"""The mods folder: list, switch on and off, remove."""
from .util import ApiError, is_safe_filename

DISABLED = ".disabled"


def listing(server):
    folder = server.data / "mods"
    files = [f for f in folder.iterdir() if f.is_file() and f.name.endswith((".jar", ".jar" + DISABLED))] if folder.is_dir() else []
    mods = [{"file": f.name, "name": f.name.removesuffix(DISABLED), "enabled": not f.name.endswith(DISABLED),
             "size": f.stat().st_size} for f in files]
    return sorted(mods, key=lambda m: m["name"].lower())


def act(server, action, filename):
    """action: toggle or delete. The file must be one that listing() shows."""
    if not is_safe_filename(filename) or filename not in {m["file"] for m in listing(server)}:
        raise ApiError(404, "No such mod.")
    path = server.data / "mods" / filename
    if action == "delete":
        path.unlink()
    elif action == "toggle":
        path.rename(path.with_name(filename.removesuffix(DISABLED) if filename.endswith(DISABLED) else filename + DISABLED))
    else:
        raise ApiError(400, "Unknown action.")
