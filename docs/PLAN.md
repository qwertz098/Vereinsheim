# Vereinsverwaltung – Projektplan

Stand: 21.12.2026 · Kristian

## Ziel

Eine quelloffene, mobil-taugliche Vereinssoftware für Mitglieder, Beiträge, SEPA-Einzug, Anwesenheit, Übungsleiter-Abrechnung, Handkasse und Vereins-Homepage. Zunächst für unseren Verein, aber so konfigurierbar, dass andere Vereine sie nutzen können.

## Funktionen

### Mitglieder

- Zugänge, Abgänge und aktueller Mitgliederbestand.
- Jede Person wird einzeln geführt, auch jede Person einer Familienmitgliedschaft: Anschrift, Telefon, E-Mail und die nötigen SEPA-Angaben.
- Mitgliedschaften in verschiedenen Vereinsbereichen bzw. Gruppen.
- Familienmitgliedschaft: die ganze Familie zu einem eigenen Betrag.
- Kontakte je Mitglied, z. B. Notfallkontakt und Erziehungsberechtigte (Eltern der Kinder), mit Name, Telefon und E-Mail (ergänzt 20.12.2026).
- Struktur frei: Verein → Bereiche → Gruppen, jede Ebene optional; Mitglieder in mehreren Gruppen als Teilnehmer, Übungsleiter oder Helfer; je Bereich und Gruppe Ansprechpartner und Vertreter, von oben geerbt und unten änderbar (ergänzt 20.12.2026).

### Beiträge und SEPA

- Beitragssätze je Vereinsbereich, Ermäßigungen (z. B. Kinder, Schüler, Rentner).
- Familienpauschale je Bereich konfigurierbar (in allen, einigen oder keinem Bereich).
- Familienbeitrag höher als die Summe der Einzelbeiträge (ergänzt 21.12.2026, Kristian: „Familienbeitrag zur deckelung vorschlagen“): Der Entwurf eines Beitragslaufs zeigt jede solche Familie je Bereich und schlägt die Einstellung „Familienbeitrag höchstens so hoch wie die Einzelbeiträge“ vor (standardmäßig aus); eingeschaltet zahlt die Familie je Bereich den niedrigeren Betrag, Zahlungsaufforderungen nennen ihn „gedeckelt“. Geprüft: reine Regeln (beide Bereiche, Anteile, Eintritt im Zeitraum, beitragsfreie Mitglieder, Kategorien, Rundung, Familie mit einem Mitglied), Entwurf mit Hinweis und Schaltfläche über die API, Text der Zahlungsaufforderung, Browser-Test bei 390 px. Nach der Durchsicht (Fable): Nachlauf nach gedeckeltem Lauf berechnet nur das Wachstum der Einzelbeiträge, „höher“ vor dem Runden entschieden, durch die Deckelung geänderte Lastschriften bekommen eine Vorabankündigung, auf nichts gedeckelte Familien werden gezählt (Spalte `fee_run.capped_free`, Migration 1 erweitert, vor 0.1.0), `family_cap` in der Einrichtungsdatei, Hinweis bei veraltetem Entwurf in beide Richtungen; je Befund ein Test.
- Abrechnungszeitraum konfigurierbar (bei uns: Halbjahr).
- Kündigungsfrist konfigurierbar (bei uns: 6 Wochen vor Ende des Halbjahres, Austritt wirkt zum Periodenende).
- Einzug nachträglich nach Ende des Zeitraums, damit Ein- und Austritte feststehen.
- Beitragsläufe von Hand oder automatisch, nach Wahl des Admins (Vorgabe: von Hand). Automatisch entsteht der Entwurf nach Ende des Zeitraums, erst ab einem Start-Zeitraum, und wird als Hinweis gezeigt; Prüfen, Abschließen und Hochladen der SEPA-Datei bleiben beim Vorstand (ergänzt 20.12.2026).
- Anteilige Beiträge bei Eintritt und Austritt; angefangene Zeiträume werden voll berechnet.
- Die App erzeugt eine SEPA-Lastschriftdatei (XML, pain.008) für den Upload ins Online-Banking.
- Rückmeldung „bezahlt“: von Hand und aus dem Kontoauszug (camt.053/054 oder CSV); offene Posten, Hinweis am Mitglied, Zahlungserinnerung, Rücklastschrift-Gebühr (ergänzt 20.12.2026).
- Umgesetzt 21.12.2026 (Schritt 3b, Zahlungsstand): Forderungen mit Verlauf und Stand (erwartet, offen, teilweise, bezahlt, Guthaben, zurückgegangen, ausgebucht, übernommen); Lastschrift gilt 5 Geschäftstage nach dem Einzug als eingezogen; von Hand erfassen (Überweisung, bar mit Quittung, Korrektur, Erstattung, Rücklastschrift mit Grundcode und Gebühr, Ausbuchung, Guthaben umbuchen); Kontoauszug CAMT.052/053/054 (Versionen 02–13) und MT940 mit Vorschau und Bestätigung, jede Buchung einmal; Seite *Beiträge › Offene Posten* mit Filtern, Summen, Export und Zahlungserinnerungen (Stufe 1/2, E-Mail oder Druck), Beitragskonto am Mitglied; offene Beträge optional in den nächsten Lauf (Vorgabe aus); Rücklastschriftgebühr als weitere Forderung (nächster Lauf oder sofort). CSV-Auszüge deutscher Banken nicht. Offen: automatische Vorabankündigung bei geändertem Lastschriftbetrag, Mahngebühr.
- Barzahlung optional für Aufnahmegebühr und Beiträge, mit Quittung (ergänzt 20.12.2026).
- Aufnahmegebühr: Grundbetrag des Vereins und optional je Bereich, je Kategorie; eingezogen mit dem nächsten Beitragslauf (oder bar); Erlass ganz oder teilweise mit Grund; bei Wiedereintritt wieder fällig, außer sie wird erlassen (ergänzt 20.12.2026).
- Antrag mit SEPA-Mandat wird im Portal auf dem Bildschirm unterschrieben und als PDF abgelegt, ebenso Kündigungen. Anträge und Kündigungen stößt immer der Verein an: per persönlichem Link oder selbst eingetragen, je Fall (ergänzt 20.12.2026).
- Wiedereintritt: gleicher Datensatz und gleiche Mitgliedsnummer mit neuem Mitgliedszeitraum; frühere Zeiten, Beiträge und Einwilligungen bleiben sichtbar (ergänzt 20.12.2026).
- Archiv (ergänzt 21.12.2026): frühere Mitglieder archivieren (ausgeblendet, Daten bleiben, Statistik früherer Tage zählt sie), zurückholen, Wiedereintritt holt zurück; Einstellung „Immer archivieren statt löschen“; Aufbewahrungsfrist (Vorgabe 10 Jahre ab Jahresende) mit Hinweis, nie automatisch gelöscht; endgültig löschen nur Vorstand mit eingetipptem Namen.
- Eine Währung je Verein (Euro, Franken, Pfund, Dollar …); SEPA nur in Euro und abschaltbar. Ohne Lastschrift (und für Überweiser, Barzahler und alle, die die Lastschrift nicht erreicht): Forderungen als CSV/Excel und Zahlungsaufforderung je Zahler als PDF und per E-Mail, mit QR-Code (EPC „GiroCode“ in Euro, Schweizer QR-Rechnung in Franken); Kontoangaben als IBAN oder freier Text (ergänzt 21.12.2026).

