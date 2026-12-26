"""Reading and editing the server's text config files."""
import shutil

from . import options
from .util import ApiError

FOLDERS = ("config", "defaultconfigs", "world/serverconfig")
SUFFIXES = {".toml", ".json", ".json5", ".conf", ".cfg", ".properties", ".txt", ".yml", ".yaml", ".snbt"}
MAX_BYTES = 400_000


def listing(server):
    """Paths relative to the data folder. Only these can be read or written."""
    data = server.data.resolve()
    # plugins/ also holds web maps and per-player data by the thousand: only look near the top, and skip those
    plugins = (f for depth in ("*/*", "*/*/*") for f in (data / "plugins").glob(depth)
               if not {"web", "data", "userdata", "cache", "libs"} & set(f.relative_to(data / "plugins").parts[1:-1]))
    found = [data / "server.properties", *(f for d in FOLDERS for f in (data / d).rglob("*")), *plugins]
    return sorted(f.relative_to(data).as_posix() for f in found
                  if f.suffix.lower() in SUFFIXES and f.is_file() and f.resolve().is_relative_to(data)
                  and f.stat().st_size <= MAX_BYTES)


def _path(server, name):
    if name not in listing(server):
        raise ApiError(404, "No such config file.")
    return server.data / name


def read(server, name):
    try:
        return _path(server, name).read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise ApiError(400, "That file is not plain UTF-8 text, so it cannot be edited here.")


def save(server, name, text):
    """Keeps the previous version next to the file as NAME.bak."""
    path = _path(server, name)
    if not isinstance(text, str) or len(text.encode()) > MAX_BYTES:
        raise ApiError(400, "The file is too large to save here.")
    shutil.copy2(path, path.with_name(path.name + ".bak"))
    path.write_bytes(text.encode())
    if name == "server.properties":  # the Quadlet may pin a setting and would override the file
        props = options.read_props(server)
        for key, spec in options.PROPS.items():
            if key in props:
                server.edit_env(spec[2], props[key], create=False)
