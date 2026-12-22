# Docs, die Dokumentenablage

Freiwillig: Vereinsheim legt lesbare Kopien ausgewählter Unterlagen in [Docs](https://github.com/qwertz098/docs) ab, das als eigener Stack läuft. Was das bringt und wer was öffnen kann, steht im Handbuch: [Einstellungen › Docs](../guide/settings.md#docs). Hier geht es darum, dass Vereinsheim Docs erreicht; umgekehrt ruft Docs nie Vereinsheim auf.

Docs muss Gruppen ein Leserecht auf die Dokumente einer App geben können (`POST /api/v1/apps/readers`, seit dem 2026-12-22); ein älteres Docs wird mit einer passenden Meldung abgelehnt.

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
4. In Vereinsheim unter *Einstellungen › Docs*: Docs ist `http://docs:8080` (schon eingetragen).

Vereinsheim zuerst starten: Das Netz gehört ihm. Um das Netz wieder zu entfernen, zuerst Docs anhalten oder die Datei aus dessen `COMPOSE_FILE` nehmen.

| | |
|---|---|
| Netz | `vereinsheim-docs`, nur die App und Docs, kein Weg ins Internet; `VH_DOCS_NET`, falls `172.31.253` belegt ist |
| Was Docs erreicht | nichts: Es stellt Vereinsheim keine Frage, und die Verwaltung wird diesem Netz verweigert |
| Was Vereinsheim erreicht | Docs mit dem Dienst-Token, das nur die Dokumente der App `vereinsheim` öffnet |

## Auf verschiedenen Servern

Docs unter seiner `https://`-Adresse braucht keine zusätzliche Datei und keinen Weg zurück zu Vereinsheim. Unverschlüsseltes `http://` geht nur zu Adressen im eigenen Netz.

## Sicherungen

Die Originale sind in der Sicherung von Vereinsheim; für das Wiederherstellen des Vereins wird Docs nicht gebraucht. Das Dienst-Token liegt mit `VH_DATA_KEY` verschlüsselt. Nach dem Einspielen hält die Verbindung an, bis der Vorstand sie fortsetzt, ebenso bei einer Sicherung, die auf einem anderen Server ausprobiert wird: Dort *Verbindung hier vergessen* wählen, nie *Fortsetzen*. Zwei Installationen am selben Docs löschen sich gegenseitig die Kopien.

## Wer in Docs selbst liest

Zum Suchen und Öffnen braucht niemand ein Konto in Docs: Das geschieht in Vereinsheim, nach dessen Rollen. Ein Konto in Docs mit demselben Anmeldenamen wie hier öffnet nichts.

Die Administratoren von Docs können dort einer **Gruppe** das Leserecht auf die Unterlagen der App `vereinsheim` geben: *Administration › Personen › Gruppen*. Ihre Mitglieder finden und lesen dann dort **alle** Kopien, gleich welcher Art und welche Rolle sie hier haben, und ändern keine. Anfangs hat das keine Gruppe. Auch wer den Server von Docs betreibt oder dessen Sicherungen hat, kann die Kopien lesen.
