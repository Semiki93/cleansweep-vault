"""What happens when the disk with the app's own data is full, damaged or read-only."""
import errno
import io
import json
import os
import sqlite3
import sys
from types import SimpleNamespace

import pytest

from cleansweep import actions, duplicates, history, photos, reminder, restore, scanner, store
from cleansweep.store import HashCache
from test_server import Client


def full(*args, **kwargs):
    raise OSError(errno.ENOSPC, "No space left on device")


def scan(root):
    progress = dict.fromkeys(("files", "bytes", "skipped", "unreadable", "checked", "to_check"), 0)
    return scanner.scan(scanner.resolve_roots([str(root)]), progress, lambda: False), progress


def pick(root, *names):
    items = {item.name: item for item in scan(root)[0].values()}
    return [items[name] for name in names]


def fail_append(monkeypatch, *calls):
    """Make the log refuse new lines on the given calls, counted from 1. No numbers means every call."""
    real, count = history._append, []

    def append(line, *options):
        count.append(line)
        if not calls or len(count) in calls:
            full()
        return real(line, *options)

    monkeypatch.setattr(history, "_append", append)


class BrokenDatabase:
    def __init__(self, problem):
        self.problem = problem

    def execute(self, *args):
        raise self.problem

    def commit(self):
        raise self.problem

    def rollback(self):
        raise self.problem

    def close(self):
        pass


def broken_cache(problem):
    cache = HashCache()
    cache.db.close()
    cache.db = BrokenDatabase(problem)
    return cache


def test_scan_and_photo_check_work_without_the_cache(demo):
    items, progress = scan(demo)
    cache, prints = HashCache(), {}
    groups = duplicates.find(items, cache, progress, lambda: False, prints)
    similar = photos.find_similar(items, prints, cache, progress, lambda: False)
    assert groups and similar[1]

    broken = broken_cache(sqlite3.OperationalError("database or disk is full"))
    assert duplicates.find(items, broken, progress, lambda: False) == groups
    assert photos.find_similar(items, prints, broken, progress, lambda: False) == similar


def test_cache_that_runs_out_of_space(app_data):
    cache = HashCache()
    cache.db.execute("PRAGMA max_page_count=1")
    items = [scanner.Item(n, "x" * 20000 + str(n), "x", 1, 1) for n in range(5)]
    for item in items:
        cache.put(item, "a", "b")
    cache.save()
    assert cache.get(items[-1]) == (None, None)

    cache.db.execute("PRAGMA max_page_count=100000")
    cache.put(items[0], "a", "b")
    cache.save()
    assert cache.get(items[0]) == ("a", "b")


def test_dates_too_far_off_for_the_cache(app_data):
    cache = HashCache()
    item = scanner.Item(1, "x", "x", 1, 1 << 70)
    cache.put(item, "a", "b")
    assert cache.get(item) == (None, None)


def test_damaged_cache_file_is_replaced(app_data):
    path = os.path.join(store.data_dir(), "cache.sqlite3")
    with open(path, "wb") as handle:
        handle.write(b"not a database " * 1000)
    item = scanner.Item(1, "x", "x", 1, 1)
    cache = HashCache()
    cache.put(item, "a", "b")
    cache.save()
    assert HashCache().get(item) == ("a", "b")


def test_cache_damage_found_later(app_data):
    item = scanner.Item(1, "x", "x", 1, 1)
    cache = broken_cache(sqlite3.DatabaseError("database disk image is malformed"))
    assert cache.get(item) == (None, None)
    cache.save()
    cache.put(item, "a", "b")
    cache.save()
    assert HashCache().get(item) == ("a", "b")


def test_cache_file_that_cannot_be_opened(app_data):
    os.mkdir(os.path.join(store.data_dir(), "cache.sqlite3"))
    item = scanner.Item(1, "x", "x", 1, 1)
    cache = HashCache()
    cache.put(item, "a", "b")
    cache.save()
    assert cache.get(item) == ("a", "b")


def test_results_survive_when_the_scan_time_cannot_be_saved(server, demo, monkeypatch):
    monkeypatch.setattr(store, "update_settings", full)
    client = Client(server)
    client.scan(demo)
    with server.app.lock:
        state = client.call("GET", "/api/state")[1]
    assert state["status"] == "ready" and state["error"] is None and state["levels"]


def test_settings_stay_whole_when_saving_fails(app_data, monkeypatch):
    store.update_settings(skip=["x"])

    def half(found, handle, **options):
        handle.write('{"skip": [')
        full()

    with monkeypatch.context() as patch:
        patch.setattr(store.json, "dump", half)
        with pytest.raises(OSError):
            store.update_settings(last_scan=1)
    assert store.settings() == {"skip": ["x"]}


