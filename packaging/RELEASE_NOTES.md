**More reliable when your disk is full.** This version fixes problems and adds no new features.

- A full disk no longer stops a scan or a cleanup part way.
- Every removal is logged before it happens. If it cannot be logged, the file stays where it is and the app tells you why.
- If a drive is too full for its Recycle Bin or Trash, the file stays and the app offers permanent deletion instead.
- One damaged line in the history no longer stops History and Restore from working.
- On Windows, folders marked as Hidden are now locked. They are not scanned, and nothing in them can be removed.
- The app keeps up to 1 MB of disk space aside, enough to log a small cleanup when the disk is full.

If your disk is already completely full when you first open this version, free a little space first, for example by emptying the Recycle Bin or Trash.

See `CHANGELOG.md` for all changes.

## Install

- **Windows 10/11:** run `CleanSweepVault-0.4.1-windows-setup.exe`. Quit CleanSweep first if it is open. The installer is not code signed, so Windows may show a SmartScreen warning.
- **Linux Mint 21+ / Ubuntu 22.04+:** open `cleansweep-vault_0.4.1_amd64.deb`, or run `sudo apt install ./cleansweep-vault_0.4.1_amd64.deb` in the download folder.

This is still an early version. Check the Recycle Bin or Trash before emptying it. Previews and similar photos do not support HEIC or RAW pictures yet.