### Mitgliederportal und Aufnahme

- Neue Mitglieder erhalten einen persönlichen Link mit Token, geben dort ihre Daten ein und erteilen das SEPA-Mandat.
- Das Aufnahmeportal kann nur Daten abgeben, nie Daten lesen. Lesen können angemeldete Mitglieder und Eltern im Mitgliederbereich (Modul `memberarea`, umgesetzt 22.12.2026): nur die eigenen Daten und die ihrer Kinder unter 18, ohne Bankdaten.
- Zustimmung zu Datenschutzerklärung, Vereinsregeln und Datenverwendung (z. B. dass Namen für Übungsleiter in der App sichtbar sind).
- Gesonderte Einwilligung für Fotos und deren Veröffentlichung (Veranstaltungen, Homepage).

### Zustimmungen verwalten

- Alle Texte sind versioniert. Gespeichert wird, wer welcher Version wann und auf welchem Weg zugestimmt hat.
- Bei der Umstellung oder einer Textänderung erhalten Bestandsmitglieder eine E-Mail mit persönlichem Bestätigungslink.
- Wer keine E-Mail hat oder nicht reagiert, erscheint mit Hinweis in der Anwesenheitsliste. Der Übungsleiter informiert die Person und bestätigt mündliche Zustimmung, protokolliert mit Name und Zeitpunkt. Umgesetzt 22.12.2026 auf der Seite des Übungsleiter-Links (`attendance/consent.py`).
- Übersicht für den Vorstand, wessen Zustimmung noch fehlt.
- Hinweis: Für die reine Mitgliederverwaltung ist meist keine Einwilligung nötig (Vertragszweck), wohl aber die Information. Einwilligungen sind vor allem für Fotos und Veröffentlichungen wichtig. Keine Rechtsberatung.

### E-Mails

- Aufnahmebestätigung an neue Mitglieder, Kündigungsbestätigung an Ex-Mitglieder.
- Mitgliedschaftsbestätigung auf Anfrage. Umgesetzt 22.12.2026 (`membership_letter.py`): als PDF oder per E-Mail am Mitglied, am Bildschirm unterschrieben, auf Papier oder ohne Unterschrift, von Mitgliedern selbst im Mitgliederbereich.
- Versand über ein Vereinspostfach, SMTP-Zugangsdaten konfigurierbar (Postfach noch offen).
- Optional eigener Mailserver (Modul „Mail“, Stalwart im eigenen Container): Funktionsadressen, Postfächer für Ehrenamtliche, Verteiler und Versand für Vereinsheim, alles aus Vereinsheim heraus eingerichtet; ausgehend über das Relay des Anbieters oder direkt (ergänzt 20.12.2026).
- WhatsApp als zweiter Kanal über die offizielle WhatsApp Cloud API (eigene Vereinsnummer): direkt an Mitglieder bzw. Kontakte und „an eine Gruppe“ als Einzelnachrichten an alle, die zugestimmt haben (ergänzt 20.12.2026).
- WhatsApp auch ohne Vereinsnummer: Übungsleiter senden vom eigenen Handy, Vereinsheim bereitet Text und je Empfänger einen Link vor, der WhatsApp mit dem Text öffnet, mit Liste zum Abhaken; die Vereinsnummer ist optional (ergänzt 20.12.2026).
- Nachrichten an Mitglieder, Gruppen, Bereiche oder den ganzen Verein mit Empfängervorschau, Versand im Hintergrund mit Fortschritt und Protokoll; Texte werden nach einer Aufbewahrungszeit gelöscht (ergänzt 20.12.2026).
- Weg je Nachricht wählbar (beides, nur E-Mail, nur WhatsApp, WhatsApp sonst E-Mail); Art der Nachricht Information oder Vereinspflicht: Informationen lassen sich abbestellen (Link in der E-Mail, Häkchen am Mitglied und Kontakt), Pflichtmitteilungen erreichen alle (ergänzt 20.12.2026).
- Übungsleiter senden an ihre eigenen Gruppen über ihren persönlichen Übungsleiter-Link (mit den Anwesenheitslisten), nur an Empfänger mit Zustimmung (ergänzt 20.12.2026).

