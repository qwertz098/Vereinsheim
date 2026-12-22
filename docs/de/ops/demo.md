# Öffentliche Demo

Eine öffentliche Demo zeigt Vereinsheim mit einem erfundenen Verein: *Die Vereinsheimer e. V.* auf Deutsch und den
*Sporting Chance Club* auf Englisch. Jede und jeder kann die Verwaltung ohne Passwort öffnen, sie ausprobieren und die
Demo zurücksetzen. Nichts verlässt den Server.

**Wir übernehmen keine Garantie oder Gewährleistung; Betrieb und Nutzung der Demo erfolgen auf eigenes Risiko.** Die
Demo zeigt diesen Hinweis auf jeder Seite.

## Was der Demo-Modus macht

`VH_DEMO=1` schaltet ihn ein:

- **Kein Passwort, ein Vorstand für alle.** Alle Besucher sind der Benutzer „Demo-Vorstand“ (`demo`) mit allen
  Rechten, egal was sein Konto sagt; Cookies und API-Tokens werden nicht ausgewertet. Anmelden, die
  Ersteinrichtungsseite, Konten, Rollen, API-Tokens sowie eigener Name und eigenes Passwort werden abgelehnt („Nicht
  in der Demo“), damit niemand die anderen aussperren kann. Die Sprachumschaltung geht.
- **Nichts wird versendet.** Nachrichten stehen als „würde gesendet (Demo)“ im Protokoll und erreichen nie den
  SMTP-Server oder die WhatsApp Cloud API; SMTP-Test, Mailserver (Stalwart) und das Hochladen von Sicherungen in Git
  lehnen ab. Dahinter verweigert die App jede Verbindung, jedes Datagramm und jede Namensauflösung zu einem anderen
  Rechner sowie das Starten anderer Programme (ein Audit-Hook von Python), und in `compose.demo.yaml` hängt die App an
  einem internen Netz ohne Weg nach draußen. WhatsApp-Links „von Hand“ öffnen das eigene WhatsApp der Besucher mit
  einer Nummer aus dem Bereich für Filme und Serien (+44 7700 900xxx). Eine SEPA-Einreichung gibt es nicht:
  Vereinsheim schreibt nur die Datei.
- **Keine echten Daten.** Öffentliche Formulare (Anmeldung, Zustimmung, Kündigung, Abbestellen, Postfach-Passwort)
  zeigen zuerst den Hinweis „Das ist eine Demo, bitte nichts Echtes eingeben“, der bestätigt werden muss. Angenommen
  werden nur die erfundenen IBANs der Demo (Mitglieder, Anmeldungen, Mitgliederimport, Gläubigerkonto des Vereins).
  Name, Kurzname und Logo des Vereins bleiben; die Farben lassen sich ändern. Neue persönliche Links (Anmeldung,
  Zustimmung, Kündigung, Postfach-Passwort, Übungsleiter-Links) werden abgelehnt; die angelegten
  funktionieren. Auf der Website lassen sich Layout und Schriften ändern, nicht aber eigenes CSS, die Texte des
  Titelbilds und die Beschreibung. Suchmaschinen bleiben
  draußen (`robots.txt`, `X-Robots-Tag: noindex`).
- **Grenzen.** Anfragen mit höchstens `VH_DEMO_MAX_BODY` Bytes (Vorgabe 2 MB, gezählt, wie sie ankommen); höchstens 60
  Änderungen pro Minute je Adresse; enthält der Datenordner mehr als `VH_DEMO_MAX_DATA_MB` (Vorgabe 200 MB), nimmt die
  Demo bis zum nächsten Reset keine Änderungen mehr an (der Reset selbst geht). Sicherungen sind abgeschaltet: keine
  nächtliche Sicherung, kein Erstellen, Wiederherstellen, Herunterladen oder Hochladen.
- **Ein Hinweis auf jeder Seite:** Demo, erfundene Daten, nächtlicher Reset, nichts wird versendet, keine Garantie oder
  Gewährleistung, der letzte Reset und ein Knopf **Demo zurücksetzen**. Auf dem Handy ist er eine Zeile mit „Mehr“;
  beim ersten Besuch steht einmal alles da.
- **Nur mit dem Demo-Verein.** Beim Start füllt die App eine leere Datenbank. Jede andere Datenbank verhindert den
  Start, auch eine, die zum Ausprobieren gefüllt wurde (siehe unten): Der Demo-Modus öffnet nie ohne Passwort Daten,
  die echt sein könnten.
