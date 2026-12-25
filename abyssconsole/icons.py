"""Item pictures for the inventory screen, read from the game's own jar and the server's mods."""
import base64
import hashlib
import json
import os
import re
import threading
import urllib.request
import zipfile
from functools import lru_cache

from . import config, nbt
from .inventory import ITEM_ID

MANIFEST = os.environ.get("ABYSSCONSOLE_MANIFEST_URL", "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json")
_lock = threading.Lock()


def _version(server):
    try:
        level = nbt.loads((server.data / "world/level.dat").read_bytes())
        return level["Data"][1]["Version"][1]["Name"][1]
    except (OSError, ValueError, EOFError, KeyError):
        return server.mc_version()


def _client_jar(version):
    """Vanilla pictures are not in the server files, so the game jar is fetched from Mojang once per version."""
    if not re.fullmatch(r"\d+\.\d+(\.\d+)?", version):
        raise ValueError("The Minecraft version of this world is not known yet.")
    jar = config.CONF_DIR / f"client-{version}.jar"
    with _lock:
        if not jar.exists():
            with urllib.request.urlopen(MANIFEST, timeout=30) as r:
                url = next((v["url"] for v in json.load(r)["versions"] if v["id"] == version), None)
            if not url:
                raise ValueError(f"Mojang lists no version {version}.")
            with urllib.request.urlopen(url, timeout=30) as r:
                client = json.load(r)["downloads"]["client"]
            with urllib.request.urlopen(client["url"], timeout=60) as r:
                data = r.read()
            if hashlib.sha1(data).hexdigest() != client["sha1"]:
                raise ValueError("The download from Mojang was damaged. Try again.")
            config.CONF_DIR.mkdir(parents=True, exist_ok=True)
            jar.with_suffix(".part").write_bytes(data)
            jar.with_suffix(".part").replace(jar)
    return jar


@lru_cache(maxsize=1000)
def _assets_in(path, mtime):
    try:
        with zipfile.ZipFile(path) as z:
            return tuple(n for n in z.namelist() if n.startswith("assets/") and n.endswith((".json", ".png")))
    except (OSError, zipfile.BadZipFile):
        return ()


class _Assets:
    def __init__(self, jars):
        self.where = {name: jar for jar in jars for name in _assets_in(str(jar), jar.stat().st_mtime)}  # later jars win
        self.open = {}

    def read(self, name):
        jar = self.where.get(name)
        if jar is None:
            return None
        if jar not in self.open:
            self.open[jar] = zipfile.ZipFile(jar)
        return self.open[jar].read(name) if self.open[jar].getinfo(name).file_size < 1_000_000 else None

    def texture(self, ref):
        space, _, path = str(ref).rpartition(":")
        data = self.read(f"assets/{space or 'minecraft'}/textures/{path}.png")
        return data and "data:image/png;base64," + base64.b64encode(data).decode()

    def textures(self, model):
        """The texture names of a model and everything it inherits from."""
        found = {}
        for _ in range(10):
            space, _, path = model.rpartition(":")
            try:
                body = json.loads(self.read(f"assets/{space or 'minecraft'}/models/{path}.json"))
                found = {**body.get("textures", {}), **found}
                model = body["parent"]
            except (TypeError, ValueError, KeyError, AttributeError):
                break
        for _ in range(3):  # "#side" points at another entry
            found = {k: found.get(v[1:], v) if isinstance(v, str) and v.startswith("#") else v for k, v in found.items()}
        return found

    def icon(self, item_id):
        space, path = item_id.split(":", 1)
        names = self.textures(f"{space}:item/{path}")
        if flat := self.texture(names.get("layer0", "")):
            return {"flat": flat}
        faces = {face: next(filter(None, (self.texture(names[k]) for k in keys if k in names)), None)
                 for face, keys in (("top", ("up", "top", "end", "all", "texture", "particle")),
                                    ("left", ("north", "front", "side", "all", "texture", "particle")),
                                    ("right", ("east", "side", "all", "texture", "particle")))}
        if all(faces.values()):
            return faces  # a block: drawn as a little cube
        flat = self.texture(f"{space}:item/{path}") or self.texture(f"{space}:block/{path}")
        return {"flat": flat} if flat else None


def item_ids(server):
    """Every item the game and the mods have a model for, for the "add item" suggestions."""
    jars = list((server.data / "mods").glob("*.jar"))
    try:
        jars.append(_client_jar(_version(server)))
    except (OSError, ValueError, KeyError):
        pass  # mod items are still listed
    found = set()
    for jar in jars:
        for name in _assets_in(str(jar), jar.stat().st_mtime):
            if m := re.fullmatch(r"assets/([^/]+)/models/item/([^/]+)\.json", name):
                found.add(f"{m[1]}:{m[2]}")
    return sorted(found)


def icons(server, ids):
    problem, jars = None, []
    try:
        jars.append(_client_jar(_version(server)))
    except (OSError, ValueError, KeyError) as e:
        problem = f"Pictures of normal Minecraft items are missing: {e}"
    assets = _Assets(jars + sorted((server.data / "mods").glob("*.jar")))
    try:
        found = {i: assets.icon(i) for i in ids[:600] if ITEM_ID.match(i)}
    finally:
        for jar in assets.open.values():
            jar.close()
    return {"icons": {k: v for k, v in found.items() if v}, "problem": problem}
