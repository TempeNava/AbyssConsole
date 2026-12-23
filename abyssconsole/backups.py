"""World backups: make, list, restore, delete."""
import shutil
import tarfile
import time

from .util import ApiError, is_safe_filename, sh


def need_space(path, size, what):
    free = shutil.disk_usage(path).free
    if free < size * 1.1:
        raise RuntimeError(f"Not enough free disk for {what}: about {size / 1e9:.1f} GB needed, "
                           f"{free / 1e9:.1f} GB free. Delete old backups or other files first.")


def world_size(server):
    code, out = sh("du", "-sb", str(server.data / "world"), timeout=300)
    first = out.split()[0] if code == 0 and out.split() else ""
    return int(first) if first.isdigit() else 0


def listing(server):
    folder = server.backups_dir
    files = list(folder.glob("*.tar.gz")) if folder.is_dir() else []
    items = [{"name": f.name, "size": f.stat().st_size, "time": int(f.stat().st_mtime)} for f in files]
    return sorted(items, key=lambda i: -i["time"])


def path_of(server, filename):
    """Full path of an existing backup. Refuses anything that is not in the backups folder."""
    if not is_safe_filename(filename) or not (server.backups_dir / filename).is_file():
        raise ApiError(404, "No such backup.")
    return server.backups_dir / filename


def pack_world(server, filename):
    """tar.gz of the world folder into the backups folder."""
    server.backups_dir.mkdir(exist_ok=True)
    need_space(server.backups_dir, world_size(server), "a backup")
    tmp = server.backups_dir / (filename + ".tmp")
    code, out = sh("tar", "-czf", str(tmp), "-C", str(server.data), "world", timeout=None)
    if code not in (0, 1):  # 1 means a file changed while it was read, normal for a running server
        tmp.unlink(missing_ok=True)
        raise RuntimeError("Backup failed: " + out[-300:])
    tmp.replace(server.backups_dir / filename)


def backup_now(server, log):
    running = server.state() == "active"
    if running:  # a consistent copy without stopping: pause saving, flush, copy, resume
        server.rcon("save-off")
        server.rcon("save-all flush")
    try:
        log("Packing the world. This takes a few minutes...")
        pack_world(server, f"manual-{time.strftime('%F-%H%M%S')}.tar.gz")
        log("Backup finished.")
    finally:
        if running:
            server.rcon("save-on")


def restore(server, log, filename):
    archive = path_of(server, filename)
    with tarfile.open(archive, "r:gz") as t:
        first = t.next()
    if not first or first.name.strip("./").split("/")[0] != "world":
        raise RuntimeError("That archive does not start with a 'world' folder.")
    need_space(server.data, archive.stat().st_size * 1.1, "restoring")
    was_running = server.is_running()
    server.stop_and_wait(log)
    world = server.data / "world"
    aside = server.data / f"world_before_restore_{time.strftime('%F-%H%M%S')}"
    if world.exists():
        world.rename(aside)
    log("Unpacking the backup...")
    code, out = sh("tar", "-xzf", str(archive), "-C", str(server.data), timeout=None)
    if code != 0:
        shutil.rmtree(world, ignore_errors=True)
        if aside.exists():
            aside.rename(world)
        raise RuntimeError("Unpacking failed, the old world is back in place: " + out[-300:])
    log(f"Restored. The previous world is kept as {aside.name}. Delete it when you are sure.")
    if was_running:
        server.start()
        log("The server is starting again.")


def delete(server, filename):
    path_of(server, filename).unlink()
