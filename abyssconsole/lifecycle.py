"""Creating and deleting servers."""
import re
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from . import backups, config, packs, public, quadlet, schedule, servers
from .util import NAME_RE, TIME_RE, ApiError, ctl, sh, tailscale_ip


@dataclass
class NewServer:
    name: str
    mode: str  # "zip", "curseforge", "modrinth" or one of PLAIN
    zip: Optional[Path] = None
    url: str = ""  # pack link or short name (curseforge/modrinth)
    version: str = ""  # CurseForge file id or Modrinth version, empty = newest
    cf_key: str = ""
    java: str = "17"  # only used when the Java version cannot be read from the pack
    memory: int = 9
    port: int = 25565
    world: Optional[Path] = None
    mods: List[Path] = field(default_factory=list)
    bluemap: bool = True
    voice: bool = True
    chunky: bool = True
    nightly: bool = True
    time: str = "05:00"
    boot: bool = False
    eula: bool = False
    seed: str = ""  # world seed, level type and game mode: empty = the pack's or Minecraft's default
    level_type: str = ""
    gamemode: str = ""


LEVEL_TYPES = {"flat": "flat", "large_biomes": "largeBiomes", "amplified": "amplified"}  # value: its name before 1.19
GAMEMODES = ("survival", "creative", "adventure", "spectator")
PLAIN = ("vanilla", "paper", "fabric", "forge", "neoforge")  # no modpack: the container downloads the server itself


def check_new_name(name):
    if not NAME_RE.match(name):
        raise ApiError(400, "Name: lowercase letters, digits, - or _ (up to 40 characters).")
    if any(s.name == name for s in servers.all_servers()) or (config.HOME / name).exists() \
            or (config.QUADLETS / f"{name}.container").exists():
        raise ApiError(409, "That name is already used.")


def validate(ns):
    """Check everything that can be checked before any work starts."""
    check_new_name(ns.name)
    if not ns.eula:
        raise ApiError(400, "You must accept the Minecraft EULA (https://www.minecraft.net/eula).")
    if ns.mode not in ("zip", "curseforge", "modrinth", *PLAIN):
        raise ApiError(400, "Pick where the server comes from.")
    if not 1 <= ns.memory <= 64 or not 1024 <= ns.port <= 65535:
        raise ApiError(400, "Memory must be 1 to 64 GB and the port 1024 to 65535.")
    if not TIME_RE.match(ns.time):
        raise ApiError(400, "Restart time must be HH:MM.")
    if ns.mode == "zip":
        if not ns.zip or not ns.zip.is_file():
            raise ApiError(400, "Pick the server zip.")
    elif ns.mode in PLAIN:
        if not re.fullmatch(r"\d+\.\d+(\.\d+)?", ns.version):
            raise ApiError(400, "Type the Minecraft version, for example 1.20.1.")
    else:
        if not re.fullmatch(r"[\w./:-]{2,200}", ns.url):
            raise ApiError(400, "Paste the pack link or its short name.")
        if ns.version and not re.fullmatch(r"[\w.-]{1,60}", ns.version):
            raise ApiError(400, "The version or file id has odd characters.")
    if ns.mode == "curseforge":
        ns.cf_key = ns.cf_key or config.load().get("cf_key", "")
        if not re.fullmatch(r"[A-Za-z0-9$./_-]{10,200}", ns.cf_key):
            raise ApiError(400, "CurseForge needs an API key. Get a free one at console.curseforge.com.")
    if not re.fullmatch(r"[^\x00-\x1f\\%$]{0,64}", ns.seed) or ns.level_type not in ("", *LEVEL_TYPES) or ns.gamemode not in ("", *GAMEMODES):
        raise ApiError(400, "Check the seed (64 characters at most), world type and game mode.")
    if ns.world:
        if not ns.world.is_file() or not ns.world.name.lower().endswith((".tar.gz", ".tgz")):
            raise ApiError(400, "The world must be a .tar.gz file.")
    for jar in ns.mods:
        if not jar.is_file():
            raise ApiError(400, f"Mod file not found: {jar.name}")


