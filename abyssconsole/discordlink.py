"""The optional link to the mc-discord-status watcher (a separate project that posts to Discord and records activity).

AbyssConsole and the watcher share one folder, ~/.config/mc-discord: settings in config.json, activity logs in stats/.
AbyssConsole never reads the logs itself: it asks the watcher (`mc-discord --stats`), so there is one source of numbers.
"""
import json
import os
import re
import urllib.request
from pathlib import Path

from . import config, servers
from .util import ApiError, ctl, sh

BOT = config.HOME / ".local" / "bin" / "mc-discord"
BOT_CONF = config.HOME / ".config" / "mc-discord" / "config.json"
BOT_URL = os.environ.get("ABYSSCONSOLE_BOT_URL", "https://raw.githubusercontent.com/TempeNava/mc-discord-status/main/mc-discord.py")
MIN_VERSION = 2  # the first watcher version that records statistics and reads these settings

# Same keys as the watcher's SHOW_DEFAULTS: key -> (label, default)
SHOW = {
    "players": ("Who is online", True), "uptime": ("Online since", True), "today": ("Today: players, time played, most at once", True),
    "alltime": ("All time totals", False), "tps": ("Speed (TPS)", True), "ram": ("Memory use of the laptop", True),
    "disk": ("Free disk space", True), "next_restart": ("Next restart", True), "last_backup": ("Last backup", True),
    "chunky": ("Chunky progress", True), "map": ("Live map link", True),
}
WEBHOOK = re.compile(r"^(https://|http://(127\.0\.0\.1|localhost)[:/])\S+$")
MENTION = re.compile(r"^(@everyone|@here|<@[&!]?\d+>)( (@everyone|@here|<@[&!]?\d+>))*$")


def _conf():
    try:
        return json.loads(BOT_CONF.read_text())
    except (OSError, ValueError):
        return {}


def version():
    """None when the watcher is not installed, 1 for an old version without --version, else its major version."""
    if not BOT.exists():
        return None
    code, out = sh(str(BOT), "--version", timeout=10)
    return int(out.split(".")[0]) if code == 0 and re.match(r"\d+\.", out) else 1


def watchers():
    out = sh("systemctl", "--user", "list-units", "mc-discord@*", "--all", "--plain", "--no-legend", timeout=10)[1]
    return sorted({m[1] for m in re.finditer(r"mc-discord@([\w.-]+)\.service", out)})


def _mask(url):
    return re.sub(r"(/webhooks/\d+/).+", r"\1…", url or "")


def status():
    v, c = version(), _conf()
    recap = {"weekly": True, "weekly_day": 0, "hour": 18, "daily": False, **c.get("recap", {})}
    return {
        "installed": v is not None, "outdated": v is not None and v < MIN_VERSION, "connected": bool(c.get("webhook_url")),
        "webhook": _mask(c.get("webhook_url")), "crash_webhook": _mask(c.get("crash_webhook")), "feed_webhook": _mask(c.get("feed_webhook")),
        "watchers": watchers(), "servers": [s.name for s in servers.all_servers()],
        "settings": {
            "show": {k: c.get("show", {}).get(k, d) for k, (_, d) in SHOW.items()}, "show_labels": {k: l for k, (l, _) in SHOW.items()},
            "refresh_seconds": c.get("refresh_seconds", 300), "feed": bool(c.get("feed")), "crash_ping": c.get("crash_ping", ""),
            "map_url": c.get("map_url", ""), "recap": recap},
    }