def test_app_starts_when_the_access_key_cannot_be_saved(app_data, monkeypatch):
    folder = store.data_dir()
    with monkeypatch.context() as patch:
        patch.setattr(store.os, "open", full)
        assert len(store.access_key()) >= 32
    assert not os.path.exists(os.path.join(folder, "access.key"))


def test_nothing_is_removed_without_a_log_entry(demo, fake_trash, monkeypatch):
    items = pick(demo, "setup.exe", "empty")
    with monkeypatch.context() as patch:
        fail_append(patch)
        results = actions.delete(items)
    assert not any(r["ok"] for r in results) and all("disk is full" in r["result"] for r in results)
    assert not fake_trash and all(os.path.exists(i.path) for i in items)
    assert all(r["ok"] for r in actions.delete(items))


def test_one_failed_log_entry_does_not_stop_the_batch(server, demo, fake_trash, monkeypatch):
    client = Client(server)
    client.scan(demo)
    files = {f["name"]: f for f in client.call("GET", "/api/files")[1]["files"]}
    chosen = [files[name] for name in ("setup.exe", "driver.deb", "movie.part")]
    fail_append(monkeypatch, 2)
    reply, data = client.call("POST", "/api/delete", {"ids": [f["id"] for f in chosen]})
    assert reply.status == 200 and [r["ok"] for r in data["results"]] == [True, False, True]
    assert [os.path.exists(f["path"]) for f in chosen] == [False, True, False]
    left = {f["name"] for f in client.call("GET", "/api/files")[1]["files"]}
    assert "driver.deb" in left and not {"setup.exe", "movie.part"} & left
    logged = history.entries()
    assert [e["id"] for e in logged] == [data["results"][0]["log"], data["results"][2]["log"]]
    assert all(e["can_restore"] for e in logged)


def test_removal_is_logged_before_it_happens(demo, fake_trash, monkeypatch):
    items = pick(demo, "setup.exe", "driver.deb")
    seen = []

    def trash(path):
        seen.append(history.recent()[0])
        if len(seen) == 1:
            raise RuntimeError("Something odd")
        os.remove(path)

    monkeypatch.setattr(actions, "send2trash", trash)
    results = actions.delete(items)
    assert [(e["path"], e["ok"], e["result"]) for e in seen] == [(i.path, False, history.UNFINISHED) for i in items]
    assert [(r["ok"], r["result"]) for r in results] == [(False, "Something odd"), (True, "moved to trash")]
    assert [e["result"] for e in history.entries()] == ["Something odd", "moved to trash"]


@pytest.mark.parametrize("can_append", [True, False])
def test_outcome_that_cannot_be_written_in_place(demo, fake_trash, monkeypatch, can_append):
    items = pick(demo, "setup.exe")

    def no_updates(path, mode="r", **options):
        return full() if mode == "r+b" else open(path, mode, **options)

    monkeypatch.setattr(history, "open", no_updates, raising=False)
    if not can_append:
        fail_append(monkeypatch, 2)
    result = actions.delete(items)[0]
    assert result["ok"] and result["result"] == "moved to trash" and not os.path.exists(items[0].path)
    entry = next(e for e in history.entries() if e["id"] == result["log"])
    assert entry["path"] == items[0].path and entry["can_restore"]


def test_undo_when_the_outcome_was_never_logged(demo, monkeypatch):
    item = pick(demo, "setup.exe")[0]

    def no_updates(path, mode="r", **options):
        return full() if mode == "r+b" else open(path, mode, **options)

    monkeypatch.setattr(history, "open", no_updates, raising=False)
    fail_append(monkeypatch, 2)
    result = actions.delete([item])[0]
    assert result["ok"] and history.entries()[0]["result"] == history.UNFINISHED
    back = restore.restore([result["log"]])[0]
    assert back["ok"], back
    with open(item.path, "rb") as handle:
        assert handle.read() == b"installer"
    assert not history.entries()[0]["can_restore"]


def test_files_that_were_never_touched_cannot_be_restored(demo):
    item = pick(demo, "setup.exe")[0]
    history.start(action="delete", path=item.path, size=item.size, mtime_ns=item.mtime_ns)
    assert not history.entries()[0]["can_restore"]


def test_full_trash_offers_permanent_deletion(demo, fake_trash, monkeypatch):
    item = pick(demo, "setup.exe")[0]
    monkeypatch.setattr(actions, "send2trash", full)
    result = actions.delete([item])[0]
    assert not result["ok"] and result["needs_permanent"] and "too full" in result["result"]
    assert os.path.exists(item.path)


