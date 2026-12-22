# Übergabe an Claude Code (Stand 22.12.2026)

Für die nächste Sitzung: Diese Datei zuerst lesen, dann `CLAUDE.md`, `docs/testing.md` und die letzten Zeilen von
`docs/decisions.md`. Ist alles hier abgearbeitet, wird die Datei gelöscht.

## Erster Auftrag zum Hineinkopieren

> Lies `docs/UEBERGABE.md` und `CLAUDE.md`. Prüfe zuerst `./ci.sh` und `./ci.sh image` auf `claude/v1`. Klär dann die
> Fragen aus den zusammengeführten Modulen mit mir und arbeite „Danach“ ab. Fragen an mich immer als Karte.

## Stand

`claude/v1` (PR #2) ist vollständig: Alle acht Modulzweige und die Korrekturen aus dem ersten echten Start der Container
sind zusammengeführt. Alles ist von Fable geprüft, auch die Korrekturen und das Zusammenführen selbst; alle Befunde sind
behoben. Stand der Tests am 22.12.2026: 1435 Backend-, 131 Frontend- und 78 Browser-Tests. Das Image startet, Haupt-Stack,
Demo und Mailserver liefen mit echten Containern.

## Fragen an Kristian aus den zusammengeführten Modulen

Gebaut ist jeweils die vorsichtigste Lesart; Einzelheiten in `docs/decisions.md` („von Kristian zu bestätigen“, 21. und 22.12.2026).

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
- **Hallen und Inventar:** (a) Schulferien mitliefern? (b) Ein nicht zurückgegebener Schlüssel verhindert nur das
  endgültige Löschen, nicht das Archivieren; so lassen? (c) Erinnerungen auch ohne Recht „Nachrichten“? (d) Erinnerung
  bei Ausleihen an Gruppen? (e) Grenzen für Anfragen (20 offene, 180 Tage)? (f) Daten externer Mieter werden nach der
  Aufbewahrungsfrist des Archivs automatisch gelöscht.
- **Qualifikationen und Führungszeugnis:** (a) Neue Rolle „Kinderschutz“, und die Mitgliederverwaltung pflegt Lizenzen mit?
  (b) Helfer mit Führungszeugnis (gebaut) oder Selbstverpflichtung? (c) Bei fehlendem Nachweis warnen (gebaut) oder
  sperren? (d) A-Lizenz zwei Jahre nach dem LiMS-Leitfaden des DOSB; je Verband anpassbar; (e) Urteile der Durchsicht:
  Link sagt nur „zu klären“, sechs Monate erst, wenn jemand gar keine Gruppe mehr leitet, Namen in den
  Erinnerungs-E-Mails; (f) gelöschte Vermerke bleiben in Sicherungen, bis diese ablaufen. Nicht gebaut: Nachweis je Gruppe
  von Hand, Fortbildungen als eigene Einträge, Scans über Docs.

- **Gesamtstand und Container:** (a) Menü in fünf Gruppen (Mitglieder, Geld, Sport, Verein, Kommunikation), bis sechs
  Seiten ohne Gruppen; (b) das Relay eines Mailanbieters braucht ein gültiges Zertifikat, sonst bleibt die Post liegen;
  (c) jedes Update legt alle Container neu an (einige Sekunden ohne Seite); (d) Datenbanken aus Ständen vor 0.1.0 werden
  mit klarer Meldung verweigert, nicht umgewandelt; (e) Urteile A–E der Abschlussdurchsicht.

## Danach

- Zahlungsaufforderung **per WhatsApp als Text** (Betrag, Frist, IBAN, Verwendungszweck); von Kristian bestätigt, noch
  nicht gebaut. Texte gibt es in beiden Anredeformen (`owntexts`).
- Offen zum individuellen Touch: automatische E-Mails für Anmeldebestätigung, Zustimmungsanfrage und
  Kündigungsbestätigung? Adressfeld nach DIN 5008 anfangs aus? Dürfen Mitglieder die Nutzungsbedingungen ablehnen?
- Familienverwaltung: Kristian „Schaue später. Lass im todo“.
- Vor Version 0.1.0: Checkliste in `docs/PLAN.md` (eigene Migration für die Modultabellen). Bis dahin ändert sich
  Migration 1; bestehende Testdatenbanken müssen neu angelegt werden.
- Doku-Werkzeug auf Zensical umstellen, sobald es stabil ist (Material endet am 5.5.2027).

## Noch nie getestet

- Die drei Stacks (Caddy 2, Stalwart 1.3.2) liefen am 2026-12-22 mit echten Containern, auch das Update einer
  Installation des älteren Stands und alle Browser-Tests gegen den Container durch Caddy (Entscheidungen,
  `tests/test_stacks.py`). Offen bleibt, was das Internet oder andere Rechner braucht: Zertifikate von Let's Encrypt (Caddy
  und Stalwart per HTTP-01), Zustellung an fremde Server, das Relay eines echten Anbieters (gegen einen nachgebauten auf
  Port 465 geprüft; STARTTLS auf 587 nicht), DNS-Prüfungen, der Start der arm64-Images, `start.bat` und Docker Desktop
  unter Windows, Stalwart, der mit einer Version vor 1.3.2 eingerichtet wurde.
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
