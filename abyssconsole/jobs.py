"""Long tasks (backups, restores, creating servers...) run in the background and report progress."""
import secrets
import threading
import time

from .util import ApiError

_lock = threading.Lock()
_busy = set()  # server names that have a task running
_jobs = {}  # job id -> job, oldest first


def is_busy(name):
    return name in _busy


def start(title, owner, work):
    """Run work(log) in a thread. `owner` is a server name; only one task per owner at a time."""
    with _lock:
        if owner in _busy:
            raise ApiError(409, "Another task is already running on this server.")
        _busy.add(owner)
        job = {"id": secrets.token_hex(4), "title": title, "state": "running", "log": [], "t": time.time()}
        _jobs[job["id"]] = job
        for old in list(_jobs)[:-30]:
            del _jobs[old]

    def run():
        try:
            work(job["log"].append)
            job["state"] = "done"
        except Exception as e:  # shown to the user in the task list
            job["log"].append(f"ERROR: {e}")
            job["state"] = "failed"
        finally:
            _busy.discard(owner)

    threading.Thread(target=run, daemon=True).start()
    return job["id"]


def recent(count=15):
    return [{**j, "log": j["log"][-200:]} for j in list(_jobs.values())[-count:]]
