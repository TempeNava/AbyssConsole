"""Every URL the panel answers, in one table.

A handler takes a `Req` and returns something JSON-friendly (or a FileResponse).
Raise ApiError for a mistake the user should see.
"""
import base64
import re
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import (__version__, backups, config, configs, discordlink, downloads, extras, files as fm, icons, inventory, jobs, packsearch, lifecycle, logs, mods, monitor, options, packs, players, public, servers,
               stats, tasks, update, world, worldstats)
from .util import ApiError, ctl, is_safe_filename, tailscale_ip

ROUTES = []  # (method, compiled pattern, handler)
UPLOAD_KINDS = {"zip": (".zip",), "world": (".tar.gz", ".tgz"), "mod": (".jar",)}


@dataclass
class Req:
    body: dict = field(default_factory=dict)
    query: dict = field(default_factory=dict)
    server: object = None


@dataclass
class FileResponse:
    path: Path
    name: str
    temporary: bool = False  # delete once sent


def route(method, path):
    pattern = re.compile("^" + path.replace("{name}", "(?P<name>[a-z0-9][a-z0-9_-]{0,39})") + "$")

    def register(handler):
        ROUTES.append((method, pattern, handler))
        return handler
    return register


def dispatch(method, path, body, query):
    """Find the handler. Returns its result. Raises ApiError(404) when nothing matches."""
    for verb, pattern, handler in ROUTES:
        m = pattern.match(path)
        if m and verb == method:
            req = Req(body=body, query=query)
            if "name" in m.groupdict():
                req.server = servers.get(m["name"])
            return handler(req)
    raise ApiError(404, "Not found.")


# ---------- helpers ----------

def _download(name):
    """A file in the Downloads folder, by name. Nothing outside that folder can be named."""
    path = config.DOWNLOADS / str(name)
    if not is_safe_filename(str(name)) or not path.is_file():
        raise ApiError(400, f"File not found in your Downloads folder: {name}")
    return path


def _idle(server):
    if jobs.is_busy(server.name):
        raise ApiError(409, "A task is running on this server. Wait for it to finish.")


def _text(body, key, limit=200):
    value = str(body.get(key, "")).strip()
    if "\n" in value or "\r" in value or len(value) > limit:
        raise ApiError(400, f"{key} is too long or has line breaks.")
    return value


# ---------- the panel itself ----------

@route("GET", "/api/info")
def info(req):
    conf = config.load()
    return {"version": __version__, "ip": tailscale_ip(), "downloads": str(config.DOWNLOADS),
            "cf_key": bool(conf.get("cf_key")), "keep_mods": conf["keep_mods"]}


@route("GET", "/api/servers")
def list_servers(req):
    return [s.brief() for s in servers.all_servers()]


@route("GET", "/api/system")
def system(req):
    return stats.system()


@route("GET", "/api/files")
def files(req):
    suffixes = UPLOAD_KINDS.get(req.query.get("kind", ""), tuple(x for v in UPLOAD_KINDS.values() for x in v))
    folder = config.DOWNLOADS
    found = [f for f in folder.iterdir() if f.is_file() and f.name.lower().endswith(suffixes)] if folder.is_dir() else []
    found.sort(key=lambda f: -f.stat().st_mtime)
    return [{"name": f.name, "size": f.stat().st_size} for f in found[:100]]


@route("GET", "/api/jobs")
def job_list(req):
    return jobs.recent()


@route("POST", "/api/download")
def download(req):
    url, name = downloads.plan(str(req.body.get("url", "")), str(req.body.get("name", "")))
    jobs.start(f"Download {name}", "downloads", lambda log: downloads.fetch(url, name, log))
    return {"ok": True}


@route("POST", "/api/settings")
def settings(req):
    changes = {}
    key = str(req.body.get("cf_key", "")).strip()
    if key:
        if not re.fullmatch(r"[A-Za-z0-9$./_-]{10,200}", key):
            raise ApiError(400, "That does not look like a CurseForge API key.")
        changes["cf_key"] = key
        # Containers read the key from this file, so it never appears in a Quadlet.
        config.write_secret(config.CF_ENV, f"CF_API_KEY={key}\n")
    if "keep_mods" in req.body:
        keep = [str(m).lower() for m in req.body["keep_mods"]]
        if not all(re.fullmatch(r"[a-z0-9_-]{2,40}", m) for m in keep):
            raise ApiError(400, "Mod names: letters, digits, - or _.")
        changes["keep_mods"] = keep
    config.save(**changes)
    return {"ok": True}


