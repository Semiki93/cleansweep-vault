# Changelog

## 0.2.0 (2026-12-25)

### Added
- Separate lists for real duplicates, identical project and program files, and files that only share a name.
- The matching file size and SHA-256 checksum on every duplicate group.
- Folders to always skip.
- Show in folder.
- An audio format group.
- License files inside both installers.

### Fixed
- Identical files that projects or programs need are no longer mixed with duplicates or selected for removal.
- Driver folders, Windows system profiles, system files and `node_modules` are no longer listed.

## 0.1.0 (2026-12-25)

- First release: scan, dashboard, safe removal to the Recycle Bin or Trash, duplicate merge, history, and installers for Windows and Linux.