def save_settings(body):
    if not _conf():
        raise ApiError(409, "Connect Discord first.")
    c = _conf()
    if isinstance(body.get("show"), dict):
        c["show"] = {k: bool(body["show"].get(k, d)) for k, (_, d) in SHOW.items()}
    if "refresh_seconds" in body:
        c["refresh_seconds"] = max(60, min(3600, int(body["refresh_seconds"])))
    if "feed" in body:
        c["feed"] = bool(body["feed"])
    if "crash_ping" in body:
        ping = str(body["crash_ping"]).strip()
        if ping and not MENTION.match(ping):
            raise ApiError(400, "The crash ping must be a role or user mention like <@&123456789>, or @here.")
        c["crash_ping"] = ping
    for key in ("webhook_url", "crash_webhook", "feed_webhook"):
        value = str(body.get(key, "")).strip()
        if value:
            if not WEBHOOK.match(value):
                raise ApiError(400, "A webhook link starts with https://")
            c[key] = value
    if "map_url" in body:
        url = str(body["map_url"]).strip()
        if url and not re.match(r"^https?://\S+$", url):
            raise ApiError(400, "The map link must start with http:// or https://")
        c["map_url"] = url
    if isinstance(body.get("recap"), dict):
        r = body["recap"]
        c["recap"] = {"weekly": bool(r.get("weekly")), "daily": bool(r.get("daily")),
                      "weekly_day": max(0, min(6, int(r.get("weekly_day", 0)))), "hour": max(0, min(23, int(r.get("hour", 18))))}
    config.write_secret(BOT_CONF, json.dumps(c, indent=2))
    return {"ok": True}


def connect(webhook, crash_webhook, log):
    """Download the watcher, then let its own setup create the config and a service per server."""
    names = [s.name for s in servers.all_servers()]
    if not names:
        raise RuntimeError("Create a server first. The watcher follows servers.")
    if webhook and not WEBHOOK.match(webhook) or crash_webhook and not WEBHOOK.match(crash_webhook):
        raise RuntimeError("A webhook link starts with https://")
    if not webhook and not _conf().get("webhook_url"):
        raise RuntimeError("Paste a Discord webhook link.")
    log("Downloading the Discord watcher...")
    with urllib.request.urlopen(urllib.request.Request(BOT_URL, headers={"User-Agent": "abyssconsole"}), timeout=30) as r:
        script = r.read().decode()
    if not script.startswith("#!/usr/bin/env python3") or "mc-discord" not in script:
        raise RuntimeError("The download does not look like the watcher script.")
    if "--services" not in script:
        raise RuntimeError("The watcher on GitHub (mc-discord-status) is an old version that AbyssConsole cannot set up. "
                           "Upload the newest mc-discord.py there, then connect again. Nothing was changed.")
    BOT.parent.mkdir(parents=True, exist_ok=True)
    BOT.write_text(script)
    BOT.chmod(0o755)
    log("Setting up a watcher for each server...")
    args = [str(BOT), "--setup", "--services", ",".join(names)]
    args += ["--webhook", webhook] if webhook else []
    args += ["--crash-webhook", crash_webhook] if crash_webhook else []
    code, out = sh(*args, timeout=120)
    log(out)
    if code != 0:
        raise RuntimeError("Setup failed. See the lines above.")
    log("Connected. Use Send test message to check the webhook.")


def disconnect():
    for name in watchers():
        ctl("disable", "--now", f"mc-discord@{name}")


def _ask_bot(*args):
    if not BOT.exists():
        raise ApiError(409, "The Discord watcher is not installed. Connect Discord first.")
    code, out = sh(str(BOT), *args, timeout=60)
    if code != 0:
        raise ApiError(502, out.splitlines()[-1] if out else "The watcher failed.")
    return out


def test(name):
    servers.get(name)
    return _ask_bot("--test", name)


def recap(name, days):
    servers.get(name)
    return _ask_bot("--recap", name, "--days", str(max(1, min(int(days), 90))))


def activity(name, days):
    """The watcher's numbers for one server, or None when it is missing, old, or has nothing recorded."""
    if not BOT.exists() or (version() or 0) < MIN_VERSION:
        return None
    code, out = sh(str(BOT), "--stats", name, "--days", str(max(0, min(int(days), 3650))), timeout=60)
    try:
        data = json.loads(out) if code == 0 else None
    except ValueError:
        return None
    return data if data and data.get("recorded") else None
