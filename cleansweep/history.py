import datetime
import json
import os
import secrets
import threading

from .store import data_dir

RESTORABLE = {"moved to trash", "removed empty folder", "removed broken shortcut"}
_lock = threading.Lock()


def log_path():
    return os.path.join(data_dir(), "cleanup_history.log")


def record(**entry):
    entry = {"id": secrets.token_hex(8),
             "time": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), **entry}
    with _lock, open(log_path(), "a", encoding="ascii") as handle:
        handle.write(json.dumps(entry) + "\n")
    return entry["id"]


def timestamp(entry):
    return datetime.datetime.fromisoformat(entry["time"]).timestamp()


def entries():
    """Every logged action, oldest first, marked with whether it can still be undone."""
    try:
        with open(log_path(), encoding="ascii") as handle:
            lines = handle.readlines()
    except OSError:
        return []
    found = []
    for number, line in enumerate(lines):
        if line.strip():
            entry = json.loads(line)
            # Version 0.1 and 0.2 wrote no IDs.
            entry.setdefault("id", f"line{number}")
            found.append(entry)
    restored = {e["restores"] for e in found if e["action"] == "restore" and e["ok"]}
    for entry in found:
        entry["restored"] = entry["id"] in restored
        entry["can_restore"] = entry["ok"] and entry["result"] in RESTORABLE and not entry["restored"]
    return found


def recent(limit=200):
    return entries()[:-limit - 1:-1]
