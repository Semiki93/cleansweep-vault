# Checks on real devices

GitHub tests CleanSweep with demo files only. These checks cover what it cannot. Use copies of files you do not need, never originals.

## Before you start

1. Make a folder called `cleansweep-check`.
2. Put these in it: two identical copies of a photo, a text file, a file renamed to end in `.iso`, and an empty folder.
3. In CleanSweep, scan **only** that folder. Use **Add another folder**, and untick Downloads.

## The basic check

Do this in each place below.

1. Scan the folder. The files listed should match what you put in.
2. Open **Duplicates**. The two photos should be one group.
3. In **Files**, remove the `.iso` file. Read where the message says it went.
4. If it went to the Recycle Bin or Trash, choose **Undo**. The file should be back and still open.
5. Open **History**. The removal and its result should be listed.

## Where to check

| Place | Also check | Result and date |
| :--- | :--- | :--- |
| Linux Mint, home folder | The `.deb` installs, the app opens from the menu, **Quit** stops it, and uninstalling works | |
| Linux Mint, USB drive | The file goes to the drive's own Trash, or the app says there is none | |
| Windows, USB drive | The app says the drive has no Recycle Bin and does **not** delete the file. Cancel there | |
| Windows, network drive | Same as the USB drive | |
| Windows, OneDrive folder | Set the `.iso` file to **Free up space** first. Scanning must not download it, and its reason should say it is stored online only. Skip removing it | |
| Windows, nearly full USB **hard drive** or spare partition | Fill it with copied files until under 200 KB is free. The app should say the drive is too full, or has no Recycle Bin, and must **not** say the file was moved | |
| Windows, hidden folder | Tick **Hidden** in a folder's Properties. It should be locked in the folder picker, and its files not listed | |

If something goes wrong, note the version, the place, the step and the exact message.
