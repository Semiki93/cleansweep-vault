import os
import sys
from types import SimpleNamespace

import pytest

from cleansweep import actions, scanner, server
from cleansweep.platforms import linux, windows

READONLY, HIDDEN, SYSTEM = 0x1, 0x2, 0x4
REASON = "Hidden settings folder"
windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Only Windows has these attributes")


def mark(path, bits):
    import ctypes

    assert ctypes.windll.kernel32.SetFileAttributesW(str(path), os.lstat(path).st_file_attributes | bits)
    assert os.lstat(path).st_file_attributes & bits == bits


def scan(root):
    progress = dict.fromkeys(("files", "bytes", "skipped", "unreadable"), 0)
    items = scanner.scan(scanner.resolve_roots([str(root)]), progress, lambda: False)
    return {item.name for item in items.values()}, progress


@pytest.fixture
def tree(tmp_path):
    root = tmp_path / "tree"
    for folder in ("open", "secret", "secret/inner"):
        (root / folder).mkdir(parents=True)
        (root / folder / f"{os.path.basename(folder)}.bin").write_bytes(b"demo")
    (root / "secret" / "nothing").mkdir()
    return type(root)(os.path.realpath(root))


def check_locked(tree):
    """The folder named secret is hidden, and nothing else is."""
    names, progress = scan(tree)
    assert names == {"open.bin"}
    assert progress["skipped"] == 1 and progress["unreadable"] == 0

    shown = server.browse(str(tree))
    assert shown["locked"] is None
    assert {f["name"]: f["locked"] for f in shown["folders"]} == {"open": None, "secret": REASON}
    inside = server.browse(str(tree / "secret"))
    assert inside["locked"] == REASON
    assert {f["name"]: f["locked"] for f in inside["folders"]} == {"inner": REASON, "nothing": REASON}

    for folder in ("secret", "secret/inner"):
        with pytest.raises(ValueError, match=REASON):
            scanner.resolve_roots([str(tree / folder)])
    assert scanner.resolve_roots([str(tree / "open")]) == [str(tree / "open")]


def test_hidden_folders_are_locked_but_the_drive_root_is_not(tree, monkeypatch):
    def is_hidden(folder):
        path = os.fspath(folder)
        return REASON if os.path.basename(path) == "secret" or os.path.dirname(path) == path else None

    monkeypatch.setattr(scanner.platform, "is_hidden", is_hidden)
    check_locked(tree)
    assert scanner.hidden_above(os.path.abspath(os.sep)) is None


def test_folders_hidden_after_the_scan_are_left_alone(tree, fake_trash, monkeypatch):
    progress = dict.fromkeys(("files", "bytes", "skipped", "unreadable"), 0)
    items = scanner.scan([str(tree)], progress, lambda: False).values()
    chosen = [i for i in items if i.name in ("inner.bin", "nothing")]
    assert len(chosen) == 2
    monkeypatch.setattr(scanner.platform, "is_hidden",
                        lambda folder: REASON if os.path.basename(folder) in ("inner", "nothing") else None)
    results = actions.delete(chosen)
    assert [r["result"] for r in results] == ["Location is locked"] * 2
    assert not fake_trash and all(os.path.exists(i.path) for i in chosen)


@pytest.mark.parametrize("bits, locked", [
    (0x10, False), (0x10 | READONLY, False), (0x10 | SYSTEM, False), (0x10 | READONLY | SYSTEM, False),
    (0x10 | HIDDEN, True), (0x10 | HIDDEN | SYSTEM, True),
])
def test_only_the_hidden_attribute_counts(monkeypatch, bits, locked):
    info = SimpleNamespace(st_file_attributes=bits)
    monkeypatch.setattr(windows, "os", SimpleNamespace(DirEntry=os.DirEntry, lstat=lambda path: info))
    assert windows.is_hidden(r"C:\Users\me\Stuff") == (REASON if locked else None)


def test_folders_that_cannot_be_read_do_not_stop_the_check(monkeypatch):
    def refuse(path):
        raise PermissionError(path)

    monkeypatch.setattr(windows, "os", SimpleNamespace(DirEntry=os.DirEntry, lstat=refuse))
    assert windows.is_hidden(r"C:\Users\me\Stuff") is None


def test_nothing_changes_on_linux(tmp_path):
    assert linux.is_hidden(str(tmp_path)) is None


@windows_only
@pytest.mark.parametrize("bits", [HIDDEN, HIDDEN | SYSTEM])
def test_folders_marked_hidden_are_locked(tree, bits):
    mark(tree / "secret", bits)
    check_locked(tree)


@windows_only
def test_readonly_and_system_folders_stay_open(tree):
    mark(tree / "open", READONLY)
    mark(tree / "secret", SYSTEM)
    names, progress = scan(tree)
    assert names == {"open.bin", "secret.bin", "inner.bin", "nothing"} and progress["skipped"] == 0
    assert not any(f["locked"] for f in server.browse(str(tree))["folders"])
    assert scanner.resolve_roots([str(tree / "secret")])


@windows_only
def test_hidden_files_are_still_listed(tree):
    mark(tree / "open" / "open.bin", HIDDEN)
    assert "open.bin" in scan(tree)[0]


@windows_only
def test_real_drive_root_can_be_chosen():
    root = os.environ["SystemDrive"] + "\\"
    assert scanner.resolve_roots([root]) == [root]
    assert server.browse(root)["locked"] is None
