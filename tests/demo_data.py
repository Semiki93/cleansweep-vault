"""Builds the demo folders used by the tests. Run directly to create a large set for timing."""
import os
import pathlib
import sys
import time
import zipfile

OLD = time.time() - 400 * 86400


def put(path, data=b"demo", old=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    if old:
        os.utime(path, (OLD, OLD))
    return path


def build(root):
    root = pathlib.Path(root)
    down = root / "Downloads"
    put(down / "setup.exe", b"installer")
    put(down / "driver.deb", b"package")
    put(down / "movie.part", b"partial")
    put(down / "tax-form.pdf", b"old tax form")
    put(down / "beach.jpg", b"loose photo")
    put(down / "mystery.zip", b"not really a zip")
    put(down / "notes" / "a.txt", b"extracted text")
    with zipfile.ZipFile(down / "notes.zip", "w") as archive:
        archive.write(down / "notes" / "a.txt", "a.txt")
    (down / "empty").mkdir()

    for number in range(1, 5):
        put(root / "trip" / f"IMG_00{number}.JPG", b"camera" * number)
    put(root / "Photos" / "2023" / "Vacation" / "sunset.jpg", b"sunset" * 50000)
    put(down / "sunset (1).jpg", b"sunset" * 50000)
    put(root / "Family" / "sunset copy.jpg", b"sunset" * 50000)

    put(down / "report.pdf", b"first version ")
    put(down / "report (1).pdf", b"second version")
    put(root / "code" / "src" / "one" / "helper.js", b"shared helper")
    put(root / "code" / "src" / "two" / "helper.js", b"shared helper")
    put(root / "code" / "node_modules" / "thing" / "license.txt", b"license")
    put(root / "Chipset" / "driver.inf", b"driver")
    put(root / "Chipset" / "driver.cat", b"signature")

    put(root / "Games" / "Foo" / "foo.exe", b"game")
    put(root / "Games" / "Foo" / "engine.dll", b"library")
    put(root / "Games" / "Foo" / "save.zip", b"save")
    put(root / "AppData" / "secret.tmp", b"settings")
    put(root / ".config" / "settings.tmp", b"settings")
    put(root / "code" / "package.json", b"{}")
    put(root / "code" / "src" / "tool.tmp", b"source")
    return root


def build_large(root, total=100_000):
    root = pathlib.Path(root)
    for number in range(total):
        folder = root / f"set{number // 500}"
        if number % 500 == 0:
            folder.mkdir(parents=True, exist_ok=True)
        content = number // 2 if number % 10 < 2 else number
        (folder / f"item{number}.dat").write_bytes(f"{content}".encode() * 200)


if __name__ == "__main__":
    build_large(sys.argv[1])
