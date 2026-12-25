import datetime
import json
import os
import threading

from .store import data_dir

_lock = threading.Lock()


def log_path():
    return os.path.join(data_dir(), "cleanup_history.log")


def record(**entry):
    entry = {"time": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), **entry}
    with _lock, open(log_path(), "a", encoding="ascii") as handle:
        handle.write(json.dumps(entry) + "\n")


def recent(limit=200):
    try:
        with open(log_path(), encoding="ascii") as handle:
            lines = handle.readlines()[-limit:]
    except OSError:
        return []
    return [json.loads(line) for line in reversed(lines) if line.strip()]
