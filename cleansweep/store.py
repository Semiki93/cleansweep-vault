import json
import os
import secrets
import sqlite3
import threading

from .platforms import current as platform


def data_dir():
    path = os.environ.get("CLEANSWEEP_DATA") or platform.data_dir()
    os.makedirs(path, mode=0o700, exist_ok=True)
    return path


def access_key():
    path = os.path.join(data_dir(), "access.key")
    try:
        with open(path, encoding="ascii") as handle:
            key = handle.read().strip()
        if len(key) >= 32:
            return key
    except OSError:
        pass
    key = secrets.token_urlsafe(32)
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="ascii") as handle:
        handle.write(key)
    return key


def skipped_folders():
    path = os.path.join(data_dir(), "settings.json")
    try:
        with open(path, encoding="ascii") as handle:
            folders = json.load(handle)["skip"]
        if not isinstance(folders, list) or not all(isinstance(f, str) for f in folders):
            raise ValueError
        return folders
    except FileNotFoundError:
        return []
    except (OSError, ValueError, KeyError, TypeError):
        # Never carry on as if nothing was skipped.
        raise ValueError(f"The list of skipped folders cannot be read: {path}") from None


def save_skipped_folders(folders):
    path = os.path.join(data_dir(), "settings.json")
    with open(path + ".new", "w", encoding="ascii") as handle:
        json.dump({"skip": sorted(folders)}, handle, indent=2)
    os.replace(path + ".new", path)


def _key(path):
    return path.encode("utf-8", "surrogatepass")


class HashCache:
    """Hashes from earlier scans, reused while size and modified time are unchanged."""

    def __init__(self):
        self.lock = threading.Lock()
        self.db = sqlite3.connect(os.path.join(data_dir(), "cache.sqlite3"), check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS hashes (path BLOB PRIMARY KEY, size INTEGER, "
                        "mtime_ns INTEGER, partial TEXT, full TEXT)")

    def get(self, item):
        with self.lock:
            row = self.db.execute("SELECT partial, full FROM hashes WHERE path=? AND size=? AND mtime_ns=?",
                                  (_key(item.path), item.size, item.mtime_ns)).fetchone()
        return row or (None, None)

    def put(self, item, partial, full):
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO hashes VALUES (?,?,?,?,?)",
                            (_key(item.path), item.size, item.mtime_ns, partial, full))

    def save(self):
        with self.lock:
            self.db.commit()
