"""Times a first scan and a rescan: python tests/speed.py FOLDER"""
import sys
import time

from cleansweep import duplicates, scanner
from cleansweep.store import HashCache

for label in ("First scan", "Rescan"):
    progress = dict.fromkeys(("files", "bytes", "skipped", "unreadable", "checked", "to_check"), 0)
    started = time.monotonic()
    items = scanner.scan(scanner.resolve_roots([sys.argv[1]]), progress, lambda: False)
    groups = duplicates.find(items, HashCache(), progress, lambda: False)
    print(f"{label}: {len(items):,} files, {len(groups):,} duplicate groups, {time.monotonic() - started:.1f} s")
