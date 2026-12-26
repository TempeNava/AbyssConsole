"""The mods folder (plugins on Paper and friends): list, switch on and off, remove."""
import base64
import json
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
    for manifest in ("plugin.yml", "paper-plugin.yml"):  # a plugin's configs are in plugins/<its name>/
        try:
            with zipfile.ZipFile(jar) as z:
                ids |= {_plain(n) for n in re.findall(r"^name:\s*[\"']?([\w-]+)", z.read(manifest).decode(errors="replace"), re.M)}
        except (OSError, KeyError, zipfile.BadZipFile):
            pass
    return ids


def _config_id(path):
    """config/create-common.toml and config/create/x.json both belong to "create"."""
    name = re.sub(r"^(config|defaultconfigs|world/serverconfig|plugins)/", "", path)
    name = name.split("/")[0] if "/" in name else name.rsplit(".", 1)[0]
    return _plain(re.sub(r"[-_.](common|server|client)$", "", name))


def listing(server):
    folder = server.jar_dir
    files = [f for f in folder.iterdir() if f.is_file() and f.name.endswith((".jar", ".jar" + DISABLED))] if folder.is_dir() else []
    mods = [{"file": f.name, "name": f.name.removesuffix(DISABLED), "enabled": not f.name.endswith(DISABLED),
             "size": f.stat().st_size} for f in files]
    found = [(_config_id(c), c) for c in configs.listing(server) if c != "server.properties"]
    for f, mod in zip(files, mods):
        ids = _mod_ids(f)
        mod["configs"] = [path for key, path in found if key in ids]
    return sorted(mods, key=lambda m: m["name"].lower())


def _logo(jar):
    """The mod's own picture: the one Forge or Fabric names, else the jar's pack.png."""
    with zipfile.ZipFile(jar) as z:
        names = set(z.namelist())
        wanted = []
        for toml in ("META-INF/neoforge.mods.toml", "META-INF/mods.toml"):
            if toml in names:
                wanted += re.findall(r"^\s*logoFile\s*=\s*[\"']([^\"']+)", z.read(toml).decode(errors="replace"), re.M)
        if "fabric.mod.json" in names:
            try:
                icon = json.loads(z.read("fabric.mod.json"), strict=False).get("icon")
            except (ValueError, AttributeError):
                icon = None
            wanted += list(icon.values())[-1:] if isinstance(icon, dict) else [icon]
        for name in [*wanted, "pack.png", "logo.png"]:
            if isinstance(name, str) and name.lstrip("/") in names and z.getinfo(name.lstrip("/")).file_size <= 300_000:
                data = z.read(name.lstrip("/"))
                if data.startswith(b"\x89PNG"):
                    return "data:image/png;base64," + base64.b64encode(data).decode()
    return None


def logos(server):
    found, total = {}, 0
    for mod in listing(server):
        try:
            logo = _logo(server.jar_dir / mod["file"])
        except (OSError, zipfile.BadZipFile, RuntimeError, NotImplementedError):
            continue  # a damaged or unusual jar just has no picture
        if logo and total + len(logo) <= 12_000_000:
            found[mod["file"]], total = logo, total + len(logo)
    return found


def act(server, action, filename):
    """action: toggle or delete. The file must be one that listing() shows."""
    if not is_safe_filename(filename) or filename not in {m["file"] for m in listing(server)}:
        raise ApiError(404, "No such mod.")
    path = server.jar_dir / filename
    if action == "delete":
        path.unlink()
        server.drop_download(filename.removesuffix(DISABLED))
    elif action == "toggle":
        if not filename.endswith(DISABLED):
            server.drop_download(filename)
        path.rename(path.with_name(filename.removesuffix(DISABLED) if filename.endswith(DISABLED) else filename + DISABLED))
    else:
        raise ApiError(400, "Unknown action.")