@pytest.mark.skipif(sys.platform != "win32", reason="Only Windows deletes for good without saying so")
def test_full_windows_drive_does_not_use_the_recycle_bin(demo, monkeypatch):
    from cleansweep.platforms import windows

    item = pick(demo, "setup.exe")[0]
    assert windows.trash_problem(item.path, item.size) is None
    monkeypatch.setattr(windows.shutil, "disk_usage", lambda root: SimpleNamespace(total=1 << 40, free=0))
    assert "too full" in windows.trash_problem(item.path, item.size)


def test_reserve_is_released_only_during_a_removal(server, demo, fake_trash, monkeypatch):
    path = os.path.join(store.data_dir(), "reserve.bin")
    client, seen = Client(server), []
    client.scan(demo)
    files = {f["name"]: f for f in client.call("GET", "/api/files")[1]["files"]}
    monkeypatch.setattr(actions, "send2trash", lambda target: (seen.append(os.path.exists(path)), os.remove(target)))
    assert os.path.exists(path)
    assert client.call("POST", "/api/delete", {"ids": [files["setup.exe"]["id"]]})[1]["results"][0]["ok"]
    assert seen == [False] and os.path.exists(path)


def test_reminder_on_a_full_disk(app_data, monkeypatch):
    monkeypatch.setattr(reminder.platform, "ask", lambda message: True)
    with monkeypatch.context() as patch:
        patch.setattr(store, "update_settings", full)
        assert reminder.run()
    with open(os.path.join(store.data_dir(), "settings.json"), "w", encoding="ascii") as handle:
        handle.write("{broken")
    assert not reminder.run()


def test_undo_works_when_it_cannot_be_logged(demo, monkeypatch):
    items = pick(demo, "empty")
    log = actions.delete(items)[0]["log"]
    fail_append(monkeypatch)
    result = restore.restore([log])[0]
    assert result["ok"] and "could not be logged" in result["result"]
    assert os.path.isdir(items[0].path)


def test_damaged_log_lines_are_left_out(app_data):
    old = json.dumps({"time": "2026-12-25T18:36:14+05:00", "action": "delete", "path": "x", "size": 1,
                      "ok": True, "result": "moved to trash"}).encode("ascii")
    with open(history.log_path(), "wb") as handle:
        handle.write(b"\n".join([old, old[:40], b"\x00\xff", b"5", b"{}", b"", old, old[:30]]))
    assert [e["id"] for e in history.entries()] == ["line0", "line6"]
    added = history.finish(history.start(action="delete", path="y", size=2), True, "moved to trash")
    assert [e["id"] for e in history.entries()] == ["line0", "line6", added]
    assert history.recent()[0]["can_restore"]


def test_half_written_line_is_taken_back(app_data, monkeypatch):
    class Short(io.FileIO):
        def write(self, data):
            return super().write(data[:20])

    with monkeypatch.context() as patch:
        patch.setattr(history, "open", lambda path, mode, **options: Short(path, mode), raising=False)
        with pytest.raises(OSError):
            history.start(action="delete", path="x", size=1)
    assert os.path.getsize(history.log_path()) == 0
    added = history.finish(history.start(action="delete", path="y", size=2), True, "moved to trash")
    assert [(e["id"], e["path"]) for e in history.entries()] == [(added, "y")]


def test_long_outcomes_do_not_run_into_the_next_line(app_data):
    first = history.start(action="delete", path="x", size=1)
    second = history.start(action="delete", path="y", size=2)
    history.finish(first, False, "\u00e9" * 2000)
    history.finish(second, True, "moved to trash")
    found = history.entries()
    assert [e["path"] for e in found] == ["x", "y"]
    assert found[0]["result"].startswith("\u00e9") and found[1]["ok"]


def test_reserved_space_is_released_while_removing(app_data, monkeypatch):
    path = os.path.join(store.data_dir(), "reserve.bin")
    history.set_aside()
    assert os.path.getsize(path) == history.RESERVE
    monkeypatch.setattr(history.shutil, "disk_usage", lambda folder: SimpleNamespace(free=0))
    history.set_aside()
    assert os.path.getsize(path) == history.RESERVE
    with history.room():
        assert not os.path.exists(path)
    assert not os.path.exists(path)
    monkeypatch.setattr(history.shutil, "disk_usage", lambda folder: SimpleNamespace(free=100_000))
    history.set_aside()
    assert os.path.getsize(path) == 50_000
