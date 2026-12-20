# Vereinsverwaltung – Projektplan

Stand: 20.12.2026 · Kristian

## Ziel

Eine quelloffene, mobil-taugliche Vereinssoftware für Mitglieder, Beiträge, SEPA-Einzug, Anwesenheit, Übungsleiter-Abrechnung, Handkasse und Vereins-Homepage. Zunächst für unseren Verein, aber so konfigurierbar, dass andere Vereine sie nutzen können.

## Funktionen

### Mitglieder

- Zugänge, Abgänge und aktueller Mitgliederbestand.
- Jede Person wird einzeln geführt, auch jede Person einer Familienmitgliedschaft: Anschrift, Telefon, E-Mail und die nötigen SEPA-Angaben.
- Mitgliedschaften in verschiedenen Vereinsbereichen bzw. Gruppen.
- Familienmitgliedschaft: die ganze Familie zu einem eigenen Betrag.

### Beiträge und SEPA

- Beitragssätze je Vereinsbereich, Ermäßigungen (z. B. Kinder, Schüler, Rentner).
- Familienpauschale je Bereich konfigurierbar (in allen, einigen oder keinem Bereich).
- Abrechnungszeitraum konfigurierbar (bei uns: Halbjahr).
- Kündigungsfrist konfigurierbar (bei uns: 6 Wochen vor Ende des Halbjahres, Austritt wirkt zum Periodenende).
- Einzug nachträglich nach Ende des Zeitraums, damit Ein- und Austritte feststehen.
- Anteilige Beiträge bei Eintritt und Austritt; angefangene Zeiträume werden voll berechnet.
- Die App erzeugt eine SEPA-Lastschriftdatei (XML, pain.008) für den Upload ins Online-Banking.

### Mitgliederportal und Aufnahme

- Neue Mitglieder erhalten einen persönlichen Link mit Token, geben dort ihre Daten ein und erteilen das SEPA-Mandat.
- Das Portal kann nur Daten abgeben, nie Daten lesen.
- Zustimmung zu Datenschutzerklärung, Vereinsregeln und Datenverwendung (z. B. dass Namen für Übungsleiter in der App sichtbar sind).
- Gesonderte Einwilligung für Fotos und deren Veröffentlichung (Veranstaltungen, Homepage).

### Zustimmungen verwalten

- Alle Texte sind versioniert. Gespeichert wird, wer welcher Version wann und auf welchem Weg zugestimmt hat.
- Bei der Umstellung oder einer Textänderung erhalten Bestandsmitglieder eine E-Mail mit persönlichem Bestätigungslink.
- Wer keine E-Mail hat oder nicht reagiert, erscheint mit Hinweis in der Anwesenheitsliste. Der Übungsleiter informiert die Person und bestätigt mündliche Zustimmung, protokolliert mit Name und Zeitpunkt.
- Übersicht für den Vorstand, wessen Zustimmung noch fehlt.
- Hinweis: Für die reine Mitgliederverwaltung ist meist keine Einwilligung nötig (Vertragszweck), wohl aber die Information. Einwilligungen sind vor allem für Fotos und Veröffentlichungen wichtig. Keine Rechtsberatung.

### E-Mails

- Aufnahmebestätigung an neue Mitglieder, Kündigungsbestätigung an Ex-Mitglieder.
- Mitgliedschaftsbestätigung auf Anfrage.
- Versand über ein Vereinspostfach, SMTP-Zugangsdaten konfigurierbar (Postfach noch offen).

### Anwesenheitslisten

- Für einzelne Sportgruppen, optimiert fürs Handy.
- Jeder Übungsleiter erhält einen persönlichen Link je Gruppe, als Lesezeichen oder App-Symbol speicherbar.
- Sichtbar sind nur die Namen der Gruppe, keine Adressen, Telefonnummern oder Bankdaten. Nur Anwesenheit eintragbar, rückwirkend nur wenige Tage.
- Der Vorstand kann Links jederzeit sperren und neu erzeugen, optional mit kurzer PIN.

### Übungsleiter-Abrechnung

- Grundlage sind die Anwesenheitslisten.
- Vergütung pro Einheit, getrennte Sätze für Übungsleiter und Helfer.
- Anzeige, wie viel der jährlichen Übungsleiterpauschale bereits ausgeschöpft ist.
- Auszahlung per Überweisung.

### Handkasse

- Einfaches Kassenbuch mit Ein- und Ausgaben und Saldo.
- Belege als Scan bzw. PDF ablegen.

### Exporte und Statistik

- Mitgliederlisten exportieren, gefiltert nach Gruppen, Bereichen usw., für Meldungen an Verbände und andere Stellen.
- Statistik auf einen Blick: Zugänge und Abgänge pro Jahr, aktueller Bestand, Altersverteilung.

### Datenschutzerklärung (DSGVO)

- Mitgelieferter Generator bzw. ein Prompt-Text für eine KI, die Vereinsname und weitere Angaben abfragt und daraus eine brauchbare Datenschutzerklärung erstellt.

### Vereins-Homepage

- Teil der Software, mit fester Struktur: Vereinsvorstellung, eine Seite je Sportart bzw. Bereich, Jahreskalender mit Veranstaltungen, Blog mit Fotos von Veranstaltungen.
- Kalender und Blog werden regelmäßig gepflegt; die übrigen Seiten sind weitgehend statisch und in Markdown.
- Editor umschaltbar zwischen Markdown und WYSIWYG.
- Optional: Kalender als Abo-Link fürs Handy.
- Beim Hochladen von Fotos warnt die App, wenn abgebildete Personen keine Foto-Einwilligung haben.

## Sicherheit und Zugriff

- Gestufter Zugang nach Zugangsweg:
  - **Öffentlich:** Homepage, Mitgliederportal (nur schreibend) und Anwesenheits-Links.
  - **Nur über VPN:** die Verwaltung mit allen Bankdaten (SEPA, IBANs, Exporte, Beitragslauf).
- WireGuard läuft als Container im selben Docker-Aufbau. Der Vorstand lädt Nutzer aus der App per QR-Code ein und kann Zugänge per Klick sperren. Auf dem Handy wird einmalig die WireGuard-App installiert.
- Einfacher Login, vorerst sind alle Verwaltungsnutzer gleichberechtigt. Später optional ein robusteres Zugangssystem.
- IBANs werden verschlüsselt gespeichert und in Listen maskiert angezeigt. Backups sind verschlüsselt.

## Technik

- Web-App mit getrennter API und Oberfläche.
- Backend: Python mit FastAPI. Frontend: Vue oder Svelte, mobil-optimiert.
- Datenbank: SQLite.
- Betrieb: eigener Server, alles mit Docker Compose, Webserver mit automatischem HTTPS.
- Open Source unter AGPL.
- Datenübernahme aus Excel einmalig mit KI über die API, ohne eigene Importfunktion.

## Umsetzung in Stufen

**Version 1:** Mitglieder und Familien, Gruppen, Beiträge mit SEPA-Datei, Mitgliederportal, Anwesenheitslisten.

**Danach:** Übungsleiter-Abrechnung, Handkasse, Exporte, Statistik, Homepage, Datenschutz-Generator, Foto-Einwilligung.

## Noch offen

- GitHub-Repository.
- Vereinspostfach für den E-Mail-Versand.
- Bestätigung der Lizenz (AGPL angenommen).
