import hmac
import json
import os
import secrets
import subprocess
import threading
import time
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from . import actions, classifier, duplicates, history, scanner, store
from .platforms import current as platform

WEB = os.path.join(os.path.dirname(__file__), "web")
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/sw.js": ("sw.js", "text/javascript; charset=utf-8"),
    "/icon.svg": ("icon.svg", "image/svg+xml"),
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
}
MAX_BODY = 32 * 1024 * 1024


class App:
    def __init__(self):
        self.lock = threading.Lock()
        self.cache = store.HashCache()
        self.items, self.groups, self.roots = {}, {}, []
        self.fingerprints, self.lookalikes = {}, []
        self.status, self.error = "idle", None
        self.progress = {}
        self.stop = threading.Event()

    def start_scan(self, paths):
        if not isinstance(paths, list) or not paths:
            raise ValueError("Choose at least one folder.")
        roots = scanner.resolve_roots(paths)
        skip = store.skipped_folders()
        for root in roots:
            if scanner.inside(root, skip):
                raise ValueError(f"{root} is in your list of skipped folders.")
        if not self.lock.acquire(blocking=False):
            raise ValueError("Another task is still running.")
        self.stop.clear()
        self.items, self.groups, self.roots, self.error = {}, {}, roots, None
        self.fingerprints, self.lookalikes = {}, []
        self.progress = {"files": 0, "bytes": 0, "skipped": 0, "unreadable": 0, "checked": 0, "to_check": 0}
        self.status = "scanning"
        threading.Thread(target=self._scan, args=(roots, skip), daemon=True).start()

    def _scan(self, roots, skip):
        started = time.monotonic()
        try:
            items = scanner.scan(roots, self.progress, self.stop.is_set, skip)
            self.status = "comparing"
            prints = {}
            groups = duplicates.find(items, self.cache, self.progress, self.stop.is_set, prints)
            self.progress["seconds"] = round(time.monotonic() - started, 1)
            self.fingerprints, self.lookalikes = prints, duplicates.lookalikes(items, prints)
            self.items, self.groups, self.status = items, groups, "ready"
        except scanner.Cancelled:
            self.status = "idle"
        except Exception as problem:
            self.status, self.error = "idle", f"The scan stopped: {problem}"
        finally:
            self.lock.release()

    def state(self):
        levels, formats = {}, {}
        for item in list(self.items.values()):
            for table, key in ((levels, item.level), (formats, item.format)):
                entry = table.setdefault(key, {"count": 0, "size": 0})
                entry["count"] += 1
                entry["size"] += item.size
        groups = list(self.groups.values())
        return {
            "status": self.status, "error": self.error, "progress": self.progress, "roots": self.roots,
            "levels": levels, "formats": formats, "trash": "Recycle Bin" if os.name == "nt" else "Trash",
            "duplicates": total(groups, "personal"), "software": total(groups, "software"),
            "lookalikes": len(self.lookalikes),
        }

    def filtered(self, query):
        level, fmt, text = query.get("level"), query.get("format"), query.get("q", "").lower()
        found = [i for i in self.items.values()
                 if (not level or i.level == level) and (not fmt or i.format == fmt)
                 and (not text or text in i.path.lower())]
        keys = {"size": lambda i: -i.size, "name": lambda i: i.name.lower(), "oldest": lambda i: i.mtime_ns}
        found.sort(key=keys.get(query.get("sort"), keys["size"]))
        return found

    def group_view(self, group):
        members = [self.items[i] for i in group["items"]]
        return {**group, "items": [describe(m) for m in members]}

    def pick(self, ids):
        if not isinstance(ids, list) or not ids or len(set(ids)) != len(ids):
            raise ValueError("Select at least one file.")
        if any(type(i) is not int or i not in self.items for i in ids):
            raise ValueError("The file list is out of date. Scan again.")
        return [self.items[i] for i in ids]

    def act(self, work):
        if not self.lock.acquire(blocking=False):
            raise ValueError("Another task is still running.")
        try:
            if self.status != "ready":
                raise ValueError("Run a scan first.")
            results = work()
            self._forget({r["id"] for r in results if r["ok"]})
            return {"results": results}
        finally:
            self.lock.release()

    def _forget(self, gone):
        self.groups = {
            key: {**group, "items": left} for key, group in self.groups.items()
            if len(left := [i for i in group["items"] if i not in gone]) > 1
        }
        self.items = {key: item for key, item in self.items.items() if key not in gone}
        self.lookalikes = duplicates.lookalikes(self.items, self.fingerprints)

    def skip_folder(self, body):
        """Add a folder to the skipped list, or take it off, and drop its files from the results."""
        path = body.get("path")
        if not isinstance(path, str) or not os.path.isabs(path):
            raise ValueError("Choose a full folder path.")
        if not self.lock.acquire(blocking=False):
            raise ValueError("Another task is still running.")
        try:
            folders = store.skipped_folders()
            if body.get("skip") is True:
                path = os.path.realpath(path)
                if not os.path.isdir(path):
                    raise ValueError(f"Folder not found: {path}")
                if not scanner.inside(path, folders):
                    folders = [f for f in folders if not scanner.inside(f, [path])] + [path]
            else:
                folders = [f for f in folders if f != path]
            store.save_skipped_folders(folders)
            self._forget({i.id for i in self.items.values() if scanner.inside(i.path, folders)})
            return {"skipped": folders}
        finally:
            self.lock.release()

    def reveal(self, body):
        item = self.pick([body.get("id")])[0]
        if not os.path.lexists(item.path):
            raise ValueError("That file is no longer there.")
        if os.name == "nt":
            subprocess.Popen(f'explorer /select,"{item.path}"')
        else:
            subprocess.Popen(["xdg-open", os.path.dirname(item.path)], start_new_session=True)
        return {"ok": True}

    def delete(self, body):
        permanent = is_permanent(body)
        return self.act(lambda: actions.delete(self.pick(body.get("ids")), permanent))

    def merge(self, body):
        permanent = is_permanent(body)

        def work():
            plan = []
            for choice in body.get("groups") or []:
                group = self.groups.get(choice.get("id"))
                if not group:
                    raise ValueError("The duplicate list is out of date. Scan again.")
                original = self.pick([choice.get("keep")])[0]
                copies = self.pick(choice.get("remove"))
                members = set(group["items"])
                if original in copies or not {original.id, *(c.id for c in copies)} <= members:
                    raise ValueError("That choice does not match the duplicate group.")
                if any(c.level == classifier.PROTECTED for c in copies) and body.get("confirm_protected") is not True:
                    raise ValueError("Confirm that copies in protected folders can be removed.")
                plan.append((original, copies, group["hash"]))
            if not plan or len({p[2] for p in plan}) != len(plan):
                raise ValueError("Select at least one copy to remove.")
            return [r for original, copies, digest in plan
                    for r in actions.merge(original, copies, digest, permanent)]

        return self.act(work)