### Anwesenheitslisten

- Für einzelne Sportgruppen, optimiert fürs Handy.
- Jeder Übungsleiter erhält einen persönlichen Link je Gruppe, als Lesezeichen oder App-Symbol speicherbar.
- Sichtbar sind nur die Namen der Gruppe, keine Adressen, Telefonnummern oder Bankdaten. Nur Anwesenheit eintragbar, rückwirkend nur wenige Tage.
- Der Vorstand kann Links jederzeit sperren und neu erzeugen, optional mit kurzer PIN.
- Adressbuch der betreuten Gruppen fürs Telefon, Statistik zu eigenen Stunden und Mitgliedern; als installierbare Web-App (PWA), optional auch für Mitglieder (ergänzt 20.12.2026).
- Umgesetzt 21.12.2026 als Modul „Anwesenheitslisten“ (Seite *Anwesenheit*): Trainingsplan je Gruppe mit Pausen, Einheiten mit anwesend/entschuldigt/gefehlt für Teilnehmer, Übungsleiter und Helfer nach der Gruppenzugehörigkeit des Tages; ein Übungsleiter-Link je Person (alle heute geleiteten Gruppen, optional PIN, sperren und erneuern) mit Anwesenheit (heute und 3 Tage zurück, ohne Netz auf dem Handy zwischengespeichert), Adressbuch nach Einwilligung „Kontaktdaten für Übungsleiter“ (vCard), Nachrichten an die eigenen Gruppen, Statistik und dem Website-Teil; installierbar (PWA). Verwaltung: Monat je Gruppe mit Korrekturen und Export (Excel/CSV), Trainingsplan, Links, Statistik (Stunden je Übungsleiter und Monat), Einstellungen. Gelöschte Mitglieder bleiben namenlos in der Anwesenheit; Gruppen mit Anwesenheit lassen sich nicht löschen. Hinweis auf fehlende Zustimmung in der Liste mit mündlicher Bestätigung: umgesetzt 22.12.2026. Offen: PWA für Mitglieder.

### Übungsleiter-Abrechnung

- Grundlage sind die Anwesenheitslisten.
- Vergütung pro Einheit, getrennte Sätze für Übungsleiter und Helfer.
- Anzeige, wie viel der jährlichen Übungsleiterpauschale bereits ausgeschöpft ist.
- Auszahlung per Überweisung.
- Umgesetzt 21.12.2026 als Modul „Übungsleiter-Abrechnung“ (`backend/app/coachpay/`, Seite *Übungsleiter*, anfangs aus): Sätze je Verein, Bereich, Gruppe und Person (vererbt), je Einheit oder Stunde, für Übungsleitung und Helfer, gültig ab einem Tag; Abrechnung je Monat/Quartal/Halbjahr/Jahr aus den Anwesenheitslisten (vom Übungsleiter angelegte Einheiten erst nach Bestätigung), Korrekturen mit Grund, neu berechenbar, abschließen sperrt, Storno mit Grund; SEPA-Überweisungsdatei pain.001.001.09 (Euro), sonst Liste CSV/Excel; Abrechnung je Person als PDF oder per E-Mail; Übungsleiter- und Ehrenamtspauschale je Jahr als änderbare Tabelle (ab 2026 3.300 €/960 €), je Person gewählt, gezahlt/frei, Warnung vor dem Überschreiten, Erklärung je Jahr mit Datum und Blatt; Reiter *Zahlungen* am Übungsleiter-Link (nur lesen); Recht `coachpay` für Vorstand und Kasse; gelöschte Personen nach der Aufbewahrung anonymisiert; Demo. Offen: siehe Entscheidungen 21.12.2026 (zu bestätigen).

### Handkasse

- Einfaches Kassenbuch mit Ein- und Ausgaben und Saldo.
- Belege als Scan bzw. PDF ablegen.
- Ablage: ohne Docs in einem Ordner im Datenvolume; mit Docs über die App-Anbindung (ergänzt 20.12.2026).
- Umgesetzt 21.12.2026 als Modul „Handkasse“ (`backend/app/pettycash/`, Seite *Handkasse*): mehrere Kassen mit Kassenführung (Konten mit der neuen Rolle „Handkasse“ buchen nur in ihren Kassen, Vorstand und Kasse in allen; Mitglieder ohne Konto als verantwortlich genannt), Buchungen mit laufendem Bestand, Belege als Foto oder PDF (verschlüsselt), kein negativer Bestand, Storno statt Löschen, Festschreibung nach Tagen oder Kassensturz, Kassensturz mit Differenzbuchung, Überträge zwischen Kassen und zur Bank, Auswertung je Monat/Jahr und Kategorie, Excel/CSV, PDF-Kassenbuch, Belege als ZIP, Demo mit zwei Kassen. Offen: Ablage über Docs mit dem Dateispeicher.
- Durchsicht (Fable) eingearbeitet 21.12.2026: Vereinswährung, Währungswechsel gesperrt nach der ersten Buchung, Änderbar-bis beim Buchen festgehalten, Belege nur am Buchungstag ersetzbar und nie entfernt, Änderungsverlauf, keine Storno von Kassendifferenzen, Dateien als Hintergrundauftrag, strenge PDF-Prüfung (pypdf), Trigger und CHECKs, Bestand je Buchung nie unter null, Modul anfangs aus (Entscheidungen 21.12.2026, teils zu bestätigen).

### Wettkämpfe

