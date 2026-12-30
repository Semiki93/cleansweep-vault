import contextlib
import datetime
import errno
import json
import os
import secrets
import shutil
import threading

from .store import data_dir

RESTORABLE = {"moved to trash", "removed empty folder", "removed broken shortcut"}
NEEDED = {"time", "action", "path", "size", "ok", "result"}
UNFINISHED = "Started, but how it ended could not be logged"
SPARE = 200
RESERVE = 1 << 20
_lock = threading.Lock()


def log_path():
    return os.path.join(data_dir(), "cleanup_history.log")


def _reserve_path():
    return os.path.join(data_dir(), "reserve.bin")


def set_aside():
    """Hold back a little disk space, so removals can still be logged once the disk is full."""
    try:
        path = _reserve_path()
        held = os.path.getsize(path) if os.path.exists(path) else 0
        size = min(RESERVE, shutil.disk_usage(data_dir()).free // 2)
        if size > held:
            with open(path, "wb") as handle:
                # Random data, because some disks store zeros without using any space.
                handle.write(os.urandom(size))
    except OSError:
        pass


@contextlib.contextmanager
def room():
    """Release the held space while files are removed. The log needs it, and so does the Trash."""
    try:
        os.remove(_reserve_path())
    except OSError:
        pass
    try:
        yield
    finally:
        set_aside()


def _stamp():
    return {"id": secrets.token_hex(8),
            "time": datetime.datetime.now().astimezone().isoformat(timespec="seconds")}


def _append(line, sync=False):
    """Add one line and return where it ends. Raises OSError unless all of it was written."""
    with _lock, open(log_path(), "ab+", buffering=0) as handle:
        end = handle.seek(0, os.SEEK_END)
        if end:
            handle.seek(end - 1)
            if handle.read(1) != b"\n":
                # An earlier line was cut short. Start a new one, so only that one is lost.
                line = b"\n" + line
        try:
            if handle.write(line) != len(line):
                raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
            if sync:
                os.fsync(handle.fileno())
        except OSError:
            # Part of a line could look like a real entry.
            with contextlib.suppress(OSError):
                handle.truncate(end)
            raise
        return handle.tell()


def start(sync=False, **details):
    """Log an action before it happens, so the record of a removal can never be lost.

    Raises OSError if the log cannot be written. Spaces at the end leave room for the outcome.
    """
    entry = {**_stamp(), **details, "ok": False, "result": UNFINISHED}
    line = json.dumps(entry).encode("ascii") + b" " * SPARE + b"\n"
    return entry, line, _append(line, sync) - len(line)


def finish(started, ok, result):
    """Write the outcome over the started line, which takes no extra disk space. Returns the entry's ID."""
    entry, line, position = started
    stamp = _stamp()
    entry = {**entry, "time": stamp["time"], "ok": ok, "result": result}
    while len(json.dumps(entry)) >= len(line):
        entry["result"] = entry["result"][:len(entry["result"]) // 2]

    def text():
        return json.dumps(entry).encode("ascii").ljust(len(line) - 1) + b"\n"

    try:
        with _lock, open(log_path(), "r+b", buffering=0) as handle:
            handle.seek(position)
            if handle.read(len(line)) == line:
                handle.seek(position)
                if handle.write(text()) == len(line):
                    return entry["id"]
    except OSError:
        pass
    try:
        # The started line is out of reach, so add a complete one.
        entry["id"] = stamp["id"]
        _append(text())
        return entry["id"]
    except OSError:
        return started[0]["id"]


def timestamp(entry):
    return datetime.datetime.fromisoformat(entry["time"]).timestamp()


def _parse(line):
    """Return the entry, or None for a line that is damaged or was only half written."""
    try:
        entry = json.loads(line) if line.isascii() else None
    except ValueError:
        return None
    return entry if isinstance(entry, dict) and NEEDED <= entry.keys() else None


def _can_restore(entry):
    if entry["restored"]:
        return False
    if entry["result"] == UNFINISHED:
        # It may have been removed. The Trash is searched for an exact match before anything is put back.
        return entry["action"] in ("delete", "merge") and not os.path.lexists(entry["path"])
    return entry["ok"] and entry["result"] in RESTORABLE


def entries():
    """Every logged action, oldest first, marked with whether it can still be undone."""
    try:
        with _lock, open(log_path(), encoding="ascii", errors="replace") as handle:
            lines = handle.readlines()
    except OSError:
        return []
    found = []
    for number, line in enumerate(lines):
        entry = _parse(line)
        if entry:
            # Version 0.1 and 0.2 wrote no IDs. Damaged lines still count, so these never shift.
            entry.setdefault("id", f"line{number}")
            found.append(entry)
    restored = {e.get("restores") for e in found if e["action"] == "restore" and e["ok"]}
    for entry in found:
        entry["restored"] = entry["id"] in restored
        entry["can_restore"] = _can_restore(entry)
    return found


def recent(limit=200):
    return entries()[:-limit - 1:-1]