def total(groups, kind):
    chosen = [g for g in groups if g["kind"] == kind]
    return {"groups": len(chosen), "size": sum(g["size"] * (len(g["items"]) - 1) for g in chosen)}


def is_permanent(body):
    if body.get("mode", "trash") == "trash":
        return False
    if body.get("mode") != "permanent" or body.get("confirm") != "DELETE":
        raise ValueError("Permanent deletion was not confirmed.")
    return True


def describe(item):
    return {"id": item.id, "path": item.path, "name": item.name, "size": item.size, "level": item.level,
            "format": item.format, "reason": item.reason, "modified": item.mtime_ns // 1_000_000,
            "folder": os.path.dirname(item.path), "needed": item.needed}


def locations():
    found = [{"path": platform.downloads_dir(), "label": "Downloads", "default": True}]
    found.append({"path": os.path.expanduser("~"), "label": "Home folder", "default": False})
    found += [{"path": path, "label": "Drive", "default": False} for path in platform.drives()]
    return {"locations": [f for f in found if os.path.isdir(f["path"])]}


def browse(path):
    if not os.path.isabs(path):
        raise ValueError("Choose a full folder path.")
    folders = []
    try:
        with os.scandir(path) as listing:
            for entry in listing:
                if entry.is_dir(follow_symlinks=False) and not entry.is_symlink():
                    folders.append({"name": entry.name, "path": entry.path,
                                    "locked": platform.is_blocked(entry.path)})
    except OSError:
        raise ValueError("That folder cannot be opened.") from None
    folders.sort(key=lambda f: (bool(f["locked"]), f["name"].lower()))
    parent = os.path.dirname(path)
    return {"path": path, "parent": parent if parent != path else None,
            "locked": platform.is_blocked(path), "folders": folders}