- Wettkampfteilnahmen und Auswertungen (Kristian, 20.12.2026: „Bereite Wettkampfteilnahmen und auswertungen vor.“).
- Umgesetzt 21.12.2026 als Modul „Wettkämpfe“ (`backend/app/competitions/`, Seite *Wettkämpfe*, anfangs aus): Disziplinen (Zeit, Weite, Punkte, Zahl oder nur Platz, besser ist weniger/mehr, Mannschaft), Wettkämpfe mit Art, Ebene, Bereich und Gruppe, Starts von Mitgliedern und Mannschaften mit Status, Platz, Ergebnis (genau als ganze Zahl), Altersklasse aus dem Geburtsjahr (einstellbar oder von Hand), Startgeld zur Information; persönliche Bestleistungen, Vereinsrekorde, Auswertung je Saison für Verein, Bereich oder Gruppe mit Rangliste, Excel/CSV; Übungsleiter tragen über ihren Link für ihre Gruppen ein und sehen deren Statistik; Termin im Website-Kalender verknüpfen oder anlegen (nie doppelt), Ergebnisse dort mit Namen nur nach Einwilligung „Wettkampfergebnisse auf der Website“; Demo mit Läufen, Turnfest, Turnier und Bestleistungen. Offen: Import von Ergebnislisten, Verbandsmeldung, Startgelder im Beitragslauf.

### Trainingsplan

- Trainingsplan mit Feedback und Statistik (Kristian, 20.12.2026: „modul: trainongsplan vorbereiten inkl. Feedback und statistik“).
- Umgesetzt 21.12.2026 als Modul „Trainingsplan“ (`backend/app/training/`, Seite *Trainingsplan*, anfangs aus): Übungssammlung (Markdown, Minuten, Intensität, Material, Alter, Kategorie, Schlagwörter, Bereich, Disziplin, Links, Bild), Pläne je Einheit der Anwesenheitslisten oder für eine freie Zeit in Abschnitten mit Übungen und Minuten, Vorlagen (auch je wöchentlichem Termin), letzte Woche übernehmen, Saison mit Makro- und Mesozyklen und Zielen, Rückmeldung der Übungsleitung (Bewertung, was gut lief, gemachte Minuten), anonyme Rückmeldung der Teilnehmenden über einen kurzen Link je Einheit (anfangs aus), Statistik (Minuten je Kategorie, Schlagwort und Abschnitt, geplant gegen gemacht, Bewertungen je Monat, Anwesenheit mit und ohne Plan mit Korrelation, je Übungsleiter); Reiter *Training* im Übungsleiter-Link (nur mit Netz); Demo mit 15 Übungen, Plänen einer Woche und Rückmeldungen. Geprüft: reine Regeln, API, Übungsleiter-Link, Anonymität und Drossel, Statistik, Sommerzeit, gelöschte Person, Browser bei 390 px und am Desktop. Offen: Übungen von Übungsleitern, Link an Teilnehmende über *Nachrichten*.

### Mein Training und Sportabzeichen

- „Was fehlt ggf. noch bei Wettkampfplanung und Trainingsplänen … Hier wäre jeweils auch das Mitgliederportal relevant für eigene Pläne, Fortschritte und Statistik“ (Kristian, 22.12.2026); auf der Karte gewählt: „Mein Training und Sportabzeichen“.
- Umgesetzt 22.12.2026: im Mitgliederbereich Trainings mit Absage, eigene Anwesenheit, freigegebene Trainingspläne, eigene Wettkämpfe mit Bestleistungen und Verlauf; Modul „Sportabzeichen“ (`backend/app/badges/`, Seite *Sportabzeichen*, anfangs aus).
- Nicht gebaut, weil nicht gewählt: eigene Ziele und Messwerte, Wettkampforganisation, Aufstellungen, Ausgabe der Prüfkarte, Erinnerungen per E-Mail zum Sportabzeichen.

### Spenden

- Spendenquittungen (Kristian, Karte 21.12.2026: „Spendenquittungen“, „Als module“): Zuwendungsbestätigungen nach amtlichem Muster (Geld/Sach, Sammelbestätigung), Spenderverwaltung, Freistellungsbescheid-Daten, Fristen.
- Umgesetzt 21.12.2026 als Modul „Spenden“ (`backend/app/donations/`, Seite *Spenden*, anfangs aus): Spender (Mitglieder oder extern), Geld, Sachzuwendungen und Aufwandsverzichte mit ihren Voraussetzungen, Bestätigungen einzeln oder als Sammelbestätigung je Kalenderjahr nach den Mustern des BMF-Schreibens vom 7.11.2013 (nur Deutsch, nur Euro), Prüfung des Bescheids am Ausstellungstag (§ 63 Abs. 5 AO), lückenlose Nummern je Jahr, Doppel abgelegt, Duplikat mit Vermerk, Storno, nie doppelt bestätigt, maschinelle Erstellung nach Anzeige, Mitgliedsbeiträge nie als Spende, Buchen einer Kontozeile als Spende, Aufbewahrung und Anonymisierung, Demo. Offen: elektronische Übermittlung, Sammelbestätigungen aller Spender auf einmal, Rückspenden.

### Arbeitsstunden und Ehrungen

