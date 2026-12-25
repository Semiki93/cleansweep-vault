"""Builds the demo folders used by the tests. Run directly to create a large set for timing."""
import base64
import os
import pathlib
import sys
import time
import zipfile

# The same small drawing saved at two sizes, so building the demo needs no image library.
PHOTO_LARGE = base64.b64decode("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"
    "e78YUOj9Ynv/etXf/dJ6vxq9X03Q6v1q9351er+6vV890O/94apfy96vVe+XAda9X2bv16b3a9uz/CbaZ2T7N9X+Tbd/59u/GVBo"
    "/1lVf/e70f7dBK3273b7d6f9u9v+3QP99h8O+71s/161fxtg3f5ttn9v2r+3bUuYaJ6RzTDVDNPNcL4ZZkCh+eeG/U242TxrNcPt"
    "ZrjTDHeb4R7oN8OD5h+oCuvN8LIZXjXDBlg3w2YzvGmGt03LNVE/I+vXVP2arl/n69fM2Z9e9TfXzfpZq37drl936tfd+nUP9OvX"
    "g/r1sH49qv+TSdfz+vWifq3Xr5f161X92gDr+rVZv97Ur7d1yw1ROyNrN1Tthq7d5Gs3zNlfEXbTrJ21ajft2k2ndtOt3fRAv3Yz"
    "qN0Mazej2s347P9Iuvmp3czBonaj126WtZtV7cYA69qNWbvZ1G62NUuUkM9IOUrJUVqO5uUoc/ZXhEWb8llLjrblaEeOduVoD/Tl"
    "6ECODuXoSI6OwbscncjRDzn6KUen4EuOzuTotxz9kaNzsJCjuhxdytGVHDXAWo6acnQjR7eyJUZIZ6QUo6QYLcXyUow5+yvCYk3p"
    "rCXF2lKsI8W6UqwH+lJsIMWGUmwkxcbgXYpNpNiHFPuUYlPwJcVmUuxbiv1IsTlYSDFdii2l2EqKGWAtxUwptpFiW8lyS1TOyMot"
    "VbmlK7f5yi1z9leE3TYrZ63Kbbty26ncdiu3PdCv3A4qt8PK7ahyOwbvldtJ5fajcvtZuZ2Cr8rtrHL7Xbn9qdzOwaJyq1dul5Xb"
    "VeXWAOvKrVm53VRutxXLHSGekeIdJd7R4l1evGPO/oqwu6Z41hLv2uJdR7zrinc90BfvBuLdULwbiXdj8C7eTcS7D/HuU7ybgi/x"
    "bibefYt3P+LdHCzEO128W4p3K/HOAGvxzhTvNuLdVrTcE6UzsnRPle7p0n2+dM+AQunPrbpvlO6boFW6b5fuO6X7bum+B/ql+0Hp"
    "fli6H5Xux+C9dD8p3X+U7j9L91PwVbqfle6/S/c/pfs5WJTu9dL9snS/Kt0bYF26N0v3m9L9tmRBieIZWUSpIkoX0XwRZUChiLLF"
    "PzEMbRTRJmgV0XYR7RTRbhHtgX4RHRTRYREdFdExeC+ikyL6UUQ/i+gUfBXRWRH9LqI/RXQOFkVUL6LLIroqogZYF1GziG6K6LZo"
    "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")
