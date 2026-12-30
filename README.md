# CleanSweep Vault

Finds clutter and duplicate files on Windows and Linux, and helps you remove them safely. Everything stays on your computer.

## Features

- Sorts files into **Safe to Remove**, **Review** and **Protected**, with a reason for each.
- Finds exact duplicates and similar photos.
- Shows the largest files and folders.
- Previews pictures in every file list. HEIC and RAW pictures have no preview and are left out of the similar photo check.
- Undoes a cleanup, or restores single items from History.
- Can remind you at sign-in when your last scan was a month ago. This is off by default and needs the installed app.

## Install

Download the installer from the repository's Releases page. Both are for 64-bit Intel or AMD computers, and Python is not needed.

- **Windows 10/11:** run the `windows-setup.exe` file. It is not code signed, so Windows may show a SmartScreen warning.
- **Linux Mint 21+ / Ubuntu 22.04+:** open the `.deb` file, or install it with `sudo apt install ./FILE.deb`.

Then open **CleanSweep Vault** from the Start menu or app menu. Use **Quit** in the app to stop it. Uninstalling keeps your cleanup history.

## Run from source

Needs Python 3.11 or later. The first start needs internet for a one-time setup.

- **Windows:** double-click `start-windows.bat`
- **Linux:** run `sh start-linux.sh`. Mint and Ubuntu may first need `sudo apt install python3-venv`.

Your browser opens CleanSweep. In Chrome or Edge, choose **Install app** to give it its own window and icon.

That browser app is only the window. A web app cannot read your disks by itself, so CleanSweep must be running too. For the same reason, it cannot clean a phone or another computer.

## Safety

- Scanning never changes files. System and application folders are locked, and so are hidden folders: names that start with a dot and, on Windows, folders marked as Hidden.
- Only photos, videos and documents are protected. Loose ones in Downloads and Temp folders are for review instead.
- Videos named like a film or episode, or kept in a folder such as Movies, are for review too. Check your own videos there before removing any.
- Everything else, including music, archives and source code, can be removed after review, even in personal folders.
- Protected files cannot be deleted from the file lists. Protected extra copies of a duplicate can be removed after a separate confirmation.
- Duplicates must match in size and in the SHA-256 checksum of their full contents. Copies that projects or programs may need are listed separately and never selected for you.
- Folders on your skip list are never scanned.
- Similar photos are not identical, so they are never selected for you, and protected ones stay locked.
- Undo puts files back from the Recycle Bin or Trash, and never overwrites a newer file.
- Every file is checked again just before removal, and skipped if it changed.
- Files go to the Recycle Bin or Trash. Permanent deletion is offered only when that is unavailable, and cannot be undone.
- Empty folders and broken links are removed directly. Undo recreates them.
- Nothing is removed unless it can be logged first. The app keeps up to 1 MB of disk space aside for this, enough for a small cleanup when the disk is full.
- Removals and restores are logged in `cleanup_history.log`; the History page shows where it is.

## Development

- **Design:** see [PLAN.md](PLAN.md). Changes in each version are in [CHANGELOG.md](CHANGELOG.md).
- **Tests:** they use generated demo files and run on GitHub's Windows and Linux machines after every push (`.github/workflows/test.yml`).
- **Releases:** update `cleansweep/__init__.py`, `CHANGELOG.md` and `packaging/RELEASE_NOTES.md`, including the version in its file names. Then push a matching tag such as `v0.4.1`. GitHub builds, checks and publishes the installers (`.github/workflows/release.yml`).

## License

[MIT](LICENSE)
