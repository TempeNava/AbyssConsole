"""Scheduled tasks and automatic backups, kept in tasks.json in the server's folder. monitor.py runs them."""
import json
import re
import secrets
import threading
import time
from datetime import datetime

from . import backups, jobs
from .util import TIME_RE, ApiError

REPEATS = ("once", "daily", "interval", "start", "stop")
STEPS = ("command", "say", "wait", "backup", "start", "stop", "restart")
LATE = 3600  # a clock task missed by more than this (laptop asleep or off) waits for its next time
MAX_WAIT = 600  # the power buttons are locked while a task runs
_lock = threading.RLock()


def read(server):
    try:
        data = json.loads((server.base / "tasks.json").read_text())
        return {"tasks": data["tasks"], "auto": data["auto"]}
    except (OSError, ValueError, KeyError, TypeError):
        return {"tasks": [], "auto": {"enabled": False, "hours": 6, "keep": 3, "since": 0, "last": 0}}


def _write(server, data):
    tmp = server.base / "tasks.json.tmp"
    tmp.write_text(json.dumps(data, indent=1))
    tmp.replace(server.base / "tasks.json")


def _number(value, low, high, what):
    if not str(value).isdigit() or not low <= int(value) <= high:
        raise ApiError(400, f"{what} must be a number from {low} to {high}.")
    return int(value)


def clean(body):
    """A task from the browser, checked and reduced to the fields that are used."""
    name = str(body.get("name", "")).strip()
    repeat = body.get("repeat")
    steps = body.get("steps")
    if not name or len(name) > 60:
        raise ApiError(400, "Give the task a name of up to 60 characters.")
    if repeat not in REPEATS:
        raise ApiError(400, "Choose when the task repeats.")
    if not isinstance(steps, list) or not 1 <= len(steps) <= 20:
        raise ApiError(400, "A task needs 1 to 20 steps.")
    task = {"name": name, "repeat": repeat, "enabled": bool(body.get("enabled", True)), "steps": []}
    waiting = 0
    for step in steps:
        kind = step.get("type") if isinstance(step, dict) else None
        if kind not in STEPS:
            raise ApiError(400, "Unknown step.")
        if repeat in ("start", "stop") and kind in ("start", "stop", "restart"):
            raise ApiError(400, "A task that runs on start or stop cannot start or stop the server: it would loop.")
        entry = {"type": kind}
        if kind in ("command", "say"):
            value = str(step.get("value", "")).strip().lstrip("/" if kind == "command" else "")
            if not value or len(value) > 300 or not value.isprintable():
                raise ApiError(400, "Commands and messages need one line of up to 300 characters.")
            entry["value"] = value
        if kind == "wait":
            entry["value"] = _number(step.get("value"), 1, MAX_WAIT, "Seconds to wait")
            waiting += entry["value"]
        task["steps"].append(entry)
    if waiting > MAX_WAIT:
        raise ApiError(400, f"A task can wait {MAX_WAIT // 60} minutes in total.")
    if repeat in ("daily", "once"):
        if not TIME_RE.match(str(body.get("time", ""))):
            raise ApiError(400, "Time must be HH:MM.")
        task["time"] = body["time"]
    if repeat == "once":
        try:
            datetime.strptime(str(body.get("date", "")), "%Y-%m-%d")
        except ValueError:
            raise ApiError(400, "Type the date as dd/mm/yyyy.") from None
        task["date"] = body["date"]
    if repeat == "interval":
        task["unit"] = body.get("unit") if body.get("unit") in ("minutes", "hours") else "hours"
        task["every"] = _number(body.get("every"), 5 if task["unit"] == "minutes" else 1, 999, "The interval")
    return task


def save(server, body):
    task = clean(body)
    with _lock:
        data = read(server)
        old = next((t for t in data["tasks"] if t["id"] == body.get("id")), None)
        if not old and len(data["tasks"]) >= 30:
            raise ApiError(400, "That is enough tasks. Delete one first.")
        task.update(id=old["id"] if old else secrets.token_hex(4), since=int(time.time()), last=old["last"] if old else 0)
        data["tasks"] = [task if t is old else t for t in data["tasks"]] if old else data["tasks"] + [task]
        _write(server, data)


