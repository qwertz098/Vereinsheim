# Die Container im Überblick

Was auf dem Server läuft, wenn alles eingeschaltet ist, und wer was erreicht. Zwei Container sind immer da, `caddy` und `app`; die anderen sind freiwillig und kommen einzeln dazu.

!!! tip "Zu viel?"
    Die [Desktop-App](desktop.md) braucht nichts davon: ein Programm auf einem Rechner.

[![Die Container im Vollausbau; die Tabellen darunter sagen dasselbe in Worten](../assets/diagrams/docker-de.svg){ width=960 }](../assets/diagrams/docker-de.svg)

Schwarze Pfeile kommen von außen und nennen den offenen Port. Farbige Linien sind Docker-Netze: Nur Container im selben Netz können miteinander sprechen, und der Pfeil zeigt auf den, der angesprochen wird.

## Die Container

| Container | Was er tut | Eingeschaltet mit |
|---|---|---|
| `caddy` | Der einzige Weg zur App. Zwei Türen: die öffentliche für Homepage, Aufnahmeportal, Mitgliederbereich und persönliche Links; die Verwaltung hinter einem eigenen Port. Holt die HTTPS-Zertifikate. | immer dabei |
| `app` | Vereinsheim selbst: Web-App, API, Datenbank, Hintergrundarbeit. Kein Port davon ist nach außen offen. | immer dabei |
| `vpn` | WireGuard: bringt den Vorstand von außen zu Caddy und sonst nirgendwohin ([VPN](vpn.md)) | `compose.vpn.yaml` |
| `mail` | Der eigene Mailserver des Vereins, Stalwart ([Mailserver](mail.md)) | `compose.mail.yaml` |
| `docs` | Die Dokumentenablage Docs, ein eigenes Programm mit eigenem Stack. Die Datei legt nur das Netz dorthin an ([Docs](docs.md)). | `compose.docs.yaml` |

## Die offenen Ports

| Port | Wer ihn nutzt | Wo er offen ist |
|---|---|---|
| 80, 443 | alle: die öffentlichen Seiten (80 leitet nur auf 443 weiter und wird für Zertifikate gebraucht) | Internet |
| 8443 | der Vorstand: die Verwaltung | nur an der LAN- oder WireGuard-Adresse (`VH_ADMIN_BIND`), **nie** zum Internet |
| 51820/udp | der Vorstand unterwegs, mit der WireGuard-App | Internet; antwortet ohne gültigen Schlüssel niemandem |
| 25, 465, 993 | andere Mailserver (25), Mail-Apps zum Senden (465) und Lesen (993) | Internet |

## Die Netze

| Netz | Wer darin ist | Wofür |
|---|---|---|
| `edge` | `caddy`, `app` | jede Seite und jeder Klick |
| `vpn` | `vpn`, `caddy` | aus dem Tunnel zu den Türen, nicht zur App selbst |
| `mail` | `mail`, `app`, `caddy` | die App verschickt Post und verwaltet Postfächer; Caddy reicht die Zertifikatsprüfung weiter. Dem Mail-Container verweigert die App die Verwaltung. |
| `docs` (heißt `vereinsheim-docs`) | `app`, `docs` | die App übergibt Kopien und sucht; Docs ruft nie zurück. Kein Weg ins Internet. |

`app` und `vpn` teilen kein Netz, nur zwei Volumes: Die App schreibt, wer sich verbinden darf, der Tunnel meldet, was gilt.

## Die Volumes

| Volume | Inhalt | Sicherung |
|---|---|---|
| `data` | Datenbank, Unterlagen, Sicherungen | macht Vereinsheim jede Nacht selbst; Kopien [außerhalb des Servers](data.md) aufbewahren |
| `mail-data`, `mail-etc` | alle Post und die Einstellungen des Mailservers | **nicht** in der Sicherung von Vereinsheim, selbst kopieren |
| `vpn-config`, `vpn-state` | wer sich verbinden darf, und der Stand | schreiben App und Container neu |
| `caddy-data`, `caddy-config` | Zertifikate | entstehen von selbst neu |

## Alles zusammen

Eine Zeile in der `.env` nennt die Dateien, hier alle (weglassen, was du nicht brauchst; unter Windows `;` statt `:`):

```sh
COMPOSE_FILE=compose.yaml:compose.vpn.yaml:compose.mail.yaml:compose.docs.yaml
```

Dann `docker compose up -d`. Vorher einstellen, was jeder Teil braucht; das steht auf seiner Seite. Fang mit den beiden Grundcontainern an und nimm einen Teil nach dem anderen dazu, dann ist klar, wo zu suchen ist, wenn etwas nicht geht.
