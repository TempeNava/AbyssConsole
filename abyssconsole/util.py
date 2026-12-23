"""Small helpers shared by every module."""
import re
import subprocess

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")  # server names
FILE_RE = re.compile(r"^[^/\\\x00-\x1f]{1,200}$")  # file names the panel is allowed to touch
PLAYER_RE = re.compile(r"^[A-Za-z0-9_]{3,16}$")
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class ApiError(Exception):
    """An error that is shown to the user as is. `code` is the HTTP status."""

    def __init__(self, code, message, **extra):
        super().__init__(message)
        self.code = code
        self.extra = extra


def sh(*cmd, timeout=30):
    """Run a command. Returns (exit code, output). Never raises."""
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)
    return done.returncode, (done.stdout + done.stderr).strip()


def ctl(*args, timeout=60):
    """systemctl --user ..."""
    return sh("systemctl", "--user", *args, timeout=timeout)


def is_safe_filename(name):
    return isinstance(name, str) and bool(FILE_RE.match(name)) and not name.startswith(".")


def tailscale_ip():
    code, out = sh("tailscale", "ip", "-4", timeout=10)
    return out.split()[0] if code == 0 and out else ""


def human_bytes(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1000 or unit == "GB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1000
