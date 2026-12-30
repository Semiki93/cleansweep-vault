import ntpath
import os
import shutil
import struct

ROOT_BLOCKED = {
    "windows", "windows.old", "program files", "program files (x86)", "programdata",
    "recovery", "boot", "perflogs", "msocache", "$windows.~bt", "$windows.~ws", "$winreagent", "esd",
    "documents and settings", "amd", "nvidia", "intel", "drivers", "swsetup",
}
SYSTEM_PROFILES = {"default", "default user", "all users", "defaultuser0", "wdagutilityaccount"}
ANY_BLOCKED = {
    "appdata", "windowsapps", "steamapps", "steamlibrary", "xboxgames", "epic games", "riot games",
    "$recycle.bin", "system volume information",
}
ENV_BLOCKED = ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData", "APPDATA", "LOCALAPPDATA")
DRIVE_FIXED = 3
TRASH_NAME = "Recycle Bin"
# The Recycle Bin needs a little space for its own record of each file.
MIN_FREE = 256 * 1024
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def is_blocked(path):
    drive, tail = ntpath.splitdrive(ntpath.normpath(path))
    if not drive or drive.startswith(("\\\\?\\", "\\\\.\\")):
        return "Unsupported location"
    parts = [p.rstrip(". ").lower() or p for p in tail.split("\\") if p]
    if parts and parts[0] in ROOT_BLOCKED:
        return "System or application folder"
    if len(parts) > 1 and parts[0] == "users" and parts[1] in SYSTEM_PROFILES:
        return "Windows system profile"
    for part in parts:
        if part in ANY_BLOCKED:
            return "System or application folder"
        if part.startswith("."):
            return "Hidden settings folder"
    normal = ntpath.normcase(ntpath.normpath(path))
    for name in ENV_BLOCKED:
        value = os.environ.get(name)
        if value:
            base = ntpath.normcase(ntpath.normpath(value))
            if normal == base or normal.startswith(base + "\\"):
                return "System or application folder"
    return None


def is_hidden(folder):
    """Check a path or a scandir entry, which already knows its attributes, so scanning costs no extra disk call.

    Only Hidden counts. Windows also puts ReadOnly or System on ordinary folders that have a custom icon or name.
    """
    try:
        info = folder.stat(follow_symlinks=False) if isinstance(folder, os.DirEntry) else os.lstat(folder)
    except OSError:
        return None
    return "Hidden settings folder" if getattr(info, "st_file_attributes", 0) & 0x2 else None


def downloads_dir():
    import winreg

    try:
        key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
            value, _ = winreg.QueryValueEx(handle, "{374DE290-123F-4565-9164-39C4925E467B}")
        return os.path.expandvars(value)
    except OSError:
        return os.path.join(os.path.expanduser("~"), "Downloads")


def data_dir():
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "CleanSweep")


def drives():
    import ctypes

    found = []
    for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        root = f"{letter}:\\"
        if ctypes.windll.kernel32.GetDriveTypeW(root) in (2, 3, 4) and os.path.isdir(root):
            found.append(root)
    return found


def is_mount_parent(path):
    return False


def _bin_settings(root):
    import ctypes
    import winreg

    guid = ctypes.create_unicode_buffer(64)
    if not ctypes.windll.kernel32.GetVolumeNameForVolumeMountPointW(root, guid, 64):
        return None, None
    volume = guid.value[guid.value.find("{"):guid.value.find("}") + 1]
    key = rf"Software\Microsoft\Windows\CurrentVersion\Explorer\BitBucket\Volume\{volume}"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
            return (winreg.QueryValueEx(handle, "NukeOnDelete")[0],
                    winreg.QueryValueEx(handle, "MaxCapacity")[0] * 1024 * 1024)
    except OSError:
        return None, None


def _bin_disabled_by_policy():
    import winreg

    key = r"Software\Microsoft\Windows\CurrentVersion\Policies\Explorer"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, key) as handle:
                if winreg.QueryValueEx(handle, "NoRecycleFiles")[0]:
                    return True
        except OSError:
            pass
    return False


def trash_problem(path, size):
    """Windows silently deletes for good when an item cannot be recycled, so check first."""
    import ctypes

    buffer = ctypes.create_unicode_buffer(1024)
    if not ctypes.windll.kernel32.GetVolumePathNameW(path, buffer, 1024):
        return "The Recycle Bin could not be checked for this drive"
    root = buffer.value
    if ctypes.windll.kernel32.GetDriveTypeW(root) != DRIVE_FIXED:
        return "This drive has no Recycle Bin"
    if _bin_disabled_by_policy():
        return "The Recycle Bin is turned off"
    disabled, capacity = _bin_settings(root)
    if disabled:
        return "The Recycle Bin is turned off for this drive"
    if capacity is None:
        capacity = shutil.disk_usage(root).total // 20
    if size >= capacity:
        return "This file is too large for the Recycle Bin"
    try:
        if shutil.disk_usage(root).free < MIN_FREE:
            return "This drive is too full to use the Recycle Bin safely"
    except OSError:
        return "The Recycle Bin could not be checked for this drive"
    return None


def parse_bin_record(data):
    """Read the original path and deletion time from a Recycle Bin $I file."""
    version, _, filetime = struct.unpack_from("<qqq", data)
    if version == 2:
        length = struct.unpack_from("<i", data, 24)[0]
        raw = data[28:28 + length * 2]
    elif version == 1:
        raw = data[24:24 + 520]
    else:
        raise ValueError("Unknown Recycle Bin format")
    path = raw.decode("utf-16-le", "surrogatepass").split("\0")[0]
    return path.removeprefix("\\\\?\\"), filetime / 1e7 - 11644473600


def trash_index(paths):
    index = {}
    for root in {os.path.splitdrive(path)[0] + "\\" for path in paths}:
        try:
            owners = [entry.path for entry in os.scandir(os.path.join(root, "$Recycle.Bin"))]
        except OSError:
            continue
        for owner in owners:
            try:
                names = [name for name in os.listdir(owner) if name.upper().startswith("$I")]
            except OSError:
                continue
            for name in names:
                info = os.path.join(owner, name)
                try:
                    with open(info, "rb") as handle:
                        path, when = parse_bin_record(handle.read(1 << 17))
                except (OSError, ValueError, struct.error):
                    continue
                index.setdefault(os.path.normcase(path), []).append(
                    (when, os.path.join(owner, "$R" + name[2:]), info))
    return index


def reminder_enabled():
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as handle:
            winreg.QueryValueEx(handle, "CleanSweepVault")
        return True
    except OSError:
        return False


def set_reminder(program, on):
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as handle:
        if on:
            winreg.SetValueEx(handle, "CleanSweepVault", 0, winreg.REG_SZ, f'"{program}" --remind')
        elif reminder_enabled():
            winreg.DeleteValue(handle, "CleanSweepVault")


def ask(message):
    import ctypes

    # Yes and No buttons, a question icon, in front of other windows. 6 means Yes.
    return ctypes.windll.user32.MessageBoxW(None, message, "CleanSweep Vault", 0x4 | 0x20 | 0x10000) == 6