class Handler(BaseHTTPRequestHandler):
    server_version = "CleanSweep"
    timeout = 60

    def log_message(self, *args):
        pass

    def reply(self, status, body, kind="application/json", headers=()):
        data = body if isinstance(body, bytes) else json.dumps(body).encode("ascii")
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store" if kind == "application/json" else "no-cache")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def from_here(self):
        """Reject other websites, including ones that point their own name at this computer."""
        host = self.server.host
        origin = self.headers.get("Origin")
        return self.headers.get("Host") == host and origin in (None, f"http://{host}")

    def signed_in(self):
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", "")).get(self.server.cookie)
        except CookieError:
            return False
        return bool(cookie) and hmac.compare_digest(cookie.value.encode(), self.server.key.encode())

    def do_GET(self):
        url = urlsplit(self.path)
        query = {key: values[0] for key, values in parse_qs(url.query).items()}
        if not self.from_here():
            return self.reply(403, {"error": "Not allowed."})
        if url.path == "/launch":
            if not self.server.use_code(query.get("code", "")):
                return self.reply(403, b"This link was already used. Start CleanSweep again.", "text/plain")
            cookie = f"{self.server.cookie}={self.server.key}; Path=/; HttpOnly; SameSite=Strict; Max-Age=31536000"
            return self.reply(303, b"", "text/plain", [("Set-Cookie", cookie), ("Location", "/")])
        if url.path in STATIC:
            name, kind = STATIC[url.path]
            with open(os.path.join(WEB, name), "rb") as handle:
                return self.reply(200, handle.read(), kind)
        self.api(lambda: self.get_api(url.path, query))

    def do_POST(self):
        path = urlsplit(self.path).path
        if not self.from_here():
            return self.reply(403, {"error": "Not allowed."})
        if path == "/api/launch":
            given = self.headers.get("X-CleanSweep-Key", "")
            if not hmac.compare_digest(given.encode(), self.server.key.encode()):
                return self.reply(403, {"error": "Not allowed."})
            return self.reply(200, {"code": self.server.new_code()})
        self.api(lambda: self.post_api(path))

    def api(self, work):
        if not self.signed_in():
            return self.reply(401, {"error": "Start CleanSweep from its launcher to connect."})
        try:
            result = work()
        except (ValueError, TypeError, AttributeError) as problem:
            return self.reply(400, {"error": str(problem)})
        except Exception as problem:
            return self.reply(500, {"error": f"Something went wrong: {problem}"})
        if result is None:
            return self.reply(404, {"error": "Not found."})
        self.reply(200, result)

    def get_api(self, path, query):
        app = self.server.app
        if path == "/api/state":
            return app.state()
        if path == "/api/locations":
            return locations()
        if path == "/api/browse":
            return browse(query.get("path", ""))
        if path == "/api/history":
            return {"entries": history.recent(), "file": history.log_path()}
        offset = max(0, int(query.get("offset", 0)))
        if path == "/api/files":
            found = app.filtered(query)
            return {"total": len(found), "size": sum(i.size for i in found),
                    "files": [describe(i) for i in found[offset:offset + 200]]}
        if path == "/api/ids":
            return {"files": [[i.id, i.size] for i in app.filtered(query) if i.level != classifier.PROTECTED]}
        if path == "/api/duplicates":
            groups = [g for g in app.groups.values() if g["kind"] == query.get("kind", "personal")]
            return {"total": len(groups), "groups": [app.group_view(g) for g in groups[offset:offset + 50]]}
        if path == "/api/lookalikes":
            groups = app.lookalikes
            return {"total": len(groups), "groups": [app.group_view(g) for g in groups[offset:offset + 50]]}
        if path == "/api/skipped":
            return {"skipped": store.skipped_folders()}
        return None

    def post_api(self, path):
        length = int(self.headers.get("Content-Length", 0))
        if not 0 <= length <= MAX_BODY or self.headers.get("Content-Type") != "application/json":
            raise ValueError("Bad request.")
        body = json.loads(self.rfile.read(length) or b"{}")
        if not isinstance(body, dict):
            raise ValueError("Bad request.")
        app = self.server.app
        if path == "/api/scan":
            app.start_scan(body.get("paths"))
            return {"ok": True}
        if path == "/api/cancel":
            app.stop.set()
            return {"ok": True}
        if path == "/api/quit":
            app.stop.set()
            # Keep the lock, so no removal can start while the app closes.
            if not app.lock.acquire(timeout=10):
                raise ValueError("Files are still being removed. Try again when it finishes.")
            threading.Timer(0.3, self.server.shutdown).start()
            return {"ok": True}
        if path == "/api/skip":
            return app.skip_folder(body)
        if path == "/api/reveal":
            return app.reveal(body)
        if path == "/api/delete":
            return app.delete(body)
        if path == "/api/merge":
            return app.merge(body)
        return None


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows, address reuse would let two programs share the port.
    allow_reuse_address = os.name != "nt"

    def __init__(self, port):
        super().__init__(("127.0.0.1", port), Handler)
        port = self.server_address[1]
        self.host = f"127.0.0.1:{port}"
        self.cookie = f"cleansweep_{port}"
        self.key = store.access_key()
        self.codes = set()
        self.app = App()

    def new_code(self):
        code = secrets.token_urlsafe(24)
        self.codes.add(code)
        return code

    def use_code(self, code):
        if code in self.codes:
            self.codes.discard(code)
            return True
        return False
