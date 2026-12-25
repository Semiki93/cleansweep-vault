# CleanSweep Vault

Finds clutter and duplicate files on Windows and Linux, and helps you remove them safely. Everything stays on your computer.

## Install

Download the Windows setup or Linux `.deb` from the repository's Releases page, then open **CleanSweep Vault** from the Start menu or app menu. Use **Quit** in the app to stop it. Uninstalling keeps your cleanup history.

To publish a new version, update `cleansweep/__init__.py` and `packaging/RELEASE_NOTES.md`, then push a matching tag such as `v0.1.1`.

## Run from source

Needs Python 3.11 or later. The first start needs internet for a one-time setup.

- **Windows:** double-click `start-windows.bat`
- **Linux:** run `sh start-linux.sh`

Your browser opens CleanSweep. In Chrome or Edge, choose **Install app** to give it its own window and icon.

The installed app is only the window. A web app cannot read your disks by itself, so the launcher must be running too. For the same reason, it cannot clean a phone or another computer.

## Safety

- Scanning never changes files. System, application and hidden folders are locked.
- Only photos, videos and documents are protected. Other files in personal folders can be removed after review.
- Protected files cannot be bulk deleted. Extra copies in protected folders can be merged after a separate confirmation.
- Duplicates must match in size and in the SHA-256 checksum of their full contents. Copies that projects or programs may need are listed separately and never selected for you.
- Folders on your skip list are never scanned.
- Similar photos are not identical, so they are never selected for you, and protected ones stay locked.
- Undo puts files back from the Recycle Bin or Trash, and never overwrites a newer file.
- Every file is checked again just before removal, and skipped if it changed.
- Files go to the Recycle Bin or Trash. Permanent deletion is offered only when that is unavailable.
- Removals are logged in `cleanup_history.log`; the History page shows where it is.

## License

[MIT](LICENSE)

## Tests

Tests use generated demo files and run on GitHub's Windows and Linux machines (`.github/workflows/test.yml`).
