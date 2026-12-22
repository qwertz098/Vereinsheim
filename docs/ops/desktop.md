# On one computer without a server

For a small club with one computer there is Vereinsheim as an ordinary program: an installer with everything inside, no Docker, no server, no web address. One person works with it and may do everything.

## Installing and starting

1. Run the installer (`Vereinsheim_…-setup.exe` for Windows 10 and 11). It needs no administrator rights. Windows 11 has all it needs; on an older Windows 10 the installer may fetch Microsoft's WebView2 from the internet once. The program is not signed: Windows may say “Windows protected your PC”; then choose *More info › Run anyway*. On a Mac with an Apple chip (M1 or newer, macOS 13 or newer) open the `.dmg` and drag Vereinsheim into *Applications*; the first start is refused, then choose *System Settings › Privacy & Security › Open Anyway*. Older Macs with an Intel chip are not supported. On Debian and Ubuntu install the `.deb` (Debian 13, Ubuntu 24.04 or newer).
2. Open *Vereinsheim* from the start menu or *Applications*. The first start takes a little longer.
3. Enter the club's name, colours and logo under *Settings › Club look*.

About 140 MB (Windows) to 230 MB (Linux) on the disk and 400 to 600 MB of memory are needed. Closing the window ends the program. Before that it lets a running job finish and makes a backup if something changed, so it may take a moment.

## Backups come first

Everything is on this one computer. If it breaks or is stolen, only a backup elsewhere helps:

1. In the menu *Vereinsheim › Backup folder …* choose a folder on a USB stick, a second disk or a network drive. Vereinsheim restarts for it.
2. Under *Settings › Backup* set a **backup key** and keep it somewhere else than on this computer.

From then on there is a backup every day on which the program runs, and another one on closing if something changed since. So leave the USB stick plugged in until the window is gone. If the folder is not there, Vereinsheim says so and tries again an hour later. The rest works as on a server, see *Backups* in the guide; only the Git repository is left out. To go back to the folder in the data folder, choose its `backups` folder.

## A new computer

1. Install Vereinsheim there and open it.
2. *Vereinsheim › Backup folder …*: choose the folder with the backups.
3. Under *Settings › Backup* set a backup key, then *Restore* beside the newest backup, with the backup key it was made with.

The encrypted backup of this program also holds the key of the bank data, so everything can be read again. That is different on a server, where the data key is in `.env`.

## Password

The program opens without a password: whoever uses the computer under your account sees all member data. *Settings › Password and data* switches a password on; then the program asks for it every time it opens. The password protects the program, not the files: for that, encrypt the disk (BitLocker, FileVault, LUKS). After five wrong passwords it waits a while; closing and opening the program ends the wait.

**Forgotten?** Close Vereinsheim and delete the file `password.json` in the data folder (`%LOCALAPPDATA%\Vereinsheim-Daten` on Windows, `~/Library/Application Support/Vereinsheim-Daten` on a Mac, `~/.local/share/Vereinsheim-Daten` on Linux). Then it opens without a password again.

## What it does not have

Whatever others would open from outside needs a server: the sign-up portal, the website, the club's own mail server, and the personal links for coaches, helpers, consents, cancellations and hall calendars. E-mails go out through the club's mailbox as usual (*Messages › Settings*). A mailing goes on only while the program is open and continues at the next start. The same is true of the daily work, such as counting direct debits as collected or reminders. Nothing else goes to the internet by itself.

Several computers with the same data: not yet. Do not put the data folder into OneDrive or a similar service; the database can break there.

## Moving to a server later

Set up Vereinsheim on the server, sign in there and set a backup key under *Settings › Backup*. Copy the newest backup into the server's backup folder and restore it on that page, with the backup key of the desktop program. The bank data are then encrypted with the server's own key, and you stay signed in with your account on the server. On the command line (`app.cli restore`) the account of the desktop program is the only one afterwards: give it a password with `python -m app.cli set-password local`.

## The data folder

| File | What it is |
|---|---|
| `vereinsheim.sqlite3` (and `-wal`, `-shm`) | the database |
| `files/` | stored files |
| `data.key` | the key of the bank data. Without it they cannot be read; it is in every encrypted backup |
| `password.json` | only with a password switched on |
| `backups/` | backups, as long as no other folder is chosen |
| `logs/` | what the program noted; look here first if it does not start |

Uninstalling leaves this folder where it is. An update is the newer installer, run over the old one; make a backup first.

## Building the installer

GitHub builds the installers with every published release and attaches them to it; by hand: *Actions › Desktop app › Run workflow*. Or on the system the installer is for, with uv, Node LTS, Rust and Tauri's [prerequisites](https://v2.tauri.app/start/prerequisites/):

```sh
(cd frontend && npm ci && npm run build)
python3 desktop/scripts/build_server.py     # Python, packages, app and help into desktop/src-tauri/server
cd desktop && npm ci && npx tauri build
```
