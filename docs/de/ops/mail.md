# Mailserver

Vereinsheim versendet E-Mails (Nachrichten, Anmelde- und Bestätigungslinks, Tests) auf einem von zwei Wegen:

- **Über ein SMTP-Konto** des Vereins bei seinem Anbieter (Vorgabe). Eingestellt in der App, nicht in der `.env`: *Nachrichten › Einstellungen › E-Mail (SMTP)*. Das Passwort wird mit `VH_DATA_KEY` verschlüsselt gespeichert. Der Server muss den Mailserver des Anbieters erreichen (ausgehend Port 587 oder 465); eine Anmeldung ohne Verschlüsselung wird verweigert, außer der Mailserver läuft auf demselben Rechner.
- **Über den eigenen Mailserver des Vereins** (Modul *Mail*, optional): ein Stalwart-Container neben Vereinsheim, mit Funktionsadressen, Postfächern und Verteilern, die Vereinsheim verwaltet. Das Kapitel [Mailserver](../guide/mail-server.md) im Handbuch beschreibt die Einrichtung Schritt für Schritt; hier steht, was den Server betrifft.

## Der eigene Mailserver auf dem Server

| | |
|---|---|
| Compose-Datei | `compose.mail.yaml`, eingeschaltet mit `COMPOSE_FILE=compose.yaml:compose.mail.yaml` in der `.env` (Windows: `;` statt `:`), dann `docker compose up -d` |
| Image | `stalwartlabs/stalwart:v1` (AGPL-3.0, eigener Container; Hauptversion wegen des Datenformats festgelegt) |
| Einstellungen | `VH_MAIL_DOMAIN`, `VH_MAIL_HOST`, `VH_MAIL_ADMIN_PASSWORD` (nur für den ersten Zugang), `VH_MAIL_BIND`, `VH_MAIL_NET`, `VH_MAIL_CPUS`, `VH_MAIL_MEM` ([Einstellungen](environment.md)) |
| Ports | 25 (SMTP von anderen Servern), 465 (Senden mit TLS: Handys und Vereinsheim), 993 (IMAP mit TLS), aus dem Internet erreichbar; Port 80 bleibt bei Caddy, das die Zertifikatsprüfung weiterreicht |
| Verwaltung | Die Verwaltungs-API von Stalwart (Port 8080) nur im Netz `mail`, nie veröffentlicht; dem Netz des Mail-Containers verweigert die App die Verwaltung |
| Daten | Volumes `mail-data` und `mail-etc`: **nicht** in der Sicherung von Vereinsheim, getrennt sichern ([Daten, Schlüssel und Sicherungen](data.md)) |

**DNS:** Der MX-Eintrag der Domain schickt all ihre Post an diesen Server; die App nennt jeden Eintrag (A, MX, SPF, DKIM, DMARC, Autoconfig, SRV und PTR für direkte Zustellung). An einem Heimanschluss oder ohne feste Adresse über das Relay des Anbieters senden (*Mail › Einstellungen › Ausgehende Post*).

**Aktualisieren:** Nach einem neuen Image des Mailservers innerhalb von v1 muss Stalwart seinen Rollen einmal neue Rechte geben:

1. `docker compose pull && docker compose up -d --force-recreate`
2. In der `.env`: `STALWART_UPDATE_ROLE_PERMISSIONS=1`, dann `docker compose up -d mail` (der Container startet damit neu).
3. In der `.env` wieder leeren (`STALWART_UPDATE_ROLE_PERMISSIONS=`), dann `docker compose up -d mail`.

Vereinsheim warnt unter *Mail › Überblick*, wenn der Server eine andere Hauptversion als 1 meldet. Stalwart 1.3 nennt seine Version dort nicht; `docker compose logs mail` zeigt sie beim Start.

**Dem Konto von Vereinsheim fehlen Rechte:** Eine neue Version von Vereinsheim kann Rechte auf dem Mailserver brauchen, die ihr Konto noch nicht hat. *Mail › Überblick* sagt es dann; Adressen und Verteiler folgen weiter, aber Postfächer lassen sich nicht anlegen, ändern oder sperren (auch die von Ausgetretenen nicht), und die Einstellungen für ausgehende Post bleiben, wie sie sind. Einmalig:

1. In der `.env` ein neues zufälliges `VH_MAIL_ADMIN_PASSWORD` setzen (mindestens 24 Zeichen), dann `docker compose up -d`.
2. *Mail › Einstellungen › Zugang › Eigenes Konto anlegen*.
3. `VH_MAIL_ADMIN_PASSWORD` wieder aus der `.env` entfernen, dann `docker compose up -d`: Ohne es hat Stalwart keinen Notfall-Administrator.

**Gut zu wissen für den Server:**

- **Relay:** Das Passwort des Anbieters geht nur über eine verschlüsselte Verbindung mit gültigem Zertifikat hinaus. Ist das Zertifikat des Anbieters falsch oder fehlt es, wartet die Post in der Warteschlange (höchstens drei Tage), und `docker compose logs mail` nennt den Grund. Wer die Verschlüsselung ausgehender Post auf dem Mailserver von Hand ändert, schaltet damit das Relay für Vereinsheim ab: Ohne die eigene Regel leitet es keine Post dorthin.
- **Zertifikat:** Der Mailserver meldet sich beim ersten Abgleich bei Let's Encrypt an und braucht dann einen Weg ins Internet. Misslingt das, steht es im Protokoll des Abgleichs, und der nächste Abgleich versucht es wieder. Bis das Zertifikat da ist, warnen Mail-Apps, und Vereinsheim verschickt nichts über diesen Server.
- **Grenzen von Stalwart** (seine Vorgaben): fünf Verbindungen je Sekunde von einer Adresse, zehn Nachrichten je Verbindung (Vereinsheim öffnet von selbst eine neue).
- **Fragt andere Server:** Stalwart selbst holt beim Start seine Weboberfläche und Listen von IP-Adressbereichen von GitHub. Ohne Weg dorthin läuft es genauso und schreibt einen Fehler ins Protokoll.