def delete(server, task_id):
    with _lock:
        data = read(server)
        data["tasks"] = [t for t in data["tasks"] if t["id"] != task_id]
        _write(server, data)


def save_auto(server, body):
    hours = _number(body.get("hours"), 1, 168, "Hours between backups")
    keep = _number(body.get("keep"), 1, 50, "Backups to keep")
    with _lock:
        data = read(server)
        data["auto"] = {"enabled": bool(body.get("enabled")), "hours": hours, "keep": keep,
                        "since": int(time.time()), "last": data["auto"].get("last", 0)}
        _write(server, data)


def next_run(task, now):
    """When a task is due next (epoch), or None for on-start, on-stop, finished and switched-off tasks."""
    if not task["enabled"]:
        return None
    ran = max(task.get("last", 0), task.get("since", 0))
    if task["repeat"] == "interval":
        return ran + task["every"] * (60 if task["unit"] == "minutes" else 3600)
    if task["repeat"] not in ("daily", "once"):
        return None
    day = task.get("date") or datetime.fromtimestamp(now).strftime("%Y-%m-%d")
    at = datetime.strptime(f"{day} {task['time']}", "%Y-%m-%d %H:%M").timestamp()
    if task["repeat"] == "daily" and (at < ran or now - at >= LATE):
        at = datetime.fromtimestamp(at + 86400).replace(hour=int(task["time"][:2]), minute=int(task["time"][3:])).timestamp()
    elif task["repeat"] == "once" and (task.get("last", 0) >= at or now - at >= LATE):
        return None
    return int(at)


def run_steps(server, steps, log):
    for step in steps:
        kind, value = step["type"], step.get("value")
        running = server.is_running()
        if kind == "wait":
            log(f"Waiting {value} seconds...")
            time.sleep(value)
        elif kind == "backup":
            backups.backup_now(server, log)
        elif kind in ("command", "say"):
            if not running:
                log("The server is stopped, so the command was skipped.")
                continue
            code, out = server.rcon(value if kind == "command" else f"say {value}")
            if code != 0:
                raise RuntimeError(out or "The server does not answer yet.")
            log(out or "Sent.")
        elif kind == "start" and not running:
            if others := server.conflicts():
                raise RuntimeError(f"Not started: {others[0].name} uses the same port.")
            server.start()
            log("Starting.")
        elif kind == "stop":
            server.stop_and_wait(log)
        elif kind == "restart" and running:
            server.stop_and_wait(log)
            server.start()
            log("Starting again.")


def auto_backup(server, keep, log):
    server.backups_dir.mkdir(exist_ok=True)
    running = server.state() == "active"
    if running:
        server.rcon("save-off")
        server.rcon("save-all flush")
    try:
        backups.pack_world(server, f"auto-{time.strftime('%F-%H%M%S')}.tar.gz")
    finally:
        if running:
            server.rcon("save-on")
    # only the automatic ones are ever removed, and only after the new one is safely written
    for old in sorted(server.backups_dir.glob("auto-*.tar.gz"), key=lambda f: f.name)[:-keep]:
        old.unlink()
    log("Automatic backup finished.")


def tick(server, event=None, now=None):
    """Start whatever is due. A busy server is left alone; its task stays due and runs on a later tick."""
    now = now or time.time()
    with _lock:
        data = read(server)
        for task in data["tasks"]:
            at = next_run(task, now)
            if not task["enabled"] or not (task["repeat"] == event or (at is not None and at <= now)):
                continue
            if jobs.is_busy(server.name):
                return
            task["last"] = int(now)
            if task["repeat"] == "once":
                task["enabled"] = False
            _write(server, data)
            jobs.start(f"Task: {task['name']} ({server.name})", server.name, lambda log, s=task["steps"]: run_steps(server, s, log))
            return
        auto = data["auto"]
        # only while running: copies of a stopped world are all the same and would push out the older ones
        if auto["enabled"] and now - max(auto["last"], auto["since"]) >= auto["hours"] * 3600 and server.shown_state() == "active" \
                and not jobs.is_busy(server.name):
            auto["last"] = int(now)
            _write(server, data)
            jobs.start(f"Automatic backup ({server.name})", server.name, lambda log: auto_backup(server, auto["keep"], log))