- „Arbeitsstunden & Ehrungen“ (Kristian, 21.12.2026, Karte: „Pflichtstunden mit Ersatzbeitrag, Helferlisten für Feste; Jubiläen/Geburtstage/Ehrungen mit Urkunde“, „Als module“).
- Umgesetzt 21.12.2026 als zwei Module (anfangs aus): **Arbeitsstunden** (`backend/app/workhours/`, Seite *Arbeitsstunden*): Pflicht je Mitglied und Jahr nach Alter, Beitragsgruppe und Monaten, Befreiungen, Familien gemeinsam mit Obergrenze; Aufgaben mit Schichten, Plätzen und Warteliste, Schichtplan als PDF; persönlicher Helfer-Link zum Eintragen für sich und die Familie, Absagen, Stunden melden und Bestätigen durch die Leitung (auch im Übungsleiter-Link); Jahresabschluss mit Nachforderungen für den nächsten Beitragslauf, Abrechnungen als PDF, Excel/CSV; Demo mit Sommerfest und Arbeitseinsatz. **Ehrungen** (`backend/app/honours/`, Seite *Ehrungen*): Jubiläen über alle Mitgliedschaften, runde Geburtstage (Vorstand), Arten von Ehrungen, Ehrenmitglied mit Beitragsfreiheit, Urkunde als PDF, Liste für die Mitgliederversammlung, Einwilligung für öffentliche Glückwünsche; Demo mit zwei Jubilaren. Offen: Helfer-Links per E-Mail verschicken, Erinnerung vor einer Schicht, Übertrag von Überstunden, Ehrungen auf der Website.

### Versammlungen und Gremien

- Mitgliederversammlung & Gremien (Kristian, 21.12.2026, „Als module“): fristgerechte Einladung nach Satzung, Tagesordnung, Anwesenheit/Stimmrecht, Wahlen, Beschlüsse, Protokoll als PDF, Vorstandsämter mit Amtszeiten.
- Umgesetzt 21.12.2026 als Modul „Versammlungen“ (`backend/app/assembly/`, Seite *Versammlungen*, anfangs aus): Gremien mit den Regeln der Satzung (Kreis der Stimmberechtigten, Alter am Tag, Monate, aktive Mitglieder, Minderjährige über Erziehungsberechtigte, Frist und Formen der Einladung, Antragsfrist, Vollmachten mit Grenze, Beschlussfähigkeit, Enthaltungen), Ämter mit Sitzen, Amtszeiten und Verlauf, bald endende oben; Sitzungen mit Tagesordnung, Anhängen, Anträgen, Einladung per E-Mail (Pflicht), Brief und Website mit Fristwarnung (Wochenende, Feiertage, Postlaufzeit), Anwesenheit fürs Handy, Abstimmungen und Wahlen mit Mehrheiten, Gleichstand und weiterem Wahlgang, Übernehmen ins Amt; Protokoll mit eingefügten Ergebnissen, Unterschriften, gesperrtem PDF, Versand und Website-Zusammenfassung; neue Rolle „Schriftführung“. Entscheidungen in `docs/decisions.md`.

### Hallen und Inventar

- Hallen & Inventar (Kristian, 21.12.2026, Karte „Als module“): „Hallen-/Platzbelegung, Raumbuchung, Material- und Schlüsselverwaltung mit Ausgabe/Rückgabe“.
- Umgesetzt 21.12.2026 als Modul „Hallen und Inventar“ (`backend/app/facilities/`, Seite *Hallen*, anfangs aus): Hallen, Plätze, Räume und Bahnen mit Teilen (Drittel, auch übergreifende Teile), Eigentümer, Kapazität, Öffnungszeiten, Schließungen und Schulferien je Bundesland als änderbare Liste; Belegung aus dem Trainingsplan der Anwesenheit (Ort über den Namen gefunden oder verknüpft) und aus Buchungen (einmal, wöchentlich, alle zwei Wochen; Spiele, Veranstaltungen, Fremdmieter) mit Konfliktprüfung über überlappende Teile, Schließungen und Öffnungszeiten; Woche/Monat am Telefon und am Desktop; Anfragen der Übungsleiter über ihren Link mit Zusage/Absage; Kalender-Link je Halle (iCalendar) und auf der Website die Belegung ohne Namen; Inventar mit Einzelstücken und Beständen, Ausleihe an Mitglieder oder Gruppen mit Rückgabetag, Rückgabe mit Verlust und Schaden, Erinnerungen per E-Mail, Liste als Excel/CSV/PDF; Schlüssel mit Türen, Ausgabe und Rückgabe mit Unterschrift, Pfand zur Information, verlorene Schlüssel, Quittung als PDF, Schlüssel ausscheidender Mitglieder mit Erinnerung, endgültiges Löschen gesperrt, solange ein Schlüssel aussteht; neue Rolle „Hallen und Material“; Demo mit Halle in Dritteln, Platz, Spiel, Fremdmieter, Anfrage, Inventar und Schlüsseln. Offen: mitgelieferte Ferientermine, Erinnerungen an Gruppen (Übungsleiter).

### Qualifikationen und Führungszeugnis

- Übungsleiter-Lizenzen mit Ablaufdatum, erweitertes Führungszeugnis (§ 72a SGB VIII) mit Wiedervorlage, Erste Hilfe, Erinnerungen (Kristian, Karte 21.12.2026: „Als module“).
- Umgesetzt 21.12.2026 als Modul „Qualifikationen“ (`backend/app/qualifications/`, Seite *Qualifikationen*, anfangs aus): Arten (DOSB-Lizenzen C/B/A, Juleica, Erste Hilfe, Rettungsschwimmer, Schiedsrichter, eigene) mit Gültigkeit und Fortbildungsstunden; je Person erworben, gültig bis, Nummer, Aussteller, Scan (verschlüsselt, geprüft), Verlängerung mit Verlauf; Führungszeugnis nur als Vermerk nach § 72a Abs. 5 (eingesehen, Datum, von wem, einschlägig ja/nein) oder Selbstverpflichtung, Wiedervorlage nach 5 Jahren, höchstens 3 Monate alt, Löschen 6 Monate nach Ende der Tätigkeit; Bedarf aus den Gruppen mit Minderjährigen (Alter heute) je Rolle oder von Hand; Aufforderungsschreiben nach § 30a Abs. 2 BZRG als PDF; Übersicht mit Ampeln; Warnen oder Ablehnen beim Eintragen als Übungsleitung/Helfer; Erinnerungen per E-Mail an die Person und Übersicht an die Verwaltung (je Sache einmal); eigener Reiter im Übungsleiter-Link; Trainerlizenzen bei der Übungsleiter-Abrechnung; neue Rolle „Kinderschutz“; Demo. Offen: siehe Entscheidungen 21.12.2026 (zu bestätigen).

