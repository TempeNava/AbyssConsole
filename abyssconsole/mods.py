"""The mods folder: list, switch on and off, remove."""
import re
import zipfile

from . import configs, packs
from .util import ApiError, is_safe_filename

DISABLED = ".disabled"


def _plain(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _mod_ids(jar):
    """Names a mod's config files can go by: its Forge mod id, and the jar name without the version."""
    ids = {_plain(packs.mod_token(jar.name.removesuffix(DISABLED).removesuffix(".jar")))}
    try:
        with zipfile.ZipFile(jar) as z:
            text = z.read("META-INF/mods.toml").decode(errors="replace")
        ids |= {_plain(i) for i in re.findall(r"\[\[mods\]\][^\[]*?^\s*modId\s*=\s*[\"']([\w-]+)", text, re.M)}
    except (OSError, KeyError, zipfile.BadZipFile):
        pass
    return ids


def _config_id(path):
    """config/create-common.toml and config/create/x.json both belong to "create"."""
    name = re.sub(r"^(config|defaultconfigs|world/serverconfig)/", "", path)
    name = name.split("/")[0] if "/" in name else name.rsplit(".", 1)[0]
    return _plain(re.sub(r"[-_.](common|server|client)$", "", name))


def listing(server):
    folder = server.data / "mods"
    files = [f for f in folder.iterdir() if f.is_file() and f.name.endswith((".jar", ".jar" + DISABLED))] if folder.is_dir() else []
    mods = [{"file": f.name, "name": f.name.removesuffix(DISABLED), "enabled": not f.name.endswith(DISABLED),
             "size": f.stat().st_size} for f in files]
    found = [(_config_id(c), c) for c in configs.listing(server) if c != "server.properties"]
    for f, mod in zip(files, mods):
        ids = _mod_ids(f)
        mod["configs"] = [path for key, path in found if key in ids]
    return sorted(mods, key=lambda m: m["name"].lower())


def act(server, action, filename):
    """action: toggle or delete. The file must be one that listing() shows."""
    if not is_safe_filename(filename) or filename not in {m["file"] for m in listing(server)}:
        raise ApiError(404, "No such mod.")
    path = server.data / "mods" / filename
    if action == "delete":
        path.unlink()
        server.drop_download(filename.removesuffix(DISABLED))
    elif action == "toggle":
        if not filename.endswith(DISABLED):
            server.drop_download(filename)
        path.rename(path.with_name(filename.removesuffix(DISABLED) if filename.endswith(DISABLED) else filename + DISABLED))
    else:
        raise ApiError(400, "Unknown action.")
