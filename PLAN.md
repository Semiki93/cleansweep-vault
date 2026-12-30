# CleanSweep Vault: Technical Plan

How the app works as of version 0.4.1, for Windows 10/11 and Linux. It began as a prototype based on PRD v1.0.0. macOS is out of scope for now.

## 1. Approach

- One Python codebase. A small local server does the work, and the interface opens in the browser.
- Python standard library for scanning, hashing, SQLite and the server. Two dependencies: `Send2Trash` for the Recycle Bin (Windows) and Trash (Linux), and `Pillow` for previews and similar photos.
- Plain HTML, CSS and JavaScript, bundled with the app. No CDN or other network requests, so it stays fully offline.
- Python 3.11 or later. Tests run on 3.11 and 3.13, and the installers include 3.13.

## 2. Structure

```text
CleanSweep/
  cleansweep/
    __main__.py      Starts the server and opens the browser
    server.py        Local API
    scanner.py       Read-only file discovery
    classifier.py    Importance and format rules
    categories.py    Tells films, installers and disk images from personal files
    duplicates.py    Size, partial hash, full SHA-256
    photos.py        Previews and similar photos
    actions.py       The only module that removes files
    restore.py       Puts removed files back
    store.py         SQLite cache, settings and access key
    history.py       cleanup_history.log
    reminder.py      Optional monthly reminder
    platforms/       windows.py and linux.py
    web/             Interface
  packaging/         Installers, icon, licenses, release notes and the installed-app check
  tests/
  .github/workflows/ Tests and installer builds
  start-windows.bat, start-linux.sh
  requirements.txt
```

## 3. Windows and Linux differences

| Area | Windows | Linux |
| :--- | :--- | :--- |
| Default folder | Downloads known folder | `xdg-user-dir DOWNLOAD`, else `~/Downloads` |
| Blocked paths | Windows, Program Files, ProgramData, driver and recovery folders at the top of any drive; AppData anywhere; system profiles; folders marked Hidden, except drive roots | `/usr`, `/etc`, `/bin`, `/sbin`, `/lib*`, `/boot`, `/var`, `/opt`, `/proc`, `/sys`, `/dev`, `/run`, `/snap`, `/root`, `/srv`, `/lost+found`; Windows folders on mounted drives |
| Drives offered | Fixed, removable and network drive letters | Mounts under `/media`, `/mnt`, `/run/media` (exception to `/run`) |
| Broken shortcuts | `.lnk` files and links | Links; `.desktop` files are only for review |
| No Recycle Bin or Trash | Checked first: drive type, settings, policy and file size | Reported by `Send2Trash` |
| App data | `%LOCALAPPDATA%\CleanSweep` | `$XDG_DATA_HOME/cleansweep`, else `~/.local/share/cleansweep` |
| Reminder | Registry `Run` entry | Autostart `.desktop` file |

On both systems:

- Folders whose names start with a dot, and Steam libraries, are blocked. Windows also blocks Xbox, Epic and Riot game folders.
- Installed programs are recognised by their contents, such as an `.exe` next to a `.dll`, and skipped. The Downloads folder itself is the exception, since loose installers collect there.
- Dependency folders such as `node_modules` are skipped.
- File age uses the modified date only.

## 4. Classification

Rules run in this order, and the first match wins. Every result shows its reason in the interface.

1. **Not listed:** blocked paths, application folders, dependency folders, skipped folders, system files, and files whose names start with a dot.
2. **Films and series, Review:** videos and subtitles named like a film or episode, in any folder. Also those in folders such as Movies or Season 1, unless the file or folder name marks them as the user's own. Neither applies to camera file names or software folders.
3. **Protected:** photos, videos and documents, except loose ones in Downloads and Temp folders. Those are still protected if they sit in a personal or project folder, or belong to a camera series.
4. **Safe to Remove:**
   - Installers directly in Downloads, unless they may be a program the user runs from there.
   - Temporary files over a day old in Downloads or Temp folders.
   - Broken shortcuts, unless they may point to a disconnected drive.
   - Zip files whose contents are all found extracted nearby.
   - Empty folders.
5. **Review:** everything else, such as music, other archives, disk images, source code and unrecognised files.

A file that would be Safe becomes Review if it sits in a personal or project folder. Empty folders there are not listed.

**Changes from the PRD:** age alone never makes a file Safe. Old personal files and screen recordings are never Safe. If the app is unsure, it uses the more cautious level.

## 5. Duplicates and similar photos