### Exporte und Statistik

- Mitgliederlisten exportieren, gefiltert nach Gruppen, Bereichen usw., für Meldungen an Verbände und andere Stellen.
- Statistik auf einen Blick: Zugänge und Abgänge pro Jahr, aktueller Bestand, Altersverteilung.
- Umgesetzt 21.12.2026 als Modul „Exporte und Statistik“ (Seite *Auswertungen*): Mitgliederexport (Excel/CSV, Filter wie die Mitgliederliste plus Beitragskategorie, Geschlecht, Alter, Ein-/Austritt zwischen zwei Tagen, Zustimmungen; Spaltenauswahl mit gespeicherten Vorlagen; Hintergrundauftrag, Datei einmal abholbar, nach 1 Stunde gelöscht), Statistik zu einem Stichtag (Abteilungen, Gruppen, Kategorien, Geschlecht, Altersgruppen, Altersverteilung, Mitgliedsjahre, Ein- und Austritte pro Jahr mit Bestand am 1. Januar) und Bestandserhebung (Altersgruppe × Geschlecht je Abteilung zum 1. Januar). Statistik für Übungsleiter (eigene Stunden und Mitglieder) kam mit den Anwesenheitslisten (21.12.2026).

### Umstieg auf Vereinsheim (ergänzt 20.12.2026)

- Mitgelieferter KI-Prompt (deutsch und englisch, im Handbuch und unter Einstellungen › Einrichten mit Kopierknopf): Die KI fragt nach Vereinsseite und Material (Flyer, Broschüren, Beitragsordnung, Satzung, Datenschutzhinweise), erfindet nichts, nennt offene Fragen und Vermutungen und gibt genau eine Einrichtungsdatei (JSON, versioniert, mit JSON-Schema) aus.
- Einrichtungsdatei: Aussehen (Name, Kurzname, Farben; Logo-Adresse zum Herunterladen und Hochladen), Module, Bereiche und Gruppen mit Ansprechpartnern (per Name unter den Mitgliedern gesucht), Beitragseinstellungen, Kategorien, Sätze (auch je Monat oder Jahr angegeben), Aufnahmegebühr, Zustimmungstexte als Entwürfe, Hinweise der KI. Alles optional. Vorschau vor dem Übernehmen; Übernehmen über die vorhandenen Befehle, erneutes Übernehmen ändert nichts.
- Mitgliederliste: CSV (UTF-8 oder Windows-1252, ; , oder Tab) oder Excel (.xlsx), Spalten aus deutschen und englischen Überschriften erraten und änderbar, Vorschau mit Problemen je Zeile (Pflichtfelder, Datum, IBAN, unbekannte Bereiche) und möglichen Doppelten, Import der guten Zeilen in Schritten mit Fortschritt, Familien aus einer Familienspalte. Vorlage als Excel (öffnet auch in LibreOffice/OpenOffice) und CSV.
- Mitgliederdaten gehen nie durch die KI.
- Durchsicht (Fable) eingearbeitet 20.12.2026: Beitragssätze und Zustimmungstexte mit einem ungültigen Wert fallen ganz weg, `null` leert nie, Beispielwerte des Prompts werden abgelehnt bzw. markiert, Vorschau mit Vermutungen, Fragen, Hinweisen, Logo-Adresse und voller Vereins-IBAN; Import mit Importkennung je Mitglied (Wiederholung legt niemanden doppelt an, „Fortsetzen“), Familien nur aus Mitgliedern desselben Imports, Nummern und Mandatsreferenzen in Datei und Bestand geprüft, unbekannte Bereiche zusammengefasst mit „Anlegen“ oder „Ohne sie einlesen“.
- Zellen, die mit `=`, `+`, `-` oder `@` beginnen, werden beim Import unverändert übernommen; jeder CSV-/Excel-Export entschärft sie mit einem Apostroph (`app/sheets.py`, erledigt 21.12.2026).

### Datenschutzerklärung (DSGVO)

- Mitgelieferter Generator bzw. ein Prompt-Text für eine KI, die Vereinsname und weitere Angaben abfragt und daraus eine brauchbare Datenschutzerklärung erstellt.
- Umgesetzt 21.12.2026: Generator aus den eingeschalteten Modulen und einem Fragebogen (de/en, Absatz je Modul), KI-Prompt mit Kopierknopf, Fassungen mit Vergleich, Veröffentlichen als Datenschutz-Dokument der Vereinsdokumente (siehe decisions.md).

### Vereins-Homepage

- Teil der Software, mit fester Struktur: Vereinsvorstellung, eine Seite je Sportart bzw. Bereich, Jahreskalender mit Veranstaltungen, Blog mit Fotos von Veranstaltungen.
- Kalender und Blog werden regelmäßig gepflegt; die übrigen Seiten sind weitgehend statisch und in Markdown.
- Editor umschaltbar zwischen Markdown und WYSIWYG.
- Optional: Kalender als Abo-Link fürs Handy.
- Beim Hochladen von Fotos warnt die App, wenn abgebildete Personen keine Foto-Einwilligung haben.
- Personen auf Fotos von Hand markieren (Mitglieder oder ganze Gruppe), Gesichtserkennung später; Übungsleiter schreiben über einen persönlichen Link für ihren Bereich, die Redaktion (Rolle „Homepage“) prüft (ergänzt 20.12.2026).
- Gestaltung: Aufbau-Vorlagen, Schriften, Startbild, eigenes CSS nur für die Homepage (ergänzt 20.12.2026).
- Kalender: Kontakt, Anhang, einzelne Termine als Download und QR-Code aufs Handy (ergänzt 20.12.2026).
- Seiten in zwei Ebenen, jede Seite mit statischem Inhalt und optionalem Blog (ergänzt 20.12.2026).

