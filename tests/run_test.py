"""End-to-end test with a fake systemctl/podman. Run: python3 tests/run_test.py"""
import base64, hashlib, http.cookiejar, json, os, subprocess, shutil, sys, tempfile, time, urllib.error, urllib.request, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
T = Path(tempfile.mkdtemp()); H = T / "home"; B = T / "bin"
for d in (H / "state", H / "Downloads", H / ".config/containers/systemd", B): d.mkdir(parents=True)
(B / "systemctl").write_text('''#!/bin/bash
shift
while [[ "$1" == --* ]]; do shift; done
cmd=$1; shift
while [[ "$1" == --* || "$1" == -p ]]; do shift; done
S="$HOME/state"
case $cmd in
 is-active) s=$(cat "$S/$1" 2>/dev/null || echo inactive); echo $s; [ "$s" = active ];;
 is-enabled) [ -f "$S/$1.en" ];;
 enable) touch "$S/$1.en";; disable) rm -f "$S/$1.en";;
 start|restart) echo active > "$S/$1";; stop) echo inactive > "$S/$1";;
 show) echo 1000000;;
esac
exit 0
''')
(B / "podman").write_text('''#!/bin/bash
case "$*" in
 *"rcon-cli list") echo "There are 2 of a max of 20 players online: Alice, Bob";;
 *"forge tps") echo "Overall: Mean tick time: 12.5 ms. Mean TPS: 20.0";;
 *"stats"*) echo "5.0%|2.1GiB / 9GiB";;
 *rcon-cli*) echo "ran: ${@: -1}";;
esac
exit 0
''')
(B / "tailscale").write_text("#!/bin/bash\necho 100.1.2.3\n")
(B / "loginctl").write_text("#!/bin/bash\nexit 0\n")
for f in B.iterdir(): f.chmod(0o755)
env = {**os.environ, "HOME": str(H), "PATH": f"{B}:{os.environ['PATH']}", "PYTHONPATH": str(ROOT)}

Q = H / ".config/containers/systemd"
(H / "old/data/world").mkdir(parents=True); (H / "old/data/world/level.dat").write_text("L")
(H / "old/data/mods").mkdir(); (H / "old/data/mods/a-1.jar").write_text("j"); (H / "old/data/mods/b-1.jar").write_text("j")
(H / "old/data/logs").mkdir(); (H / "old/data/logs/latest.log").write_text("[10:00:00] [Server thread/INFO]: hi\n[10:00:01] [Server thread/ERROR]: boom\n")
(H / "old/data/whitelist.json").write_text('[{"uuid":"1","name":"Alice"}]')
(H / "old/data/server.properties").write_text("online-mode=true\nmotd=Hello\nview-distance=10\ndifficulty=normal\n")
(Q / "old.container").write_text('[Container]\nContainerName=old\nImage=docker.io/itzg/minecraft-server:java17\nPublishPort=25565:25565\nVolume=%h/old/data:/data:Z\nEnvironment="TYPE=FORGE"\nEnvironment=MEMORY=9G\n\n[Service]\nRestart=always\n')
D = H / "Downloads"
with zipfile.ZipFile(D / "pack.zip", "w") as z:
    z.writestr("pack/mods/x-1.jar", "j"); z.writestr("pack/libraries/net/minecraftforge/forge/1.20.1-47.4.20/unix_args.txt", "x")

import threading, http.server
HITS = []
class FakeDiscord(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        HITS.append((self.path, self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()))
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b'{"id":"7"}')
    def log_message(self, *a): pass
threading.Thread(target=http.server.HTTPServer(("127.0.0.1", 18998), FakeDiscord).serve_forever, daemon=True).start()
BOT_SRC = os.environ.get("ABYSSCONSOLE_BOT_URL", "")
if BOT_SRC: env["ABYSSCONSOLE_BOT_URL"] = BOT_SRC
env["ABYSSCONSOLE_MANIFEST_URL"] = (H / "manifest.json").as_uri()  # no real download in tests
# world statistics for the server called "old"
(H / "old/data/world/stats").mkdir(parents=True); (H / "old/data/world/advancements").mkdir()
(H / "old/data/usercache.json").write_text(json.dumps([{"name": "Alice", "uuid": "u-1"}, {"name": "Bob", "uuid": "u-2"}]))
for u, play, deaths in (("u-1", 72000 * 5, 4), ("u-2", 72000, 9)):
    (H / f"old/data/world/stats/{u}.json").write_text(json.dumps({"stats": {"minecraft:custom": {"minecraft:play_time": play, "minecraft:deaths": deaths, "minecraft:mob_kills": 10, "minecraft:walk_one_cm": 200000, "minecraft:aviate_one_cm": 100000, "minecraft:damage_dealt": 400, "minecraft:fish_caught": 6}, "minecraft:mined": {"minecraft:stone": 100},
        "minecraft:killed_by": {"minecraft:creeper": deaths}, "minecraft:killed": {"minecraft:zombie": 7, "create:thing": 3}}}))
(H / "old/data/world/advancements/u-1.json").write_text(json.dumps({"DataVersion": 1, "minecraft:story/root": {"done": True}, "minecraft:recipes/x": {"done": True}, "create:recipes/y": {"done": True}, "minecraft:story/a": {"done": False}}))

