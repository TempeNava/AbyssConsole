"""Download a file (server pack, world, mod) from a link into the Downloads folder."""
import urllib.request
from pathlib import Path
from urllib.parse import unquote, urlparse

from . import config
from .util import ApiError, is_safe_filename


def plan(url, name=""):
    """Check a link and decide the file name. Raises ApiError so mistakes show up at once."""
    parts = urlparse(url.strip())
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise ApiError(400, "Paste a full link that starts with http:// or https://")
    if parts.netloc.endswith("curseforge.com") and "/minecraft/" in parts.path:
        raise ApiError(400, "CurseForge pages cannot be downloaded this way. For a modpack, choose 'CurseForge modpack' and "
                            "paste the link there. For one file, download it in your browser and upload it.")
    name = name or unquote(Path(parts.path).name)
    if not is_safe_filename(name) or "." not in name:
        raise ApiError(400, "Cannot tell the file name from that link. Give it a name like pack.zip.")
    return url.strip(), name


def fetch(url, name, log):
    config.DOWNLOADS.mkdir(parents=True, exist_ok=True)
    target, tmp = config.DOWNLOADS / name, config.DOWNLOADS / (name + ".part")
    log(f"Downloading {name}...")
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "abyssconsole"})
        with urllib.request.urlopen(request, timeout=30) as response, open(tmp, "wb") as out:
            total, done, shown = int(response.headers.get("Content-Length") or 0), 0, -10
            while chunk := response.read(1 << 20):
                out.write(chunk)
                done += len(chunk)
                if total and done * 100 // total >= shown + 10:  # one log line per 10 percent
                    shown = done * 100 // total
                    log(f"{shown}% of {total / 1e6:.0f} MB")
        tmp.replace(target)
    finally:
        tmp.unlink(missing_ok=True)
    log(f"Saved to {target}")
    return target
