# Daten, Schlüssel und Sicherungen

## Was sicher aufbewahrt werden muss

| Was | Wo | Warum |
|---|---|---|
| Datenbank und gespeicherte Dateien | Docker-Volume `data` (`vereinsheim.sqlite3`, `files/`) | alles, was der Verein eingegeben hat |
| `.env`, vor allem `VH_DATA_KEY` | neben `compose.yaml` | ohne den Schlüssel sind IBANs, Anmeldungen und gespeicherte Passwörter nicht lesbar, auch nicht aus einer Sicherung |
| Der Sicherungsschlüssel | in der App gesetzt (*Einstellungen › Sicherung*), beim Verein aufbewahrt | ohne ihn sind Sicherungen nicht lesbar |
| Mailserver (Modul *Mail*) | Volumes `mail-data`, `mail-etc` | alle E-Mails; nicht in der Sicherung von Vereinsheim |
| Caddys Zertifikate | Volumes `caddy-data`, `caddy-config` | entstehen bei Verlust von selbst neu |

## Der Datenschlüssel

`VH_DATA_KEY` verschlüsselt IBANs, wartende Anmeldungen, gespeicherte Passwörter (Mailserver, WhatsApp-Token) und jede gespeicherte Datei: Anträge, Belege, Protokolle, SEPA-Dateien, Bilder (Fernet). *Einstellungen › Sicherung › Unterlagen auf dem Server* schaltet die Verschlüsselung der Dateien aus; alles andere bleibt verschlüsselt. Namen, Anschriften und die übrigen Eingaben liegen unverschlüsselt in der Datenbank, und der Schlüssel liegt auf demselben Server. Die Verschlüsselung der Dateien schützt ein kopiertes Volume oder eine Sicherung, nicht einen übernommenen Server: Zusätzlich die Festplatte des Servers verschlüsseln (LUKS). Ohne ihn startet die App nicht, außer im Entwicklungsmodus. Eine Kopie außerhalb des Servers aufbewahren, z. B. im Passwortmanager des Vereins, getrennt von den Sicherungen.

**Schlüssel wechseln:**

1. Einen neuen Schlüssel vorn eintragen, den alten mit Komma dahinter: `VH_DATA_KEY=<neu>,<alt>`, dann `docker compose up -d`.
2. `docker compose exec app python -m app.cli rotate-key` verschlüsselt alles neu mit dem neuen Schlüssel.
3. Den alten Schlüssel aus der `.env` entfernen und wieder `docker compose up -d`.

## Passwörter und Tokens

- Passwörter der Verwaltungsnutzer werden als Hash gespeichert, API-Tokens, Anmeldelinks und andere persönliche Links nur als SHA-256. Nichts davon lässt sich zurücklesen.
- **Passwort vergessen** beim einzigen Verwaltungsnutzer: `docker compose exec app python -m app.cli set-password <login>` (fragt zweimal, beendet die Anmeldungen dieser Person).

## Sicherungen

Vereinsheim macht selbst verschlüsselte Sicherungen: jede Nacht in den Sicherungsordner (`/data/backups` im Volume `data` oder `VH_BACKUP_DIR`, z. B. ein in den Container eingebundenes NAS), jede geprüft, 14 tägliche und 12 monatliche bleiben, auf Wunsch zusätzlich in ein privates Git-Repository, mit Herunterladen und Wiederherstellen in der App (nur Rolle *Sicherung*). Einrichten und Wiederherstellen, auch auf einem neuen Server, beschreibt das Handbuch: [Einstellungen › Sicherungen](../guide/settings.md#sicherungen).

Was die Sicherung **nicht** enthält und selbst aufbewahrt wird:

- `VH_DATA_KEY` und der **Sicherungsschlüssel** (in der App gesetzt): beide außerhalb des Servers, zusammen. Wiederherstellen braucht beide.
- Die Volumes `mail-data` und `mail-etc` des Mailservers, wenn das Modul *Mail* genutzt wird: Mail-Container anhalten oder Snapshot, dann wie unten kopieren.

Jetzt sichern und eine Sicherung prüfen (die App läuft weiter; Sicherungen liegen im Container unter `/data/backups` oder in `VH_BACKUP_DIR`):

```sh
docker compose exec app python -m app.cli backup
docker compose exec app python -m app.cli test-restore /data/backups/<name>.vhbak
```

Alle Unterlagen entschlüsselt und mit lesbaren Namen herausholen (nicht verschlüsselt: die ZIP-Datei sicher aufbewahren):

```sh
docker compose exec app python -m app.cli export-documents /data/unterlagen.zip de
docker compose cp app:/data/unterlagen.zip .
docker compose exec app rm /data/unterlagen.zip
```

Eine Sicherungsdatei aus dem aktuellen Ordner des Servers zurückspielen. Vorher die App anhalten:

```sh
docker compose stop app
```

In eine neue, leere Installation:

```sh
docker compose run --rm -v "$PWD/<name>.vhbak:/restore.vhbak:ro" app python -m app.cli restore /restore.vhbak
```

Über eine Installation, die schon Daten hat (ihr Stand wird vorher gesichert):

```sh
docker compose run --rm -v "$PWD/<name>.vhbak:/restore.vhbak:ro" app python -m app.cli restore /restore.vhbak --replace
```

Danach wieder starten:

```sh
docker compose up -d
```

Das Zurückspielen fragt nach dem Sicherungsschlüssel.

Ein Volume lässt sich immer von Hand kopieren, solange sein Container angehalten ist:

```sh
docker compose stop app
docker run --rm -v vereinsheim_data:/data:ro -v "$PWD":/backup alpine tar czf /backup/vereinsheim-data-$(date +%F).tgz -C /data .
docker compose start app
```

So ein Archiv enthält Namen und Anschriften im Klartext: so sorgfältig aufbewahren wie den Server.
