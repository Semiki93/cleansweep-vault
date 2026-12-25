import os
import re
import shutil
import stat
import struct
import time
import zipfile
import zlib

from . import categories
from .platforms import current as platform

SAFE, REVIEW, PROTECTED = "safe", "review", "protected"

FORMATS = {
    "images": {".jpg", ".jpeg", ".png", ".heic", ".heif", ".raw", ".cr2", ".cr3", ".nef", ".arw", ".dng",
               ".gif", ".webp", ".tif", ".tiff", ".bmp", ".avif", ".jfif", ".orf", ".rw2", ".raf", ".sr2", ".pef",
               ".svg", ".psd", ".xcf", ".ai", ".kra", ".xmp", ".lrcat"},
    "videos": {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".wmv", ".3gp", ".mts",
               ".m2ts", ".mpg", ".mpeg", ".flv", ".vob", ".ogv"},
    "audio": {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".wma"},
    "documents": {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".odt", ".ods", ".odp",
                  ".rtf", ".csv", ".md", ".epub", ".pst", ".ost", ".kdbx", ".kdb", ".pages", ".numbers", ".key",
                  ".docm", ".xlsm", ".pptm", ".tex", ".one", ".accdb", ".mdb", ".vcf", ".ics", ".eml", ".msg", ".mbox"},
    "archives": {".zip", ".rar", ".7z", ".tar", ".gz", ".tgz", ".xz", ".bz2", ".iso", ".img",
                 ".exe", ".msi", ".dmg", ".deb", ".rpm", ".appimage", ".run", ".msix", ".appx", ".pkg"},
}
FORMAT_BY_EXT = {ext: name for name, exts in FORMATS.items() for ext in exts}
INSTALLERS = {".exe", ".msi", ".dmg", ".deb", ".rpm", ".appimage", ".run"}
# The only formats that are ever protected. Everything else can be removed after review.
PROTECTED_FORMATS = {"images": "picture", "videos": "video", "documents": "document"}
TEMP_EXTS = {".tmp", ".temp", ".crdownload", ".part", ".partial"}
CLUTTER_NAMES = {"downloads", "temp", "tmp"}
PERSONAL_WORDS = {
    "photo", "photos", "picture", "pictures", "camera", "dcim", "vacation", "holiday", "family", "wedding",
    "birthday", "memories", "video", "videos", "movies", "music", "document", "documents", "tax", "taxes",
    "project", "projects", "school", "university", "thesis", "medical", "insurance", "finance", "bank",
    "receipts", "invoices", "contracts", "legal", "personal", "backup", "backups",
}
PROJECT_MARKERS = {".git", ".hg", ".svn", "package.json", "pyproject.toml", "cargo.toml", "go.mod",
                   "cmakelists.txt", "makefile", "pom.xml", "build.gradle", "build.gradle.kts",
                   "settings.gradle", "settings.gradle.kts", "project.godot", "composer.json", "pubspec.yaml"}
PROJECT_EXTS = {".sln", ".prproj", ".aep", ".lrcat", ".blend", ".uproject", ".csproj", ".vcxproj",
                ".xcodeproj"}
# Films are often kept in these, so they say nothing about whether a video is your own.
NEUTRAL_WORDS = {"video", "videos", "movies"}
SOFTWARE_WORDS = {"project", "projects", "build", "builds", "src", "sdk"}
# Downloaded parts of programming projects. They are never worth listing.
DEPENDENCY_FOLDERS = {"node_modules", "bower_components", "site-packages", "__pycache__", "venv"}
SYSTEM_FILES = {"desktop.ini", "thumbs.db"}
CAMERA = re.compile(r"^((img|dsc|dscn|dscf|pxl|vid|mvi|gopr|_mg|_dsc|p)[-_]?\d{3,}|\d{8}[-_]\d{6})", re.I)
DAY = 86400


def file_format(ext):
    return FORMAT_BY_EXT.get(ext, "other")


def folder_names(path):
    """Folder names in a path, leaving out the home folder so a user name never counts."""
    home = os.path.normcase(os.path.expanduser("~"))
    normal = os.path.normcase(path)
    if normal == home or normal.startswith(home.rstrip(os.sep) + os.sep):
        path = path[len(home):]
    else:
        path = os.path.splitdrive(path)[1]
    return [part for part in path.split(os.sep) if part]


