"""The only module that removes files."""
import errno
import os
import stat

from send2trash import send2trash
from send2trash.exceptions import TrashPermissionError

from . import classifier, history, scanner
from .duplicates import full_hash
from .platforms import current as platform


class Skipped(Exception):
    pass


class NoTrash(Exception):
    pass


def verify(item):
    """Confirm the item is still exactly what was scanned."""
    parent = os.path.dirname(item.path)
    if platform.is_blocked(parent) or scanner.hidden_above(item.path if item.kind == "folder" else parent):
        raise Skipped("Location is locked")
    if os.path.normcase(os.path.realpath(parent)) != os.path.normcase(parent):
        raise Skipped("Its folder now points somewhere else")
    try:
        info = os.lstat(item.path)
    except OSError:
        raise Skipped("No longer there") from None
    if item.kind == "folder":
        if not stat.S_ISDIR(info.st_mode) or os.listdir(item.path):
            raise Skipped("Folder is no longer empty")
        return
    if item.kind == "link":
        if not stat.S_ISLNK(info.st_mode) or os.path.exists(item.path):
            raise Skipped("Shortcut works again")
        return
    if not stat.S_ISREG(info.st_mode) or info.st_size != item.size or info.st_mtime_ns != item.mtime_ns:
        raise Skipped("Changed since the scan")


def _remove(item, permanent):
    if item.kind == "folder":
        # rmdir refuses to remove a folder that has contents.
        os.rmdir(item.path)
        return "removed empty folder"
    if item.kind == "link":
        os.unlink(item.path)
        return "removed broken shortcut"
    if permanent:
        if not item.needs_permanent:
            raise Skipped("This file can go to the Recycle Bin or Trash instead")
        os.remove(item.path)
        return "deleted permanently"
    problem = platform.trash_problem(item.path, item.size)
    if problem:
        raise NoTrash(problem)
    try:
        send2trash(item.path)
    except TrashPermissionError:
        raise NoTrash("This drive has no usable Trash") from None
    except OSError as problem:
        if problem.errno == errno.ENOSPC and os.path.lexists(item.path):
            raise NoTrash(f"This drive is too full to use the {platform.TRASH_NAME}") from None
        raise
    if os.path.lexists(item.path):
        raise Skipped("The system did not move it")
    return "moved to trash"


def _not_logged(problem):
    if problem.errno == errno.ENOSPC:
        return ("The disk is full, so this removal could not be logged. Free some space, for example by "
                f"emptying the {platform.TRASH_NAME}, then try again")
    return f"The log could not be written: {problem}"


def _run(item, action, permanent, digest=None, original=None):
    result = {"id": item.id, "path": item.path, "size": item.size, "ok": False, "needs_permanent": False, "log": None}
    try:
        # Nothing is removed unless its log entry was written. Permanent deletion also waits for the disk itself.
        entry = history.start(
            sync=permanent, action=action, path=item.path, size=item.size, mtime_ns=item.mtime_ns, hash=digest,
            kept=original.path if original else None, link_target=item.target or None)
    except OSError as problem:
        result["result"] = _not_logged(problem)
        return result
    try:
        verify(item)
        if original is not None:
            _verify_copy(item, original, digest)
        elif item.ext == ".zip" and item.level == classifier.SAFE and not classifier.archive_is_extracted(item.path):
            raise Skipped("Its extracted copy is gone or changed")
        result["result"] = _remove(item, permanent)
        result["ok"] = True
    except NoTrash as problem:
        item.needs_permanent = True
        result.update(result=str(problem), needs_permanent=True)
    except Exception as problem:
        # Whatever went wrong here must not stop the rest of the batch.
        result["result"] = str(problem)
    result["log"] = history.finish(entry, result["ok"], result["result"])
    return result


def _verify_copy(item, original, digest):
    try:
        verify(original)
    except Skipped as problem:
        raise Skipped(f"Original not usable: {problem}") from None
    if os.path.samefile(item.path, original.path):
        raise Skipped("Same file as the original")
    if full_hash(original.path) != digest or full_hash(item.path) != digest:
        raise Skipped("No longer identical to the original")


def delete(items, permanent=False):
    if any(item.level == classifier.PROTECTED for item in items):
        raise ValueError("The selection includes protected files. Nothing was removed.")
    return [_run(item, "delete", permanent) for item in items]


def merge(original, copies, digest, permanent=False):
    return [_run(item, "merge", permanent, digest, original) for item in copies]
