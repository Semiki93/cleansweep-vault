import pytest

from cleansweep.categories import category, entertainment


@pytest.mark.parametrize("name, folders", [
    ("Show.Name.S01E02.720p.mkv", ["Downloads"]),
    ("show name s1e2.mp4", ["Videos"]),
    ("Some.Film.2019.1080p.BluRay.x264.mp4", ["Downloads"]),
    ("film.mp4", ["Videos", "Some Film (2019) [WEBRip] [YTS]"]),
    ("Some.Film.2019.WEB-DL.srt", ["Downloads"]),
])
def test_films_and_episodes(name, folders):
    assert entertainment(name, folders) == "strong"
    assert category(name, "videos", folders) == "entertainment"


@pytest.mark.parametrize("name, folders", [
    ("Birthday 2023 1080p.mp4", ["Videos"]),
    ("Party 2019 720p.mov", ["Family"]),
])
def test_uncertain_videos_are_only_a_hint(name, folders):
    assert entertainment(name, folders) == "weak"


@pytest.mark.parametrize("folders", [["TV Shows", "Some Show"], ["Some Show", "Season 1"], ["Movies"]])
def test_folders_for_films_and_series(folders):
    assert entertainment("plain name.mp4", folders) == "folder"


@pytest.mark.parametrize("name", [
    "20200120_181059.mp4", "VID_20230101_101010.mp4", "wedding.mov", "class se1.mp4", "Screen Recording 2024.mp4",
    "holiday 1080p.mp4",
])
def test_own_videos_stay_personal(name):
    assert entertainment(name, ["Downloads"]) is None
    assert category(name, "videos", ["Downloads"]) == "personal"


def test_other_categories():
    assert category("setup.exe", "archives", ["Downloads"]) == "installers"
    assert category("tool.AppImage", "archives", ["Downloads"]) == "installers"
    assert category("linuxmint.iso", "archives", ["Downloads"]) == "disk_images"
    assert category("Film.2019.BluRay.pdf", "documents", ["Downloads"]) == "personal"
    assert category("notes.zip", "archives", ["Downloads"]) == "other"
