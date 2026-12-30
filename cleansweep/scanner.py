import os
import stat
from dataclasses import dataclass

from . import categories, classifier
from .platforms import current as platform


class Cancelled(Exception):
    pass


@dataclass(slots=True)
class Item:
    id: int
    path: str
    name: str
    size: int
    mtime_ns: int
    mode: int = 0
    kind: str = "file"
    ext: str = ""
    format: str = "other"
    level: str = classifier.REVIEW
    reason: str = ""
    online_only: bool = False
    target: str = ""
    needs_permanent: bool = False
    needed: bool = False
    category: str = categories.OTHER
    in_project: bool = False


def resolve_roots(paths):
    """Resolve the chosen folders, reject blocked ones and drop folders nested in another."""
    roots = []
    for path in paths:
        if not isinstance(path, str) or not os.path.isabs(path):
            raise ValueError("Choose a full folder path.")
        root = os.path.realpath(path)
        if not os.path.isdir(root):
            raise ValueError(f"Folder not found: {path}")
        reason = platform.is_blocked(root) or hidden_above(root) or app_folder_above(root)
        if reason:
            raise ValueError(f"{path} is locked: {reason}")
        roots.append(root)
    roots.sort(key=len)
    kept = []
    for root in roots:
        if not inside(root, kept):
            kept.append(root)
    return kept


def inside(path, folders):
    """True if path is one of the folders or sits anywhere below one."""
    normal = os.path.normcase(path)
    return any(normal == base or normal.startswith(base.rstrip(os.sep) + os.sep)
               for base in map(os.path.normcase, folders))


def hidden_above(path):
    """Check the folder and its parents, but not the drive root, which Windows itself marks as hidden."""
    while (parent := os.path.dirname(path)) != path:
        reason = platform.is_hidden(path)
        if reason:
            return reason
        path = parent
    return None


def app_folder_above(path):
    while True:
        parent = os.path.dirname(path)
        if parent == path:
            return None
        if not classifier.is_downloads(path):
            try:
                if classifier.is_app_folder(os.listdir(path)):
                    return "Installed application folder"
            except OSError:
                pass
        path = parent


def _enterable(entry):
    """Do not follow links or junctions. OneDrive folders are allowed."""
    if entry.is_symlink() or not entry.is_dir(follow_symlinks=False):
        return False
    info = entry.stat(follow_symlinks=False)
    if getattr(info, "st_file_attributes", 0) & 0x400:
        return (getattr(info, "st_reparse_tag", 0) & 0xFFFF0FFF) == 0x9000001A
    return True


def _listable_when_empty(path, roots):
    home = os.path.normcase(os.path.expanduser("~"))
    above = os.path.normcase(os.path.dirname(path))
    # Standard folders such as Links or Saved Games are often empty, in every user's home folder.
    return not (path in roots or above == home or os.path.dirname(above) == os.path.dirname(home)
                or platform.is_mount_parent(path) or os.path.ismount(path))


def scan(roots, progress, cancelled, excluded=()):
    """Walk the folders without changing anything. Returns the items found, keyed by ID."""
    items = {}
    next_id = 1
    stack = [(root, _project_above(root)) for root in roots]
    while stack:
        if cancelled():
            raise Cancelled
        path, in_project = stack.pop()
        try:
            with os.scandir(path) as listing:
                entries = list(listing)
        except OSError:
            progress["unreadable"] += 1
            continue
        names = [entry.name for entry in entries]
        downloads = classifier.is_downloads(path)
        if not downloads and classifier.is_app_folder(names):
            progress["skipped"] += 1
            continue
        in_project = in_project or (not downloads and classifier.is_project(names))
        folder = classifier.Folder(path, names, downloads, in_project)

        if not entries:
            if _listable_when_empty(path, roots) and not folder.reason:
                info = os.lstat(path)
                items[next_id] = Item(next_id, path, os.path.basename(path), 0, info.st_mtime_ns, kind="folder",
                                      level=classifier.SAFE, reason="Empty folder")
                next_id += 1
            continue

        for entry in entries:
            try:
                if entry.is_symlink():
                    if os.path.exists(entry.path):
                        continue
                    info = entry.stat(follow_symlinks=False)
                    item = Item(next_id, entry.path, entry.name, 0, info.st_mtime_ns, kind="link",
                                target=os.path.join(path, os.readlink(entry.path)))
                elif entry.is_dir(follow_symlinks=False):
                    if (entry.name.lower() in classifier.DEPENDENCY_FOLDERS or inside(entry.path, excluded)
                            or platform.is_blocked(entry.path)):
                        progress["skipped"] += 1
                    elif _enterable(entry):
                        if platform.is_hidden(entry):
                            progress["skipped"] += 1
                        else:
                            stack.append((entry.path, in_project))
                    continue
                else:
                    info = entry.stat(follow_symlinks=False)
                    if not stat.S_ISREG(info.st_mode) or entry.name.startswith((".", "~$")):
                        continue
                    if classifier.is_system_file(entry.name, info):
                        continue
                    ext = os.path.splitext(entry.name)[1].lower()
                    item = Item(next_id, entry.path, entry.name, info.st_size, info.st_mtime_ns, info.st_mode,
                                ext=ext, format=classifier.file_format(ext),
                                online_only=classifier.is_online_only(info))
                item.needed = folder.needs(item)
                item.in_project = folder.in_project
                item.category = categories.category(item.name, item.format, folder.parts)
                item.level, item.reason = classifier.classify(item, folder)
                if item.level == classifier.PROTECTED and item.category == categories.ENTERTAINMENT:
                    item.category = categories.PERSONAL
            except OSError:
                progress["unreadable"] += 1
                continue
            items[next_id] = item
            next_id += 1
            progress["files"] += 1
            progress["bytes"] += item.size
    return items


def _project_above(path):
    while True:
        if not classifier.is_downloads(path):
            try:
                if classifier.is_project(os.listdir(path)):
                    return True
            except OSError:
                pass
        parent = os.path.dirname(path)
        if parent == path:
            return False
        path = parent
