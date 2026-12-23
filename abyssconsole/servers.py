"""Finding servers (from their Quadlet files) and talking to them."""
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from . import config, quadlet
from .util import NAME_RE, ApiError, ctl, sh, tailscale_ip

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

    def start(self):
        ctl("reset-failed", self.name)
        ctl("start", "--no-block", self.name)

    def stop(self):
        ctl("stop", "--no-block", self.name)

    def restart(self):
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
        return sh("podman", "exec", self.cname, "rcon-cli", command, timeout=timeout)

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
                "kind": self.kind, "managed": self.managed, "address": self.address()}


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
