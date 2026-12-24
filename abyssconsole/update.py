"""Updating a server to a new pack version without touching its world."""
import shutil
import time
from pathlib import Path

from . import backups, config, packs, quadlet, servers

# Files in a pack zip that must never overwrite the server's own.
PRESERVE = {"world", "server.properties", "whitelist.json", "ops.json", "banned-players.json", "banned-ips.json",
            "eula.txt", "user_jvm_args.txt", "usercache.json", "logs", "crash-reports", "backups"}


def _backup_world(server, log):
    if (server.data / "world").exists():
        log("Backing up the world first...")
        backups.pack_world(server, f"manual-before-update-{time.strftime('%F-%H%M%S')}.tar.gz")


def _restart_if(server, was_running, log):
    if was_running:
        server.start()
        log("The server is starting again.")


def from_zip(server, log, zip_path):
    keep = config.load()["keep_mods"]
    was_running = server.is_running()
    server.stop_and_wait(log)
    _backup_world(server, log)
    data, scratch = server.data, server.base / "update_tmp"
    shutil.rmtree(scratch, ignore_errors=True)
    try:
        log("Unpacking the new server pack...")
        packs.unpack_zip(zip_path, scratch)
        root = packs.pack_root(scratch)
        stash = scratch / "_keep"  # extra mods and their configs, restored after the swap
        stash.mkdir()
        kept_jars = [j for j in (data / "mods").glob("*.jar") if any(k in j.name.lower() for k in keep)]
        for jar in kept_jars:
            shutil.copy2(jar, stash / jar.name)
        for conf in (data / "config").iterdir() if (data / "config").is_dir() else []:
            if any(k in conf.name.lower() for k in keep):
                (stash / "config").mkdir(exist_ok=True)
                (shutil.copytree if conf.is_dir() else shutil.copy2)(conf, stash / "config" / conf.name)
        shutil.rmtree(data / "mods", ignore_errors=True)
        for item in root.iterdir():
            if item.name in PRESERVE or item.name == "_keep":
                continue
            if item.is_dir():
                shutil.copytree(item, data / item.name, dirs_exist_ok=True)
            else:
                shutil.copy2(item, data / item.name)
        new_tokens = {packs.mod_token(j.name) for j in (data / "mods").glob("*.jar")}
        for jar in kept_jars:
            if packs.mod_token(jar.name) not in new_tokens:
                shutil.copy2(stash / jar.name, data / "mods" / jar.name)
                log(f"Kept your extra mod {jar.name}")
        if (stash / "config").is_dir():
            shutil.copytree(stash / "config", data / "config", dirs_exist_ok=True)
        if server.env.get("MODRINTH_PROJECTS"):  # the new pack may now include one of the extra mods
            asked = server.env["MODRINTH_PROJECTS"].split(",")  # "name?" or "name?:version"
            missing = packs.addon_projects(data, [a.split("?")[0] for a in asked])
            server.edit_env("MODRINTH_PROJECTS", ",".join(a for a in asked if a.split("?")[0] + "?" in missing))
        found = packs.detect_forge(data)
        if found and server.kind == "FORGE":
            server.edit_env("VERSION", found[0])
            server.edit_env("FORGE_VERSION", found[1])
            log(f"The server now uses Minecraft {found[0]} with Forge {found[1]}.")
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    log("Updated. The world was not touched.")
    _restart_if(server, was_running, log)


def managed(server, log, version):
    """CurseForge/Modrinth servers fetch their own files. Set the wanted version and restart."""
    key = servers.MANAGED[server.kind]
    was_running = server.is_running()
    server.stop_and_wait(log)
    _backup_world(server, log)
    if version:
        server.edit_env(key, version)
    else:
        quadlet.remove_env(server.file, key)
    log("Pack version set. The server downloads the new files when it starts.")
    _restart_if(server, was_running, log)
