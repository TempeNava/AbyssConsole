"""The `abyssconsole` command."""
import argparse
import getpass
import os
import sys
import time
from pathlib import Path

from . import __version__, backups, config, discordlink, downloads, lifecycle, logs, servers, stats, web, worldstats
from .util import ApiError, ctl, human_bytes, sh, tailscale_ip

UNIT = config.UNITS / "abyssconsole.service"


def die(message):
    print(f"Error: {message}", file=sys.stderr)
    sys.exit(1)


def pick(name):
    try:
        return servers.get(name)
    except ApiError as e:
        names = ", ".join(s.name for s in servers.all_servers()) or "none yet"
        die(f"{e} Servers: {names}")


def run_job(work):
    """Run a long task in the foreground, printing its log. Same code the web panel uses."""
    try:
        work(print)
    except (RuntimeError, ApiError) as e:
        die(e)


# ---------- panel ----------

def cmd_serve(a):
    web.serve(a.host, a.port)


def cmd_setup(a):
    if not config.has_password():
        password = os.environ.get("ABYSSCONSOLE_PASSWORD") or getpass.getpass("Choose a panel password: ")
        if len(password) < 8:
            die("The password needs at least 8 characters.")
        if not os.environ.get("ABYSSCONSOLE_PASSWORD") and getpass.getpass("Again: ") != password:
            die("The two passwords differ.")
        config.set_password(password)
    config.UNITS.mkdir(parents=True, exist_ok=True)
    UNIT.write_text(f"""[Unit]
Description=Minecraft server panel
After=network-online.target

[Service]
Environment=PYTHONPATH={Path(__file__).parent.parent}
ExecStart={sys.executable} -m abyssconsole serve
Restart=always
RestartSec=3

[Install]
WantedBy=default.target
""")
    ctl("daemon-reload")
    ctl("enable", "abyssconsole")
    ctl("restart", "abyssconsole")
    sh("loginctl", "enable-linger", getpass.getuser())  # keeps the panel and servers up when nobody is logged in
    port = config.load()["port"]
    print("The panel is running and starts on boot.")
    print(f"  On this laptop: http://localhost:{port}")
    if tailscale_ip():
        print(f"  From your other PC (Tailscale): http://{tailscale_ip()}:{port}")


def cmd_passwd(a):
    password = os.environ.get("ABYSSCONSOLE_PASSWORD") or getpass.getpass("New panel password: ")
    if len(password) < 8:
        die("The password needs at least 8 characters.")
    config.set_password(password)
    config.save(secret="")  # signs everyone out
    ctl("restart", "abyssconsole")
    print("Password changed. Everyone is logged out.")


def cmd_uninstall(a):
    ctl("disable", "--now", "abyssconsole")
    UNIT.unlink(missing_ok=True)
    ctl("daemon-reload")
    print("The panel is stopped and removed. Your servers are untouched.")
    print("To delete the panel files too: rm -rf ~/.local/share/abyssconsole ~/.local/bin/abyssconsole ~/.config/abyssconsole")


def cmd_self_update(a):
    code = os.system(f"curl -fsSL https://raw.githubusercontent.com/{config.REPO}/main/install.sh | sh")
    sys.exit(1 if code else 0)


# ---------- servers ----------

def cmd_list(a):
    found = servers.all_servers()
    for s in found:
        print(f"{s.name:<24}{s.state():<12}{s.address() or '-':<24}{s.env.get('MEMORY', '')}")
    if not found:
        print("No servers yet. Create one with: abyssconsole create --help")


def cmd_status(a):
    s = pick(a.name)
    o = stats.server_overview(s)
    print(f"{s.name}: {o['state']}   join: {o['address'] or '-'}")
    if o.get("online"):
        print(f"players: {o['online']['count']}/{o['online']['max']}  {', '.join(o['online']['names'])}")
    if "tps" in o:
        print(f"tps: {o['tps']}  tick: {o['mspt']} ms  memory: {o.get('usage', {}).get('memory', '-')}")
    disk = o.get("disk") or {}
    if disk:
        print(f"disk: world {human_bytes(disk['world'])}, backups {human_bytes(disk['backups'])}")