- `VH_ADMIN_NETS=0.0.0.0/0,::/0` (jede Adresse darf in die Verwaltung) ist nur zusammen mit `VH_DEMO=1` erlaubt.
  `VH_BACKUP_DIR` gilt in der Demo nicht.

## Der Demo-Verein

Bereiche (Ballsport, Turnen, Schach) mit fünf Gruppen, 18 Mitglieder mit Wortspielen als Namen (Rainer Zufall,
Klara Fall, Anna Nass … / Justin Case, Sue Flay, Paige Turner …), drei Familien mit Erziehungsberechtigten,
Beitragsregeln für Halbjahre mit Kinder-, Familien- und Aufnahmebeitrag, ein abgeschlossener Beitragslauf des letzten
Halbjahrs mit SEPA-Datei, ein Zahler ohne Mandat und einer, der bar zahlt, ein Ehrenmitglied ohne Beitrag, zwei
Anmeldungen, die auf den Vorstand warten, und ein offener Anmeldelink, Zustimmungen samt Fotos je Ort, eine
Kündigung, ein ehemaliges Mitglied, zwei Nachrichten und für das Mail-Modul Funktionsadressen (Vorstand, Kasse, je
Bereich eine) und ein Verteiler (keine Postfächer: Die Demo hat keinen Mailserver) sowie eine Website im Layout
„klassisch“: Startseite, Verein und Vorstand, je Bereich eine Seite, ein Kalender mit drei Terminen und ein Blog mit
zwei Beiträgen (Fotos zeigen nur Landschaften, keine Menschen) und ein Übungsleiter-Link, dazu Anwesenheitslisten:
ein Wochenplan für jede Gruppe, eine Pause, etwa ein Monat Anwesenheit und die Zustimmung für das Adressbuch der
Übungsleiter. Die Farben sind die des
Demo-Vereins, das Logo ist das Vereinsheim-Zeichen in diesen Farben.

Alles ist erfunden: Adressen in erfundenen Orten, E-Mail-Adressen unter `example.org`, Handynummern aus Ofcoms Bereich
für Filme und Serien, IBANs mit der Bankleitzahl 00000000 (deutsche Bankleitzahlen beginnen mit ihrem Clearinggebiet
1–8; zufällig könnte es ein solches Konto trotzdem irgendwo geben, was nichts ausmacht, weil die Demo nichts an eine
Bank schickt), Gläubiger-ID `DE98ZZZ09999999999` (die Test-ID der Bundesbank). Die Daten richten sich nach dem
heutigen Tag, die Demo wirkt also jeden Tag aktuell.

## Betrieb

Immer mit eigener Einstellungsdatei, nie mit der `.env` eines echten Vereins:

```sh
cp .env.example .env.demo      # VH_SITE (eine echte Domain bekommt ein Zertifikat), VH_DATA_KEY, VH_HSTS=on bei Domain
docker compose --env-file .env.demo -f compose.demo.yaml up -d --build
```

`--env-file .env.demo` liefert die Variablen der Compose-Datei, und beide Container lesen dieselbe Datei. Der Stack hat
einen eigenen Projektnamen (`vereinsheim-demo`), ein eigenes Datenvolume und eigene Netze und teilt nichts mit einem
echten Verein auf derselben Maschine; den Demo-Modus auf einer Datenbank mit anderen Daten lehnt die App ohnehin ab.
Caddy nimmt `caddy/Caddyfile.demo`: eine öffentliche Seite, die alles als Verwaltungsseite an die App weitergibt,
`noindex`, HSTS nur mit `VH_HSTS=on`. Die Demo braucht genau einen App-Prozess (das Image startet einen; kein
`--workers`): Wartezeit des Resets, Änderungsgrenze und Reset-Zeitplan liegen in seinem Speicher.