def run(*a, **kw): return subprocess.run([sys.executable, "-m", "abyssconsole", *a], env={**env, **kw.pop("env", {})}, capture_output=True, text=True, cwd=ROOT, **kw)
subprocess.run([sys.executable, "-c", "from abyssconsole import config; config.set_password('correct horse')"], env=env, check=True)
srv = subprocess.Popen([sys.executable, "-m", "abyssconsole", "serve", "--host", "127.0.0.1", "--port", "18765"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=ROOT)
time.sleep(1.5)
U = "http://127.0.0.1:18765"
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def call(path, body=None, method=None, headers=None, opener=None, raw=None):
    h = {"X-Panel": "1", "Content-Type": "application/json", **(headers or {})}
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(U + path, data=data, headers=h, method=method or ("POST" if data is not None else "GET"))
    try:
        with (opener or op).open(req) as r: return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")
def jobs_done():
    for _ in range(100):
        _, js = call("/api/jobs")
        if js and all(j["state"] != "running" for j in js): return js[-1]
        time.sleep(0.2)
    raise SystemExit("job stuck")
bad = []
def ok(c, msg):
    print(("PASS " if c else "FAIL ") + msg)
    if not c: bad.append(msg)

try:
    anon = urllib.request.build_opener()
    ok(call("/api/servers", opener=anon)[0] == 401, "no login gives 401")
    ok(call("/api/login", {"password": "nope"})[0] == 401, "wrong password gives 401")
    ok(call("/api/login", {"password": "correct horse"})[0] == 200, "login works")
    ok(call("/api/servers/old/stop", raw=b"{}", headers={"X-Panel": ""})[0] == 403, "POST without X-Panel gives 403")
    ok(call("/api/session")[1]["auth"] is True, "session is logged in")
    other = urllib.request.build_opener(urllib.request.HTTPCookieProcessor())
    ok(call("/api/login", {"password": "correct horse"}, opener=other)[0] == 200, "second device logs in")
    pw = lambda old, new: call("/api/password", {"old": old, "new": new})[0]
    ok(pw("nope", "new password 1") == 403 and pw("correct horse", "short") == 400 and pw("correct horse", "new password 1") == 200, "password change checks the old one and the length")
    ok(call("/api/session")[1]["auth"] is True and call("/api/session", opener=other)[1]["auth"] is False, "other devices are logged out, this one stays")
    ok(pw("new password 1", "correct horse") == 200, "password changed back")
    ok(call("/api/login", {"password": "correct horse"}, opener=other)[0] == 200 and call("/api/logout-others", {})[0] == 200
       and call("/api/session")[1]["auth"] is True and call("/api/session", opener=other)[1]["auth"] is False, "log out other devices keeps this one")
    s, lst = call("/api/servers"); ok(s == 200 and lst[0]["name"] == "old" and lst[0]["address"] == "100.1.2.3:25565", "server listed with join address")
    call("/api/servers/old/start", {}); s, o = call("/api/servers/old")
    ok(o["state"] == "active" and o["online"]["names"] == ["Alice", "Bob"] and o["tps"] == 20.0 and o["usage"]["memory"] == "2.1GiB", "overview: state, players, tps, memory")
    ok(call("/api/servers/old/cmd", {"command": "say hi\nop x"})[0] == 400, "command with newline refused")
    ok("ran: say hi" in call("/api/servers/old/cmd", {"command": "/say hi"})[1]["output"], "command runs")
    ok("boom" in call("/api/servers/old/logs")[1]["text"], "log read")
    ok(call("/api/servers/old/logs?key=old:../../etc/passwd")[0] == 404, "log path traversal refused")
    p = call("/api/servers/old/players")[1]; ok(p["whitelist"] == ["Alice"] and p["online"]["count"] == 2, "players overview")
    ok(call("/api/servers/old/players", {"action": "kick", "name": "x; stop"})[0] == 400, "bad player name refused")
    ok(call("/api/servers/old/players", {"action": "ban", "name": "Bob", "reason": "grief"})[0] == 200, "ban works")
    ok(len(call("/api/servers/old/mods")[1]) == 2, "mods listed")
    call("/api/servers/old/mods", {"action": "toggle", "file": "a-1.jar"}); ok((H / "old/data/mods/a-1.jar.disabled").exists(), "mod switched off")
    ok(call("/api/servers/old/mods", {"action": "delete", "file": "../x.jar"})[0] == 404, "mod traversal refused")
    ok(call("/api/servers/old/world/chunky", {"action": "start", "world": "minecraft:overworld", "x": 1824, "z": -825, "radius": 6000})[0] == 200, "chunky start")
    ok(call("/api/servers/old/world/chunky", {"action": "start", "world": "x; stop", "x": 0, "z": 0, "radius": 100})[0] == 400, "chunky bad world refused")
    call("/api/servers/old/backup", {}); ok(jobs_done()["state"] == "done", "backup job done")
    b = call("/api/servers/old/backups")[1]["items"]; ok(len(b) == 1 and b[0]["name"].startswith("manual-"), "backup listed")
    ok(call("/api/servers/old/restore", {"file": "../../etc/passwd"})[0] == 404, "restore traversal refused")
    (H / "old/data/world/level.dat").write_text("CHANGED")
    call("/api/servers/old/restore", {"file": b[0]["name"]}); ok(jobs_done()["state"] == "done" and (H / "old/data/world/level.dat").read_text() == "L", "restore brings the world back")
    # server icon: only a real 64x64 PNG is written
    png = lambda side: base64.b64encode(b"\x89PNG\r\n\x1a\n" + (13).to_bytes(4, "big") + b"IHDR" + side.to_bytes(4, "big") * 2 + b"x" * 20).decode()
    ok(call("/api/servers/old/icon", {"png": png(128)})[0] == 400 and call("/api/servers/old/icon", {"png": "!!"})[0] == 400, "wrong icon refused")
    ok(call("/api/servers/old/icon", {"png": png(64)})[0] == 200 and call("/api/servers/old")[1]["icon"] > 0, "icon saved")
    (H / "old/data/server-icon.png").unlink()
    # mod pictures come out of the jars themselves
    pic = b"\x89PNG\r\n\x1a\nlogo"
    with zipfile.ZipFile(H / "old/data/mods/pic.jar", "w") as z:
        z.writestr("META-INF/mods.toml", 'logoFile="art.png"'); z.writestr("art.png", pic)
    ok(call("/api/servers/old/modicons")[1].get("pic.jar", "").endswith(base64.b64encode(pic).decode()), "mod picture read from its jar")
    (H / "old/data/mods/pic.jar").unlink()
    # a Paper server keeps its add-ons in plugins/, not mods/
    q = Q / "old.container"; before = q.read_text(); q.write_text(before.replace("TYPE=FORGE", "TYPE=PAPER"))
    (H / "old/data/plugins/Essentials/userdata").mkdir(parents=True)
    with zipfile.ZipFile(H / "old/data/plugins/EssentialsX-2.0.jar", "w") as z:
        z.writestr("plugin.yml", "name: Essentials\nversion: 2.0\n")
    (H / "old/data/plugins/Essentials/config.yml").write_text("a: 1\n")
    (H / "old/data/plugins/Essentials/userdata/x.yml").write_text("a: 1\n")
    got = call("/api/servers/old/mods")[1]
    ok([m["file"] for m in got] == ["EssentialsX-2.0.jar"] and got[0]["configs"] == ["plugins/Essentials/config.yml"]
       and call("/api/servers/old")[1]["plugins"] is True, "plugin server lists plugins and their configs, not player data")
    ok(call("/api/servers/old/mods", {"action": "delete", "file": "EssentialsX-2.0.jar"})[0] == 200 and not (H / "old/data/plugins/EssentialsX-2.0.jar").exists(), "plugin deleted")
    q.write_text(before); shutil.rmtree(H / "old/data/plugins")
    # performance graph, scheduled tasks, automatic backups
    st, p = call("/api/servers/old/perf"); ok(st == 200 and p["memory"] == "9G" and "points" in p, "performance route answers")
    good = {"name": "night", "repeat": "daily", "time": "04:00", "steps": [{"type": "say", "value": "bye"}, {"type": "restart"}]}
    ok(call("/api/servers/old/tasks", good)[0] == 200, "task saved")
    t = call("/api/servers/old/tasks")[1]["tasks"][0]; ok(t["next"] > time.time() and t["steps"][0]["value"] == "bye", "task has its next run")
    for bad_task in ({**good, "time": "25:00"}, {**good, "steps": []}, {**good, "steps": [{"type": "command", "value": "a\nb"}]},
                     {**good, "repeat": "start"}, {**good, "repeat": "interval", "every": "1", "unit": "minutes"},
                     {**good, "steps": [{"type": "wait", "value": 400}, {"type": "wait", "value": 400}]}):
        ok(call("/api/servers/old/tasks", bad_task)[0] == 400, f"bad task refused: {bad_task}")
    ok(call("/api/servers/old/rmtask", {"id": t["id"]})[0] == 200 and not call("/api/servers/old/tasks")[1]["tasks"], "task deleted")
    ok(call("/api/servers/old/autobackup", {"enabled": True, "hours": 6, "keep": 0})[0] == 400, "keeping no backups refused")
    c = subprocess.run([sys.executable, "-c", r'''
import time
from datetime import datetime
from abyssconsole import jobs, monitor, servers, tasks
s = servers.get("old"); s.backups_dir.mkdir(exist_ok=True)
def wait():
    while jobs.is_busy("old"): time.sleep(.05)
had = set(s.backups_dir.glob("*"))
(s.backups_dir / "manual-keep.tar.gz").write_text("m")
for n in range(3): (s.backups_dir / f"auto-2000-01-0{n+1}.tar.gz").write_text("a")
tasks.auto_backup(s, 2, print)
left = sorted(f.name for f in s.backups_dir.glob("auto-*"))
assert len(left) == 2 and left[0] == "auto-2000-01-03.tar.gz" and (s.backups_dir / "manual-keep.tar.gz").exists(), left
noon = datetime(2030, 5, 1, 12, 0).timestamp()
daily = {"enabled": True, "repeat": "daily", "time": "12:00", "since": noon - 100, "last": 0}
assert tasks.next_run(daily, noon + 5) == noon                                  # due
assert tasks.next_run({**daily, "last": noon + 5}, noon + 10) == noon + 86400   # ran today
assert tasks.next_run(daily, noon + 7200) == noon + 86400                       # laptop was asleep
assert tasks.next_run({**daily, "since": noon + 60}, noon + 70) == noon + 86400 # made after today's time
once = {**daily, "repeat": "once", "date": "2030-05-01"}
assert tasks.next_run(once, noon) == noon and tasks.next_run({**once, "last": noon}, noon + 5) is None
tasks.save(s, {"name": "i", "repeat": "interval", "every": 1, "unit": "hours", "steps": [{"type": "backup"}]})
tasks.tick(s, now=time.time() + 10); assert not jobs.is_busy("old")
tasks.tick(s, now=time.time() + 3700); wait()
assert jobs.recent()[-1]["state"] == "done", jobs.recent()[-1]
tasks.delete(s, tasks.read(s)["tasks"][0]["id"])
for n in set(s.backups_dir.glob("*")) - had: n.unlink()
monitor._last_cpu.clear()
assert monitor.parse_stats("x", "900%|1GiB / 9GiB|0", 10) is None
cpu, mb = monitor.parse_stats("x", "900%|1GiB / 9GiB|5000000000", 15)
import os
assert mb == 1024 and cpu == round(100 / os.cpu_count(), 1), (cpu, mb)
assert monitor.parse_stats("y", "8.0%|500MB / 9GB", 1)[1] == 477
print("tasks-ok")
'''], env=env, capture_output=True, text=True)
    ok("tasks-ok" in c.stdout, "scheduler, pruning and CPU parsing: " + c.stderr[-600:])
    with op.open(urllib.request.Request(U + f"/api/servers/old/backup-file?file={b[0]['name']}")) as r: ok(len(r.read()) > 20, "backup download")
    call("/api/servers/old/rmbackup", {"file": b[0]["name"]}); ok(call("/api/servers/old/backups")[1]["items"] == [], "backup deleted")
    ok(call("/api/servers/old/options", {"props": {"motd": "New", "difficulty": "hard"}, "memory": 6, "nightly": {"enabled": True, "time": "04:30", "days": 3}})[0] == 200, "options save")
    ob = call("/api/servers/old/options")[1]
    ok(ob["props"]["motd"] == "New" and ob["memory"] == 6 and ob["nightly"] == {"enabled": True, "time": "04:30", "days": 3}, "options read back, nightly schedule parsed")
    ok(call("/api/servers/old/options", {"props": {"difficulty": "evil"}})[0] == 400, "bad choice refused")
    s, up = call("/api/upload?kind=zip&name=up.zip", raw=b"PK-test", headers={"Content-Type": "application/octet-stream"}); ok(s == 200 and (D / "up.zip").exists(), "upload")
    ok(call("/api/upload?kind=zip&name=evil.sh", raw=b"x")[0] == 400, "upload of wrong type refused")
    ok(call("/api/upload?kind=zip&name=..%2Fup.zip", raw=b"x")[0] == 400, "upload name traversal refused")
    s, _ = call("/api/servers", {"name": "fresh", "mode": "zip", "file": "pack.zip", "memory": 4, "port": 25565, "eula": True}); ok(s == 200, "create accepted")
    ok(jobs_done()["state"] == "done" and (Q / "fresh.container").exists(), "server created with a Quadlet")
    ok((H / "fresh/data/eula.txt").read_text() == "eula=true\n" and "MODRINTH_PROJECTS=bluemap?:5.3-forge-1.20,simple-voice-chat?,chunky?" in (Q / "fresh.container").read_text(), "EULA written and extra mods requested")
    sys.path.insert(0, str(ROOT)); from abyssconsole import world
    class Unloaded:  # a server whose BlueMap never loaded
        data = D / "bm"; sent = []; plugins = False
        def rcon(self, c): self.sent.append(c); return 0, "Incorrect argument for command\nbluemap start<--[HERE]" if c != "bluemap reload" else "ok"
    (D / "bm/config/bluemap").mkdir(parents=True); (D / "bm/config/bluemap/core.conf").write_text("# x\naccept-download: false\n")
    ok("now allowed" in world.bluemap(Unloaded(), "start") and "accept-download: true" in (D / "bm/config/bluemap/core.conf").read_text() and Unloaded.sent[-1] == "bluemap reload", "BlueMap download accepted and reloaded")
    (D / "bm/logs").mkdir(); (D / "bm/logs/latest.log").write_text("x\n[BlueMap] Port 8100 is in use\n")
    ok("Port 8100" in world.bluemap(Unloaded(), "start"), "why BlueMap did not load is shown")
    from abyssconsole import packsearch
    asked = []
    packsearch._get = lambda url, headers=None: asked.append(url) or {"hits": [{"slug": "cool", "title": "Cool", "icon_url": "https://evil.example/x.png", "versions": ["1.9", "1.20.1", "23w01a"], "categories": ["fabric", "magic"]}]}
    found = packsearch.search("modrinth", "coo", "1.20.1", "fabric")[0]
    ok(found["versions"] == ["1.20.1", "1.9"] and found["loaders"] == ["fabric"] and found["icon"] == "" and "versions%3A1.20.1" in asked[0] and "modpack" in asked[0], "modpack search: versions sorted, foreign pictures dropped")
    base = {"name": "wiz", "mode": "vanilla", "version": "1.20.1", "eula": True, "nightly": False}
    ok(call("/api/servers", {**base, "seed": "a%h"})[0] == 400 and call("/api/servers", {**base, "gamemode": "god"})[0] == 400, "bad seed and game mode refused")
    ok(call("/api/servers", {**base, "seed": "-42", "level_type": "flat", "gamemode": "creative"})[0] == 200 and jobs_done()["state"] == "done", "create with world settings")
    wiz = (Q / "wiz.container").read_text()
    ok(all(line in wiz for line in ('"SEED=-42"', '"LEVEL_TYPE=minecraft:flat"', '"MODE=creative"')), "world settings reach the container")
    call("/api/servers/wiz/delete", {"confirm": "wiz", "permanent": True}); jobs_done()
    cfg = "/api/servers/old/configs"
    (H / "old/data/config").mkdir(exist_ok=True); (H / "old/data/config/m.toml").write_text("a = 1\n")
    (H / "old/data/config/out.txt").symlink_to(H / ".config/abyssconsole/config.json")
    ok(call(cfg)[1]["files"] == ["config/m.toml", "server.properties"], "configs listed, link out of the server skipped")
    ok(call(cfg, {"file": "config/m.toml", "text": "a = 2\n"})[0] == 200 and (H / "old/data/config/m.toml").read_text() == "a = 2\n" and (H / "old/data/config/m.toml.bak").read_text() == "a = 1\n", "config saved with a .bak")
    ok(call(cfg + "?file=../../../etc/passwd")[0] == 404 and call(cfg, {"file": "config/out.txt", "text": "x"})[0] == 404, "config traversal refused")
    ok(call("/api/servers", {"name": "fresh2", "mode": "zip", "file": "pack.zip", "eula": False})[0] == 400, "EULA is required")
    ok(call("/api/servers", {"name": "../x", "mode": "zip", "file": "pack.zip", "eula": True})[0] == 400, "bad name refused")
    ok(call("/api/servers", {"name": "cf", "mode": "curseforge", "url": "https://curseforge.com/x", "eula": True})[0] == 400, "CurseForge needs a key")
    call("/api/servers/old/start", {}); s, r = call("/api/servers/fresh/start", {})
    ok(s == 409 and r["conflicts"] == ["old"], "port clash gives 409 with the name")
    call("/api/servers/fresh/start", {"stop_others": True}); jobs_done()
    ok(call("/api/servers/old")[1]["state"] == "inactive" and call("/api/servers/fresh")[1]["state"] == "active", "switching stops the other server")
    ok(call("/api/servers/fresh/delete", {"confirm": "wrong"})[0] == 400, "delete needs the typed name")
    call("/api/servers/fresh/delete", {"confirm": "fresh"}); jobs_done()
    ok(not (Q / "fresh.container").exists() and any((H / "abyssconsole-trash").iterdir()), "delete moves the server to the trash folder")
    ok(call("/api/settings", {"cf_key": "abcdefghij1234", "keep_mods": ["bluemap"]})[0] == 200 and oct((H / ".config/abyssconsole/cf.env").stat().st_mode)[-3:] == "600", "settings, key file is private")

    with zipfile.ZipFile(D / "cool-forge-2.0.jar", "w") as z: z.writestr("META-INF/mods.toml", '[[mods]]\nmodId="coolmod"\n[[dependencies.coolmod]]\nmodId="forge"\n')
    (H / "old/data/config/coolmod-common.toml").write_text("a=1"); (H / "old/data/config/forge-common.toml").write_text("a=1")
    ok(call("/api/servers/old/mods", {"action": "add", "file": "cool-forge-2.0.jar"})[0] == 200, "mod added from Downloads")
    mine = [m for m in call("/api/servers/old/mods")[1] if m["name"] == "cool-forge-2.0.jar"][0]
    ok(mine["configs"] == ["config/coolmod-common.toml"], "mod linked to its config, not its dependency's")
    (H / "old/data/logs/latest.log").write_text("Attempted to load class x for invalid dist DEDICATED_SERVER\n")
    ok("players' computers" in call("/api/servers/old/why")[1]["hint"], "crash reason explained")

    ok(call("/api/servers/old/options", {"port": 8100, "boot": False})[0] == 200 and call("/api/servers/old/options")[1]["port"] == 8100, "game port changed")
    ok(call("/api/servers/old/options", {"port": 80})[0] == 400, "bad port refused")
    call("/api/servers/old/options", {"port": 25565, "boot": True})
    call("/api/servers", {"name": "second", "mode": "zip", "file": "pack.zip", "boot": True, "eula": True}); jobs_done()
    ok("PublishPort=25565:25565" in (Q / "second.container").read_text(), "new servers use the same port")
    ok("WantedBy" not in (Q / "old.container").read_text() and "WantedBy" in (Q / "second.container").read_text(), "only one server starts on boot")
    call("/api/servers/old/start", {}); (H / "old/data/logs/latest.log").write_text("Thread RCON Client /127.0.0.1 started\nhello\n")
    ok(call("/api/servers/old/logs")[1]["text"] == "hello\n", "health check lines hidden")

    plus = "spy_glass-1.5+mc1.20[forge].jar"; (H / "old/data/mods" / plus).write_text("j")
    ok(call("/api/servers/old/mods", {"action": "toggle", "file": plus})[0] == 200 and call("/api/servers/old/mods", {"action": "delete", "file": plus + ".disabled"})[0] == 200, "mod with + in its name toggles and deletes")
    call("/api/servers/old/options", {"info": "ModPack: X\nver 1"}); ok(call("/api/servers/old")[1]["note"] == "ModPack: X\nver 1", "info for players saved and shown")

    q = Q / "fresh2.container"; (H / "fresh2/data/mods").mkdir(parents=True); (H / "fresh2/data/mods/bluemap-5.12-mc1.20-6-forge.jar").write_text("j")
    q.write_text('[Container]\nContainerName=fresh2\nImage=docker.io/itzg/minecraft-server:java17\nPublishPort=25565:25565\nVolume=%h/fresh2/data:/data:Z\nEnvironment="VERSION=1.20.1"\nEnvironment="MODRINTH_PROJECTS=bluemap?,chunky?"\n')
    call("/api/servers/old/stop", {}); call("/api/servers/fresh2/start", {"stop_others": True}); time.sleep(0.5)
    ok("bluemap?:5.3-forge-1.20,chunky?" in q.read_text(), "old BlueMap request repaired on start")
    call("/api/servers/fresh2/mods", {"action": "delete", "file": "bluemap-5.12-mc1.20-6-forge.jar"})
    ok('MODRINTH_PROJECTS=chunky?"' in q.read_text(), "deleted mod is not downloaded again")
    ok(call("/api/servers/fresh2/kill", {})[0] == 200 and call("/api/servers/fresh2")[1]["state"] == "inactive", "force close")
    (H / "fresh2/data/crash-reports").mkdir(); (H / "fresh2/data/crash-reports/c.txt").write_text("-- MOD bluemap --\n Failure message: x\n java.lang.UnsupportedClassVersionError: y\n\tat z.Exception\n")
    w = call("/api/servers/fresh2/why")[1]; ok("newer Java" in w["hint"] and len(w["lines"]) == 2 and call("/api/servers/fresh2")[1]["crashed_at"], "crash report read")
    (H / "fresh2/data/logs").mkdir(); (H / "fresh2/data/logs/latest.log").write_text("[10:00:00] go\n[10:03:20] [x]: Done (9.1s)! For help, type \"help\"\n\x1b[0mhi\n")
    ok(call("/api/servers/fresh2/logs")[1]["text"].endswith("\nhi\n"), "colour codes removed")
    from_logs = subprocess.run([sys.executable, "-c", "from abyssconsole import logs, servers; print(logs.usual_start(servers.get('fresh2')))"], env=env, capture_output=True, text=True, cwd=ROOT).stdout
    ok(from_logs.strip() == "200", "start time estimated from the log")
    q.unlink()

    anon = urllib.request.build_opener()
    pub = lambda path, body=None: call(path, body, opener=anon)
    ok(pub("/api/public")[1] == [] and pub("/api/public-settings")[0] == 401, "public page shares nothing by default")
    ok(pub("/api/public/action", {"name": "old", "action": "start"})[0] == 403, "visitor cannot start an unshared server")
    call("/api/public-settings", {"shared": {"old": ["status", "start", "bogus"], "nope": ["status"]}})
    ok(pub("/api/public")[1][0]["kind"] == "FORGE", "shared status carries the loader for the header")
    call("/api/servers/old/stop", {}); time.sleep(5.5)
    seen = pub("/api/public")[1][0]
    ok(set(seen) - {"icon"} == {"name", "state", "can_start", "kind", "version"}, "visitor sees only ticked things")
    ok(pub("/api/public/action", {"name": "old", "action": "start"})[0] == 200 and call("/api/servers/old")[1]["state"] == "active", "visitor starts a shared server")
    ok(pub("/api/public/action", {"name": "old", "action": "start"})[0] == 409, "no second start")
    with zipfile.ZipFile(H / "old/data/mods/adv.jar", "w") as z:
        z.writestr("data/create/advancements/shown.json", '{"display": {}}'); z.writestr("data/create/advancements/hidden.json", "{}")
    (H / "old/data/world/advancements/u-2.json").write_text(json.dumps({"create:shown": {"done": True}, "create:hidden": {"done": True}}))
    board = call("/api/servers/old/statistics")[1]["world"]["players"]
    ok([p["advancements"] for p in board] == [1, 1], "only advancements the game shows are counted")
    (H / "old/data/mods/adv.jar").unlink()

    fs = lambda action, path, **kw: call("/api/fs", {"action": action, "path": path, **kw})[0]
    from urllib.parse import quote
    ls = lambda path: [i["name"] for i in call("/api/fs?path=" + quote(path))[1].get("items", [])]
    ok("old" in ls("") and "data" in ls("old") and call("/api/fs", opener=urllib.request.build_opener())[0] == 401, "files: roots, password needed")
    ok(call("/api/fs?path=old/../..")[0] == 404 and call("/api/fs?path=.config")[0] == 404 and fs("delete", "old/data") == 400 and fs("delete", "old") == 400, "files: nothing outside, main folders stay")
    os.symlink("/etc", H / "old/data/link")
    ok(call("/api/fs?path=old/data/link")[0] == 400 and "link" not in ls("old/data"), "files: links refused")
    ok(fs("mkdir", "old/data", name="stuff") == 200 and fs("mkdir", "old/data", name="../x") == 400, "files: new folder")
    ok(call("/api/upload?kind=file&path=old/data/stuff&name=n.txt", raw=b"hi")[0] == 200 and (H / "old/data/stuff/n.txt").read_text() == "hi", "files: upload")
    ok(call("/api/upload?kind=file&path=old/data/stuff&name=n.txt", raw=b"no")[0] == 409, "files: upload never overwrites")
    ok(fs("save", "old/data/stuff/n.txt", text="new") == 200 and call("/api/fs-text?path=old/data/stuff/n.txt")[1]["text"] == "new" and (H / "old/data/stuff/n.txt.bak").read_text() == "hi", "files: edit keeps a copy")
    zipped = anon_get = op.open(U + "/api/fs-download?path=old/data/stuff").read()
    (H / "Downloads/s.zip").write_bytes(zipped)
    ok(fs("unzip", "Downloads/s.zip") == 200 and (H / "Downloads/s/n.txt").read_text() == "new", "files: folder download and unzip")
    ok(fs("rename", "old/data/stuff/n.txt", name="m.txt") == 200 and fs("delete", "old/data/stuff") == 200 and not (H / "old/data/stuff").exists() and list((H / "abyssconsole-trash").glob("files-*/stuff/m.txt")), "files: rename, delete goes to trash")
    (H / "state/old").write_text("active")
    ok(fs("delete", "old/data/world") == 409 and fs("mkdir", "old/data", name="world_x") == 409, "files: world is safe while running")
    (H / "state/old").write_text("inactive")
    ok("temp" in call("/api/system")[1], "laptop sensors")

    # inventories: an NBT file round-trips, items can be seen and changed, never while the player is online
    sys.path.insert(0, str(ROOT))
    from abyssconsole import nbt
    U1 = "00000000-0000-0000-0000-000000000001"
    stack = lambda slot, i, n, **tag: {"Slot": [1, slot], "id": [8, i], "Count": [1, n], **({"tag": [10, tag]} if tag else {})}
    ref = b"\x00\x00\x00\x04" + bytes(range(16))
    player = {"DataVersion": [3, 3465], "Health": [5, b"A\xa0\x00\x00"], "name": [8, "caf\u00e9"],
              "Inventory": [9, [10, [stack(0, "minecraft:bread", 5), stack(9, "sophisticatedbackpacks:backpack", 1, contentsUuid=[11, ref]),
                                      stack(10, "minecraft:shulker_box", 1, BlockEntityTag=[10, {"Items": [9, [10, [stack(0, "create:cogwheel", 7)]]]}])]]],
              "EnderItems": [9, [0, []]]}
    sacks = {"data": [10, {"backpackContents": [9, [10, [{"uuid": [11, ref], "contents": [10, {"inventory": [10, {"Items": [9, [10, [stack(0, "minecraft:diamond", 3)]]]}]}]}]]]}]}
    ok(nbt.loads(nbt.dumps(player)) == player, "nbt round trip")
    (H / "old/data/world/playerdata").mkdir(); (H / "old/data/world/data").mkdir()
    dat = H / f"old/data/world/playerdata/{U1}.dat"; dat.write_bytes(nbt.dumps(player))
    (H / "old/data/world/data/sophisticatedbackpacks.dat").write_bytes(nbt.dumps(sacks))
    cache = (H / "old/data/usercache.json").read_text()
    (H / "old/data/usercache.json").write_text(json.dumps([{"name": "Alice", "uuid": U1}]))
    inv = lambda **kw: call("/api/servers/old/inventory", {"uuid": U1, **kw})[0]
    sec = call(f"/api/servers/old/inventory?uuid={U1}")[1]["sections"]
    items = sec[0]["items"]
    ok([s["title"] for s in sec] == ["Inventory", "Ender chest"] and items[1]["inside"][0]["items"][0]["id"] == "minecraft:diamond"
       and items[2]["inside"][0]["items"][0]["count"] == 7, "inventory, backpack and shulker contents listed")
    ok(inv(action="add", path=["EnderItems"], id="apple", count=3) == 200 and inv(action="set", path=items[0]["path"], id="minecraft:bread", count=64) == 200, "add and change items")
    now = nbt.loads(dat.read_bytes())
    ok(now["Inventory"][1][1][0]["Count"][1] == 64 and now["EnderItems"][1][1][0]["id"][1] == "minecraft:apple" and now["Health"] == player["Health"], "rest of the file untouched")
    deep = items[1]["inside"][0]["items"][0]
    ok(inv(action="remove", file="backpacks", path=deep["path"], id=deep["id"]) == 200 and inv(action="remove", path=items[0]["path"], id="minecraft:wrong") == 409, "backpack edit, stale edit refused")
    (H / "state/old").write_text("active")
    ok(inv(action="set", path=items[0]["path"], id="minecraft:bread", count=1) == 409, "no edits while the player is online")
    ok(inv(action="add", file="backpacks", path=["data"], id="apple") == 409, "no backpack edits while running")
    (H / "state/old").write_text("inactive")

    # drag and drop, split, sort, undo
    dat.write_bytes(nbt.dumps(player))
    (H / "old/data/world/data/sophisticatedbackpacks.dat").write_bytes(nbt.dumps(sacks))
    view = lambda: call(f"/api/servers/old/inventory?uuid={U1}")[1]
    at = lambda title_i=0: {i["slot"]: i for i in view()["sections"][title_i]["items"]}
    def move(src, slot, path=["Inventory"], file="player"):
        return inv(action="move", file=src["file"], path=src["path"], id=src["id"], to={"file": file, "path": path, "slot": slot})
    ok(move(at()[0], 100) == 200 and at()[100]["id"] == "minecraft:bread" and 0 not in at(), "drag to an empty (armor) slot")
    ok(move(at()[100], 10) == 200 and at()[10]["id"] == "minecraft:bread" and at()[100]["id"] == "minecraft:shulker_box", "drag onto another item swaps them")
    ok(inv(action="split", path=at()[10]["path"], id="minecraft:bread", count=2) == 200 and at()[0]["count"] == 2 and at()[10]["count"] == 3, "split a stack")
    ok(move(at()[0], 10) == 200 and at()[10]["count"] == 5 and 0 not in at(), "same items merge")
    box = at()[100]
    ok(move(box, 0, box["inside"][0]["path"]) == 409, "a container cannot go into itself")
    pack = at()[9]["inside"][0]
    ok(move(at()[10], 0, pack["path"], "backpacks") == 200 and at()[9]["inside"][0]["items"][0]["id"] == "minecraft:bread" and at()[10]["id"] == "minecraft:diamond", "swap between inventory and backpack")
    ok(view()["undo"] is True and inv(action="undo") == 200 and at()[10]["id"] == "minecraft:bread" and at()[9]["inside"][0]["items"][0]["id"] == "minecraft:diamond", "undo restores both files")
    ok(inv(action="undo") == 409, "only one step of undo")
    ok(inv(action="duplicate", path=at()[9]["path"], id="sophisticatedbackpacks:backpack") == 409, "backpacks are not copied")
    ok(inv(action="duplicate", path=at()[10]["path"], id="minecraft:bread") == 200 and at()[0]["count"] == 5, "duplicate a stack")
    ok(inv(action="add", path=["Inventory"], slot=103, id="iron_helmet") == 200 and inv(action="add", path=["Inventory"], slot=103, id="apple") == 409 and inv(action="add", path=["Inventory"], slot=500, id="apple") == 409, "add into a chosen slot")
    ok(inv(action="sort", path=["Inventory"]) == 200 and at()[9]["id"] == "minecraft:bread" and at()[0]["id"] == "minecraft:bread", "sort leaves the hotbar alone")
    dat.write_bytes(nbt.dumps(player))
    ok(view()["undo"] is False and inv(action="undo") == 409, "no undo after the game saved")

    (H / "old/data/usercache.json").write_text(cache)
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")
    client = D / "client.jar"
    with zipfile.ZipFile(client, "w") as z:
        z.writestr("assets/minecraft/models/item/apple.json", '{"parent":"item/generated","textures":{"layer0":"item/apple"}}')
        z.writestr("assets/minecraft/models/item/stone.json", '{"parent":"minecraft:block/stone"}')
        z.writestr("assets/minecraft/models/block/stone.json", '{"parent":"block/cube_all","textures":{"all":"block/stone"}}')
        z.writestr("assets/minecraft/textures/item/apple.png", png); z.writestr("assets/minecraft/textures/block/stone.png", png)
    (D / "v.json").write_text(json.dumps({"downloads": {"client": {"url": client.as_uri(), "sha1": hashlib.sha1(client.read_bytes()).hexdigest()}}}))
    (H / "manifest.json").write_text(json.dumps({"versions": [{"id": "1.20.1", "url": (D / "v.json").as_uri()}]}))
    (H / "old/data/world/level.dat").write_bytes(nbt.dumps({"Data": [10, {"Version": [10, {"Name": [8, "1.20.1"]}]}]}))
    got = call("/api/servers/old/icons?ids=minecraft:apple,minecraft:stone,minecraft:nothing")[1]
    ok(got["problem"] is None and set(got["icons"]) == {"minecraft:apple", "minecraft:stone"} and "flat" in got["icons"]["minecraft:apple"]
       and set(got["icons"]["minecraft:stone"]) == {"top", "left", "right"}, "item pictures: flat items and blocks")

    # optional mods switched on an existing server, copying, plain servers
    ok(call("/api/servers/old/options", {"extras": {"bluemap": True}})[0] == 200, "bluemap on")
    qt = (Q / "old.container").read_text()
    ok("8100:8100" in qt and "bluemap?:5.3-forge-1.20" in qt and call("/api/servers/old/options")[1]["extras"]["bluemap"], "bluemap has port and right version")
    call("/api/servers/old/options", {"extras": {"bluemap": False}})
    qt = (Q / "old.container").read_text()
    ok("8100:8100" not in qt and "bluemap?" not in qt, "bluemap off")
    ok(call("/api/servers/old/duplicate", {"name": "old2"})[0] == 200 and jobs_done()["state"] == "done" and sorted(os.listdir(H / "old2/data/mods")) == sorted(os.listdir(H / "old/data/mods"))
       and not (H / "old2/data/world").exists() and "ContainerName=old2" in (Q / "old2.container").read_text(), "copy a server")
    ok(call("/api/servers", {"name": "plain", "mode": "paper", "version": "1.21.1", "eula": True, "nightly": False})[0] == 200 and jobs_done()["state"] == "done", "plain paper server")
    qt = (Q / "plain.container").read_text()
    ok("java21" in qt and "TYPE=PAPER" in qt and "VERSION=1.21.1" in qt, "paper settings")
    call("/api/servers/plain/stop", {}); (Q / "plain.container").unlink(); (Q / "old2.container").unlink()

    # more for visitors
    call("/api/public-settings", {"shared": {"old": ["stats", "mods", "stop"]}}); time.sleep(5.5)
    ok(pub("/api/public/statistics?name=old&days=7")[0] == 200 and pub("/api/public/statistics?name=plain")[0] == 403, "shared statistics")
    ok("mods" in pub("/api/public")[1][0] and pub("/api/public/action", {"name": "old", "action": "restart"})[0] == 403, "only ticked buttons")

    # statistics and the optional Discord link
    s, st = call("/api/servers/old/statistics?days=7")
    w = st["world"]
    ok(s == 200 and st["activity"] is None and st["linked"] is False, "statistics work without the Discord watcher")
    ok([p["name"] for p in w["players"]] == ["Alice", "Bob"] and w["players"][0]["play"] == 18000 and w["players"][0]["advancements"] == 1, "world leaderboard: names, play time, advancements")
    ok(w["players"][0]["damage_dealt"] == 20 and w["players"][0]["travel"] == {**w["players"][0]["travel"], "On foot": 2.0, "Elytra": 1.0}
       and w["totals"]["fish"] == 12 and w["top"]["killed_by"] == [["minecraft:creeper", 13]] and w["top"]["mined"] == [["minecraft:stone", 200]], "damage in hearts, travel by kind, server-wide top lists")
    ok(w["totals"]["deaths"] == 13 and any(r["label"] == "Most deaths" and r["name"] == "Bob" for r in w["records"]), "world totals and records")
    ok(call("/api/discord")[1]["installed"] is False, "discord: not installed at first")
    ok(call("/api/discord/settings", {"feed": True})[0] == 409, "discord: settings refused before connecting")
    if BOT_SRC:
        hook = "http://127.0.0.1:18998/api/webhooks/1/secret"
        ok(call("/api/discord/connect", {"webhook": "ftp://x"})[0] == 200 and jobs_done()["state"] == "failed", "discord: bad webhook fails the job")
        call("/api/discord/connect", {"webhook": hook}); ok(jobs_done()["state"] == "done", "discord: connect installs the watcher")
        d = call("/api/discord")[1]
        ok(d["connected"] and d["installed"] and not d["outdated"] and "secret" not in json.dumps(d), "discord: status connected, webhook hidden")
        ok(oct((H / ".config/mc-discord/config.json").stat().st_mode)[-3:] == "600", "discord: config file is private")
        ok(call("/api/discord/settings", {"crash_ping": "hi <@1>"})[0] == 400, "discord: bad crash ping refused")
        ok(call("/api/discord/settings", {"show": {"tps": False, "alltime": True}, "refresh_seconds": 10, "feed": True, "crash_ping": "<@&123>",
                                          "recap": {"weekly": True, "weekly_day": 4, "hour": 20, "daily": True}})[0] == 200, "discord: settings saved")
        d = call("/api/discord")[1]["settings"]
        ok(d["show"]["tps"] is False and d["show"]["alltime"] is True and d["refresh_seconds"] == 60 and d["recap"]["weekly_day"] == 4 and d["crash_ping"] == "<@&123>", "discord: settings read back (refresh at least 60)")
        HITS.clear(); ok(call("/api/discord/test", {"server": "old"})[0] == 200 and "Test message" in HITS[0][1], "discord: test message reaches the webhook")
        HITS.clear(); ok(call("/api/discord/recap", {"server": "old", "days": 7})[0] == 200 and "recap" in HITS[0][1], "discord: recap reaches the webhook")
        ok(call("/api/discord/test", {"server": "../x"})[0] in (404, 400), "discord: bad server name refused")
        now = int(time.time()); (H / ".config/mc-discord/stats").mkdir(parents=True, exist_ok=True)
        (H / ".config/mc-discord/stats/old.jsonl").write_text("\n".join(json.dumps(e) for e in [
            {"t": now - 7200, "k": "ready"}, {"t": now - 7000, "k": "join", "p": "Alice"}, {"t": now - 3400, "k": "leave", "p": "Alice"},
            {"t": now - 3000, "k": "sample", "players": 0, "tps": 19.5, "ram": 1000}]) + "\n")
        a = call("/api/servers/old/statistics?days=7")[1]["activity"]
        ok(a and a["unique_players"] == 1 and a["playtime_seconds"] == 3600 and a["avg_tps"] == 19.5, "statistics: activity numbers come from the watcher")
        out = run("stats", "old", "--days", "7").stdout; ok("Alice" in out and "Most deaths: Bob" in out, "cli stats prints activity and world records")
        ok("watcher installed: True" in run("discord", "status").stdout, "cli discord status")
        call("/api/discord/disconnect", {})
    # static and headers
    with urllib.request.urlopen(U + "/") as r: ok(b"<div id=\"app\">" in r.read() and "default-src" in r.headers["Content-Security-Policy"], "page served with CSP")
    with urllib.request.urlopen(U + "/..%2f..%2fetc/passwd") as r: ok(b"root:" not in r.read(), "static path traversal refused")
    # CLI
    ok("old" in run("list").stdout, "cli list"); ok("ran: say yo" in run("cmd", "old", "say", "yo").stdout, "cli cmd")
    ok("abyssconsole" in run("version").stdout, "cli version")
    d = run("download", "file:///etc/passwd"); ok(d.returncode == 1, "cli download refuses non-http links")
    ok(run("create", "x", "--zip", str(D / "pack.zip")).returncode == 1, "cli create without --eula refused")
    c = run("create", "viacli", "--zip", str(D / "pack.zip"), "--eula", "--memory", "3"); ok(c.returncode == 0 and (Q / "viacli.container").exists(), "cli create works")
    # installer from a local tarball
    tb = T / "src.tar.gz"; subprocess.run(["tar", "-czf", str(tb), "--transform", "s,^,abyssconsole-main/,", "-C", str(ROOT), "abyssconsole", "install.sh"], check=True)
    ih = {**env, "ABYSSCONSOLE_TARBALL": f"file://{tb}", "ABYSSCONSOLE_PASSWORD": "installer-pass", "PYTHONPATH": ""}
    ih["HOME"] = str(T / "h2"); (T / "h2").mkdir()
    old = T / "h2/.config/lodestone"; old.mkdir(parents=True); (old / "config.json").write_text('{"port": 9999}')
    unit = T / "h2/.config/systemd/user/lodestone.service"; unit.parent.mkdir(parents=True); unit.write_text("")
    i = subprocess.run(["sh", str(ROOT / "install.sh")], env=ih, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    ok(i.returncode == 0 and (T / "h2/.local/bin/abyssconsole").exists() and (T / "h2/.config/systemd/user/abyssconsole.service").exists(), "installer installs and sets up the service")
    ok(not unit.exists() and old.exists() and '"port": 9999' in (T / "h2/.config/abyssconsole/config.json").read_text(), "installer takes over an old lodestone install")
    v = subprocess.run([str(T / "h2/.local/bin/abyssconsole"), "version"], env=ih, capture_output=True, text=True); ok("abyssconsole 1" in v.stdout, "installed command runs")
finally:
    srv.terminate(); out = srv.stdout.read().decode()
    if "Traceback" in out or "error in" in out: print("SERVER LOG:\n" + out[-1500:]); bad.append("server errors")
print(f"\n{len(bad)} failed" if bad else "\nall passed"); sys.exit(1 if bad else 0)