def create(ns, log):
    """Build the server folder and Quadlet, then start it. Undoes everything if a step fails."""
    base = config.HOME / ns.name
    data, quadlet_file = base / "data", config.QUADLETS / f"{ns.name}.container"
    try:
        data.mkdir(parents=True)
        (base / "backups").mkdir()
        env = {"EULA": "TRUE", "UID": "0", "GID": "0", "MEMORY": f"{ns.memory}G", "MAX_TICK_TIME": "600000",
               "LEVEL": "world", "ALLOW_FLIGHT": "TRUE", "STOP_SERVER_ANNOUNCE_DELAY": "30", "STOP_DURATION": "120"}
        image, env_file = "java" + ns.java, None
        if ns.mode == "zip":
            image = _fill_from_zip(ns, data, base, env, log)
        elif ns.mode == "curseforge":
            env["TYPE"] = "AUTO_CURSEFORGE"
            env["CF_PAGE_URL" if "://" in ns.url else "CF_SLUG"] = ns.url
            if ns.version:
                env["CF_FILE_ID"] = ns.version
            config.write_secret(config.CF_ENV, f"CF_API_KEY={ns.cf_key}\n")
            config.save(cf_key=ns.cf_key)
            env_file = config.CF_ENV
        elif ns.mode in PLAIN:
            env.update(TYPE=ns.mode.upper(), VERSION=ns.version)
            image = packs.java_image(ns.version)
            if ns.mode == "vanilla":
                ns.bluemap = ns.voice = ns.chunky = False
        else:
            env.update(TYPE="MODRINTH", MODRINTH_MODPACK=ns.url)
            if ns.version:
                env["MODRINTH_VERSION"] = ns.version
        if ns.seed:
            env["SEED"] = ns.seed
        if ns.level_type:
            old = re.match(r"1\.(\d+)", env.get("VERSION", ""))
            env["LEVEL_TYPE"] = LEVEL_TYPES[ns.level_type] if old and int(old[1]) < 19 else f"minecraft:{ns.level_type}"
        if ns.gamemode:
            env["MODE"] = ns.gamemode
        if ns.mods:
            packs.add_mods(data, ns.mods, log, "plugins" if env.get("TYPE") in packs.PLUGIN_TYPES else "mods")
        if ns.world:
            packs.put_world(data, ns.world, log)
        _addons(ns, data, env, image)
        # written here because a pack can ship eula=false, which the container never overwrites
        (data / "eula.txt").write_text("eula=true\n")
        ports = [(ns.port, 25565, False)]
        ports += [(8100, 8100, False)] if ns.bluemap else []
        ports += [(24454, 24454, True)] if ns.voice else []
        quadlet_file.parent.mkdir(parents=True, exist_ok=True)
        quadlet_file.write_text(quadlet.render(ns.name, image, env, ports, ns.boot, env_file))
        ctl("daemon-reload")
        schedule.write(servers.get(ns.name), ns.nightly, ns.time, 2)
        server = servers.get(ns.name)
        if ns.boot:
            servers.only_boot(server)
            ctl("daemon-reload")
        running = [o.name for o in server.conflicts()]
        if running:
            log(f"Created, but not started: {', '.join(running)} is running on the same port. Press Start to switch.")
            return
        ctl("start", "--no-block", ns.name)
        slow = " It downloads the pack on first start, so this takes a while." if ns.mode != "zip" else ""
        log(f"Created and starting.{slow} Address: {tailscale_ip() or '<your tailscale address>'}:{ns.port}")
    except BaseException:
        shutil.rmtree(base, ignore_errors=True)
        quadlet_file.unlink(missing_ok=True)
        ctl("daemon-reload")
        raise


