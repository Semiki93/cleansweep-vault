import os
import posixpath
import re
import subprocess

BLOCKED = (
    "/usr", "/etc", "/bin", "/sbin", "/boot", "/var", "/opt", "/proc", "/sys",
    "/dev", "/run", "/snap", "/root", "/srv", "/lost+found",
)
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