def cmd_power(action):
    def run(a):
        s = pick(a.name)
        if action != "stop":
            others = s.conflicts()
            if others and not a.stop_others:
                die(f"{', '.join(o.name for o in others)} uses the same ports. Add --stop-others to stop it first.")
            for o in others:
                o.stop_and_wait(print)
        getattr(s, action)()
        print(f"{action} sent to {s.name}.")
    return run


def cmd_logs(a):
    s = pick(a.name)
    print(logs.read(s, "live", a.lines))


def cmd_cmd(a):
    code, out = pick(a.name).rcon(" ".join(a.command).lstrip("/"))
    print(out or ("(no output)" if code == 0 else "The server is not running."))


def cmd_backup(a):
    s = pick(a.name)
    run_job(lambda log: backups.backup_now(s, log))


def cmd_backups(a):
    for b in backups.listing(pick(a.name)):
        print(f"{b['name']:<44}{human_bytes(b['size']):>10}  {time.strftime('%F %H:%M', time.localtime(b['time']))}")


def cmd_restore(a):
    s = pick(a.name)
    run_job(lambda log: backups.restore(s, log, a.file))


def cmd_create(a):
    ns = lifecycle.NewServer(
        name=a.name, mode="zip" if a.zip else "curseforge" if a.curseforge else "modrinth",
        zip=Path(a.zip).expanduser() if a.zip else None, url=a.curseforge or a.modrinth or "", version=a.version,
        cf_key=a.cf_key, java=a.java, memory=a.memory, port=a.port or servers.next_free_port(),
        world=Path(a.world).expanduser() if a.world else None, mods=[Path(m).expanduser() for m in a.mod],
        bluemap=not a.no_bluemap, voice=not a.no_voice, nightly=not a.no_nightly, time=a.time, boot=a.boot, eula=a.eula)
    try:
        lifecycle.validate(ns)
    except ApiError as e:
        die(e)
    run_job(lambda log: lifecycle.create(ns, log))


def cmd_download(a):
    try:
        url, name = downloads.plan(a.url, a.name or "")
    except ApiError as e:
        die(e)
    run_job(lambda log: downloads.fetch(url, name, log))