### Individueller Touch (ergänzt 21.12.2026)

- Homepage-Gestaltung (umgesetzt 20.12.2026, siehe oben).
- Anrede Sie/Du für alle deutschen Texte an Mitglieder, Eltern und Übungsleiter; eigene Texte des Vereins für E-Mails, PDF-Fußzeile, Portal und Texte zu persönlichen Links, mit Platzhaltern, Vorschau und Zurücksetzen (umgesetzt 21.12.2026).
- Ein Briefkopf für jedes PDF (Logo, Anschrift, DIN-5008-Anschriftfeld, Fußzeile mit drei Spalten, Seitenzahlen, Vereinsfarbe); Belegnummern im eigenen Format; Belege der Handkasse als PDF (umgesetzt 21.12.2026).
- Automatische E-Mails, einzeln einschaltbar: Anmeldung eingegangen und angenommen, Zustimmungsanfrage nach neuen Texten, Kündigung bestätigt; ohne Mailserver Handversand (umgesetzt 22.12.2026).
- Nutzungsbedingungen, Datenschutzhinweise und Impressum mit Fassungen, Vorlagen und Links in den Fußzeilen; Zustimmung zu den Nutzungsbedingungen bei der Anmeldung mit Fassung (umgesetzt 21.12.2026).

## Sicherheit und Zugriff

- Gestufter Zugang nach Zugangsweg:
  - **Öffentlich:** Homepage, Aufnahmeportal (nur schreibend), Mitgliederbereich (nur nach Anmeldung, nur eigene Daten) und Anwesenheits-Links.
  - **Nur über VPN:** die Verwaltung mit allen Bankdaten (SEPA, IBANs, Exporte, Beitragslauf).
- WireGuard läuft als Container im selben Docker-Aufbau. Der Vorstand lädt Nutzer aus der App per QR-Code ein und kann Zugänge per Klick sperren. Auf dem Handy wird einmalig die WireGuard-App installiert.
- Einfacher Login mit Rollen (Vorstand, Kasse, Mitgliederverwaltung, Nachrichten, Sicherung; mehrere je Konto, ergänzt 20.12.2026). Später optional ein robusteres Zugangssystem.
- IBANs werden verschlüsselt gespeichert und in Listen maskiert angezeigt. Backups sind verschlüsselt.
- Sicherung (ergänzt 20.12.2026): jede Nacht verschlüsselt in einen Ordner auf dem Server (14 Tage + 12 Monate) und wahlweise in ein Git-Repository; Download verschlüsselt, unverschlüsselt oder als lesbarer CSV-Export; Zurückspielen per App oder Befehlszeile; nur mit der Rolle Sicherung.

## Technik

- Web-App mit getrennter API und Oberfläche.
- Backend: Python mit FastAPI. Frontend: Vue oder Svelte, mobil-optimiert.
- Datenbank: SQLite.
- Betrieb: eigener Server, alles mit Docker Compose, Webserver mit automatischem HTTPS.
- Open Source unter AGPL-3.0-or-later (von Kristian bestätigt am 22.12.2026).
- Datenübernahme: Einrichtungsdatei von einer KI (aus Website und Material des Vereins) und Import der Mitgliederliste aus CSV oder Excel, beides mit Vorschau (geändert 20.12.2026, siehe „Umstieg auf Vereinsheim“).

## Konventionen

