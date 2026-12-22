# Übergabe an Claude Code (Stand 22.12.2026)

Für die nächste Sitzung: Diese Datei zuerst lesen, dann `CLAUDE.md`, `docs/testing.md` und die letzten Zeilen von
`docs/decisions.md`. Ist alles hier abgearbeitet, wird die Datei gelöscht.

## Erster Auftrag zum Hineinkopieren

> Lies `docs/UEBERGABE.md` und `CLAUDE.md`. Prüfe zuerst `./ci.sh` und `./ci.sh image` auf `claude/v1`. Arbeite dann
> „Danach“ ab. Fragen an mich immer als Karte.

## Stand

`claude/v1` (PR #2) ist vollständig: Alle acht Modulzweige und die Korrekturen aus dem ersten echten Start der Container
sind zusammengeführt. Alles ist von Fable geprüft, auch die Korrekturen und das Zusammenführen selbst; alle Befunde sind
behoben. Stand der Tests am 22.12.2026: 1435 Backend-, 131 Frontend- und 78 Browser-Tests. Das Image startet, Haupt-Stack,
Demo und Mailserver liefen mit echten Containern.

Die geführten Abläufe liegen auf `claude/project-thread-lfz1z2` (von Fable geprüft, von Sonnet durchgespielt), noch ohne PR.

## Vor dem ersten Einsatz (macht ein Mensch)

- Datenschutzerklärung fachkundig prüfen lassen.
- Wortlaut der Spendenbestätigung mit dem amtlichen Vordruck (formulare-bfinv.de) vergleichen.
- Satzung des TSV mit den Regeln der Gremien vergleichen (Mehrheiten, Beschlussfähigkeit, Amtszeiten); sie lag nicht vor.

Die Fragen aus den acht Modulen sind beantwortet (`docs/decisions.md`, letzte Zeilen vom 22.12.2026).

## Bewusst nicht gebaut

- **Spenden:** elektronische Übermittlung, Sammelbestätigungen für alle auf einmal, Rückspenden, Verbindung zur Handkasse.
- **Arbeitsstunden und Ehrungen:** Helfer-Links per E-Mail, Erinnerung vor der Schicht, Übertrag von Mehrstunden, Ehrungen
  auf der Website.
- **Versammlungen:** Online-Abstimmung, Stimmzettel, Satzung als Dokument, Vereinsregister-Anmeldung.
- **Hallen:** mitgelieferte Schulferien, Erinnerung bei Ausleihen an Gruppen.
- **Qualifikationen:** Nachweis je Gruppe von Hand, Fortbildungen als eigene Einträge, Scans über Docs.
- **Abläufe:** eigene Abläufe zusammenstellen, Aufgaben mit Frist an andere Konten, Konten mit Mitgliedern verknüpfen.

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
