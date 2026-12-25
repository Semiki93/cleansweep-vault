import hashlib
import os
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

from . import classifier
from .scanner import Cancelled

EDGE = 64 * 1024
COPY_NAME = re.compile(r"(\(\d+\)|\bcopy\b|\bduplicate\b)", re.I)


def full_hash(path, cancelled=lambda: False):
    digest = hashlib.sha256()
    with open(path, "rb", buffering=0) as handle:
        while block := handle.read(1 << 20):
            if cancelled():
                raise Cancelled
            digest.update(block)
    return digest.hexdigest()


def partial_hash(path, size):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        digest.update(handle.read(EDGE))
        handle.seek(max(EDGE, size - EDGE))
        digest.update(handle.read(EDGE))
    return digest.hexdigest()


def _original_rank(item):
    folder = os.path.dirname(item.path)
    names = [part.lower() for part in classifier.folder_names(folder)]
    return (item.level != classifier.PROTECTED,
            any(name in classifier.CLUTTER_NAMES for name in names),
            bool(COPY_NAME.search(item.path)),
            item.mtime_ns,
            len(item.path),
            item.path)


def find(items, cache, progress, cancelled):
    """Return groups of files with identical contents, suggested original first."""
    by_size = defaultdict(list)
    for item in items.values():
        if item.kind == "file" and item.size and not item.online_only:
            by_size[item.size].append(item)
    candidates = [item for group in by_size.values() if len(group) > 1 for item in group]
    progress["to_check"] = len(candidates)

    def partial(item):
        if cancelled():
            raise Cancelled
        try:
            info = os.stat(item.path)
            saved, full = cache.get(item)
            if not saved:
                saved = partial_hash(item.path, item.size)
                # Up to 128 KB, the partial hash already covers the whole file.
                full = saved if item.size <= 2 * EDGE else None
                cache.put(item, saved, full)
            progress["checked"] += 1
            return item, (info.st_dev, info.st_ino), saved, full
        except OSError:
            progress["unreadable"] += 1
            return None

    def complete(entry):
        item, _, saved, full = entry
        if full:
            return item, full
        try:
            full = full_hash(item.path, cancelled)
            cache.put(item, saved, full)
            return item, full
        except OSError:
            progress["unreadable"] += 1
            return None

    groups = defaultdict(list)
    try:
        with ThreadPoolExecutor(min(16, (os.cpu_count() or 4) * 2)) as pool:
            matches = defaultdict(list)
            seen = set()
            for entry in pool.map(partial, candidates):
                if entry and entry[1] not in seen:
                    # Hard links share one copy of the data, so only the first counts.
                    seen.add(entry[1])
                    matches[(entry[0].size, entry[2])].append(entry)
            likely = [entry for group in matches.values() if len(group) > 1 for entry in group]
            progress["checked"], progress["to_check"] = 0, len(likely)
            for result in pool.map(complete, likely):
                progress["checked"] += 1
                if result:
                    groups[(result[0].size, result[1])].append(result[0])
    finally:
        cache.save()

    found = {}
    ordered = sorted((g for g in groups.items() if len(g[1]) > 1), key=lambda g: -g[0][0] * (len(g[1]) - 1))
    for number, ((size, digest), members) in enumerate(ordered, 1):
        members.sort(key=_original_rank)
        found[number] = {"id": number, "hash": digest, "size": size, "items": [m.id for m in members]}
    return found
