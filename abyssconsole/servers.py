"""Finding servers (from their Quadlet files) and talking to them."""
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from . import config, packs, quadlet
from .util import NAME_RE, ApiError, ctl, sh, tailscale_ip

COLOURS = re.compile(r"\x1b\[[0-9;]*m|§[0-9a-fk-or]")
MANAGED = {"AUTO_CURSEFORGE": "CF_FILE_ID", "CURSEFORGE": "CF_FILE_ID", "MODRINTH": "MODRINTH_VERSION"}


@dataclass
class Server:
    name: str
    file: Path  # the .container file
    data: Path  # folder mounted as /data in the container
    cname: str  # container name
    ports: list = field(default_factory=list)  # [(host port, "tcp" or "udp")]
    game: Optional[int] = None  # host port that maps to Minecraft's 25565
    env: dict = field(default_factory=dict)
    boot: bool = False
    java: str = ""  # image tag, for example "java17"

    @property
    def base(self):
        return self.data.parent

    @property
    def backups_dir(self):
        return self.base / "backups"

    @property
    def kind(self):
        return self.env.get("TYPE", "")

    @property
    def plugins(self):
        return self.kind in packs.PLUGIN_TYPES

    @property
    def jar_dir(self):
        return self.data / ("plugins" if self.plugins else "mods")

    @property
    def managed(self):
        """True when the container itself downloads the pack (CurseForge/Modrinth)."""
        return self.kind in MANAGED

    # --- systemd ---
    def state(self):
        out = ctl("is-active", self.name, timeout=10)[1]
        return (out.splitlines() or ["unknown"])[0]

    def shown_state(self):
        """state(), but "activating" until the container's health check says the game answers."""
        state = self.state()
        if state == "active":
            health = sh("podman", "inspect", "--format", "{{.State.Health.Status}}", self.cname, timeout=10)[1]
            if health in ("starting", "unhealthy"):
                return "activating"
        return state

    def is_running(self):
        return self.state() in ("active", "activating")

    def mc_version(self):
        """From the Quadlet, or for CurseForge/Modrinth packs from what the container wrote after installing."""
        if self.env.get("VERSION"):
            return self.env["VERSION"]
        for f in self.data.glob(".install-*.env"):
            if m := re.search(r'^(?:export )?VERSION="?([\d.]+)', f.read_text(errors="replace"), re.M):
                return m[1]
        return ""

    def repair(self):
        """Fix an extra mod that was requested in a version this Java cannot run."""
        old = self.env.get("MODRINTH_PROJECTS", "")
        new = ",".join(packs.fit_java(e, self.java, self.mc_version()) for e in old.split(",")) if old else ""
        if new != old:
            self.edit_env("MODRINTH_PROJECTS", new)
            self.env["MODRINTH_PROJECTS"] = new
            ctl("daemon-reload")

    def drop_download(self, jar_name):
        """Stop the container from downloading this mod again after it was deleted or switched off."""
        old = self.env.get("MODRINTH_PROJECTS", "")
        token = packs.mod_token(jar_name)
        gone = {project for project, tokens in packs.ADDONS.values() if token in tokens}
        new = ",".join(e for e in old.split(",") if e.split("?")[0] not in gone)
        if new != old:
            self.edit_env("MODRINTH_PROJECTS", new)
            ctl("daemon-reload")

    def force_stop(self):
        """For a server that hangs: kill the container. Anything not yet saved is lost."""
        ctl("stop", "--no-block", self.name)  # first, so systemd does not restart it
        sh("podman", "kill", self.cname, timeout=30)
        ctl("stop", self.name, timeout=60)
        ctl("reset-failed", self.name)

    def start(self):
        self.repair()
        ctl("reset-failed", self.name)
        ctl("start", "--no-block", self.name)

    def stop(self):
        ctl("stop", "--no-block", self.name)

    def restart(self):
        self.repair()
        ctl("restart", "--no-block", self.name)

    def stop_and_wait(self, log=print):
        if self.is_running():
            log(f"Stopping {self.name}. This saves the world first...")
            ctl("stop", self.name, timeout=400)

    def conflicts(self):
        """Other running servers that publish one of the same ports."""
        mine = set(self.ports)
        return [o for o in all_servers() if o.name != self.name and mine & set(o.ports) and o.is_running()]

    # --- talking to the game ---
    def rcon(self, command, timeout=20):
        code, out = sh("podman", "exec", self.cname, "rcon-cli", command, timeout=timeout)
        return code, COLOURS.sub("", out).strip()

    # --- files ---
    def edit_env(self, key, value, create=True):
        return quadlet.set_env(self.file, key, value, create)

    def address(self):
        ip = tailscale_ip()
        return f"{ip}:{self.game}" if ip and self.game else ""

    def info(self):
        """The note for players. The Discord watcher reads the same file."""
        try:
            return (self.base / "info.txt").read_text(errors="replace").strip()
        except OSError:
            return ""

    def brief(self):
        return {"name": self.name, "state": self.shown_state(), "game": self.game, "memory": self.env.get("MEMORY", ""),
                "kind": self.kind, "managed": self.managed, "address": self.address(), "version": self.mc_version(),
                "path": str(self.base), "plugins": self.plugins, "icon": self.icon_time()}

    def icon_time(self):
        try:
            return int((self.data / "server-icon.png").stat().st_mtime)
        except OSError:
            return 0


def _load(path):
    try:
        text = path.read_text()
    except OSError:
        return None
    volume = re.search(r"^Volume=([^\s:]+):/data", text, re.M)
    if "itzg/minecraft-server" not in text or not volume or not NAME_RE.match(path.stem):
        return None
    data = Path(volume[1].replace("%h", str(config.HOME)).replace("$HOME", str(config.HOME)))
    container = re.search(r"^ContainerName=(\S+)", text, re.M)
    game = re.search(r"^PublishPort=(?:[\d.]+:)?(\d+):25565", text, re.M)
    ports = [(int(p), (proto or "/tcp")[1:])
             for p, proto in re.findall(r"^PublishPort=(?:[\d.]+:)?(\d+):\d+(/udp|/tcp)?", text, re.M)]
    return Server(name=path.stem, file=path, data=data, cname=container[1] if container else "systemd-" + path.stem,
                  ports=ports, game=int(game[1]) if game else None, env=quadlet.parse_env(text),
                  java=m[1] if (m := re.search(r"^Image=\S+minecraft-server:(java\d+)", text, re.M)) else "",
                  boot=bool(re.search(r"^WantedBy=", text, re.M)))


def all_servers():
    found = (_load(f) for f in sorted(config.QUADLETS.glob("*.container")))
    return [s for s in found if s]


def get(name):
    for s in all_servers():
        if s.name == name:
            return s
    raise ApiError(404, "No such server.")


def only_boot(server):
    """Servers that share a port cannot all start with the laptop, so the others stop doing it."""
    for other in all_servers():
        if other.name != server.name and other.boot and set(other.ports) & set(server.ports):
            quadlet.set_boot(other.file, False)
