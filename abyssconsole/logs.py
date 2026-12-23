"""Reading server logs: the live log, older logs and crash reports."""
import gzip

from .util import ApiError, is_safe_filename, sh

MAX_BYTES = 300_000


def _tail_text(data, lines):
    return b"".join(data.splitlines(keepends=True)[-lines:]).decode(errors="replace")


def sources(server):
    """What can be shown: {"key", "label"}. Keys are checked again in read()."""
    found = [{"key": "live", "label": "Live log"}]
    crashes = sorted((server.data / "crash-reports").glob("*.txt"), reverse=True)
    older = sorted((server.data / "logs").glob("*.log.gz"), reverse=True)
    found += [{"key": f"crash:{f.name}", "label": f"Crash report {f.name}"} for f in crashes[:20]]
    found += [{"key": f"old:{f.name}", "label": f"Older log {f.name}"} for f in older[:20]]
    return found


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
