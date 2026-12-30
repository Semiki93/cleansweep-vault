"""Puts removed items back. Never overwrites anything."""
import os
import stat

from . import history
from .platforms import current as platform

# The log entry is written just after the move, so the two times are close but not equal.
MAX_SECONDS_APART = 120
# An unfinished entry only knows when the removal began, and checking large copies first can take a while.
MAX_SECONDS_UNFINISHED = 3600
IN_TRASH = {"moved to trash", history.UNFINISHED}


class NotRestored(Exception):
    pass


def _move(source, target):
    try:
        # Unlike a rename, creating a link fails if something is already there.
        os.link(source, target)
    except FileExistsError:
        raise NotRestored("Something else is there now") from None
    except OSError:
        if os.path.lexists(target):
            raise NotRestored("Something else is there now") from None
        os.rename(source, target)
    else:
        os.unlink(source)


def _find(entry, index):
    logged = history.timestamp(entry)
    limit = MAX_SECONDS_UNFINISHED if entry["result"] == history.UNFINISHED else MAX_SECONDS_APART
    matches = []
    for when, data, info in index.get(os.path.normcase(entry["path"]), ()):
        try:
            found = os.lstat(data)
        except OSError:
            continue
        if (stat.S_ISREG(found.st_mode) and found.st_size == entry["size"]
                and entry.get("mtime_ns") in (None, found.st_mtime_ns)
                and abs(when - logged) <= limit):
            matches.append((abs(when - logged), data, info))
    if not matches:
        raise NotRestored(f"No longer in the {platform.TRASH_NAME}")
    return min(matches)[1:]


def _put_back(entry, index):
    path = entry["path"]
    parent = os.path.dirname(path)
    if platform.is_blocked(path):
        raise NotRestored("Location is locked")
    if os.path.lexists(path):
        raise NotRestored("Something else is there now")
    if entry["result"] in IN_TRASH:
        data, info = _find(entry, index)
    os.makedirs(parent, exist_ok=True)
    if os.path.normcase(os.path.realpath(parent)) != os.path.normcase(parent):
        raise NotRestored("Its folder now points somewhere else")
    if entry["result"] == "removed empty folder":
        os.mkdir(path)
    elif entry["result"] == "removed broken shortcut":
        os.symlink(entry["link_target"], path)
    else:
        _move(data, path)
        try:
            os.unlink(info)
        except OSError:
            pass


def restore(ids):
    entries = {entry["id"]: entry for entry in history.entries()}
    if not isinstance(ids, list) or not ids or any(i not in entries for i in ids):
        raise ValueError("Those items are not in the history.")
    chosen = [entries[i] for i in dict.fromkeys(ids)]
    index = platform.trash_index([e["path"] for e in chosen if e["result"] in IN_TRASH])
    results = []
    for entry in chosen:
        result = {"path": entry["path"], "size": entry["size"], "ok": False}
        try:
            log = history.start(action="restore", path=entry["path"], size=entry["size"], restores=entry["id"])
        except OSError:
            # Getting a file back matters more than the note about it.
            log = None
        try:
            if not entry["can_restore"]:
                raise NotRestored("This cannot be restored")
            _put_back(entry, index)
            result.update(ok=True, result="restored")
        except Exception as problem:
            result["result"] = str(problem)
        if log:
            history.finish(log, result["ok"], result["result"])
        elif result["ok"]:
            result["result"] = "restored, but this could not be logged"
        results.append(result)
    return results
