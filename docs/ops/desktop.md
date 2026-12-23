# Desktop app: on one computer without a server

For a small club there is Vereinsheim as an ordinary program: an installer with everything inside, no Docker, no server, no web address. One person works with it and may do everything. Several computers can take turns through a [shared folder](#several-computers).

## Getting the installer

The installers are attached to every version under [Releases on GitHub](https://github.com/qwertz098/Vereinsheim/releases), at the bottom under *Assets*:

| Your computer | File |
|---|---|
| Windows 10 or 11 | ends in `.exe` |
| Mac with an Apple chip (M1 or newer) | ends in `.dmg` |
| Debian or Ubuntu | ends in `.deb` |

If the list there is still empty, no version has been published yet: then there is no ready installer, only the way for developers [at the end of this page](#building-the-installer).

## Installing and starting

1. Run the installer (`Vereinsheim_…-setup.exe` for Windows 10 and 11). It needs no administrator rights. Windows 11 has all it needs; on an older Windows 10 the installer may fetch Microsoft's WebView2 from the internet once. The program is not signed: Windows may say “Windows protected your PC”; then choose *More info › Run anyway*. On a Mac with an Apple chip (M1 or newer, macOS 13 or newer) open the `.dmg` and drag Vereinsheim into *Applications*; the first start is refused, then choose *System Settings › Privacy & Security › Open Anyway*. Older Macs with an Intel chip are not supported. On Debian and Ubuntu install the `.deb` (Debian 13, Ubuntu 24.04 or newer).
2. Open *Vereinsheim* from the start menu or *Applications*. The first start takes a little longer.
3. Start the *First set-up* under *Procedures*: it leads through name and logo, modules, structure, members, fees and backups. Or enter everything one by one under *Settings*.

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

Whatever others would open from outside needs a server: the sign-up portal, the members' area, the website, the club's own mail server, and the personal links for coaches, helpers, consents, cancellations and hall calendars. The program shows none of it, nor settings for it; if a set-up file holds such things, the preview says so and leaves them out. You enter attendance, results and helpers yourself, and the privacy notice can be printed. E-mails go out through the club's mailbox as usual (*Messages › Settings*). A mailing goes on only while the program is open and continues at the next start. The same is true of the daily work, such as counting direct debits as collected or reminders. Nothing else goes to the internet by itself.

Do not put the data folder itself into OneDrive or a similar service; the database can break there. For that there is the shared folder.

## Several computers

Several computers can work with the same club through a folder they all reach: in OneDrive, Nextcloud or a similar service, or on a network drive. **One works, the others read meanwhile.** It is like checking a file out, by itself and for the whole club: opening Vereinsheim takes it, closing gives it back. If people need to work at the same time, use a server.

**Setting it up**

1. On the first computer choose the folder in the menu *Vereinsheim › Shared folder …*. If other things lie in it, Vereinsheim makes a folder of its own there. With a cloud service, set the folder to be kept on the computer always.
2. Under *Settings › Several computers* give the computer a name and choose *Share*. The data is encrypted with the **backup key**; if there is none yet, you set it here.
3. On every other computer install Vereinsheim, choose the same folder, enter the backup key under *Settings › Several computers* and choose *Take part*. What was on that computer is replaced; if anything had been entered there, it is backed up first. The computer only reads at first; when nobody else works, choose *Work here now*.

**Every day**

- Whoever opens Vereinsheim first works. The others see who is working and can look at everything, but change nothing. They get new data within a few minutes.
- Close Vereinsheim when you are done, or choose *Let others work* under *Settings › Several computers* and go on reading. Then wait until the cloud service has finished before you switch the computer off.
- Look at the note at the top of the page: while it says *Only reading here*, nothing you enter is saved.
- If the folder cannot be reached when you close, Vereinsheim says so. The last changes are then only on this computer and reach the others once you open it again.
- If somebody forgot to close, choose *Work here anyway*. What the other computer had written so far is there.
- Changes reach the folder two minutes after the last one, at the latest after 15 minutes, and on closing.

**Two versions of the data.** If two computers worked at the same time, for example because the cloud service was slow or one was offline, Vereinsheim never mixes the data. It shows both versions with the computer and the number of changes, and asks which one counts. The other one is backed up on the computer where it was made, as soon as that computer takes over the chosen version: under *Settings › Backup*, marked *keep*.

**When the newest data cannot be read** (another backup key, a newer version of Vereinsheim, a damaged file), a note says so on every page. Whoever is working can go on; the changes stay on that computer meanwhile. Enter the key or install the update, or choose *Use the data of this computer*: then what could not be read no longer counts.

**What lies in the folder**

| Where | What it is |
|---|---|
| `2026/Petty cash`, `2026/Assemblies`, `2026/Donations`, `2026/Members`, `2026/Coaches`, `2026/Qualifications` | receipts, minutes, donation receipts, applications, cancellations, declarations and proofs as normal files, named by day and content |
| `Vereinsheim-Stand` | the encrypted data and all other documents, also encrypted; do not change anything here. The names of the computers and when they worked can be read. |

The documents are for reading. Vereinsheim keeps its own copy of each: a file changed or deleted in the folder is put back within an hour while somebody works, and what was written into it is lost. A document deleted in Vereinsheim also goes from the folder, together with copies of it in the folders of the years. Other files you put there stay. **Whoever can open the folder can read them**, so share it only with those who may see them. *Documents readable in the folder* switches that off; then everything is encrypted. Applications, cancellations and declarations also hold bank details and signatures. The member data itself, SEPA files, bank statements and the pictures of the website are always encrypted. You open them in Vereinsheim.

- **Privacy:** a cloud service becomes a processor of the club. Conclude its data processing agreement and enter it under *Settings › Privacy notice*. What was deleted stays in its recycle bin and version history for a while; set there how long.
- **The folder is no backup.** It follows every mistake. Keep the backups on: the computer that works makes them.
- **A computer was lost, or somebody is to be shut out?** Take away their access to the folder at the cloud service, set a new backup key under *Settings › Backup* and enter it on the other computers. What lies on the lost computer stays readable there: protect every computer with a password and an encrypted disk.
- **A new backup key** has to be entered once on the other computers.
- **Updates:** install a new version on all computers. An older one cannot read what a newer one has written and says so.
- **Moved the folder?** Choose it again in the menu; Vereinsheim recognises it. If the new one is still empty because its files are on their way, wait until they are there.
- *Stop sharing* leaves the data on this computer and the folder for the others.

## Moving to a server later

Set up Vereinsheim on the server, sign in there and set a backup key under *Settings › Backup*. Copy the newest backup into the server's backup folder and restore it on that page, with the backup key of the desktop program. The bank data are then encrypted with the server's own key, and you stay signed in with your account on the server. On the command line (`app.cli restore`) the account of the desktop program is the only one afterwards: give it a password with `python -m app.cli set-password local`.

## The data folder

| File | What it is |
|---|---|
| `vereinsheim.sqlite3` (and `-wal`, `-shm`) | the database |
| `files/` | stored files |
| `data.key` | the key of the bank data. Without it they cannot be read; it is in every encrypted backup |
| `password.json` | only with a password switched on |
| `shared.json`, `shared-documents.json`, `shared-checked.json` | only with a shared folder: where this computer's data comes from |
| `backups/` | backups, as long as no other folder is chosen |
| `logs/` | what the program noted; look here first if it does not start |

Uninstalling leaves this folder where it is.

## Updates

An update is the newer installer, run over the old one; make a backup first. The program then brings the database to the new version by itself. The older program cannot open it afterwards: with a shared folder, update every computer.

If the program does not start and says that the database was made by an earlier development version, the data come from an installer from before 22 December 2026, 18:14 UTC. They are not converted; nothing was changed. Install the version used so far again, make a backup there and export the member list. Then close the program, rename the data folder, install the new version and take the members over with the list import. Keep the renamed folder and the backup until everything is in place.

## Building the installer

GitHub builds the installers with every published release and attaches them to it; by hand: *Actions › Desktop app › Run workflow*. Or on the system the installer is for, with uv, Node LTS, Rust and Tauri's [prerequisites](https://v2.tauri.app/start/prerequisites/):

```sh
(cd frontend && npm ci && npm run build)
python3 desktop/scripts/build_server.py     # Python, packages, app and help into desktop/src-tauri/server
cd desktop && npm ci && npx tauri build
```
