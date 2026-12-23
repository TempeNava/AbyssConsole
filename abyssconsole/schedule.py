"""The nightly backup and restart: a script, a systemd service and a timer per server."""
import re

from . import config
from .util import TIME_RE, ApiError, ctl

SCRIPT = """#!/usr/bin/env bash
# Written by abyssconsole. Warns players, stops the server, backs up the world, starts it again.
set -euo pipefail
name=@NAME@
cname=@CNAME@
data=@DATA@
out=@OUT@
keep_min=@MIN@
systemctl --user is-active --quiet "$name" || exit 0
say() { podman exec "$cname" rcon-cli "say $1" || true; }
say "Server restarts in 5 minutes"
sleep 240
say "Server restarts in 1 minute"
sleep 60
systemctl --user is-active --quiet "$name" || exit 0
# Start the server again even if the backup fails
trap 'systemctl --user reset-failed "$name" || true; systemctl --user start "$name"' EXIT
systemctl --user stop "$name"
mkdir -p "${out:?}"
# Delete old backups first, so a full disk cannot stop tonight's backup
find "${out:?}" -name 'world-*.tar.gz' -mmin +"$keep_min" -delete
find "${out:?}" -name '*.tmp' -delete
f="$out/world-$(date +%F).tar.gz"
tar -czf "$f.tmp" -C "$data" world
mv "$f.tmp" "$f"
"""


def read(server):
    """Current schedule: {"enabled", "time" (restart time), "days" (backups kept)}."""
    timer = config.UNITS / f"{server.name}-restart.timer"
    script = server.base / "backup.sh"
    try:
        m = re.search(r"OnCalendar=\*-\*-\* (\d\d):(\d\d)", timer.read_text())
        minutes = (int(m[1]) * 60 + int(m[2]) + 5) % 1440  # the timer fires 5 minutes before the restart
        keep = re.search(r"^keep_min=(\d+)|-mmin \+(\d+)", script.read_text(), re.M)  # new and old scripts
        keep_min = int(next(g for g in keep.groups() if g))
    except (OSError, TypeError, AttributeError, StopIteration):
        return {"enabled": False, "time": "05:00", "days": 2}
    enabled = ctl("is-enabled", f"{server.name}-restart.timer", timeout=10)[0] == 0
    return {"enabled": enabled, "time": f"{minutes // 60:02d}:{minutes % 60:02d}", "days": max(1, round((keep_min + 60) / 1440))}


def write(server, enabled, hhmm, days):
    if not TIME_RE.match(hhmm) or not 1 <= days <= 30:
        raise ApiError(400, "Restart time must be HH:MM and backups must be kept 1 to 30 days.")
    name = server.name
    fire = (int(hhmm[:2]) * 60 + int(hhmm[3:]) - 5) % 1440
    server.backups_dir.mkdir(exist_ok=True)
    script = SCRIPT
    quoted = {"@NAME@": name, "@CNAME@": server.cname, "@DATA@": str(server.data), "@OUT@": str(server.backups_dir)}
    for key, value in quoted.items():
        script = script.replace(key, "'" + value.replace("'", "") + "'")
    script = script.replace("@MIN@", str(days * 1440 - 60))  # delete after (days x 24h - 1h)
    (server.base / "backup.sh").write_text(script)
    config.UNITS.mkdir(parents=True, exist_ok=True)
    (config.UNITS / f"{name}-restart.service").write_text(
        f"[Unit]\nDescription=Nightly backup and restart of {name}\n\n"
        f"[Service]\nType=oneshot\nExecStart=/usr/bin/bash {server.base}/backup.sh\n")
    (config.UNITS / f"{name}-restart.timer").write_text(
        f"[Unit]\nDescription=Nightly backup and restart of {name}\n\n"
        f"[Timer]\nOnCalendar=*-*-* {fire // 60:02d}:{fire % 60:02d}:00\n\n[Install]\nWantedBy=timers.target\n")
    ctl("daemon-reload")
    ctl("enable" if enabled else "disable", "--now", f"{name}-restart.timer")


def remove(server):
    ctl("disable", "--now", f"{server.name}-restart.timer")
    for suffix in ("service", "timer"):
        (config.UNITS / f"{server.name}-restart.{suffix}").unlink(missing_ok=True)
