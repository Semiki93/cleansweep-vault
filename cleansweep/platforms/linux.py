import configparser
import datetime
import os
import posixpath
import re
import shutil
import subprocess
from urllib.parse import unquote

BLOCKED = (
    "/usr", "/etc", "/bin", "/sbin", "/boot", "/var", "/opt", "/proc", "/sys",
    "/dev", "/run", "/snap", "/root", "/srv", "/lost+found",
)
TRASH_NAME = "Trash"
MOUNT_PARENTS = ("/media", "/mnt", "/run/media")
ANY_BLOCKED = {"steamapps", "steamlibrary", "lost+found", "$recycle.bin", "system volume information"}
# Windows folders on dual-boot drives mounted under Linux.
WINDOWS_ROOTS = {"windows", "program files", "program files (x86)", "programdata", "appdata", "windowsapps"}


def _inside(path, base):
    return path == base or path.startswith(base + "/")


def is_blocked(path):
    path = posixpath.normpath(path)
    if not path.startswith("/"):
        return "Unsupported location"
    if not _inside(path, "/run/media"):
        if any(_inside(path, base) for base in BLOCKED) or re.match(r"/lib[^/]*(/|$)", path):
            return "System or application folder"
    parts = [p for p in path.split("/") if p]
    on_mount = any(_inside(path, base) for base in MOUNT_PARENTS)
    for part in parts:
        if part.startswith("."):
            return "Hidden settings folder"
        lower = part.lower()
        if lower in ANY_BLOCKED or (on_mount and lower in WINDOWS_ROOTS):
            return "System or application folder"
    return None


def is_hidden(folder):
    return None  # Hidden folders start with a dot here, which is_blocked covers.


def downloads_dir():
    home = os.path.expanduser("~")
    try:
        found = subprocess.run(["xdg-user-dir", "DOWNLOAD"], capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        found = ""
    if found and os.path.normpath(found) != os.path.normpath(home):
        return found
    return os.path.join(home, "Downloads")


def data_dir():
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "cleansweep")


def drives():
    found = []
    try:
        with open("/proc/mounts", encoding="utf-8", errors="surrogateescape") as handle:
            for line in handle:
                mount = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), line.split()[1])
                if any(mount.startswith(base + "/") for base in MOUNT_PARENTS):
                    found.append(mount)
    except OSError:
        pass
    return sorted(set(found))


def is_mount_parent(path):
    path = posixpath.normpath(path)
    return path in MOUNT_PARENTS or posixpath.dirname(path) in MOUNT_PARENTS


def trash_problem(path, size):
    return None


def _mount_of(path):
    while not os.path.ismount(path):
        path = os.path.dirname(path)
    return path


def trash_index(paths):
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    folders = {(os.path.join(base, "Trash"), "/")}
    user = os.getuid()
    for mount in {_mount_of(path) for path in paths}:
        folders.add((os.path.join(mount, ".Trash", str(user)), mount))
        folders.add((os.path.join(mount, f".Trash-{user}"), mount))
    index = {}
    for folder, mount in folders:
        try:
            names = os.listdir(os.path.join(folder, "info"))
        except OSError:
            continue
        for name in names:
            info = os.path.join(folder, "info", name)
            parser = configparser.ConfigParser(interpolation=None, strict=False)
            try:
                with open(info, encoding="utf-8", errors="surrogateescape") as handle:
                    parser.read_file(handle)
                path = unquote(parser["Trash Info"]["Path"], errors="surrogateescape")
                when = datetime.datetime.fromisoformat(parser["Trash Info"]["DeletionDate"]).timestamp()
            except (OSError, ValueError, KeyError, configparser.Error):
                continue
            data = os.path.join(folder, "files", name.removesuffix(".trashinfo"))
            index.setdefault(posixpath.normpath(os.path.join(mount, path)), []).append((when, data, info))
    return index


def _autostart_file():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "autostart", "cleansweep-vault.desktop")


def reminder_enabled():
    return os.path.exists(_autostart_file())


def set_reminder(program, on):
    path = _autostart_file()
    if on:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            # TryExec makes the desktop ignore this file once the app is uninstalled.
            handle.write("[Desktop Entry]\nType=Application\nName=CleanSweep Vault reminder\n"
                         f'TryExec={program}\nExec="{program}" --remind\nTerminal=false\n')
    elif os.path.exists(path):
        os.unlink(path)


def ask(message):
    if shutil.which("zenity"):
        return subprocess.run(["zenity", "--question", "--title=CleanSweep Vault", f"--text={message}"],
                              check=False).returncode == 0
    if shutil.which("notify-send"):
        subprocess.run(["notify-send", "CleanSweep Vault", message], check=False)
    return False
