import os
import shutil
import struct
import sys
import time

import pytest
from PIL import Image

from cleansweep import actions, duplicates, history, photos, reminder, restore, scanner, store
from cleansweep.platforms import linux, windows
from cleansweep.store import HashCache


def run(root):
    progress = dict.fromkeys(("files", "bytes", "skipped", "unreadable", "checked", "to_check"), 0)
    items = scanner.scan(scanner.resolve_roots([str(root)]), progress, lambda: False)
    groups = duplicates.find(items, HashCache(), progress, lambda: False)
    return items, groups


def by_name(items):
    return {item.name: item for item in items.values()}


def test_windows_blocklist():
    for path in (r"C:\Windows\Temp", r"D:\Program Files\App", r"c:\users\me\APPDATA\Local", r"C:\ProgramData",
                 r"D:\Games\steamapps\common", r"E:\$RECYCLE.BIN\x", r"C:\AMD\Chipset", r"C:\Users\Default\Links", r"C:\Users\me\.ssh"):
        assert windows.is_blocked(path), path
    for path in ("D:\\", r"C:\Users\me\Downloads", r"D:\Data\Windows notes"):
        assert not windows.is_blocked(path), path


def test_linux_blocklist():
    for path in ("/usr/share", "/etc", "/lib64/x", "/var/log", "/opt/app", "/run/user/1000", "/home/me/.config",
                 "/home/me/../../etc", "/media/me/disk/Windows"):
        assert linux.is_blocked(path), path
    for path in ("/", "/home/me/Downloads", "/run/media/me/USB", "/mnt/data", "/library"):
        assert bool(linux.is_blocked(path)) == (path == "/library"), path


def test_levels(demo):
    names = by_name(run(demo)[0])
    expected = {
        "setup.exe": "safe", "driver.deb": "safe", "movie.part": "safe", "notes.zip": "safe", "empty": "safe",
        "tax-form.pdf": "review", "beach.jpg": "review", "mystery.zip": "review",
        "IMG_001.JPG": "protected", "sunset.jpg": "protected", "tool.tmp": "review",
        "letter.docx": "protected", "loose.jpg": "protected",
        "old setup.exe": "review", "backup.iso": "review", "song.mp3": "review",
    }
    assert {name: names[name].level for name in expected} == expected
    assert all(names[name].reason for name in expected)


def test_films_are_for_review_but_own_videos_stay_protected(demo):
    names = by_name(run(demo)[0])
    found = {n: (names[n].category, names[n].level) for n in (
        "Some.Film.2019.1080p.BluRay.x264.mkv", "Birthday 2023 1080p.mp4", "Our.Show.S01E01.mkv",
        "plain name.mp4",
        "linuxmint.iso", "setup.exe", "tax-form.pdf")}
    assert found == {
        "Some.Film.2019.1080p.BluRay.x264.mkv": ("entertainment", "review"),
        "Birthday 2023 1080p.mp4": ("personal", "protected"),
        "Our.Show.S01E01.mkv": ("entertainment", "review"),
        "plain name.mp4": ("entertainment", "review"),
        "linuxmint.iso": ("disk_images", "review"),
        "setup.exe": ("installers", "safe"),
        "tax-form.pdf": ("personal", "review"),
    }


def test_only_pictures_videos_and_documents_are_protected(demo):
    items = run(demo)[0].values()
    assert {i.format for i in items if i.level == "protected"} <= {"images", "videos", "documents"}
    assert not [i.path for i in items if i.level == "safe" and ("Family" in i.path or i.in_project)]


def test_apps_and_settings_are_never_listed(demo):
    names = by_name(run(demo)[0])
    assert not {"foo.exe", "save.zip", "settings.tmp", "driver.inf", "license.txt"} & set(names)
    if sys.platform == "win32":
        assert "secret.tmp" not in names


def test_app_folder_cannot_be_chosen(demo):
    with pytest.raises(ValueError):
        scanner.resolve_roots([str(demo / "Games" / "Foo")])


def test_links_are_not_followed(demo, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "private.tmp").write_bytes(b"x")
    link = demo / "Downloads" / "link"
    if sys.platform == "win32":
        import _winapi
        _winapi.CreateJunction(str(outside), str(link))
    else:
        link.symlink_to(outside)
    assert "private.tmp" not in by_name(run(demo)[0])


def test_duplicates_suggest_the_organised_copy(demo):
    items, groups = run(demo)
    group = next(g for g in groups.values() if len(g["items"]) == 3)
    assert items[group["items"][0]].name == "sunset.jpg"
    assert items[group["items"][-1]].name == "sunset (1).jpg"


def test_needed_copies_are_kept_apart(demo):
    items, groups = run(demo)
    kinds = {items[g["items"][0]].name: g["kind"] for g in groups.values()}
    assert kinds == {"sunset.jpg": "personal", "helper.js": "software"}


