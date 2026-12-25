Fixes the duplicate list filling up with files that projects and programs need.

- **Duplicates** now lists personal files only, and shows the size and SHA-256 checksum that match.
- **Project & program files** holds identical files that projects or programs may rely on. Nothing there is selected for you.
- **Not duplicates** lists files that share a name but differ in size or checksum.
- **Folders to always skip:** choose folders that are never scanned.
- **Show in folder** opens a file's location so you can check it.
- Driver folders, Windows system profiles, system files and `node_modules` are no longer listed.
- Audio files have their own format group.

## Install

- **Windows 10/11:** run `CleanSweepVault-0.2.0-windows-setup.exe`. Quit CleanSweep first if it is open. The installer is not code signed, so Windows may show a SmartScreen warning.
- **Linux Mint 21+ / Ubuntu 22.04+:** open `cleansweep-vault_0.2.0_amd64.deb`, or run `sudo apt install ./cleansweep-vault_0.2.0_amd64.deb` in the download folder.

This is still an early version. Check the Recycle Bin or Trash before emptying it.