def hm(seconds):
    h, m = divmod(int(seconds) // 60, 60)
    return f"{h} h {m} min" if h else f"{m} min"


def cmd_stats(a):
    s = pick(a.name)
    act = discordlink.activity(s.name, a.days)
    print(f"{s.name}, " + ("all recorded time" if a.days == 0 else f"last {a.days} days"))
    if act:
        print(f"  players {act['unique_players']}, sessions {act['sessions']}, time played {hm(act['playtime_seconds'])}, "
              f"most at once {act['peak_players']}")
        print(f"  restarts {act['restarts']}, crashes {act['crashes']}, online {act['uptime_seconds'] * 100 // act['window_seconds']}% of the time"
              + (f", average TPS {act['avg_tps']}" if act["avg_tps"] else ""))
        for t in act["top"][:5]:
            print(f"  {t['name']:<18}{hm(t['seconds']):>12}  {t['sessions']} sessions")
    else:
        print("  No activity recorded yet. Connect the Discord watcher to record it: abyssconsole discord connect URL")
    w = worldstats.leaderboard(s)
    if w["players"]:
        print("\nWorld, all time")
        print(f"  {'player':<18}{'played':>12}{'deaths':>8}{'kills':>8}{'mined':>10}{'km':>8}")
        for p in w["players"]:
            print(f"  {p['name']:<18}{hm(p['play']):>12}{p['deaths']:>8}{p['kills']:>8}{p['mined']:>10,}{p['walked_km']:>8}")
        for r in w["records"]:
            print(f"  {r['label']}: {r['name']} ({r['value']:,})")


def cmd_discord(a):
    action = a.action
    if action == "status":
        d = discordlink.status()
        print(f"watcher installed: {d['installed']}" + (" (old version, run: abyssconsole discord connect)" if d["outdated"] else ""))
        print(f"webhook saved: {d['connected']}   watching: {', '.join(d['watchers']) or 'nothing'}")
    elif action == "connect":
        run_job(lambda log: discordlink.connect(a.target or "", a.crash_webhook, log))
    elif action == "disconnect":
        discordlink.disconnect()
        print("Watchers stopped. Your settings stay saved.")
    elif action in ("test", "recap"):
        if not a.target:
            die(f"Give a server name: abyssconsole discord {action} NAME")
        try:
            print(discordlink.test(a.target) if action == "test" else discordlink.recap(a.target, a.days or 7))
        except ApiError as e:
            die(e)


def cmd_version(a):
    print(f"abyssconsole {__version__}")


def build_parser():
    p = argparse.ArgumentParser(prog="abyssconsole", description="Manage Minecraft servers from a web panel or the terminal.")
    sub = p.add_subparsers(dest="command", metavar="command")

    def add(name, fn, help, *args):
        sp = sub.add_parser(name, help=help)
        for flags, kw in args:
            sp.add_argument(*flags, **kw)
        sp.set_defaults(fn=fn)
        return sp

    name = (("name",), {})
    add("serve", cmd_serve, "run the web panel in this terminal", (("--host",), {}), (("--port",), {"type": int}))
    add("setup", cmd_setup, "set a password and start the panel on boot")
    add("passwd", cmd_passwd, "change the panel password")
    add("uninstall", cmd_uninstall, "stop and remove the panel (servers stay)")
    add("self-update", cmd_self_update, "install the newest panel version")
    add("version", cmd_version, "show the version")
    add("list", cmd_list, "list servers")
    add("status", cmd_status, "players, tps and disk of one server", name)
    for action in ("start", "restart"):
        add(action, cmd_power(action), f"{action} a server", name,
            (("--stop-others",), {"action": "store_true", "help": "stop a running server that uses the same ports"}))
    add("stop", cmd_power("stop"), "stop a server", name)
    add("logs", cmd_logs, "show the latest log lines", name, (("-n", "--lines"), {"type": int, "default": 60}))
    add("cmd", cmd_cmd, "run a game command, for example: abyssconsole cmd mypack say hello", name,
        (("command",), {"nargs": "+"}))
    add("backup", cmd_backup, "back up the world now", name)
    add("backups", cmd_backups, "list backups", name)
    add("restore", cmd_restore, "restore a backup (see: abyssconsole backups NAME)", name, (("file",), {}))
    add("stats", cmd_stats, "numbers: players, time played, leaderboard", name, (("--days",), {"type": int, "default": 7, "help": "0 = everything"}))
    add("discord", cmd_discord, "optional Discord link: status, connect URL, test NAME, recap NAME, disconnect",
        (("action",), {"choices": ["status", "connect", "disconnect", "test", "recap"]}), (("target",), {"nargs": "?"}),
        (("--crash-webhook",), {"default": ""}), (("--days",), {"type": int}))
    add("download", cmd_download, "download a file from a link into ~/Downloads", (("url",), {}), (("--name",), {}))
    c = add("create", cmd_create, "create a server from a zip, CurseForge or Modrinth", name,
            (("--zip",), {"help": "server pack zip"}), (("--curseforge",), {"metavar": "LINK", "help": "CurseForge modpack page link"}),
            (("--modrinth",), {"metavar": "SLUG", "help": "Modrinth modpack name or link"}),
            (("--version",), {"default": "", "help": "CurseForge file id or Modrinth version, default newest"}),
            (("--memory",), {"type": int, "default": 9, "help": "GB of RAM"}), (("--port",), {"type": int}),
            (("--world",), {"help": "world as .tar.gz"}), (("--mod",), {"action": "append", "default": [], "help": "extra mod jar, repeatable"}),
            (("--java",), {"default": "17", "help": "Java version if it cannot be read from the pack"}),
            (("--cf-key",), {"default": "", "help": "CurseForge API key, saved for next time"}),
            (("--time",), {"default": "05:00", "help": "nightly restart time"}), (("--boot",), {"action": "store_true", "help": "start on boot"}),
            (("--no-bluemap",), {"action": "store_true"}), (("--no-voice",), {"action": "store_true"}),
            (("--no-nightly",), {"action": "store_true"}),
            (("--eula",), {"action": "store_true", "help": "accept the Minecraft EULA (https://www.minecraft.net/eula)"}))
    return p


def main():
    parser = build_parser()
    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        return
    if args.command == "create" and not (bool(args.zip) + bool(args.curseforge) + bool(args.modrinth) == 1):
        parser.error("Give exactly one of --zip, --curseforge or --modrinth.")
    args.fn(args)