def test_same_name_with_different_contents(demo):
    progress = dict.fromkeys(("files", "bytes", "skipped", "unreadable", "checked", "to_check"), 0)
    items = scanner.scan(scanner.resolve_roots([str(demo)]), progress, lambda: False)
    prints = {}
    groups = duplicates.find(items, HashCache(), progress, lambda: False, prints)
    found = duplicates.lookalikes(items, prints)
    assert [{items[i].name for i in g["items"]} for g in found] == [{"report.pdf", "report (1).pdf"}]
    assert "checksums" in found[0]["reason"]
    assert not {i for g in groups.values() for i in g["items"]} & set(found[0]["items"])


def test_identical_and_linked_files_are_never_called_different(tmp_path):
    root = tmp_path / "Downloads"
    (root / "more").mkdir(parents=True)
    (root / "a.pdf").write_bytes(b"same")
    (root / "a (1).pdf").write_bytes(b"same")
    os.link(root / "a.pdf", root / "more" / "a.pdf")
    progress = dict.fromkeys(("files", "bytes", "skipped", "unreadable", "checked", "to_check"), 0)
    items = scanner.scan(scanner.resolve_roots([str(root)]), progress, lambda: False)
    prints = {}
    assert len(duplicates.find(items, HashCache(), progress, lambda: False, prints)) == 1
    assert not duplicates.lookalikes(items, prints)


def test_skipped_folders_are_not_scanned(demo):
    progress = dict.fromkeys(("files", "bytes", "skipped", "unreadable", "checked", "to_check"), 0)
    items = scanner.scan([str(demo)], progress, lambda: False, [str(demo / "Downloads")])
    assert items and not any("Downloads" in i.path for i in items.values())


def test_hard_links_are_not_duplicates(tmp_path):
    root = tmp_path / "links"
    root.mkdir()
    (root / "a.bin").write_bytes(b"same")
    os.link(root / "a.bin", root / "b.bin")
    assert not run(root)[1]


def test_same_edges_different_middle(tmp_path):
    root = tmp_path / "edges"
    root.mkdir()
    edge = b"e" * 65536
    (root / "a.bin").write_bytes(edge + b"1" * 1000 + edge)
    (root / "b.bin").write_bytes(edge + b"2" * 1000 + edge)
    assert not run(root)[1]


def test_rescan_reuses_hashes(demo, monkeypatch):
    first = run(demo)[1]

    def unexpected(*args):
        raise AssertionError("hashed again")

    monkeypatch.setattr(duplicates, "partial_hash", unexpected)
    monkeypatch.setattr(duplicates, "full_hash", unexpected)
    assert len(run(demo)[1]) == len(first)


def test_protected_files_cannot_be_bulk_deleted(demo, fake_trash):
    names = by_name(run(demo)[0])
    with pytest.raises(ValueError):
        actions.delete([names["setup.exe"], names["sunset.jpg"]])
    assert not fake_trash and (demo / "Downloads" / "setup.exe").exists()


def test_changed_files_are_skipped(demo, fake_trash):
    names = by_name(run(demo)[0])
    (demo / "Downloads" / "setup.exe").write_bytes(b"different")
    (demo / "Downloads" / "empty" / "new.txt").write_bytes(b"new")
    results = actions.delete([names["setup.exe"], names["empty"], names["driver.deb"]])
    assert [r["ok"] for r in results] == [False, False, True]
    assert (demo / "Downloads" / "empty" / "new.txt").exists()
    assert len(history.recent()) == 3


def test_archive_kept_if_extracted_copy_is_gone(demo, fake_trash):
    names = by_name(run(demo)[0])
    (demo / "Downloads" / "notes" / "a.txt").unlink()
    assert not actions.delete([names["notes.zip"]])[0]["ok"]
    assert (demo / "Downloads" / "notes.zip").exists()


def test_merge_removes_protected_copy_and_keeps_original(demo, fake_trash):
    items, groups = run(demo)
    group = next(g for g in groups.values() if len(g["items"]) == 3)
    original, *copies = [items[i] for i in group["items"]]
    assert copies[0].level == "protected"
    assert all(r["ok"] for r in actions.merge(original, copies, group["hash"]))
    assert os.path.exists(original.path) and not any(os.path.exists(c.path) for c in copies)


@pytest.mark.parametrize("victim", [0, 1])
def test_merge_stops_if_content_changed(demo, fake_trash, victim):
    items, groups = run(demo)
    group = next(g for g in groups.values() if len(g["items"]) == 3)
    members = [items[i] for i in group["items"]]
    target = members[victim]
    with open(target.path, "r+b") as handle:
        handle.write(b"X")
    os.utime(target.path, ns=(target.mtime_ns, target.mtime_ns))
    assert not actions.merge(members[0], [members[1]], group["hash"])[0]["ok"]
    assert os.path.exists(members[1].path)


