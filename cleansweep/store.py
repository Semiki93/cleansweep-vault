import contextlib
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
    except (OSError, ValueError):
        pass
    key = secrets.token_urlsafe(32)
    try:
        with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="ascii") as handle:
            handle.write(key)
    except OSError:
        # On a full disk the key only lasts until the app closes.
        pass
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


def _connect(path):
    db = sqlite3.connect(path, check_same_thread=False)
    try:
        db.execute("CREATE TABLE IF NOT EXISTS hashes (path BLOB PRIMARY KEY, size INTEGER, "
                   "mtime_ns INTEGER, partial TEXT, full TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS looks (path BLOB PRIMARY KEY, size INTEGER, "
                   "mtime_ns INTEGER, look TEXT, width INTEGER, height INTEGER)")
    except sqlite3.Error:
        db.close()
        raise
    return db


def _is_damage(problem):
    # A full, locked or read-only file raises a more specific error than this one.
    return type(problem) is sqlite3.DatabaseError


class HashCache:
    """Hashes from earlier scans, reused while size and modified time are unchanged.

    It only saves time. If it fails, results are not remembered, but the scan carries on.
    """

    def __init__(self):
        self.lock = threading.Lock()
        self._open()

    def _open(self, damaged=False):
        self.readable, self.writable, self.damaged = True, True, False
        try:
            path = os.path.join(data_dir(), "cache.sqlite3")
            if damaged:
                os.remove(path)
            self.db = _connect(path)
        except (OSError, sqlite3.Error) as problem:
            if _is_damage(problem) and not damaged:
                self._open(damaged=True)
            else:
                self.db = _connect(":memory:")

    def _read(self, columns, item):
        with self.lock:
            try:
                if self.readable:
                    return self.db.execute(f"SELECT {columns} WHERE path=? AND size=? AND mtime_ns=?",
                                           (_key(item.path), item.size, item.mtime_ns)).fetchone()
            except sqlite3.Error as problem:
                # Stop trying until the next scan, because a locked file makes every attempt slow.
                self.readable = False
                self.damaged = self.damaged or _is_damage(problem)
            except OverflowError:
                # The file's date is too far off to store.
                pass
        return None

    def _write(self, query, item, *values):
        with self.lock:
            try:
                if self.writable:
                    self.db.execute(query, (_key(item.path), item.size, item.mtime_ns, *values))
            except sqlite3.Error as problem:
                self.writable = False
                self.damaged = self.damaged or _is_damage(problem)
            except OverflowError:
                pass

    def get(self, item):
        return self._read("partial, full FROM hashes", item) or (None, None)

    def put(self, item, partial, full):
        self._write("INSERT OR REPLACE INTO hashes VALUES (?,?,?,?,?)", item, partial, full)

    def get_look(self, item):
        return self._read("look, width, height FROM looks", item)

    def put_look(self, item, look, width, height):
        self._write("INSERT OR REPLACE INTO looks VALUES (?,?,?,?,?,?)", item, look, width, height)

    def save(self):
        with self.lock:
            try:
                self.db.commit()
            except sqlite3.Error as problem:
                self.damaged = self.damaged or _is_damage(problem)
                with contextlib.suppress(sqlite3.Error):
                    self.db.rollback()
            if self.damaged:
                self.db.close()
                self._open(damaged=True)
            self.readable = self.writable = True
