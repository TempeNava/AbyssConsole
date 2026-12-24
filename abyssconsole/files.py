"""The file manager. Only the server folders, Downloads and the trash can be reached."""
import os
import shutil
import tempfile
import time
import zipfile
from pathlib import Path

from . import config, configs, jobs, servers
from .util import ApiError, is_safe_filename

LIVE = ("active", "activating", "deactivating")


def roots():
    return {"Downloads": config.DOWNLOADS, **{s.name: s.base for s in servers.all_servers()}, "Trash": config.TRASH}


def locate(path):
    """(root name, parts below it, real path). Symlinks and anything outside the roots are refused."""
    top, *parts = [p for p in str(path).split("/") if p] or [""]
    base = roots().get(top)
    if base is None or any(p in (".", "..") or "\0" in p for p in parts):
        raise ApiError(404, "No such file or folder.")
    target = base.resolve().joinpath(*parts)
    if target.resolve() != target:
        raise ApiError(400, "Links are not followed here.")
    if parts and not target.exists():
        raise ApiError(404, "No such file or folder.")
    return top, parts, target


def _writable(top, parts):
    """Refuse changes that would damage a running server."""
    if top == "Downloads" or top == "Trash":
        return
    if jobs.is_busy(top):
        raise ApiError(409, "A task is running on this server. Wait for it to finish.")
    if parts[:2] and parts[0] == "data" and parts[1].startswith("world") and servers.get(top).state() in LIVE:
        raise ApiError(409, "Stop the server before changing its world.")


def listing(path):
    if not path:
        return [{"name": name, "dir": True} for name, base in roots().items() if base.is_dir()]
    top, parts, target = locate(path)
    if not target.is_dir():
        return []
    items = []
    for f in target.iterdir():
        if not f.is_symlink():
            info = f.stat()
            items.append({"name": f.name, "dir": f.is_dir(), "size": info.st_size, "time": int(info.st_mtime)})
    return sorted(items, key=lambda i: (not i["dir"], i["name"].lower()))


def read(path):
    target = locate(path)[2]
    if not target.is_file() or target.stat().st_size > configs.MAX_BYTES:
        raise ApiError(400, "Only text files up to 400 KB can be edited. Download it instead.")
    try:
        return target.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise ApiError(400, "That is not a text file. Download it instead.")


def upload_folder(path):
    top, parts, target = locate(path)
    _writable(top, parts + ["new"])
    if top == "Trash" or not (target.is_dir() or top == "Downloads" and not parts):
        raise ApiError(400, "Open a folder to upload into.")
    target.mkdir(parents=True, exist_ok=True)
    return target


def archive(path):
    """(file to send, its name, delete after sending). A folder is zipped first."""
    top, parts, target = locate(path)
    if target.is_file():
        return target, target.name, False
    if not target.is_dir():
        raise ApiError(404, "No such file or folder.")
    found = [Path(d) / f for d, _, names in os.walk(target) for f in names if not (Path(d) / f).is_symlink()]
    if shutil.disk_usage(tempfile.gettempdir()).free < sum(f.stat().st_size for f in found) * 1.1:
        raise ApiError(413, "Not enough free space to zip that folder. Download smaller parts.")
    fd, name = tempfile.mkstemp(suffix=".zip")
    os.close(fd)
    try:
        with zipfile.ZipFile(name, "w", zipfile.ZIP_DEFLATED, compresslevel=1, strict_timestamps=False) as z:
            for f in found:
                z.write(f, f.relative_to(target).as_posix())
    except OSError as e:
        os.unlink(name)
        raise ApiError(400, f"Could not zip: {e}")
    return Path(name), f"{target.name}.zip", True


def act(action, path, name="", text=None):
    top, parts, target = locate(path)
    if action in ("mkdir", "rename") and not is_safe_filename(name):
        raise ApiError(400, "That name is not allowed.")
    if action != "mkdir" and (not parts or parts == ["data"]):
        raise ApiError(400, "This folder cannot be changed.")
    _writable(top, parts + [name] if action == "mkdir" else parts)
    try:
        if action == "mkdir":
            (upload_folder(path) / name).mkdir()
        elif action == "rename":
            _writable(top, parts[:-1] + [name])
            if target.with_name(name).exists():
                raise ApiError(409, "Something with that name is already there.")
            target.rename(target.with_name(name))
        elif action == "delete":
            if top == "Trash":
                shutil.rmtree(target) if target.is_dir() else target.unlink()
            else:  # keep it: a wrong click must not lose a world
                bin_ = config.TRASH / f"files-{time.strftime('%F-%H%M%S')}-{time.time_ns() % 1000000}"
                bin_.mkdir(parents=True)
                shutil.move(target, bin_ / target.name)
        elif action == "unzip":
            out = target.with_suffix("")
            if target.suffix.lower() != ".zip" or out.exists():
                raise ApiError(409, "A folder with that name is already there, or this is not a zip.")
            _writable(top, parts[:-1] + [out.name])
            with zipfile.ZipFile(target) as z:  # extractall drops "..", absolute paths and links
                if sum(i.file_size for i in z.infolist()) > shutil.disk_usage(target.parent).free * 0.9:
                    raise ApiError(413, "Not enough free disk space to unzip.")
                z.extractall(out)
        elif action == "save":
            if not isinstance(text, str) or len(text.encode()) > configs.MAX_BYTES or not target.is_file():
                raise ApiError(400, "The file is too large to save here.")
            if top not in ("Downloads", "Trash") and parts == ["data", "server.properties"]:
                configs.save(servers.get(top), "server.properties", text)  # also updates the Quadlet
            else:
                shutil.copy2(target, target.with_name(target.name + ".bak"))
                target.write_bytes(text.encode())
        else:
            raise ApiError(400, "Unknown action.")
    except zipfile.BadZipFile:
        raise ApiError(400, "That zip is broken.")
    except OSError as e:
        raise ApiError(400, f"Could not do that: {e.strerror or e}")