def _addons(ns, data, env, image):
    """Have the container download the ticked extra mods from Modrinth."""
    wanted = [packs.ADDONS[k][0] for k in packs.ADDONS if getattr(ns, k)]
    if ns.mode == "zip":
        projects = packs.addon_projects(data, wanted)
    elif ns.mode in PLAIN:
        projects = [p + "?" for p in wanted]
    else:  # the pack is not here yet: drop its own copy, so there is only ours
        projects = [p + "?" for p in wanted]
        if ns.mode == "curseforge" and wanted:
            env["CF_EXCLUDE_MODS"] = ",".join("chunky-pregenerator-forge" if p == "chunky" else p for p in wanted)
        elif wanted:
            names = {"bluemap": "bluemap", "simple-voice-chat": "voicechat", "chunky": "chunky-"}  # matched ignoring case
            env["MODRINTH_EXCLUDE_FILES"] = ",".join(names[p] for p in wanted)
    projects = [packs.fit_java(p, image, env.get("VERSION", "")) for p in projects]
    if projects:
        env.update(MODRINTH_PROJECTS=",".join(projects), MODRINTH_DOWNLOAD_DEPENDENCIES="required")
    config_file = packs.bluemap_conf(data, env.get("TYPE") in packs.PLUGIN_TYPES)
    if ns.bluemap and not config_file.exists():  # BlueMap renders nothing until this is accepted
        config_file.parent.mkdir(parents=True, exist_ok=True)
        config_file.write_text("accept-download: true\n")


def _fill_from_zip(ns, data, base, env, log):
    log("Unpacking the server pack...")
    scratch = base / "unpack"
    packs.unpack_zip(ns.zip, scratch)
    shutil.copytree(packs.pack_root(scratch), data, dirs_exist_ok=True)
    shutil.rmtree(scratch)
    (data / "user_jvm_args.txt").unlink(missing_ok=True)  # memory comes from the Quadlet instead
    found = packs.detect_forge(data)
    if not found:
        raise ValueError("No Forge libraries found in that zip. Zips work for Forge packs; "
                         "for other loaders use the CurseForge or Modrinth option.")
    env.update(TYPE="FORGE", VERSION=found[0], FORGE_VERSION=found[1])
    log(f"Found Minecraft {found[0]} with Forge {found[1]}.")
    return packs.java_image(found[0])


def duplicate(source, name, world, log):
    """A second server with the same mods and settings. The world is optional, backups and logs are not copied."""
    base, quadlet_file = config.HOME / name, config.QUADLETS / f"{name}.container"
    check_new_name(name)
    size = int(sh("du", "-sb", str(source.data), timeout=300)[1].split()[0] or 0)
    backups.need_space(config.HOME, size, "the copy")
    try:
        log("Copying the files...")
        skip = {"logs", "crash-reports"} | (set() if world else {"world", "world_nether", "world_the_end"})
        shutil.copytree(source.data, base / "data", symlinks=True,
                        ignore=lambda folder, names: [n for n in names if folder == str(source.data) and (n in skip or n.startswith("world_before_"))])
        (base / "backups").mkdir()
        if (source.base / "info.txt").is_file():
            shutil.copy2(source.base / "info.txt", base / "info.txt")
        text = source.file.read_text()
        text = re.sub(r"^ContainerName=.*$", f"ContainerName={name}", text, flags=re.M)
        text = re.sub(r"^Description=.*$", f"Description={name} Minecraft server", text, flags=re.M)
        text = re.sub(r"^Volume=[^\s:]+:/data", f"Volume=%h/{name}/data:/data", text, flags=re.M)
        quadlet_file.write_text(text)
        quadlet.set_boot(quadlet_file, False)
        ctl("daemon-reload")
        night = schedule.read(source)
        schedule.write(servers.get(name), night["enabled"], night["time"], night["days"])
        log(f"{name} is ready. It is not started.")
    except BaseException:
        shutil.rmtree(base, ignore_errors=True)
        quadlet_file.unlink(missing_ok=True)
        ctl("daemon-reload")
        raise


def delete(server, log, permanent):
    """Remove a server. By default the folder moves to ~/abyssconsole-trash instead of being erased."""
    if server.base.parent != config.HOME or server.base == config.HOME:
        raise RuntimeError("Only servers stored directly in your home folder can be deleted here.")
    server.stop_and_wait(log)
    public.forget(server.name)
    schedule.remove(server)
    server.file.unlink(missing_ok=True)
    ctl("daemon-reload")
    if permanent:
        log("Deleting the server folder...")
        shutil.rmtree(server.base)
        log("Deleted.")
    else:
        config.TRASH.mkdir(exist_ok=True)
        target = config.TRASH / f"{server.name}-{time.strftime('%F-%H%M%S')}"
        server.base.rename(target)
        log(f"Removed. The files are in {target}. Delete that folder when you no longer need them.")
