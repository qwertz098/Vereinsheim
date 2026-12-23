# Betrieb und Installation

Wie Vereinsheim auf einem Server läuft: was es braucht, wie es eingerichtet wird, wie es aktuell bleibt und wie seine Daten sicher bleiben. Geschrieben für die Person, die sich um den Server kümmert; die App selbst beschreibt das [Handbuch](../guide/index.md).

!!! tip "Keine Erfahrung mit Servern?"
    Dann brauchst du diese Seiten nicht: Die [Desktop-App](desktop.md) ist ein gewöhnliches Programm für einen Rechner, ohne Docker und ohne Server.

!!! warning "Ohne Gewähr"
    Vereinsheim wird ohne Garantie und ohne Gewährleistung bereitgestellt; der Betrieb erfolgt auf eigenes Risiko (GNU AGPL-3.0, Abschnitte 15 und 16). Wer Vereinsheim betreibt, ist selbst für Server, Sicherungen und den Schutz der Mitgliederdaten verantwortlich.

- [Desktop-App](desktop.md) – ein Rechner ohne Server, der einfachste Weg.
- [Installation](installation.md) – Voraussetzungen, erster Start, die zwei Türen, WireGuard/LAN.
- [Die Container im Überblick](containers.md) – ein Schaubild von allem, was laufen kann, mit Netzen, Ports und Volumes.
- [VPN](vpn.md) – die Verwaltung von außen erreichen, Einladungen per QR-Code.
- [Einstellungen](environment.md) – jeder Schlüssel der `.env`.
- [Aktualisieren und zurückgehen](updates.md) – neue Versionen, zurück zu einer früheren.
- [Daten, Schlüssel und Sicherungen](data.md) – was sicher aufbewahrt werden muss, der Datenschlüssel, Passwörter.
- [Mailserver](mail.md) – E-Mails versenden.
- [Docs](docs.md) – lesbare Kopien ausgewählter Unterlagen in der Dokumentenablage des Vereins.
- [Öffentliche Demo](demo.md) – der erfundene Demo-Verein, offen für alle, jede Nacht zurückgesetzt.

## Auf einen Blick

Ohne die freiwilligen Teile laufen zwei Container; das [Schaubild](containers.md) zeigt alle.

| Teil | Was es ist |
|---|---|
| `app` | Ein Image `${REGISTRY:-local}/vereinsheim-app:${TAG:-latest}`: die API (FastAPI) und die gebaute Web-App. Läuft als Benutzer ohne Sonderrechte auf einem schreibgeschützten Dateisystem. |
| `caddy` | `caddy:2-alpine` davor: HTTPS-Zertifikate (Let's Encrypt bei einer echten Domain), die öffentliche Seite auf 80/443 und die Verwaltung auf 8443. |
| `data` | Docker-Volume mit der SQLite-Datenbank `vereinsheim.sqlite3` und gespeicherten Dateien. Kein Datenbankserver. |
| `.env` | Alle Einstellungen und der Datenschlüssel; nie in Git. |