def is_downloads(path):
    return (os.path.basename(path).lower() == "downloads"
            or os.path.normcase(path) == os.path.normcase(platform.downloads_dir()))


def is_app_folder(names):
    lower = [name.lower() for name in names]
    if any(re.match(r"unins\w*\.exe$", name) for name in lower):
        return True
    if any(name.endswith(".exe") for name in lower) and any(name.endswith(".dll") for name in lower):
        return True
    if any(name.endswith(".sys") for name in lower):
        return True
    if any(name.endswith(".inf") for name in lower) and any(name.endswith(".cat") for name in lower):
        return True
    return any(re.search(r"\.so(\.\d+)*$", name) for name in lower)


def is_project(names):
    return any(n.lower() in PROJECT_MARKERS or os.path.splitext(n)[1].lower() in PROJECT_EXTS for n in names)


class Folder:
    """Everything the rules need to know about the folder a file sits in."""

    def __init__(self, path, names, downloads, in_project):
        self.path = path
        self.downloads = downloads
        self.has_dll = any(n.lower().endswith(".dll") for n in names)
        parts = self.parts = folder_names(path)
        self.clutter = downloads or any(p.lower() in CLUTTER_NAMES for p in parts)
        self.software = in_project or any(
            SOFTWARE_WORDS.intersection(re.split(r"[\W_]+", p.lower())) for p in parts)
        self.in_project = in_project
        self.reason = None
        if in_project:
            self.reason = "Part of a project folder"
        else:
            for part in parts:
                words = re.split(r"[\W_]+", part.lower())
                if re.fullmatch(r"(19|20)\d\d([-_. ].*)?", part) or PERSONAL_WORDS.intersection(words):
                    self.reason = f"Inside the personal folder “{part}”"
                    break
        camera = sum(1 for n in names if CAMERA.match(n) and self._is_media(n))
        self.camera = camera >= 3 and camera * 2 >= len(names)

    def needs(self, item):
        """True if a project or program probably relies on this exact copy."""
        return self.software or (item.format == "other" and not self.clutter)

    def is_own(self, name):
        """True if the folder or name marks a video as the user's own, whatever else it is called."""
        words = {word for part in self.parts for word in re.split(r"[\W_]+", part.lower())}
        return self.software or bool(CAMERA.match(name)) or bool(words & (PERSONAL_WORDS - NEUTRAL_WORDS))

    @staticmethod
    def _is_media(name):
        return file_format(os.path.splitext(name)[1].lower()) in ("images", "videos")

    def protects(self, name):
        if self.reason:
            return self.reason
        if self.camera and (not self.downloads or CAMERA.match(name)):
            return "Part of a camera photo series"
        return None


def classify(item, folder, now=None):
    now = now or time.time()
    film = categories.entertainment(item.name, folder.parts)
    if not item.online_only and not folder.software and not CAMERA.match(item.name):
        if film == "strong":
            return REVIEW, "Named like a film or series episode"
        if film == "folder" and not folder.is_own(item.name):
            return REVIEW, "In a folder for films or series"
    reason = folder.protects(item.name)
    if item.format in PROTECTED_FORMATS and (reason or not folder.clutter):
        return PROTECTED, reason or f"Personal {PROTECTED_FORMATS[item.format]}"
    level, why = _judge(item, folder, film, now)
    if reason and level == SAFE:
        # Removable, but never part of the one-click safe list while it sits among personal files.
        return REVIEW, f"{why}. {reason}"
    return level, why


