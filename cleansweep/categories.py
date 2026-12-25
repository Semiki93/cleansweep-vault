"""Tells personal files apart from films, series, installers and disk images."""
import os
import re

PERSONAL, ENTERTAINMENT, INSTALLER, DISK_IMAGE, OTHER = "personal", "entertainment", "installers", "disk_images", "other"

VIDEO_EXTS = {".mp4", ".mkv", ".avi", ".m4v", ".mov", ".wmv", ".webm"}
SUBTITLE_EXTS = {".srt", ".sub", ".ass", ".ssa", ".vtt", ".idx", ".nfo"}
INSTALLER_EXTS = {".exe", ".msi", ".msix", ".appx", ".dmg", ".pkg", ".deb", ".rpm", ".appimage", ".run"}
DISK_IMAGE_EXTS = {".iso", ".img"}
PERSONAL_FORMATS = {"images", "videos", "audio", "documents"}

EPISODE = re.compile(r"(?<![a-z0-9])s\d{1,2}[ ._-]?e\d{1,3}(?!\d)", re.I)
# Names of video sources and encodings. People do not give these to their own recordings.
RELEASE = re.compile(
    r"(?<![a-z0-9])(blu-?ray|b[rd]rip|web-?rip|web-?dl|hd-?rip|dvd-?rip|hdtv|hdcam|remux|[xh][ .]?26[45]|hevc|xvid|"
    r"yify|yts|rarbg|10bit)(?![a-z0-9])", re.I)
YEAR_AND_QUALITY = re.compile(r"(?<!\d)(19|20)\d\d(?!\d).*(?<!\d)(480|720|1080|2160)p", re.I)
SEASON_FOLDER = re.compile(r"^(season|series)[ ._-]?\d{1,2}$", re.I)
ENTERTAINMENT_FOLDERS = {"movies", "films", "tv shows", "tv series", "series", "anime"}


def entertainment(name, folders):
    """Return "strong", "folder", "weak" or None for a video or subtitle file.

    Strong means the name follows film or episode naming, and folder that it is kept in a folder for them.
    Weak is only a hint, so a weak match must never lose its protection.
    """
    ext = os.path.splitext(name)[1].lower()
    if ext not in VIDEO_EXTS and ext not in SUBTITLE_EXTS:
        return None
    # A film's own folder often carries the full title while the file inside has a short name.
    for text in (name, *folders[-1:]):
        if EPISODE.search(text) or RELEASE.search(text):
            return "strong"
    if any(SEASON_FOLDER.match(f) or f.lower() in ENTERTAINMENT_FOLDERS for f in folders):
        return "folder"
    if YEAR_AND_QUALITY.search(name):
        return "weak"
    return None


def category(name, file_format, folders):
    ext = os.path.splitext(name)[1].lower()
    if ext in INSTALLER_EXTS:
        return INSTALLER
    if ext in DISK_IMAGE_EXTS:
        return DISK_IMAGE
    if entertainment(name, folders):
        return ENTERTAINMENT
    return PERSONAL if file_format in PERSONAL_FORMATS else OTHER
