# Docs, die Dokumentenablage

Freiwillig: Vereinsheim legt lesbare Kopien ausgewählter Unterlagen in [Docs](https://github.com/qwertz098/docs) ab, das als eigener Stack läuft. Was das bringt und wer was öffnen kann, steht im Handbuch: [Einstellungen › Docs](../guide/settings.md#docs). Hier geht es darum, dass sich beide erreichen.

Docs braucht die Anbindung für beliebige Apps (`POST /api/v1/apps/links`); ein älteres Docs wird mit einer passenden Meldung abgelehnt. Docs muss mit Anmeldung laufen (`DOCS_AUTH` nicht `none`): Ohne sie fragt es nie, wer lesen darf, und niemand kann die Kopien öffnen.

## Beide auf einem Server

1. In der `.env` von Vereinsheim: `COMPOSE_FILE=compose.yaml:compose.docs.yaml` (Windows: `;` statt `:`; mit dem Mailserver alle drei Dateien nennen), dann `docker compose up -d`. Damit entsteht das Netz `vereinsheim-docs`.
2. Docs in das Netz aufnehmen: neben die `compose.yaml` von Docs eine Datei `compose.vereinsheim.yaml` legen

    ```yaml
    services:
      docs:
        networks:
          vereinsheim: {}
    networks:
      vereinsheim:
        external: true
        name: vereinsheim-docs
    ```

    und sie in der `.env` von Docs eintragen: `COMPOSE_FILE=compose.yaml:compose.vereinsheim.yaml`, dann dort `docker compose up -d`.
3. In Docs unter *Administration › Apps*: ein Dienst-Token für die App `vereinsheim`.
4. In Vereinsheim unter *Einstellungen › Docs*: Docs ist `http://docs:8080`, Vereinsheim ist `http://vereinsheim:8000` (beides ist schon eingetragen).

Vereinsheim zuerst starten: Das Netz gehört ihm. Um das Netz wieder zu entfernen, zuerst Docs anhalten oder die Datei aus dessen `COMPOSE_FILE` nehmen.

| | |
|---|---|
| Netz | `vereinsheim-docs`, nur die App und Docs, kein Weg ins Internet; `VH_DOCS_NET`, falls `172.31.253` belegt ist |
| Was Docs erreicht | eine Frage, `POST /api/v1/docs/can-read`, mit einem eigenen Token, das Vereinsheim beim Verbinden erzeugt; die Verwaltung wird diesem Netz verweigert |
| Was Vereinsheim erreicht | Docs mit dem Dienst-Token, das nur die Dokumente der App `vereinsheim` öffnet |

## Auf verschiedenen Servern

Docs unter seiner `https://`-Adresse braucht keine zusätzliche Datei. Docs muss aber auch Vereinsheim erreichen, und die öffentliche Seite beantwortet seine Frage nicht: Es braucht einen Weg zur Verwaltungsseite (WireGuard oder LAN, Port 8443, ein Zertifikat, dem Docs vertraut) oder zur App im eigenen Netz. Unverschlüsseltes `http://` geht nur zu Adressen im eigenen Netz.

## Auf dem Server von Docs festgelegt

Legt der Betreiber von Docs die Anbindung in dessen Umgebung fest (`DOCS_APP_VEREINSHEIM_URL`, `DOCS_APP_VEREINSHEIM_CAN_READ_TOKEN`), den Wert der zweiten unter *Einstellungen › Docs* bei *Mehr › Lese-Token* eintragen.

## Sicherungen

Die Originale sind in der Sicherung von Vereinsheim; für das Wiederherstellen des Vereins wird Docs nicht gebraucht. Das Dienst-Token liegt mit `VH_DATA_KEY` verschlüsselt. Nach dem Einspielen hält die Verbindung an, bis der Vorstand sie fortsetzt, ebenso bei einer Sicherung, die auf einem anderen Server ausprobiert wird: Dort *Verbindung hier vergessen* wählen, nie *Fortsetzen*. Zwei Installationen am selben Docs löschen sich gegenseitig die Kopien.

## Konten

Docs fragt nach einer Person über den Anmeldenamen. Wer in Docs (oder dessen Anmeldedienst) Konten verwaltet, kann eines mit dem Anmeldenamen eines Vorstandsmitglieds anlegen und dann dessen Kopien lesen. Diese Aufgabe nur Leuten geben, die sie sehen dürften, oder einen Anmeldedienst für beide nutzen.