@route("GET", "/api/packs")
def packs_search(req):
    q = req.query
    return {"packs": packsearch.search(q.get("source", "modrinth"), q.get("q", ""), q.get("version", ""), q.get("loader", ""))}


@route("GET", "/api/versions")
def mc_versions(req):
    return {"versions": packsearch.versions()}


@route("POST", "/api/servers")
def create(req):
    b = req.body
    ns = lifecycle.NewServer(
        name=str(b.get("name", "")).strip(), mode=str(b.get("mode", "")),
        zip=_download(b["file"]) if b.get("mode") == "zip" else None,
        url=str(b.get("url", "")).strip(), version=str(b.get("version", "")).strip(), cf_key=str(b.get("cf_key", "")).strip(),
        java=str(b.get("java", "17")), memory=int(b.get("memory") or 9), port=int(b.get("port") or 25565),
        world=_download(b["world"]) if b.get("world") else None, mods=[_download(m) for m in b.get("mods", [])],
        bluemap=bool(b.get("bluemap", True)), voice=bool(b.get("voice", True)),
        chunky=bool(b.get("chunky", True)), nightly=bool(b.get("nightly", True)),
        time=str(b.get("time", "05:00")), boot=bool(b.get("boot", False)), eula=bool(b.get("eula")),
        seed=str(b.get("seed", "")).strip(), level_type=str(b.get("level_type", "")), gamemode=str(b.get("gamemode", "")))
    lifecycle.validate(ns)
    jobs.start(f"Create {ns.name}", ns.name, lambda log: lifecycle.create(ns, log))
    return {"ok": True, "name": ns.name}


@route("GET", "/api/public-settings")
def public_get(req):
    return public.settings()


@route("POST", "/api/public-settings")
def public_save(req):
    public.save(req.body)
    return {"ok": True}


# ---------- file manager ----------

@route("GET", "/api/fs")
def fs_list(req):
    return {"items": fm.listing(req.query.get("path", ""))}


@route("GET", "/api/fs-text")
def fs_text(req):
    return {"text": fm.read(req.query.get("path", ""))}


@route("GET", "/api/fs-download")
def fs_download(req):
    return FileResponse(*fm.archive(req.query.get("path", "")))


@route("POST", "/api/fs")
def fs_act(req):
    b = req.body
    fm.act(str(b.get("action", "")), str(b.get("path", "")), str(b.get("name", "")), b.get("text"))
    return {"ok": True}


# ---------- one server ----------

@route("GET", "/api/servers/{name}")
def overview(req):
    return {**req.server.brief(), **stats.server_overview(req.server), "busy": jobs.is_busy(req.server.name)}


@route("POST", "/api/servers/{name}/start")
def start(req):
    server = req.server
    _idle(server)
    others = server.conflicts()
    if others and not req.body.get("stop_others"):
        raise ApiError(409, "Another server uses the same ports.", conflicts=[o.name for o in others])

    def switch(log):
        for other in others:
            other.stop_and_wait(log)
        server.start()
        log(f"{server.name} is starting.")
    if others:
        jobs.start(f"Switch to {server.name}", server.name, switch)
    else:
        server.start()
    return {"ok": True}


@route("POST", "/api/servers/{name}/stop")
def stop(req):
    _idle(req.server)
    req.server.stop()
    return {"ok": True}


@route("POST", "/api/servers/{name}/kill")
def kill(req):
    req.server.force_stop()  # no busy check: this is the way out when a task hangs on stopping
    return {"ok": True}


@route("POST", "/api/servers/{name}/restart")
def restart(req):
    _idle(req.server)
    req.server.restart()
    return {"ok": True}


@route("POST", "/api/servers/{name}/cmd")
def command(req):
    text = _text(req.body, "command", 300).lstrip("/")
    if not text:
        raise ApiError(400, "Type a command.")
    code, out = req.server.rcon(text)
    if code != 0 and not out:
        raise ApiError(409, "The server is not running or does not answer.")
    return {"output": out}


@route("GET", "/api/servers/{name}/logs")
def log_view(req):
    return {"sources": logs.sources(req.server),
            "text": logs.read(req.server, req.query.get("key", "live"), min(int(req.query.get("lines", 400)), 2000))}


