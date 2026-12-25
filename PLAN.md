# CleanSweep Vault: Technical Plan

Prototype for Windows 10/11 and Linux, based on PRD v1.0.0. macOS is out of scope for now.

## 1. Approach

- One Python codebase. A small local server does the work, and the interface opens in the browser.
- Python standard library for scanning, hashing, SQLite and the server. One dependency: `Send2Trash`, for the Recycle Bin (Windows) and Trash (Linux).
- Plain HTML, CSS and JavaScript, bundled with the app. No CDN or other network requests, so it stays fully offline.
- Target Python 3.11 or later. This PC has 3.15.0rc3, a release candidate, so a stable release is safer for packaging.

## 2. Structure

```text
CleanSweep/
  cleansweep/
    __main__.py      Starts the server and opens the browser
    server.py        Local API
    scanner.py       Read-only file discovery
    classifier.py    Importance and format rules
    duplicates.py    Size, partial hash, full SHA-256
    actions.py       The only module that can remove files
    store.py         SQLite cache
    history.py       cleanup_history.log
    platforms/       windows.py and linux.py
    web/             Interface
  tests/
  requirements.txt
  README.md
```

## 3. Windows and Linux differences

| Area | Windows | Linux |
| :--- | :--- | :--- |
| Default folder | Downloads known folder | `xdg-user-dir DOWNLOAD`, else `~/Downloads` |
| Blocked paths | Windows, Program Files, ProgramData, AppData, on any drive | `/usr`, `/etc`, `/bin`, `/sbin`, `/lib*`, `/boot`, `/var`, `/opt`, `/proc`, `/sys`, `/dev`, `/run`, `/snap`, `/root`, hidden folders in home |
| External drives | Drive letters | Mounts under `/media`, `/mnt`, `/run/media` (exception to `/run`) |
| Installers | `.exe`, `.msi` | `.deb`, `.rpm`, `.AppImage`, `.run` |
| Shortcuts | `.lnk` | `.desktop`, broken symlinks |
| File age | Creation and modified dates | Modified date; creation date is often unavailable |
| App data | `%LOCALAPPDATA%\CleanSweep` | `~/.local/share/cleansweep` |

An `.AppImage` or `.exe` can be the installed program itself, not just an installer. Only those loose in Downloads can be marked Safe.

## 4. Classification

Rules run in this order, and the first match wins. Every result shows its reason in the interface.

1. **Blocked:** system paths and application folders on any drive. Not listed.
2. **Protected:** structured personal folders, camera sequences, project folders (such as those containing `.git`), and documents outside Downloads and Temp.
3. **Review:** other photos, videos and documents; archives with no extracted copy found; large or unrecognised files.
4. **Safe to Remove:** installers loose in Downloads, temp files, broken shortcuts, empty folders, and archives whose contents are all found extracted nearby.

**Changes from the PRD:** age alone never makes a file Safe. Old personal files and screen recordings go to Review. If the app is unsure, it uses the more cautious level.

## 5. Duplicates

1. Group by size, then hash the first and last 64 KB, then the full file with SHA-256.
2. Suggest an original by folder quality first, then oldest date.
3. Ignore hard links to the same data, since removing one frees nothing.
4. Never preselect copies in protected folders. Removing one needs a separate confirmation.
5. Skip online-only cloud files such as OneDrive placeholders, because hashing would download them.

## 6. Deletion safeguards

- The interface sends file IDs from the scan, never paths.
- Immediately before each removal, the app rechecks the blocklist, resolved path, size and modified date. Changed files are skipped and reported.
- For merges, it also rehashes the copy and the original, and confirms the original still exists.
- Bulk delete rejects any selection containing a Protected file.
- Recycle Bin or Trash is the default. If a drive has none, the app stops and asks before deleting permanently.
- Links and junctions are never followed.
- Each action is logged with time, path, size, hash if known, and result.
- The server listens only on `127.0.0.1` and requires a random token for each session, so other websites cannot trigger actions.

## 7. Interface

1. **Select:** choose folders; blocked locations appear locked.
2. **Scan:** progress and cancel.
3. **Dashboard:** possible savings, importance, format, duplicate count.
4. **Files:** filter, sort, select, confirm.
5. **Duplicates:** compare copies, change the original, merge.
6. **Summary:** what moved to Trash, what was skipped and why. Space counts as recovered only after Trash is emptied.

Badges follow the PRD (green, amber, blue) and include text labels.

## 8. Build order

| Step | Work | Done when |
| :--- | :--- | :--- |
| 1 | Platform rules and scanner | Blocked paths and links are never entered |
| 2 | Classifier | Sample files get the expected level and reason |
| 3 | Duplicates and cache | Exact copies are found; a rescan reuses unchanged hashes |
| 4 | Removal and history | Every safeguard in section 6 has a passing test |
| 5 | Server and interface | The full user flow works in a browser |
| 6 | Linux check and speed test | Tests pass on Linux; 100,000-file scan is measured |

## 9. Testing

- Tests use only generated files in a temporary folder, never real personal files.
- Trash is replaced with a stand-in in most tests, plus one real check per system using a generated file.
- The PRD target of 100,000 files in 45 seconds depends on total size and how much needs hashing, so it will be measured, not assumed.
- Linux needs a real Linux machine or WSL. Passing on Windows does not prove it works there.

## 10. Not in the prototype

macOS, packaged installers, scheduled scans, similar-photo matching, and undo inside the app (restore through the Recycle Bin or Trash).

## 11. Decisions made

1. **Testing:** no tests on the main Windows PC. Demo data runs on cloud Windows and Linux machines, with the Mint PC for a real Linux check.
2. **App type:** an installable web app (PWA). A small local helper still does the file work, because browsers cannot scan disks or use the Recycle Bin.
3. **Protected duplicates:** removable after an extra confirmation, and never preselected.