def _judge(item, folder, film, now):
    if item.online_only:
        return REVIEW, "Stored online only; removing it frees no space here"
    if item.kind == "link":
        if platform.is_mount_parent(os.path.dirname(item.target)) or item.target.startswith(("/media", "/mnt", "/run")):
            return REVIEW, "Shortcut to a drive that may be disconnected"
        return SAFE, "Shortcut to something that no longer exists"
    age = (now - item.mtime_ns / 1e9) / DAY
    old = f", untouched for {int(age)} days" if age > 180 else ""
    if film:
        return REVIEW, f"May be a film or series episode{old}"
    if item.ext in categories.DISK_IMAGE_EXTS:
        return REVIEW, f"Disk image; check you can get it again before removing it{old}"
    if item.format in ("images", "videos", "audio", "documents"):
        return REVIEW, f"Personal {item.format.removesuffix('s')} outside an organised folder{old}"
    if item.ext in TEMP_EXTS:
        if folder.clutter and age > 1:
            return SAFE, "Leftover temporary file"
        return REVIEW, "Temporary file that may still be in use"
    if item.ext in INSTALLERS:
        if not folder.downloads:
            return REVIEW, "Program or installer outside Downloads"
        if folder.has_dll or (os.name != "nt" and item.mode & stat.S_IXUSR):
            return REVIEW, "May be a program you run from Downloads"
        return SAFE, f"Installer in Downloads{old}"
    if item.ext == ".zip":
        if archive_is_extracted(item.path):
            return SAFE, "Archive already extracted next to it"
        return REVIEW, "Archive with no complete extracted copy found"
    if item.format == "archives":
        return REVIEW, f"Archive or disk image that may hold the only copy{old}"
    if item.ext == ".lnk" and shortcut_is_broken(item.path):
        return SAFE, "Shortcut to something that no longer exists"
    if item.ext == ".desktop" and not desktop_entry_works(item.path):
        return REVIEW, "Shortcut to a program that was not found"
    return REVIEW, f"Unrecognised file{old}"


def archive_is_extracted(path):
    """True only if every file in the zip exists nearby with the same size and checksum."""
    folder = os.path.dirname(path)
    try:
        with zipfile.ZipFile(path) as archive:
            members = [m for m in archive.infolist() if not m.is_dir()]
        if not members:
            return False
        for base in (os.path.join(folder, os.path.splitext(os.path.basename(path))[0]), folder):
            if all(_member_matches(base, member) for member in members):
                return True
    except (OSError, ValueError, NotImplementedError, RuntimeError, zipfile.BadZipFile):
        pass
    return False


def _member_matches(base, member):
    parts = member.filename.split("/")
    if ".." in parts or member.filename.startswith("/") or ":" in member.filename:
        return False
    path = os.path.join(base, *parts)
    try:
        info = os.lstat(path)
        if not stat.S_ISREG(info.st_mode) or info.st_size != member.file_size or is_online_only(info):
            return False
        checksum = 0
        with open(path, "rb") as handle:
            while block := handle.read(1 << 20):
                checksum = zlib.crc32(block, checksum)
        return checksum == member.CRC
    except OSError:
        return False


def is_system_file(name, info):
    return (name.lower() in SYSTEM_FILES or name.lower().startswith("ntuser")
            or bool(getattr(info, "st_file_attributes", 0) & 0x4))


def is_online_only(info):
    # OFFLINE, RECALL_ON_OPEN, RECALL_ON_DATA_ACCESS: reading these files would download them.
    return bool(getattr(info, "st_file_attributes", 0) & (0x1000 | 0x40000 | 0x400000))


def shortcut_is_broken(path):
    """Read the local target of a Windows .lnk file. Anything unclear counts as working."""
    if os.name != "nt":
        return False
    try:
        with open(path, "rb") as handle:
            data = handle.read(1 << 16)
        if struct.unpack_from("<I", data)[0] != 0x4C:
            return False
        flags = struct.unpack_from("<I", data, 0x14)[0]
        if not flags & 2:
            return False
        offset = 0x4C
        if flags & 1:
            offset += 2 + struct.unpack_from("<H", data, offset)[0]
        info_flags = struct.unpack_from("<I", data, offset + 8)[0]
        if not info_flags & 1 or info_flags & 2:
            return False
        header = struct.unpack_from("<I", data, offset + 4)[0]
        if header >= 0x24:
            start = offset + struct.unpack_from("<I", data, offset + 0x1C)[0]
            end = start
            while data[end:end + 2] != b"\0\0":
                if end >= len(data):
                    return False
                end += 2
            target = data[start:end].decode("utf-16-le")
        else:
            start = offset + struct.unpack_from("<I", data, offset + 0x10)[0]
            target = data[start:data.index(b"\0", start)].decode("mbcs")
        drive = os.path.splitdrive(target)[0]
        return (len(drive) == 2 and "?" not in target
                and os.path.isdir(drive + "\\") and not os.path.lexists(target))
    except (OSError, ValueError, struct.error):
        return False


def desktop_entry_works(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if line.startswith("Exec="):
                    command = line[5:].strip().split(" ")[0].strip('"')
                    return bool(shutil.which(command))
    except OSError:
        pass
    return True
