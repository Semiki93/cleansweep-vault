import os
import sys

import pytest

from cleansweep import actions, duplicates, history, scanner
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
        "IMG_001.JPG": "protected", "sunset.jpg": "protected", "tool.tmp": "protected",
    }
    assert {name: names[name].level for name in expected} == expected
    assert all(names[name].reason for name in expected)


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
