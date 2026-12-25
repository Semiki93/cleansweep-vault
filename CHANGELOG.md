# Changelog

## 0.4.0 (2026-12-25)

### Changed
- Only photos, videos and documents are protected. Installers, disk images, archives, music, films, series and other files can be removed from any folder that is not locked or skipped.
- Those files are for review, never "Safe to Remove", while they sit in personal or project folders.
- Loose photos and videos outside Downloads and Temp are now protected, like documents already were.
- Films are also recognised by folders such as Movies, TV Shows or Season 1.
- "Select all matching" leaves out files in code projects. You can still select them one by one.
- More photo, video and document formats are recognised, so they stay protected.

## 0.3.0 (2026-12-25)

### Added
- Image previews in every file list. Click one to enlarge it.
- Undo after a cleanup, and Restore for single items in History, using the Recycle Bin or Trash.
- A Largest page showing the biggest folders and files.
- Similar photos: finds resized copies and near-identical shots. Nothing is selected for you.
- An optional monthly reminder at sign-in, off by default.
- File types: movies and series, software installers and disk images (ISO) are sorted apart from personal files.

### Changed
- Files clearly named like a film or episode are now for review instead of protected, unless they are in a personal folder.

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