def test_permanent_delete_only_when_trash_is_unavailable(demo, fake_trash, monkeypatch):
    item = by_name(run(demo)[0])["setup.exe"]
    assert not actions.delete([item], permanent=True)[0]["ok"]
    monkeypatch.setattr(actions.platform, "trash_problem", lambda path, size: "No bin")
    assert actions.delete([item])[0]["needs_permanent"] and os.path.exists(item.path)
    assert actions.delete([item], permanent=True)[0]["ok"] and not os.path.exists(item.path)


@pytest.mark.skipif(sys.platform == "win32", reason="Creating links needs extra rights on Windows")
def test_broken_link(demo):
    link = demo / "Downloads" / "gone"
    link.symlink_to(demo / "nowhere")
    item = by_name(run(demo)[0])["gone"]
    assert item.level == "safe"
    assert actions.delete([item])[0]["ok"] and not os.path.lexists(link)


def test_real_trash(demo):
    item = by_name(run(demo)[0])["setup.exe"]
    result = actions.delete([item])[0]
    assert result["ok"], result
    assert result["result"] == "moved to trash" and not os.path.exists(item.path)


def test_undo_from_real_trash(demo):
    names = by_name(run(demo)[0])
    chosen = [names["setup.exe"], names["empty"]]
    results = actions.delete(chosen)
    assert all(r["ok"] for r in results), results
    back = restore.restore([r["log"] for r in results])
    assert all(r["ok"] for r in back), back
    assert (demo / "Downloads" / "setup.exe").read_bytes() == b"installer"
    assert (demo / "Downloads" / "empty").is_dir()
    again = restore.restore([results[0]["log"]])
    assert not again[0]["ok"]


def test_undo_never_overwrites(demo):
    result = actions.delete([by_name(run(demo)[0])["setup.exe"]])[0]
    (demo / "Downloads" / "setup.exe").write_bytes(b"newer file")
    assert not restore.restore([result["log"]])[0]["ok"]
    assert (demo / "Downloads" / "setup.exe").read_bytes() == b"newer file"


def test_undo_reads_old_log_entries(app_data):
    with open(history.log_path(), "w", encoding="ascii") as handle:
        handle.write('{"time": "2026-12-25T18:36:14+05:00", "action": "delete", "path": "x", "size": 1, '
                     '"ok": true, "result": "moved to trash"}\n')
    assert history.recent()[0]["id"] == "line0" and history.recent()[0]["can_restore"]


def test_recycle_bin_record():
    path = "C:\\Users\\me\\a.txt"
    data = struct.pack("<qqqi", 2, 5, 133_000_000_000_000_000, len(path) + 1) + (path + "\0").encode("utf-16-le")
    assert windows.parse_bin_record(data) == (path, 133_000_000_000_000_000 / 1e7 - 11644473600)


def picture(path, size, shift=0):
    image = Image.effect_mandelbrot((600, 400), (-2.0 + shift, -1.2, 1.0 + shift, 1.2), 60)
    image.convert("RGB").resize(size).save(path)


def test_similar_photos(tmp_path):
    root = tmp_path / "Downloads"
    root.mkdir()
    picture(root / "big.png", (600, 400))
    picture(root / "resized.jpg", (300, 200))
    picture(root / "other.png", (600, 400), shift=1.1)
    Image.new("RGB", (300, 200), "white").save(root / "blank.png")
    Image.new("RGB", (330, 220), "white").save(root / "blank2.png")
    (root / "broken.jpg").write_bytes(b"not a picture")
    shutil.copy(root / "big.png", root / "big copy.png")
    items, _ = run(root)
    progress, prints = dict.fromkeys(("checked", "to_check", "unreadable"), 0), {}
    cache = HashCache()
    duplicates.find(items, cache, progress, lambda: False, prints)
    groups, pixels = photos.find_similar(items, prints, cache, progress, lambda: False)
    assert len(groups) == 1
    names = [items[i].name for i in groups[0]["items"]]
    assert len(names) == 2 and names[0] in ("big.png", "big copy.png") and names[1] == "resized.jpg"
    assert pixels[groups[0]["items"][1]] == (300, 200)
    assert photos.find_similar(items, prints, cache, progress, lambda: False)[0] == groups


def test_reminder_is_due_after_a_month(app_data):
    now = time.time()
    store.update_settings(last_scan=now - 29 * 86400)
    assert not reminder.is_due(now)
    store.update_settings(last_scan=now - 31 * 86400, skip=["x"])
    assert reminder.is_due(now) and store.skipped_folders() == ["x"]


@pytest.mark.skipif(sys.platform == "win32", reason="Checked by the installer test on Windows")
def test_reminder_file(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    linux.set_reminder("/opt/app", True)
    assert linux.reminder_enabled()
    linux.set_reminder("/opt/app", False)
    assert not linux.reminder_enabled()