| Schlüssel | Vorgabe | Bedeutung |
|---|---|---|
| `VH_DEMO` | setzt die Compose-Datei auf `1` | Demo-Modus |
| `VH_EDGE_NET` | `172.31.252` | privates Netz zwischen Caddy und der Demo-App (ein echter Verein nutzt `172.31.250`, sein Mailserver `172.31.251`) |
| `VH_DEMO_LANG` | `de` | Sprache des Demo-Vereins (`de` oder `en`); ein zweiter Stack mit `en` ergibt eine englische Demo |
| `VH_DEMO_RESET_AT` | `03:30` | täglicher Reset, Vereinszeit (`VH_TIMEZONE`, Vorgabe Europe/Berlin) |
| `VH_DEMO_RESET_HOURS` | `0` | zusätzlich so viele Stunden nach dem letzten Reset zurücksetzen (für viel besuchte Demos); `0`: nur täglich |
| `VH_DEMO_MAX_BODY` | `2000000` | größte Anfrage in Bytes |
| `VH_DEMO_MAX_DATA_MB` | `200` | darüber nimmt die Demo bis zum nächsten Reset keine Änderungen an |

Zwei Stacks auf einer Maschine (ein echter Verein und eine Demo, oder Demos in beiden Sprachen) können sich die Ports 80
und 443 nicht teilen: Jeder bekommt mit `VH_PUBLIC_BIND` eine eigene Adresse. Eine zweite Demo braucht außerdem einen
eigenen Ordner, einen eigenen Projektnamen (`docker compose -p vereinsheim-demo-en …`) und ein eigenes `VH_EDGE_NET`.

Die Sprache der Oberfläche lässt sich in der Demo wie überall umschalten; die Daten des Vereins bleiben in der
Sprache, in der er angelegt wurde.

**Die Demo aktualisieren:** die neuesten Dateien holen (`git pull`), dann

```sh
docker compose --env-file .env.demo -f compose.demo.yaml up -d --build --force-recreate
```

`--force-recreate` braucht es für eine geänderte Caddyfile oder ein geändertes Netz ([Aktualisieren](updates.md)).

## Zurücksetzen

Ein Reset baut einen frischen Demo-Verein in einer neuen Datenbankdatei neben der laufenden (nichts davon erreicht die
laufende Datenbank oder den Hintergrund-Worker) und kopiert ihn dann in einem Schritt über die laufende Datenbank
(Backup-Schnittstelle von SQLite, unter der Schreibsperre der Datenbank): Jede Anfrage sieht entweder den alten oder
den neuen Verein. Während ein Hintergrundauftrag oder eine Sicherung läuft, wird er abgelehnt; der Sicherungsordner
ist dabei gesperrt und der Worker angehalten. Alles vom alten Verein verschwindet: seine Dateien (SEPA-Dateien, PDFs,
Uploads), Sicherungen, Reste von Wiederherstellungen, Downloads, Sicherungsstand und Schlüssel (diese vor dem Bauen,
damit eine volle Platte ihn nicht aufhält). Offene Seiten bemerken den Reset bei ihrer nächsten Anfrage, melden „Die
Demo wurde zurückgesetzt“ und beginnen auf der ersten Seite.

- **Von selbst:** jeden Tag um `VH_DEMO_RESET_AT` und, falls gesetzt, alle `VH_DEMO_RESET_HOURS` Stunden. Ein Server,
  der zu dieser Zeit nicht lief, holt den Reset nach, sobald er wieder läuft.
- **Durch den Betreiber:** `docker compose --env-file .env.demo -f compose.demo.yaml exec app python -m app.demo
  reset` (`--lang en` für den englischen Verein). Außerhalb des Demo-Modus abgelehnt.
- **Durch Besucher:** der Knopf **Demo zurücksetzen** im Hinweis, nach einer Rückfrage. Er braucht kein Konto,
  höchstens einmal in fünf Minuten für alle zusammen.

## Vereinsheim lokal ausprobieren

`python -m app.demo seed --lang de|en` (ohne `VH_DEMO`) füllt eine *leere* Datenbank mit demselben Verein als
*Beispiel*: Die Ersteinrichtungsseite fragt dann nach dem ersten Verwaltungsnutzer, und ab da gelten die Daten als die
des Vereins. Der Demo-Modus öffnet eine Beispiel-Datenbank nie. Eine nicht leere Datenbank wird abgelehnt; `--replace`
wirft alles darin weg (vorher sichern).

## Weitere Module

Module, die noch auf anderen Branches liegen (Vereins-Homepage), fügen ihren Teil hinzu, sobald sie zusammengeführt
sind: Der Seed ruft ihr `demo_seed(ctx, lang)` auf, wenn es das Modul gibt, und überspringt es sonst.