Es gelten die projektübergreifenden Konventionen aus [qwertz098/Konventionen](https://github.com/qwertz098/Konventionen). Übernommen werden vor allem die Programmierlogiken und allgemeinen Anforderungen an Software. Look und Kompatibilität mit der Werkbank-Suite sind für Vereinsheim nicht verpflichtend (Kristian, 20.12.2026). Für Vereinsheim heißt das konkret:

### Sprache

- Code, Kommentare, Commit-Nachrichten, PRs, README, Referenzdoku und `CLAUDE.md` auf Englisch. Dieser Plan und andere eigene Projektunterlagen bleiben Deutsch.
- i18n vom ersten Commit an: kein Oberflächentext fest im Code. Grundeinstellung Englisch, Deutsch als erste Übersetzung vollständig dabei (ein Test prüft fehlende Schlüssel), in der Oberfläche umschaltbar. Weitere Sprachen später nur über eine neue Sprachdatei.
- Gilt auch für erzeugte Ausgaben: E-Mails, Mitgliedschaftsbestätigungen, Zustimmungstexte, Exporte.
- Handbuch zweisprachig und in der App erreichbar: `docs/<name>.md` und `docs/de/<name>.md`, immer im selben PR geändert.

### Abhängigkeiten und Lizenzen

- Neueste Versionen, keine festen Versionen in Manifesten, Lockfiles committen und regelmäßig anheben. Docker-Basisimages mit mitlaufenden Tags (`python:3-slim`, `node:lts-alpine`).
- Bibliotheken nur unter MIT, Apache-2.0, BSD, ISC, Zlib (Schriften OFL); automatisch geprüft. FastAPI, Vue und Svelte passen. Die AGPL gilt für Vereinsheim selbst, nicht für die Bibliotheken.
- GPL-Teile nur als getrennter Prozess bzw. Container: Das trifft WireGuard, das ohnehin als eigener Container läuft.

### Container und Betrieb

- `compose.yaml` im Repo startet alles. Images heißen `${REGISTRY:-local}/vereinsheim-<dienst>:${TAG:-latest}`.
- `start.bat`, `deploy.bat <IP> <Port>` und `deploy-verknuepfung.bat` aus den Vorlagen; Deploy in die eigene Registry, auf dem Server `docker compose pull && docker compose up -d`.
- Mehrstufige Builds, Laufzeit-Images ohne Compiler und Build-Werkzeuge.
- Jeder Webdienst hat `/health` und einen `healthcheck`.
- Konfiguration über Umgebungsvariablen mit `.env.example`; Schlüssel nie im Repo. Kein Start mit Standard-Geheimnis, wichtig vor allem für den Schlüssel der IBAN-Verschlüsselung.
- Abweichung von der Vorlage: SQLite statt Postgres, also kein Datenbank-Container, sondern ein Volume mit der Datenbankdatei.

### Architektur

- Ein Befehlsregister für alles: Oberfläche und HTTP-API rufen nur Befehle auf, keine Logik in der Oberfläche.
- KI-zugänglich über die API: Jede Funktion ist per API erreichbar und dokumentiert, sodass eine KI damit arbeiten kann. Ein eigener MCP-Server ist nicht nötig, weil die Software wenig Interaktion hat. Die Datenübernahme läuft über Einrichtungsdatei und Mitgliederimport (20.12.2026), nicht über einen KI-Zugang zur API.
- Was sich anlegen lässt, lässt sich genauso bequem ändern und löschen (Mitglieder, Gruppen, Beitragssätze, Token-Links, Beitragsläufe).
- Fortschritt anzeigen, wenn etwas dauert (Beitragslauf, SEPA-Datei, E-Mail-Versand an viele Mitglieder).
- Einstellungen sind Konfiguration, nicht im Code (Abrechnungszeitraum, Fristen, Sätze, SMTP).
- Datenformate versioniert, Änderungen mit Schemaversion und Migration.

### Oberfläche

- Eigener Look, nicht an die Werkbank-Suite gebunden (kein Menüband, keine Suite-Kopfleiste nötig). Mobile-first für Anwesenheitslisten, Aufnahmeportal und Homepage.
- **Neue Anforderung:** Der Look ist an die Vereinsfarben anpassbar (Farben, Logo), einstellbar in der Verwaltung und wirksam für Homepage, Aufnahmeportal, Anwesenheitslisten und E-Mails.
- Schriften und Icons liegen im Programm und laden ohne Internet. Bausteine aus dem Konventionen-Repo (z. B. `wb-multi`, `wb-icons`) dürfen genutzt werden, wo sie passen.
- Datumsformat richtet sich nach der Sprache (i18n): Deutsch `20.12.2026`, Englisch nach englischer Locale. Abweichung von der Konvention `yyyy-mm-dd`, entschieden am 20.12.2026 (Kristian: „I18n“). Intern und in Dateien (Datenbank, API, SEPA-XML) bleibt es bei ISO 8601.

### Leistung

- Maßstab ist ein kleiner Server: Klicks werden sofort beantwortet, auch während eines Beitragslaufs oder E-Mail-Versands. API und Oberfläche mit höherem CPU-Gewicht, Hintergrundarbeiten mit niedrigerer Priorität, Grenzen über `.env`.
- Statische Dateien komprimiert ausliefern, nur Geändertes neu senden.

### Doku und Arbeitsweise

- `README.md` (Englisch) mit Zweck, Schnellstart, Konfiguration, Deployment; `CLAUDE.md` nach Vorlage; Diagramme als Mermaid.
- Entscheidungen mit Datum, Begründung und Kristians Wortlaut in `docs/decisions.md`; verworfene Ansätze bleiben mit Grund stehen.
- Vor jedem Push lokal Lint, Typprüfung, Tests, Build; Oberfläche mit Playwright ansehen. CI nur von Hand, Prüfungen über `ci.sh`.
- Demodaten mit einem vollständigen Beispielverein (Bereiche, Familien, Beitragslauf) und Tests dazu. Nach größeren Schritten ein Teststand zum Ausprobieren.
- Kleine Commits, Arbeit über Branch und Pull Request.

## Umsetzung in Stufen

**Version 1:** Mitglieder und Familien, Gruppen, Beiträge mit SEPA-Datei, Mitgliederportal, Anwesenheitslisten.

**Danach:** Übungsleiter-Abrechnung, Handkasse, Exporte, Statistik, Homepage, Datenschutz-Generator, Foto-Einwilligung, Wettkampfteilnahmen und Auswertungen (umgesetzt 21.12.2026, Modul „Wettkämpfe“), Arbeitsstunden und Ehrungen (umgesetzt 21.12.2026, Module „Arbeitsstunden“ und „Ehrungen“), Versammlungen und Gremien (umgesetzt 21.12.2026, Modul „Versammlungen“), Hallen und Inventar (umgesetzt 21.12.2026, Modul „Hallen und Inventar“), Qualifikationen und Führungszeugnis (umgesetzt 21.12.2026, Modul „Qualifikationen“), Trainingsplan mit Feedback und Statistik (umgesetzt 21.12.2026, Modul „Trainingsplan“), Spendenquittungen (umgesetzt 21.12.2026, Modul „Spenden“).

**Alle Pakete optional** (ergänzt 20.12.2026): Kern ist die Mitgliederverwaltung; jedes andere Paket ist ein Modul, das sich in den Einstellungen ausschalten lässt. Eingabefelder suchen beim Tippen, wo es passt.

**Vor der ersten Version (0.1.0), Checkliste** (ergänzt 21.12.2026):

- Erledigt am 22.12.2026: Die Tabellen der Module (`backend/app/<modul>/schema.py`) sind eine eigene Migration (2); jede Änderung danach ist eine weitere.

## Noch offen

- Vereinspostfach für den E-Mail-Versand (mit dem Modul „Mail“ auch über den eigenen Server).
