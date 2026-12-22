# Auf einem Rechner ohne Server

Für kleine Vereine mit nur einem Rechner gibt es Vereinsheim als gewöhnliches Programm: ein Installer, in dem alles steckt, ohne Docker, ohne Server, ohne Internetadresse. Eine Person arbeitet damit und darf alles.

## Installieren und starten

1. Den Installer ausführen (`Vereinsheim_…-setup.exe` für Windows 10 und 11). Administratorrechte braucht er nicht. Windows 11 bringt alles mit; auf einem älteren Windows 10 lädt der Installer vielleicht einmal WebView2 von Microsoft aus dem Internet. Das Programm ist nicht signiert: Windows meldet vielleicht „Der Computer wurde durch Windows geschützt“; dann *Weitere Informationen › Trotzdem ausführen* wählen. Auf einem Mac mit Apple-Chip (M1 oder neuer, ab macOS 13) das `.dmg` öffnen und Vereinsheim in *Programme* ziehen; den ersten Start lehnt der Mac ab, dann *Systemeinstellungen › Datenschutz & Sicherheit › Dennoch öffnen* wählen. Ältere Macs mit Intel-Chip gehen nicht. Unter Debian und Ubuntu das `.deb` installieren (Debian 13, Ubuntu 24.04 oder neuer).
2. *Vereinsheim* im Startmenü oder unter *Programme* öffnen. Der erste Start dauert etwas länger.
3. Name, Farben und Logo des Vereins unter *Einstellungen › Aussehen* eintragen.

Gebraucht werden etwa 140 MB (Windows) bis 230 MB (Linux) auf der Festplatte und 400 bis 600 MB Arbeitsspeicher. Wer das Fenster schließt, beendet das Programm. Vorher lässt es laufende Arbeiten zu Ende gehen und macht eine Sicherung, wenn sich etwas geändert hat; das kann kurz dauern.

## Zuerst die Sicherung

Alles liegt auf diesem einen Rechner. Geht er kaputt oder wird er gestohlen, hilft nur eine Sicherung an einem anderen Ort:

1. Im Menü *Vereinsheim › Sicherungsordner …* einen Ordner auf einem USB-Stick, einer zweiten Festplatte oder einem Netzlaufwerk wählen. Vereinsheim startet dafür neu.
2. Unter *Einstellungen › Sicherung* einen **Sicherungsschlüssel** festlegen und woanders als auf diesem Rechner aufbewahren.

Ab dann entsteht an jedem Tag, an dem das Programm läuft, eine Sicherung, und beim Schließen noch eine, wenn sich seitdem etwas geändert hat. Lass den USB-Stick also stecken, bis das Fenster zu ist. Fehlt der Ordner, sagt Vereinsheim das und versucht es eine Stunde später wieder. Alles Weitere ist wie auf einem Server, siehe *Sicherungen* im Handbuch; nur das Git-Repository gibt es hier nicht. Zurück zum Ordner im Datenordner geht es, indem du dessen Ordner `backups` wählst.

## Ein neuer Rechner

1. Vereinsheim dort installieren und öffnen.
2. *Vereinsheim › Sicherungsordner …*: den Ordner mit den Sicherungen wählen.
3. Unter *Einstellungen › Sicherung* einen Sicherungsschlüssel festlegen, dann bei der neuesten Sicherung *Zurückspielen*, mit dem Sicherungsschlüssel, mit dem sie erstellt wurde.

Die verschlüsselte Sicherung dieses Programms enthält auch den Schlüssel der Bankdaten, deshalb ist danach alles wieder lesbar. Auf einem Server ist das anders, dort steht der Datenschlüssel in der `.env`.

## Passwort

Das Programm öffnet ohne Passwort: Wer den Rechner unter deinem Konto benutzt, sieht alle Mitgliederdaten. *Einstellungen › Passwort und Daten* schaltet ein Passwort ein; dann fragt das Programm bei jedem Öffnen danach. Das Passwort schützt das Programm, nicht die Dateien: Dafür die Festplatte verschlüsseln (BitLocker, FileVault, LUKS). Nach fünf falschen Passwörtern wartet es eine Weile; Schließen und neu Öffnen beendet das Warten.

**Vergessen?** Vereinsheim schließen und im Datenordner die Datei `password.json` löschen (`%LOCALAPPDATA%\Vereinsheim-Daten` unter Windows, `~/Library/Application Support/Vereinsheim-Daten` auf dem Mac, `~/.local/share/Vereinsheim-Daten` unter Linux). Danach öffnet es wieder ohne Passwort.

## Was fehlt

Was andere von außen öffnen würden, braucht einen Server: das Anmeldeportal, die Homepage, der eigene Mailserver und die persönlichen Links für Übungsleiter, Helfer, Zustimmungen, Kündigungen und Hallenkalender. E-Mails gehen wie gewohnt über das Postfach des Vereins hinaus (*Nachrichten › Einstellungen*). Ein Versand läuft nur, solange das Programm offen ist, und geht beim nächsten Start weiter. Dasselbe gilt für die täglichen Arbeiten, etwa Lastschriften als eingezogen zu buchen oder zu erinnern. Sonst geht von selbst nichts ins Internet.

Mehrere Rechner mit denselben Daten: noch nicht. Den Datenordner nicht in OneDrive oder einen ähnlichen Dienst legen, dort kann die Datenbank kaputtgehen.

## Später auf einen Server umziehen

Vereinsheim auf dem Server einrichten, dort anmelden und unter *Einstellungen › Sicherung* einen Sicherungsschlüssel festlegen. Die neueste Sicherung in den Sicherungsordner des Servers kopieren und auf dieser Seite zurückspielen, mit dem Sicherungsschlüssel des Desktop-Programms. Die Bankdaten sind danach mit dem eigenen Schlüssel des Servers verschlüsselt, und du bleibst mit deinem Konto auf dem Server angemeldet. Auf der Befehlszeile (`app.cli restore`) ist danach das Konto des Desktop-Programms das einzige: Gib ihm mit `python -m app.cli set-password local` ein Passwort.

## Der Datenordner

| Datei | Was es ist |
|---|---|
| `vereinsheim.sqlite3` (und `-wal`, `-shm`) | die Datenbank |
| `files/` | gespeicherte Dateien |
| `data.key` | der Schlüssel der Bankdaten. Ohne ihn sind sie nicht lesbar; er steckt in jeder verschlüsselten Sicherung |
| `password.json` | nur bei eingeschaltetem Passwort |
| `backups/` | Sicherungen, solange kein anderer Ordner gewählt ist |
| `logs/` | was das Programm notiert hat; hier zuerst nachsehen, wenn es nicht startet |

Beim Deinstallieren bleibt dieser Ordner liegen. Ein Update ist der neuere Installer, über den alten ausgeführt; vorher eine Sicherung machen.

## Den Installer bauen

GitHub baut die Installer bei jedem veröffentlichten Release und hängt sie daran; von Hand: *Actions › Desktop app › Run workflow*. Oder auf dem System, für das der Installer ist, mit uv, Node LTS, Rust und den [Voraussetzungen](https://v2.tauri.app/start/prerequisites/) von Tauri:

```sh
(cd frontend && npm ci && npm run build)
python3 desktop/scripts/build_server.py     # Python, Pakete, App und Hilfe nach desktop/src-tauri/server
cd desktop && npm ci && npx tauri build
```
