# Übergabe an Claude Code (Stand 21.12.2026, 23:30 Uhr)

Für die nächste Sitzung: Diese Datei zuerst lesen, dann `CLAUDE.md`, `docs/testing.md` und die letzten Zeilen von
`docs/decisions.md`. Ist alles hier abgearbeitet, wird die Datei gelöscht.

## Erster Auftrag zum Hineinkopieren

> Lies `docs/UEBERGABE.md` und `CLAUDE.md`. Prüfe zuerst `./ci.sh` und `./ci.sh image` auf `claude/v1`. Mach dann mit
> den Modulzweigen in der dort genannten Reihenfolge weiter: auf den neuesten Stand bringen, fertigstellen, von einem
> Fable-Unterthread prüfen lassen, Befunde mit Regressionstest beheben, zusammenführen, pushen. Fragen an mich immer
> als Karte.

## Stand

`claude/v1` (PR #2) ist vollständig: Alles darin ist gebaut, von Fable geprüft, die Befunde sind behoben. Letzter ganzer
Lauf von `./ci.sh` auf dem Code-Stand `ce1ae24`: 966 Backend-, 66 Frontend- und 30 Browser-Tests grün. Die Korrekturen aus
der Durchsicht des individuellen Touch hat Fable nicht noch einmal angesehen (so wie bei den anderen Modulen auch).

Seitdem dazugekommen, jeweils von Fable geprüft und mit behobenen Befunden: SEPA-Änderungsangaben, Trainingsplan,
Datenschutzerklärung (Generator), Spenden, Arbeitsstunden und Ehrungen, Versammlungen und Gremien.
Zusammengeführt wird im Zweig `int/v1`.

Die übrigen Zweige sind **gebaut, aber nicht von Fable geprüft** oder in Arbeit; sie standen auf dem älteren Stand `c596d88` (vor dem
individuellen Touch und den neuen Paketständen). Je Zweig gibt es einen Entwurfs-PR mit Einzelheiten.

| Reihenfolge | Zweig | Inhalt | Zustand |
|---|---|---|---|
| 1 | `wip/facilities` | Hallen, Inventar, Schlüssel | Browser-Test war rot, Währungswechsel fehlt |
| 2 | `wip/qualifications` | Lizenzen, Führungszeugnis | **WIP:** Oberfläche nie gebaut, zwei unbekannte Testfehler |

Die Reihenfolge ist ein Vorschlag: das Fertigste zuerst. **Jedes Modul braucht beim Zusammenführen** einen Absatz in
`backend/app/privacy/texts.py` (Sie, Du, Englisch; nur was das Modul wirklich speichert), Zeilen zur Speicherdauer dort und
einen Eintrag in `MARK` (`tests/test_privacy.py`); seine Seiten gehören in `ADMIN_PAGES` (`frontend/e2e/app.spec.ts`).

## Vorgehen je Zweig

1. `git rebase claude/v1`. In `docs/decisions.md`, `docs/testing.md` und den Sprachdateien beide Seiten behalten
   (JSON schlüsselweise zusammenführen, nicht zeilenweise). Konflikte gibt es außerdem in `homepage/paths.py` (reservierte
   Namen: Trainingsplan, Arbeitsstunden), `router.ts` (Arbeitsstunden), `demo/__init__.py`,
   `test_demo.py` und `test_registry.py` (Hallen). Nach jedem zusammengeführten Modul kommen `migrations.py`, `modules.py`, `roles.py`,
   `i18n.py` und `main.py` dazu, weil jedes Modul dort eine Zeile ergänzt.
2. An den individuellen Touch anpassen: PDFs über `letterhead.document()` und `letterhead.add_to_footer`; Texte an
   Mitglieder, Eltern und Übungsleiter in beiden Formen (Server: `de` und `de@du`; Web-App: `de.json` und `de-du.json`).
   Die Prüfungen in `./ci.sh` schlagen an, wenn eine Form fehlt.
3. `./ci.sh`. Danach Fable-Durchsicht (nur lesen), Befunde beheben, je Befund ein Test, der ohne die Korrektur
   fehlschlägt, Zeile in `docs/testing.md`.
4. Ins Hauptzweig-Ende einreihen (`git merge --ff-only`), pushen. GitHub baut dann das Image `:v1`.

## Je Zweig: was fehlt

**`wip/facilities`**: `npx playwright test -g "halls"`; Währungswechsel für Werte und Pfand
(`settings.on_currency_change`, Vorbild `competitions/core.py`) mit Test; alle Seiten einmal bei 390 px und am Rechner
ansehen. Offen: Schulferien mitliefern? Blockiert ein nicht zurückgegebener Schlüssel auch das Archivieren? Erinnerungen
ohne Recht „Nachrichten“? Erinnerung bei Ausleihen an Gruppen? Grenzen für Anfragen (20 offene, 180 Tage)?

**`wip/qualifications`**: zuerst `uv run pytest tests/test_registry.py tests/test_demo.py tests/test_basics.py
tests/test_qualifications.py` (zwei unbekannte Fehler, am ehesten der Demo-Test), dann `npx vue-tsc -b` (vermutlich fehlt
`qualifications` in `src/coachLink.test.ts`), `npm test`, `npm run build`, Browser-Tests, Seiten ansehen. Die Gültigkeit der
A-Lizenz (2 Jahre) ist ungeprüft. Offen: Rolle „Kinderschutz“; Helfer mit Führungszeugnis oder Selbsterklärung; bei
fehlendem Nachweis warnen (gebaut) oder sperren?

## Fragen an Kristian aus den zusammengeführten Modulen

Gebaut ist jeweils die vorsichtigste Lesart; Einzelheiten in `docs/decisions.md` („von Kristian zu bestätigen“, 21.12.2026).

- **SEPA-Änderungsangaben:** (a) Mandate, die eine frühere Software schon eingezogen hat, bekommen keine Angaben, bis
  Vereinsheim einmal eingezogen hat; immer mitsenden? (b) Mehrere Änderungen in einer Lastschrift? (c) Neue IBAN bei
  derselben Bank: alte IBAN nennen (gebaut) oder immer SMNDA? (d) Auswahl „gleiches oder neues Mandat“ auch in der API
  erzwingen? (e) Vorgaben 1–6 der Durchsicht (Unterschriftstag nach entferntem Mandat, Löschen der alten IBAN, Storno
  älterer Läufe, eine Referenz je Mandat).
- **Trainingsplan:** (a) Feedback-Link über *Nachrichten* verschicken? (b) Übungsleiter dürfen Übungen vorschlagen?
  (c) Reiter nur online? (d) Statistik nach heutiger Kategorie der Übung? (e) Altershinweis (ab 14 oder Eltern) nur als
  Hinweis? (f) Reiter der Anwesenheit heißt jetzt „Trainingszeiten“; (g) anonyme Antworten nicht im Prüfprotokoll;
  (h) Statistik je Übungsleiter sehen Vorstand und Mitgliederverwaltung; (i) Freitexte bleiben ohne Frist, bis der Plan
  gelöscht wird; (j) 100 Antworten je Link, Netz und Stunde; (k) Helfer dürfen dasselbe wie Übungsleiter; (l) die
  Mitgliederverwaltung ändert auch die Einstellungen.
- **Datenschutzerklärung:** (a) Wer prüft die Rechtstexte fachkundig? (b) Nur der Vorstand erstellt und veröffentlicht?
  (c) Bei Anrede Du auch die Erklärung in Du? (d) Soll jemand erinnert werden, wenn ein Modul oder eine Einstellung den
  Text ändert? (e) O1–O5 der Durchsicht: keine automatische Löschung von Mitgliedern, WhatsApp als Frage, Hinweis
  „Vorlage“ entfällt nur mit Haken, Name der Behörde in Hessen, feste Sätze zu VPN und Zugriffsprotokollen.
- **Spenden:** (a) Wortlaut vor dem ersten Einsatz mit dem amtlichen Vordruck (formulare-bfinv.de) vergleichen: wer?
  (b) Modul anfangs aus, Recht für Vorstand und Kasse; (c) maschinelle Bestätigung mit Faksimile und Hinweis auf die
  Anzeige; (d) Rückdatieren über die Schnittstelle; (e) Sammelbestätigung im laufenden Jahr; (f) Bestätigung auf dem
  Briefkopf mit Aussteller statt Anschrift und ohne eigene Fußzeile. Nicht gebaut: elektronische Übermittlung,
  Sammelbestätigungen für alle auf einmal, Rückspenden, Verbindung zur Handkasse.
- **Arbeitsstunden und Ehrungen:** (a) Zwei Module statt eines? (b) Pflichtstunden anteilig je angefangenem Monat;
  (c) Jubiläen verschieben sich um die Dauer einer Unterbrechung; (d) Fragen A–H der Durchsicht (Leitung bestätigt auch
  eigene Stunden; Mitgliederverwaltung ändert Satz und Befreiungen; Zahler, wenn Familien getrennt zählen;
  Geburtstagsehrungen mit Alter in der Versammlungsliste; verpasste Jubiläen nicht nachgelistet; Helfer-Links einzeln;
  Warteliste bis Schichtbeginn; Familie nach heutigem Stand). Nicht gebaut: Helfer-Links per E-Mail, Erinnerung vor der
  Schicht, Übertrag von Mehrstunden, Ehrungen auf der Website.
- **Versammlungen und Gremien:** (a) Neue Rolle „Schriftführung“? (b) Fristberechnung: volle Tage, 3 Tage Postweg,
  letzter Tag an Wochenende oder Feiertag → Werktag davor; (c) „aktiv“ = in einer Gruppe; (d) ohne Geburtsdatum
  stimmberechtigt; (e) Namen gelöschter Mitglieder bleiben in Protokollen und Ämtern, dauerhaft; (f) unterschriebenes
  Protokoll nie mehr änderbar; (g) Regeln stehen ab dem Eröffnen fest, die weiteren Punkte A ff. der Durchsicht;
  (h) wer gewählt ist, steht im weiteren Wahlgang nicht mehr zur Wahl. Nicht gebaut: Online-Abstimmung, Stimmzettel,
  Satzung als Dokument, Vereinsregister-Anmeldung.

## Danach

- Zahlungsaufforderung **per WhatsApp als Text** (Betrag, Frist, IBAN, Verwendungszweck); von Kristian bestätigt, noch
  nicht gebaut. Texte gibt es in beiden Anredeformen (`owntexts`).
- Offen zum individuellen Touch: automatische E-Mails für Anmeldebestätigung, Zustimmungsanfrage und
  Kündigungsbestätigung? Adressfeld nach DIN 5008 anfangs aus? Dürfen Mitglieder die Nutzungsbedingungen ablehnen?
- Familienverwaltung: Kristian „Schaue später. Lass im todo“.
- Vor Version 0.1.0: Checkliste in `docs/PLAN.md` (eigene Migration für die Modultabellen). Bis dahin ändert sich
  Migration 1; bestehende Testdatenbanken müssen neu angelegt werden.
- Doku-Werkzeug auf Zensical umstellen, sobald es stabil ist (Material endet am 5.5.2027).

## Hier nie getestet (kein Docker in der bisherigen Umgebung)

- `./ci.sh image` und `docker compose up`: Das Image baut und startet nur auf GitHub; Caddy (`caddy/Caddyfile`, auch
  `Caddyfile.demo` und `mail.caddy`) lief noch nie.
- Der Mailserver nur gegen eine Nachbildung von Stalwart. Prüfen: Kodierung von Listen in JMAP, `ReloadSettings`, das eigene
  Konto (`mail_connect`), die Absenderprüfung in Sieve, Zertifikat per HTTP-01.
- SEPA-Dateien gegen die XSD geprüft, aber bei keiner Bank eingereicht. Die Schweizer QR-Rechnung hat kein Prüfwerkzeug von
  SIX gesehen.
- Read the Docs und GitHub Pages.

## So arbeitet Kristian

- Deutsch, kurz. Fragen immer als Karte (AskUserQuestion). Selbstständig weiterarbeiten; hängt etwas, erst anderes tun.
- Opus 5.6 baut und korrigiert, ein eigener Fable-Unterthread prüft nach jedem Schritt: Bedienung, Konventionen,
  Programmierstil, Codequalität, Logik, Randfälle, Wiederverwendung, Sicherheit.
- Unabhängiges parallel in Unterthreads, jeder in eigenem `git worktree` mit eigener `backend/.venv` (nie verlinken). Ganze
  Testläufe nacheinander: `flock /tmp/vh-ci.lock ./ci.sh`. Mit neun gleichzeitig auf zwei Kernen brachen Testläufe ab.
- Pushen auf `claude/v1` ohne Nachfrage. Nach `main` führt nur Kristian zusammen.
- Immer neueste Versionen (`./ci.sh update`); bricht etwas, die Ursache beheben. Kein Altbestand: vor der ersten Version
  keine Übergangslösungen.
- Entscheidungen mit Datum, Grund und Kristians Wortlaut in `docs/decisions.md`; was ein Unterthread selbst entschieden
  hat, als „zu bestätigen“. Antworten eines Unterthreads sind keine Zustimmung von Kristian.
