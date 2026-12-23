"""Reading server logs: the live log, older logs and crash reports."""
import gzip
import re

from .util import ApiError, is_safe_filename, sh

MAX_BYTES = 300_000
# the panel's own checks connect over RCON every few seconds, and the game logs each one
NOISE = re.compile(rb"Thread RCON Client \S+ (started|shutting down)|container health_status")


def _tail_text(data, lines):
    return b"".join([l for l in data.splitlines(keepends=True) if not NOISE.search(l)][-lines:]).decode(errors="replace")


def sources(server):
    """What can be shown: {"key", "label"}. Keys are checked again in read()."""
    found = [{"key": "live", "label": "Live log"}]
    crashes = sorted((server.data / "crash-reports").glob("*.txt"), reverse=True)
    older = sorted((server.data / "logs").glob("*.log.gz"), reverse=True)
    found += [{"key": f"crash:{f.name}", "label": f"Crash report {f.name}"} for f in crashes[:20]]
    found += [{"key": f"old:{f.name}", "label": f"Older log {f.name}"} for f in older[:20]]
    return found


# pattern in the log -> what it means. First match wins, so the specific ones come first.
CAUSES = [
    (r"invalid dist DEDICATED_SERVER", "A mod that only works on players' computers is on the server. Find its name in the lines below and switch it off in Mods."),
    (r"Missing or unsupported mandatory dependencies|Mod ID: '.+', Requested by", "A mod needs another mod that is missing or the wrong version. The lines below name both."),
    (r"DuplicateModsFoundException|Found duplicate mods", "The same mod is installed twice. Delete one copy in Mods."),
    (r"OutOfMemoryError", "The server ran out of memory. Give it more in Options."),
    (r"UnsupportedClassVersionError", "Wrong Java version. Minecraft 1.20.5 and newer need Java 21."),
    (r"FAILED TO BIND TO PORT|Address already in use", "Another program is already using the game port."),
    (r"Mod loading has failed|LoadingFailedException", "A mod failed to load. The lines below usually name it."),
]
_NAMES = r"Requested by|Mod ID:|Mod File:|Failure message|Caused by|Exception|/ERROR\]|/FATAL\]"


def why(server):
    """A guess at the reason for a crash: {"hint", "lines"} from the live log and the service journal."""
    journal = sh("journalctl", "--user", "-u", server.name, "-n", "300", "--no-pager", "-o", "cat", timeout=15)[1]
    try:
        live = read(server, "live", 2000)
    except ApiError:
        live = ""
    text = journal + "\n" + live
    hint = next((meaning for pattern, meaning in CAUSES if re.search(pattern, text)),
                "No common cause found. The last errors are below.")
    found = [line.strip()[:300] for line in text.splitlines() if re.search(_NAMES, line)]
    return {"hint": hint, "lines": list(dict.fromkeys(found))[-12:]}


def read(server, key, lines=400):
    if key == "live":
        path = server.data / "logs" / "latest.log"
        try:
            with open(path, "rb") as f:
                f.seek(0, 2)
                f.seek(max(0, f.tell() - MAX_BYTES))
                return _tail_text(f.read(), lines)
        except OSError:  # no log yet, for example while the pack is still downloading
            return sh("journalctl", "--user", "-u", server.name, "-n", "200", "--no-pager", "-o", "cat", timeout=15)[1]
    kind, _, filename = key.partition(":")
    folder = {"crash": "crash-reports", "old": "logs"}.get(kind)
    if not folder or not is_safe_filename(filename) or not (server.data / folder / filename).is_file():
        raise ApiError(404, "No such log.")
    path = server.data / folder / filename
    opener = gzip.open if filename.endswith(".gz") else open
    with opener(path, "rb") as f:
        return _tail_text(f.read()[-MAX_BYTES:], lines)