@route("GET", "/api/servers/{name}/icon")
def icon_get(req):
    path = req.server.data / "server-icon.png"
    if not path.is_file():
        raise ApiError(404, "No icon.")
    return FileResponse(path, path.name)


@route("POST", "/api/servers/{name}/icon")
def icon_set(req):
    try:
        raw = base64.b64decode(str(req.body.get("png", "")), validate=True)
    except ValueError:
        raw = b""
    # Minecraft wants exactly a 64x64 PNG: the size sits at a fixed place in the header
    if raw[:8] != b"\x89PNG\r\n\x1a\n" or raw[16:24] != (64).to_bytes(4, "big") * 2 or len(raw) > 100_000:
        raise ApiError(400, "The icon must be a 64 by 64 PNG.")
    tmp = req.server.data / "server-icon.png.tmp"
    tmp.write_bytes(raw)
    tmp.replace(req.server.data / "server-icon.png")
    return {"ok": True}


@route("GET", "/api/servers/{name}/perf")
def perf(req):
    since = req.query.get("since", "")
    state = req.server.shown_state()
    return {"points": monitor.history(req.server.name, int(since) if since.isdigit() else 0), "state": state,
            "uptime": stats._uptime(req.server) if state in ("active", "activating") else None,
            "memory": req.server.env.get("MEMORY", "")}


@route("GET", "/api/servers/{name}/tasks")
def task_list(req):
    data = tasks.read(req.server)
    now = time.time()
    return {"tasks": [{**t, "next": tasks.next_run(t, now)} for t in data["tasks"]], "auto": data["auto"]}


@route("POST", "/api/servers/{name}/tasks")
def task_save(req):
    tasks.save(req.server, req.body)
    return {"ok": True}


@route("POST", "/api/servers/{name}/rmtask")
def task_remove(req):
    tasks.delete(req.server, str(req.body.get("id", "")))
    return {"ok": True}


@route("POST", "/api/servers/{name}/autobackup")
def auto_backup(req):
    tasks.save_auto(req.server, req.body)
    return {"ok": True}


@route("GET", "/api/servers/{name}/why")
def why(req):
    return logs.why(req.server)


@route("GET", "/api/servers/{name}/backups")
def backup_list(req):
    return {"items": backups.listing(req.server), "free": shutil.disk_usage(req.server.base).free}


@route("POST", "/api/servers/{name}/backup")
def backup(req):
    jobs.start(f"Backup {req.server.name}", req.server.name, lambda log: backups.backup_now(req.server, log))
    return {"ok": True}


@route("POST", "/api/servers/{name}/restore")
def restore(req):
    filename = backups.path_of(req.server, str(req.body.get("file", ""))).name
    jobs.start(f"Restore {req.server.name}", req.server.name, lambda log: backups.restore(req.server, log, filename))
    return {"ok": True}


@route("POST", "/api/servers/{name}/rmbackup")
def remove_backup(req):
    backups.delete(req.server, str(req.body.get("file", "")))
    return {"ok": True}


@route("GET", "/api/servers/{name}/backup-file")
def backup_file(req):
    path = backups.path_of(req.server, req.query.get("file", ""))
    return FileResponse(path, path.name)


@route("GET", "/api/servers/{name}/options")
def options_get(req):
    return {**options.read(req.server), "extras": extras.read(req.server)}


@route("POST", "/api/servers/{name}/options")
def options_save(req):
    options.save(req.server, req.body)
    if isinstance(req.body.get("extras"), dict):
        _idle(req.server)
        extras.save(servers.get(req.server.name), req.body["extras"])
    return {"ok": True, "restart_needed": req.server.is_running()}


@route("GET", "/api/servers/{name}/configs")
def configs_get(req):
    name = req.query.get("file")
    return {"text": configs.read(req.server, name)} if name else {"files": configs.listing(req.server)}


@route("POST", "/api/servers/{name}/configs")
def configs_save(req):
    _idle(req.server)
    configs.save(req.server, str(req.body.get("file", "")), req.body.get("text"))
    ctl("daemon-reload")  # server.properties edits can change the Quadlet
    return {"ok": True, "restart_needed": req.server.is_running()}


@route("GET", "/api/servers/{name}/players")
def players_get(req):
    return players.overview(req.server)


@route("POST", "/api/servers/{name}/players")
def players_act(req):
    return {"output": players.act(req.server, str(req.body.get("action", "")), str(req.body.get("name", "")),
                                  req.body.get("reason", ""))}


