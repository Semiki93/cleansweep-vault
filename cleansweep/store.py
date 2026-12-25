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


_settings_lock = threading.RLock()


def settings():
    path = os.path.join(data_dir(), "settings.json")
    try:
        with open(path, encoding="ascii") as handle:
            found = json.load(handle)
        folders = found.get("skip", [])
        if not isinstance(folders, list) or not all(isinstance(f, str) for f in folders):
            raise ValueError
        return found
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, AttributeError):
        # Never carry on as if nothing was skipped.
        raise ValueError(f"The settings, including skipped folders, cannot be read: {path}") from None


def update_settings(**changes):
    path = os.path.join(data_dir(), "settings.json")
    with _settings_lock:
        found = {**settings(), **changes}
        with open(path + ".new", "w", encoding="ascii") as handle:
            json.dump(found, handle, indent=2)
        os.replace(path + ".new", path)


def skipped_folders():
    return settings().get("skip", [])


def save_skipped_folders(folders):
    update_settings(skip=sorted(folders))


def _key(path):
    return path.encode("utf-8", "surrogatepass")


class HashCache:
    """Hashes from earlier scans, reused while size and modified time are unchanged."""

    def __init__(self):
        self.lock = threading.Lock()
        self.db = sqlite3.connect(os.path.join(data_dir(), "cache.sqlite3"), check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS hashes (path BLOB PRIMARY KEY, size INTEGER, "
                        "mtime_ns INTEGER, partial TEXT, full TEXT)")
        self.db.execute("CREATE TABLE IF NOT EXISTS looks (path BLOB PRIMARY KEY, size INTEGER, "
                        "mtime_ns INTEGER, look TEXT, width INTEGER, height INTEGER)")

    def get(self, item):
        with self.lock:
            row = self.db.execute("SELECT partial, full FROM hashes WHERE path=? AND size=? AND mtime_ns=?",
                                  (_key(item.path), item.size, item.mtime_ns)).fetchone()
        return row or (None, None)

    def put(self, item, partial, full):
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO hashes VALUES (?,?,?,?,?)",
                            (_key(item.path), item.size, item.mtime_ns, partial, full))

    def get_look(self, item):
        with self.lock:
            return self.db.execute("SELECT look, width, height FROM looks WHERE path=? AND size=? AND mtime_ns=?",
                                   (_key(item.path), item.size, item.mtime_ns)).fetchone()

    def put_look(self, item, look, width, height):
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO looks VALUES (?,?,?,?,?,?)",
                            (_key(item.path), item.size, item.mtime_ns, look, width, height))

    def save(self):
        with self.lock:
            self.db.commit()