PHOTO_SMALL = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAACQAAAAYCAIAAAAd2sgZAAAGnUlEQVR42o3WscqzSgLG8VzO1lvvlQgWFhYDQQKmGAgSMMWAiKDF"
    "hGFicAgTBmNwCIoYgiEYgiFMEBsbr+RUew4Lh4+z8PLBv/81T/HMNDxp20kjk0YnbTdp+0lLJo1N2mHS+KQdJ01MWjppp0k7T1o+"
    "aXLSLpNWTFo5adWk1ZN2nbTbpDWTdp+0x6S1k/actNekdZP2nrTPpKlJ+05aP810POrbUSejTkd9N+r7UU9GnY36YdT5qB9HXYx6"
    "OuqnUT+Pej7qctQvo16Mejnq1ajXo34d9duoN6N+H/XHqLej/hz116h3o/4e9c+oq1H/jno/zgw8GNvBIINBB2M3GPvBSAaDDcZh"
    "MPhgHAdDDEY6GKfBOA9GPhhyMC6DUQxGORjVYNSDcR2M22A0g3EfjMdgtIPxHIzXYHSD8R6Mz2CowfgORj/MTKzMrTKJMqkyd8rc"
    "KzNRJlPmQZlcmUdlCmWmyjwp86zMXJlSmRdlFsoslVkps1bmVZk3ZTbqj+4/v2Z2ynwr86NMpcyvMns1A7gD2w6QDtAO7Dqw70DS"
    "AdaBQwd4B44dEB1IO3DqwLkDeQdkBy4dKDpQdqDqQN2Ba/cP5tfApwOqA98O9N1sjtv5tp2Tdk7b+a6d79t50s5ZOz+0/4L//rv5"
    "qZ2f23nezmU7v7Tzop2X7bxq53U7v7Y/YPNPO1ft/NvO+3a2wM1i2yxIs6DNYtcs9s0iaX5l/tFCNotLsyiaRdksqmZRNz9I/2uh"
    "msW3WfTNbInr5bZeknpJ6+Wu/oH5u+WlXhb1sqyXVb2s6+W1/kFafuqlqpffetnXM4gLuC0gKSAt4K74HezPYFHAsoBVAesCXosf"
    "MPgpoCrgt4B9MVvhfLXNVyRf0fw3pT9bFfmqzFdVvqrz1TVf3fJVk/+DWXX56p2vPvlK5atvvurz2Rqn6226Jumapr+PrYt0Xabr"
    "Kl3X6fqarm/puknX93T9SNdtun6m61e67tL1O11/0rVK19903aezDeabLd8QvqH897FNwTcl31R8U/PNlW9ufNPwzZ1vHnzT8s2T"
    "b1580/HNm28+fKP45ss3PZ8hnKBtgkiCaIJ2yW9iqEhQmaAqQXWCrgm6JahJ0D1BjwS1CXom6JWgLkHvBH0SpBL0TVCfzDxMvS31"
    "CPUo9XbU29OfGU9S70K9gnol9Srq1dS7Uu9GvYZ6d+o9qNdS70m9F/U66r2p96Geot6Xej2dBRgHWxwQHFAc7HCwx0GCA4b/nwnO"
    "OMhxIHFwwUGBgxIHFQ5qHFxxcMNBg4M7Dh44aHHwxMELBx0O3jj44EDh4IuDHs8iHEbbMCJhRMNoF0b7MErCiIXRIYx4GB3DSIRR"
    "GkanMDqHUR5GMowuYVSEURlGVRjVYXQNo1sYNWF0D6NHGLVh9AyjVxh1YfQOo08YqTD6hlEfzjD28dbHxMfUxzsf732c+Jj5+OBj"
    "7uOjj4WPUx+ffHz2ce5j6eOLjwsflz6ufFz7+Orjm48bH999/PBx6+Onj18+7nz89vHHx8rHXx/3/oxgRLaIEEQoIjtE9n9thTBE"
    "DohwRI6ICERSRE6InBHJEZGIXBApECkRqRCpEbkickOkQeSOyAORFpEnIi9EOkTeiHwQUYh8EenRLMZuvHVj4sbUjXduvHfjxI2Z"
    "Gx/cmLvx0Y2FG6dufHLjsxvnbizd+OLGhRuXbly5ce3GVze+uXHjxnc3frhx68ZPN365cefGbzf+uLFy468b9+6MYYdtHUYcRh22"
    "c9jeYYnDmMMODuMOOzpMOCx12MlhZ4flDpMOuziscFjpsMphtcOuDrs5rHHY3WEPh7UOezrs5bDOYW+HfRymHPZ1WO/MOIZ8CzmB"
    "nEK+g3wPeQI5g/wAOYf8CLmAPIX8BPkZ8hxyCfkF8gLyEvIK8hryK+Q3yBvI75A/IG8hf0L+gryD/A35B3IF+RfyHs4EtsXWFsQW"
    "1BY7W+xtkdiC2eJgC26Loy2ELVJbnGxxtkVuC2mLiy0KW5S2qGxR2+Jqi5stGlvcbfGwRWuLpy1etuhs8bbFxxbKFl9b9PYsw1a2"
    "tTJiZdTKdla2t7LEypiVHayMW9nRyoSVpVZ2srKzleVWJq3sYmWFlZVWVllZbWVXK7tZWWNldyt7WFlrZU8re1lZZ2VvK/tYmbKy"
    "r5X11kxiILdAEiApkDsg90AmQDIgD0ByII9ACiBTIE9AnoHMgZRAXoAsgCyBrICsgbwCeQOyAfIO5APIFsgnkK+//oN8A/kBUgH5"
    "BbIH/wXzLdazYUY6bwAAAABJRU5ErkJggg==")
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

    put(down / "linuxmint.iso", b"disk image")
    put(root / "Videos" / "Some.Film.2019.1080p.BluRay.x264.mkv", b"film")
    put(root / "Videos" / "Birthday 2023 1080p.mp4", b"own video")
    put(root / "Videos" / "Movies" / "plain name.mp4", b"another film")
    put(root / "Family" / "old setup.exe", b"family installer")
    put(root / "Family" / "backup.iso", b"family image")
    put(root / "Family" / "song.mp3", b"family song")
    put(root / "Family" / "letter.docx", b"family letter")
    put(root / "Desk" / "loose.jpg", b"loose picture")
    put(root / "Family" / "Our.Show.S01E01.mkv", b"family show")
    put(down / "garden.png", PHOTO_LARGE)
    put(down / "garden small.png", PHOTO_SMALL)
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
