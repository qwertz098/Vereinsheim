# Desktop-App: auf einem Rechner ohne Server

Für kleine Vereine gibt es Vereinsheim als gewöhnliches Programm: ein Installer, in dem alles steckt, ohne Docker, ohne Server, ohne Internetadresse. Eine Person arbeitet damit und darf alles. Mehrere Rechner können sich über einen [gemeinsamen Ordner](#mehrere-rechner) abwechseln.

## Den Installer holen

Die Installer hängen an jeder Version unter [Releases auf GitHub](https://github.com/qwertz098/Vereinsheim/releases), unten unter *Assets*:

| Dein Rechner | Datei |
|---|---|
| Windows 10 oder 11 | endet auf `.exe` |
| Mac mit Apple-Chip (M1 oder neuer) | endet auf `.dmg` |
| Debian oder Ubuntu | endet auf `.deb` |

Ist die Liste dort noch leer, ist noch keine Version erschienen: Dann gibt es keinen fertigen Installer, nur den Weg für Entwickler [am Ende dieser Seite](#den-installer-bauen).

## Installieren und starten

1. Den Installer ausführen (`Vereinsheim_…-setup.exe` für Windows 10 und 11). Administratorrechte braucht er nicht. Windows 11 bringt alles mit; auf einem älteren Windows 10 lädt der Installer vielleicht einmal WebView2 von Microsoft aus dem Internet. Das Programm ist nicht signiert: Windows meldet vielleicht „Der Computer wurde durch Windows geschützt“; dann *Weitere Informationen › Trotzdem ausführen* wählen. Auf einem Mac mit Apple-Chip (M1 oder neuer, ab macOS 13) das `.dmg` öffnen und Vereinsheim in *Programme* ziehen; den ersten Start lehnt der Mac ab, dann *Systemeinstellungen › Datenschutz & Sicherheit › Dennoch öffnen* wählen. Ältere Macs mit Intel-Chip gehen nicht. Unter Debian und Ubuntu das `.deb` installieren (Debian 13, Ubuntu 24.04 oder neuer).
2. *Vereinsheim* im Startmenü oder unter *Programme* öffnen. Der erste Start dauert etwas länger.
3. Unter *Abläufe* die *Ersteinrichtung* starten: Sie führt durch Name und Logo, Module, Struktur, Mitglieder, Beiträge und Sicherung. Oder alles einzeln unter *Einstellungen* eintragen.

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

Was andere von außen öffnen würden, braucht einen Server: das Anmeldeportal, der Mitgliederbereich, die Homepage, der eigene Mailserver und die persönlichen Links für Übungsleiter, Helfer, Zustimmungen, Kündigungen und Hallenkalender. Das Programm zeigt davon nichts, auch keine Einstellungen dazu; steht so etwas in einer Einrichtungsdatei, sagt die Vorschau es und lässt es weg. Anwesenheit, Ergebnisse und Helfer trägst du selbst ein, und die Datenschutzerklärung lässt sich ausdrucken. E-Mails gehen wie gewohnt über das Postfach des Vereins hinaus (*Nachrichten › Einstellungen*). Ein Versand läuft nur, solange das Programm offen ist, und geht beim nächsten Start weiter. Dasselbe gilt für die täglichen Arbeiten, etwa Lastschriften als eingezogen zu buchen oder zu erinnern. Sonst geht von selbst nichts ins Internet.

Den Datenordner selbst nicht in OneDrive oder einen ähnlichen Dienst legen, dort kann die Datenbank kaputtgehen. Dafür gibt es den gemeinsamen Ordner.

## Mehrere Rechner

Mehrere Rechner können mit demselben Verein arbeiten, über einen Ordner, den alle erreichen: in OneDrive, Nextcloud oder einem ähnlichen Dienst oder auf einem Netzlaufwerk. **Einer arbeitet, die anderen lesen so lange.** Das ist wie Auschecken, nur von selbst und für den ganzen Verein: Öffnen nimmt ihn, Schließen gibt ihn zurück. Wer wirklich gleichzeitig arbeiten will, nimmt einen Server.

**Einrichten**

1. Auf dem ersten Rechner den Ordner im Menü *Vereinsheim › Gemeinsamer Ordner …* wählen. Liegt schon anderes darin, legt Vereinsheim dort einen eigenen Ordner an. Bei einem Cloud-Dienst einstellen, dass der Ordner immer auf dem Rechner bleibt.
2. Unter *Einstellungen › Mehrere Rechner* dem Rechner einen Namen geben und *Teilen* wählen. Die Daten werden mit dem **Sicherungsschlüssel** verschlüsselt; gibt es noch keinen, legst du ihn hier fest.
3. Auf jedem weiteren Rechner Vereinsheim installieren, denselben Ordner wählen, unter *Einstellungen › Mehrere Rechner* den Sicherungsschlüssel eingeben und *Teilnehmen* wählen. Was auf diesem Rechner war, wird ersetzt; war dort schon etwas eingegeben, wird es vorher gesichert. Der Rechner liest zunächst nur; arbeitet sonst niemand, wähle *Jetzt hier arbeiten*.

**Im Alltag**

- Wer Vereinsheim zuerst öffnet, arbeitet. Die anderen sehen, wer arbeitet, und können alles ansehen, aber nichts ändern. Neue Daten bekommen sie nach wenigen Minuten.
- Schließe Vereinsheim, wenn du fertig bist, oder wähle unter *Einstellungen › Mehrere Rechner* *Bearbeitung abgeben* und lies weiter. Warte dann, bis der Cloud-Dienst fertig ist, bevor du den Rechner ausschaltest.
- Achte auf den Hinweis oben auf der Seite: Solange dort *Hier nur lesen* steht, wird nichts gespeichert, was du eingibst.
- Ist der Ordner beim Schließen nicht erreichbar, sagt Vereinsheim das. Die letzten Änderungen sind dann nur auf diesem Rechner und kommen zu den anderen, wenn du ihn wieder öffnest.
- Hat jemand vergessen zu schließen, wähle *Trotzdem hier arbeiten*. Was der andere Rechner bis dahin geschrieben hatte, ist da.
- Änderungen kommen zwei Minuten nach der letzten in den Ordner, spätestens nach 15 Minuten, und beim Schließen.

**Zwei Stände der Daten.** Haben zwei Rechner gleichzeitig gearbeitet, etwa weil der Cloud-Dienst langsam war oder einer offline, mischt Vereinsheim die Daten nie. Es zeigt beide Stände mit Rechner und Zahl der Änderungen und fragt, welcher gilt. Der andere wird auf dem Rechner gesichert, auf dem er entstanden ist, sobald dieser den gewählten Stand übernimmt: unter *Einstellungen › Sicherung*, zum Aufbewahren markiert.

**Lassen sich die neuesten Daten nicht lesen** (anderer Sicherungsschlüssel, neuere Version von Vereinsheim, beschädigte Datei), steht das auf jeder Seite. Wer gerade arbeitet, kann weitermachen; die Änderungen bleiben so lange auf diesem Rechner. Gib den Schlüssel ein oder installiere das Update, oder wähle *Daten dieses Rechners verwenden*: Dann gilt nicht mehr, was sich nicht lesen ließ.

**Was in dem Ordner liegt**

| Wo | Was es ist |
|---|---|
| `2026/Barkasse`, `2026/Versammlungen`, `2026/Spenden`, `2026/Mitglieder`, `2026/Übungsleiter`, `2026/Qualifikationen` | Belege, Protokolle, Spendenbestätigungen, Anträge, Kündigungen, Erklärungen und Nachweise als normale Dateien, benannt nach Tag und Inhalt |
| `Vereinsheim-Stand` | die verschlüsselten Daten und alle übrigen Dokumente, ebenfalls verschlüsselt; hier bitte nichts ändern. Lesbar sind die Namen der Rechner und wann sie gearbeitet haben. |

Die Dokumente sind zum Lesen da. Vereinsheim behält von jedem eine eigene Kopie: Eine im Ordner geänderte oder gelöschte Datei wird innerhalb einer Stunde wiederhergestellt, solange jemand arbeitet; was in sie hineingeschrieben wurde, ist dann weg. Ein in Vereinsheim gelöschtes Dokument verschwindet auch aus dem Ordner, samt Kopien in den Jahresordnern. Andere Dateien, die du dort ablegst, bleiben. **Wer den Ordner öffnen kann, kann sie lesen**, also gib ihn nur denen frei, die sie sehen dürfen. *Dokumente lesbar im Ordner ablegen* schaltet das aus; dann ist alles verschlüsselt. In Anträgen, Kündigungen und Erklärungen stehen auch Bankverbindungen und Unterschriften. Die Mitgliederdaten selbst, SEPA-Dateien, Kontoauszüge und die Bilder der Homepage sind immer verschlüsselt. Du öffnest sie in Vereinsheim.

- **Datenschutz:** Ein Cloud-Dienst wird Auftragsverarbeiter des Vereins. Schließe seinen Vertrag zur Auftragsverarbeitung ab und trage ihn unter *Einstellungen › Datenschutzerklärung* ein. Gelöschtes bleibt dort noch eine Weile im Papierkorb und im Versionsverlauf; wie lange, stellst du beim Anbieter ein.
- **Der Ordner ist keine Sicherung.** Er macht jeden Fehler mit. Lass die Sicherungen an: Der Rechner, der arbeitet, macht sie.
- **Ein Rechner ist verloren, oder jemand soll nicht mehr teilnehmen?** Nimm beim Cloud-Dienst den Zugang zum Ordner weg, setze unter *Einstellungen › Sicherung* einen neuen Sicherungsschlüssel und gib ihn auf den anderen Rechnern ein. Was auf dem verlorenen Rechner liegt, bleibt dort lesbar: Schütze jeden Rechner mit einem Passwort und verschlüsselter Festplatte.
- **Ein neuer Sicherungsschlüssel** ist auf den anderen Rechnern einmal einzugeben.
- **Updates:** Eine neue Version auf allen Rechnern installieren. Eine ältere kann nicht lesen, was eine neuere geschrieben hat, und sagt das.
- **Ordner verschoben?** Im Menü neu wählen; Vereinsheim erkennt ihn wieder. Ist der neue noch leer, weil seine Dateien unterwegs sind, warte, bis sie da sind.
- *Nicht mehr teilen* lässt die Daten auf diesem Rechner und den Ordner für die anderen.

## Später auf einen Server umziehen

Vereinsheim auf dem Server einrichten, dort anmelden und unter *Einstellungen › Sicherung* einen Sicherungsschlüssel festlegen. Die neueste Sicherung in den Sicherungsordner des Servers kopieren und auf dieser Seite zurückspielen, mit dem Sicherungsschlüssel des Desktop-Programms. Die Bankdaten sind danach mit dem eigenen Schlüssel des Servers verschlüsselt, und du bleibst mit deinem Konto auf dem Server angemeldet. Auf der Befehlszeile (`app.cli restore`) ist danach das Konto des Desktop-Programms das einzige: Gib ihm mit `python -m app.cli set-password local` ein Passwort.

## Der Datenordner

| Datei | Was es ist |
|---|---|
| `vereinsheim.sqlite3` (und `-wal`, `-shm`) | die Datenbank |
| `files/` | gespeicherte Dateien |
| `data.key` | der Schlüssel der Bankdaten. Ohne ihn sind sie nicht lesbar; er steckt in jeder verschlüsselten Sicherung |
| `password.json` | nur bei eingeschaltetem Passwort |
| `shared.json`, `shared-documents.json`, `shared-checked.json` | nur mit gemeinsamem Ordner: woher die Daten dieses Rechners kommen |
| `backups/` | Sicherungen, solange kein anderer Ordner gewählt ist |
| `logs/` | was das Programm notiert hat; hier zuerst nachsehen, wenn es nicht startet |

Beim Deinstallieren bleibt dieser Ordner liegen.

## Aktualisieren

Ein Update ist der neuere Installer, über den alten ausgeführt; vorher eine Sicherung machen. Das Programm bringt die Datenbank dann selbst auf die neue Version. Das ältere Programm kann sie danach nicht mehr öffnen: Mit einem gemeinsamen Ordner alle Rechner aktualisieren.

Startet das Programm nicht und meldet, die Datenbank stamme von einem früheren Entwicklungsstand („earlier development version“), kommen die Daten aus einem Installer von vor dem 22. Dezember 2026, 19:14 Uhr. Sie werden nicht umgewandelt; geändert wurde nichts. Dann die bisherige Version wieder installieren, dort eine Sicherung machen und die Mitgliederliste exportieren. Danach das Programm schließen, den Datenordner umbenennen, die neue Version installieren und die Mitglieder mit dem Listenimport übernehmen. Den umbenannten Ordner und die Sicherung aufheben, bis alles stimmt.

## Den Installer bauen

GitHub baut die Installer bei jedem veröffentlichten Release und hängt sie daran; von Hand: *Actions › Desktop app › Run workflow*. Oder auf dem System, für das der Installer ist, mit uv, Node LTS, Rust und den [Voraussetzungen](https://v2.tauri.app/start/prerequisites/) von Tauri:

```sh
(cd frontend && npm ci && npm run build)
python3 desktop/scripts/build_server.py     # Python, Pakete, App und Hilfe nach desktop/src-tauri/server
cd desktop && npm ci && npx tauri build
```