1. Group by size, then hash the first and last 64 KB, then the full file with SHA-256.
2. Suggest an original in this order: a copy a project or program may need, a protected copy, one outside Downloads and Temp, one not named like a copy, then the oldest modified date.
3. Ignore hard links to the same data, since removing one frees nothing.
4. Never preselect protected copies. Removing one needs a separate confirmation.
5. List groups where projects or programs may need every copy separately, with nothing selected.
6. Skip online-only cloud files such as OneDrive placeholders, because hashing would download them.
7. List files that share a name but have different contents as "Not duplicates".

Similar photos are a separate check that the user starts. It compares a 128-bit description of each JPEG, PNG, WebP, GIF, BMP or TIFF picture. Nothing is preselected, and protected photos stay locked.

## 6. Safeguards

**Removal**
- The interface asks for removals by file ID from the scan, never by path.
- Immediately before each removal, the app rechecks the blocklist, hidden folders, resolved folder, size and modified date. Changed files are skipped and reported.
- For merges, it also rehashes the copy and the original, and confirms the original still exists.
- Deleting from the file lists rejects any selection containing a Protected file. "Select all matching" also leaves out files in code projects.
- Recycle Bin or Trash is the default. If it is unavailable, the file stays until the user types DELETE to confirm permanent deletion.
- Empty folders and broken links are removed directly, because they hold no data.
- Links and junctions are never followed.
- Each removal is logged before it happens, and the outcome is written over the same line. If it cannot be logged, the file stays. A failed log never blocks a restore.
- Up to 1 MB is kept aside in `reserve.bin` and released during removals and restores, which is enough for a small cleanup on a full disk. If the disk is already full on the first start, the user must free a little space first.
- If a drive is too full for its Recycle Bin or Trash, the file stays and permanent deletion is offered instead. Windows may otherwise delete it for good without saying so.
- One failed item never stops the rest of a batch.
- Each removal and restore is logged with time, path, size, hash if known, and result.

**Undo**
- A file is restored only if its path, size, modified date and removal time match the log.
- If the app closed before it could log the outcome, Restore is still offered, with the same matching but a wider time limit.
- Nothing is ever overwritten.

**Local server**
- It listens only on `127.0.0.1` and checks the `Host` and `Origin` of every request, so other websites cannot trigger actions.
- Access needs a sign-in cookie, set through a launch link that works once. The key behind it is created on first start and kept in the app data folder.

## 7. Interface

1. **Folders:** choose folders to scan or always skip, and turn on the reminder. Blocked locations appear locked.
2. **Scan:** progress and cancel.
3. **Dashboard:** possible savings by importance, type and format.
4. **Files:** filter, sort, select, confirm.
5. **Largest:** the biggest folders and files.
6. **Duplicates:** tabs for duplicates, project and program files, similar photos, and "Not duplicates".
7. **Summary:** what was removed, what was skipped and why, and Undo. Space counts as recovered only after the Recycle Bin or Trash is emptied.
8. **History:** past removals, with Restore.

Badges follow the PRD (green, amber, blue) and include text labels.

## 8. Testing

- Tests use only generated files in a temporary folder, never real personal files.
- The Recycle Bin or Trash is replaced with a stand-in in most tests. Removal and undo are also checked with the real one on each system.
- A browser test clicks through the full interface.
- Every installer build is installed, tried and uninstalled on Windows and on Ubuntu 22.04 and 24.04, the bases of Mint 21 and 22.

The PRD target is 100,000 files in 45 seconds. These times are from the 0.4.0 test run on GitHub's machines, with 100,000 demo files of up to 1 KB. Larger files take longer to hash.

| System | First scan | Rescan |
| :--- | :--- | :--- |
| Windows | 17.7 to 28.1 s | 10.6 to 12.7 s |
| Linux | 12.4 to 16.9 s | 7.2 to 7.6 s |

## 9. Not done yet

- macOS, code signing, and automatic scheduled scans (there is only a reminder).
- Previews and similar photos for HEIC and RAW pictures.
- No test results are recorded for a real Linux Mint PC, OneDrive folders, or USB and network drives. [MANUAL_CHECKS.md](MANUAL_CHECKS.md) lists what to check.

## 10. Decisions made

1. **Testing:** no tests on the main Windows PC. Demo data runs on cloud Windows and Linux machines, with the Mint PC for a real Linux check.
2. **App type:** an installable web app (PWA). A small local helper still does the file work, because browsers cannot scan disks or use the Recycle Bin.
3. **Protected duplicates:** removable after an extra confirmation, and never preselected.
4. **What is protected (0.4.0):** only photos, videos and documents. Everything else can be removed after review, whichever folder it is in.
