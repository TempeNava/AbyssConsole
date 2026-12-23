"""Paths, saved settings and the panel password."""
import hashlib
import hmac
import json
import os
import secrets
from pathlib import Path

HOME = Path.home()
CONF_DIR = HOME / ".config" / "abyssconsole"
CONF_FILE = CONF_DIR / "config.json"
CF_ENV = CONF_DIR / "cf.env"  # CurseForge API key, handed to containers through EnvironmentFile
QUADLETS = HOME / ".config" / "containers" / "systemd"
UNITS = HOME / ".config" / "systemd" / "user"
DOWNLOADS = HOME / "Downloads"
TRASH = HOME / "abyssconsole-trash"

DEFAULTS = {
    "port": 8765,
    # Mods whose jars and configs survive a server update from a zip.
    "keep_mods": ["bluemap", "chunky", "voicechat"],
}


def load():
    try:
        saved = json.loads(CONF_FILE.read_text())
    except (OSError, ValueError):
        saved = {}
    return {**DEFAULTS, **saved}


def save(**changes):
    values = {**load(), **changes}
    write_secret(CONF_FILE, json.dumps(values, indent=2))


def write_secret(path, text):
    """Write a file that only the current user can read."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)


def _hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000).hex()


def set_password(password):
    salt = secrets.token_bytes(16)
    save(pw=salt.hex() + "$" + _hash(password, salt))


def has_password():
    return bool(load().get("pw"))


def check_password(password):
    try:
        salt, digest = load()["pw"].split("$")
        return hmac.compare_digest(_hash(password, bytes.fromhex(salt)), digest)
    except (KeyError, ValueError):
        return False


REPO = os.environ.get("ABYSSCONSOLE_REPO", "TempeNava/AbyssConsole")  # where self-update fetches from