@route("GET", "/api/servers/{name}/inventories")
def inventories(req):
    return {"players": inventory.who(req.server)}


@route("GET", "/api/servers/{name}/inventory")
def inventory_get(req):
    return inventory.read(req.server, req.query.get("uuid", ""))


@route("GET", "/api/servers/{name}/icons")
def item_icons(req):
    return icons.icons(req.server, [i for i in req.query.get("ids", "").split(",") if i])


@route("GET", "/api/servers/{name}/items")
def item_list(req):
    return {"items": icons.item_ids(req.server)}


@route("POST", "/api/servers/{name}/inventory")
def inventory_change(req):
    inventory.change(req.server, str(req.body.get("uuid", "")), req.body)
    return {"ok": True}


@route("POST", "/api/servers/{name}/duplicate")
def duplicate(req):
    name, world = str(req.body.get("name", "")).strip(), bool(req.body.get("world"))
    lifecycle.check_new_name(name)
    if world and req.server.is_running():
        raise ApiError(409, "Stop the server first to copy its world.")
    jobs.start(f"Copy {req.server.name} to {name}", req.server.name, lambda log: lifecycle.duplicate(req.server, name, world, log))
    return {"ok": True, "name": name}


@route("GET", "/api/servers/{name}/mods")
def mods_get(req):
    return mods.listing(req.server)


@route("GET", "/api/servers/{name}/modicons")
def mod_icons(req):
    return mods.logos(req.server)


@route("POST", "/api/servers/{name}/mods")
def mods_act(req):
    if req.body.get("action") == "add":
        _idle(req.server)
        packs.add_mods(req.server.data, [_download(req.body.get("file"))], lambda line: None, req.server.jar_dir.name)
    else:
        mods.act(req.server, str(req.body.get("action", "")), str(req.body.get("file", "")))
    return {"ok": True}


@route("POST", "/api/servers/{name}/world/chunky")
def world_chunky(req):
    return {"output": world.chunky(req.server, req.body)}


@route("POST", "/api/servers/{name}/world/bluemap")
def world_bluemap(req):
    return {"output": world.bluemap(req.server, str(req.body.get("action", "")))}


@route("POST", "/api/servers/{name}/update")
def update_server(req):
    server = req.server
    if server.managed:
        version = str(req.body.get("version", "")).strip()
        if version and not re.fullmatch(r"[\w.-]{1,60}", version):
            raise ApiError(400, "The version has odd characters.")
        jobs.start(f"Update {server.name}", server.name, lambda log: update.managed(server, log, version))
    else:
        archive = _download(req.body.get("file"))
        jobs.start(f"Update {server.name}", server.name, lambda log: update.from_zip(server, log, archive))
    return {"ok": True}


@route("POST", "/api/servers/{name}/delete")
def delete(req):
    if req.body.get("confirm") != req.server.name:
        raise ApiError(400, "Type the server name to confirm.")
    permanent = bool(req.body.get("permanent"))
    jobs.start(f"Delete {req.server.name}", req.server.name, lambda log: lifecycle.delete(req.server, log, permanent))
    return {"ok": True}


# ---------- statistics ----------

@route("GET", "/api/servers/{name}/statistics")
def statistics(req):
    days = int(req.query.get("days", 7))
    return {"activity": discordlink.activity(req.server.name, days), "world": worldstats.leaderboard(req.server),
            "linked": discordlink.version() is not None}


# ---------- Discord link (optional) ----------

@route("GET", "/api/discord")
def discord_status(req):
    return discordlink.status()


@route("POST", "/api/discord/settings")
def discord_settings(req):
    return discordlink.save_settings(req.body)


@route("POST", "/api/discord/connect")
def discord_connect(req):
    hook, crash = str(req.body.get("webhook", "")).strip(), str(req.body.get("crash_webhook", "")).strip()
    jobs.start("Connect Discord", "discord", lambda log: discordlink.connect(hook, crash, log))
    return {"ok": True}


@route("POST", "/api/discord/disconnect")
def discord_disconnect(req):
    discordlink.disconnect()
    return {"ok": True}


@route("POST", "/api/discord/test")
def discord_test(req):
    discordlink.test(str(req.body.get("server", "")))
    return {"ok": True}


@route("POST", "/api/discord/recap")
def discord_recap(req):
    discordlink.recap(str(req.body.get("server", "")), req.body.get("days", 7))
    return {"ok": True}
