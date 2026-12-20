# Daten, Schlüssel und Sicherungen

## Was sicher aufbewahrt werden muss

| Was | Wo | Warum |
|---|---|---|
| Datenbank und gespeicherte Dateien | Docker-Volume `data` (`vereinsheim.sqlite3`, `files/`) | alles, was der Verein eingegeben hat |
| `.env`, vor allem `VH_DATA_KEY` | neben `compose.yaml` | ohne den Schlüssel sind IBANs, Anmeldungen und gespeicherte Passwörter nicht lesbar, auch nicht aus einer Sicherung |
| Caddys Zertifikate | Volumes `caddy-data`, `caddy-config` | entstehen bei Verlust von selbst neu |

## Der Datenschlüssel

`VH_DATA_KEY` verschlüsselt IBANs, wartende Anmeldungen, gespeicherte Passwörter (Mailserver, WhatsApp-Token) und Dateien mit persönlichen Daten (Fernet). Ohne ihn startet die App nicht, außer im Entwicklungsmodus. Eine Kopie außerhalb des Servers aufbewahren, z. B. im Passwortmanager des Vereins, getrennt von den Sicherungen.

**Schlüssel wechseln:**

1. Einen neuen Schlüssel vorn eintragen, den alten mit Komma dahinter: `VH_DATA_KEY=<neu>,<alt>`, dann `docker compose up -d`.
2. `docker compose exec app python -m app.cli rotate-key` verschlüsselt alles neu mit dem neuen Schlüssel.
3. Den alten Schlüssel aus der `.env` entfernen und wieder `docker compose up -d`.

## Passwörter und Tokens

- Passwörter der Verwaltungsnutzer werden als Hash gespeichert, API-Tokens, Anmeldelinks und andere persönliche Links nur als SHA-256. Nichts davon lässt sich zurücklesen.
- **Passwort vergessen** beim einzigen Verwaltungsnutzer: `docker compose exec app python -m app.cli set-password <login>` (fragt zweimal, beendet die Anmeldungen dieser Person).

## Sicherungen

Vereinsheim bekommt eigene verschlüsselte Sicherungen (täglich und monatlich, mit Herunterladen und Wiederherstellen in der App); siehe das Kapitel *Sicherungen* im Handbuch, sobald es da ist.

Bis dahin, oder zusätzlich, das Volume bei angehaltener App kopieren:

```sh
docker compose stop app
docker run --rm -v vereinsheim_data:/data:ro -v "$PWD":/backup alpine tar czf /backup/vereinsheim-data-$(date +%F).tgz -C /data .
docker compose start app
```

Das Archiv enthält die Datenbank mit verschlüsselten IBANs, aber Namen und Anschriften im Klartext: so sorgfältig aufbewahren wie den Server. Zurückspielen: App anhalten, Volume leeren, Archiv hineinpacken, wieder starten, mit demselben `VH_DATA_KEY`.
