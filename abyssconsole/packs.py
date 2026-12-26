"""Server pack zips, mod jars and world archives."""
import re
import shutil
import zipfile

from .util import sh


def unpack_zip(zip_path, folder):
    folder.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(folder)


def pack_root(folder):
    """The folder inside an unpacked zip that holds mods/*.jar (some zips wrap everything in one folder)."""
    for candidate in [folder, *sorted(p for p in folder.iterdir() if p.is_dir())]:
        if any((candidate / "mods").glob("*.jar")):
            return candidate
    raise ValueError("No mods folder with .jar files found in that zip.")


def detect_forge(data):
    """(minecraft version, forge version) from the pack's libraries folder, or None."""
    for lib in sorted((data / "libraries/net/minecraftforge/forge").glob("*-*")):
        m = re.match(r"(\d+\.\d+(?:\.\d+)?)-(\d+\.\d+\.\d+)$", lib.name)
        if m:
            return m[1], m[2]
    return None


def java_image(minecraft_version):
    """26.x needs Java 25, 1.20.5 and newer Java 21, 1.17 and newer Java 17, older ones Java 8."""
    major, minor, patch = ([int(x) for x in minecraft_version.split(".")] + [0, 0])[:3]
    if major > 1:
        return "java25"
    return "java21" if (minor, patch) >= (20, 5) else "java17" if minor >= 17 else "java8"


# server types that run plugins from plugins/ instead of mods from mods/
PLUGIN_TYPES = ("PAPER", "PURPUR", "SPIGOT", "BUKKIT", "FOLIA", "PUFFERFISH")


def bluemap_conf(data, plugins):
    return data / ("plugins/BlueMap" if plugins else "config/bluemap") / "core.conf"


def mod_token(jar_name):
    """The mod's name without version, e.g. BlueMap-5.3-forge-1.20.jar -> bluemap."""
    return re.split(r"[-_ ](?=\d|forge|neoforge|fabric|bukkit|paper|spigot)", jar_name.lower())[0]


def add_mods(data, jars, log, folder="mods"):
    """Copy jars into mods/ or plugins/, replacing older jars of the same one."""
    (data / folder).mkdir(parents=True, exist_ok=True)
    for jar in jars:
        for old in (data / folder).glob("*.jar"):
            if mod_token(old.name) == mod_token(jar.name):
                old.unlink()
        shutil.copy2(jar, data / folder / jar.name)
        log(f"Added {folder[:-1]} {jar.name}")


def put_world(data, archive, log):
    """Unpack a .tar.gz that contains a 'world' folder with level.dat."""
    log("Checking the world file...")
    if sh("tar", "-tzf", str(archive), "world/level.dat", timeout=None)[0] != 0:
        raise RuntimeError("The world archive must be a .tar.gz with a 'world' folder that holds level.dat.")
    shutil.rmtree(data / "world", ignore_errors=True)
    log("Unpacking the world...")
    code, out = sh("tar", "-xzf", str(archive), "-C", str(data), timeout=None)
    if code != 0:
        raise RuntimeError("Unpacking the world failed: " + out[-300:])


# tick box -> (Modrinth project, names its jar can have)
ADDONS = {"bluemap": ("bluemap", {"bluemap"}), "voice": ("simple-voice-chat", {"voicechat", "simple-voice-chat"}),
          "chunky": ("chunky", {"chunky"})}


def addon_projects(data, projects):
    """The projects from `projects` whose mod is not in mods/ yet, so nothing gets installed twice."""
    have = {mod_token(j.name) for folder in ("mods", "plugins") for j in (data / folder).glob("*.jar")}
    # "?" = skip the mod, do not fail the start, when it has no build for this Minecraft version
    return [p + "?" for p, tokens in ADDONS.values() if p in projects and not tokens & have]


def fit_java(entry, java, minecraft=""):
    """A MODRINTH_PROJECTS entry that runs on this Java. BlueMap after 5.3 needs Java 21 on Minecraft 1.20 to 1.20.4."""
    if entry == "bluemap?" and java in ("java8", "java17") and (not minecraft or minecraft.startswith("1.20")):
        return "bluemap?:5.3-forge-1.20"
    return entry
