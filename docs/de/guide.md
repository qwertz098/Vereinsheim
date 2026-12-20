# Handbuch

*English version: [../guide.md](../guide.md)*

## Erste Schritte

**Was du brauchst:** die Adresse der Verwaltung (z. B. `https://verein.example.org:8443/admin`) und ein Login. Die Verwaltung enthält Bankdaten und öffnet sich deshalb nur über das VPN des Vereins (WireGuard) oder im lokalen Netz. Anderswo sagt die Seite das: VPN einschalten und neu laden.

**Beim allerersten Mal** fragt die Seite nach dem ersten Verwaltungsnutzer: Benutzername, Name und Passwort (mindestens 10 Zeichen, zweimal). Weitere Verwaltungsnutzer kommen später unter *Einstellungen › Verwaltungsnutzer* dazu.

**Anmelden** mit Benutzername und Passwort. Du bleibst auf diesem Gerät 30 Tage angemeldet oder bis du dich abmeldest (oben rechts). Nach fünf falschen Passwörtern für einen Benutzernamen pausiert dessen Anmeldung 15 Minuten.

**Passwort vergessen?** Ein anderer Verwaltungsnutzer setzt ein neues (*Bearbeiten* in deiner Zeile). Bist du der einzige, führt der Betreiber des Servers `docker compose exec app python -m app.cli set-password <Benutzername>` aus.

**Sprache:** Der Umschalter oben wechselt die Sprache sofort und merkt sie sich für dein Konto.

## Mitglieder

### Die Mitgliederliste

*Mitglieder* zeigt die heutigen Mitglieder, auch die gekündigten. Im Suchfeld folgt die Liste beim Tippen: Namensteile in beliebiger Reihenfolge, Mitgliedsnummer, Ort, E-Mail, Telefon oder der Name eines Kontakts (eines Elternteils); Groß- und Kleinschreibung und Akzente spielen keine Rolle („muller“ findet Müller). Über der Liste wählst du Ehemalige, alle, oder einen Bereich bzw. eine Gruppe; die Adresse merkt sich den Filter, Zurück und Neuladen zeigen dieselbe Liste.

### Mitglied anlegen und ändern

*Neues Mitglied*: Vorname, Nachname und Eintrittsdatum genügen; die Mitgliedsnummer ist die nächste, wenn du keine eintippst (eine Nummer wird nie zweimal vergeben, auch nicht nach dem Löschen eines Mitglieds). Alles andere kann später folgen. Wer das Formular mit ungespeicherten Änderungen verlässt, wird vorher gefragt.

- **Bereiche** (wenn dein Verein welche hat) haben eigene Ab- und Bis-Daten innerhalb der Mitgliedschaft; die Beiträge folgen ihnen. Zwei Mitgliedschaften im selben Bereich dürfen sich nicht überschneiden.
- **Gruppen:** Ein Mitglied kann in mehreren Gruppen sein, in jeder als Teilnehmer, Übungsleiter oder Helfer.
- **Kontakte:** Eltern bzw. Erziehungsberechtigte von Kindern, Notfallkontakte und andere, jeweils mit Telefon und E-Mail. *Bekommt Vereinsnachrichten* heißt: Nachrichten an das Mitglied gehen auch an diesen Kontakt (bei Kindern: an die Eltern).
- **WhatsApp:** abhaken, wenn die Person Nachrichten per WhatsApp zugestimmt hat; das Datum der Zustimmung wird gespeichert.
- **Bank und SEPA-Mandat:** Kontoinhaber, IBAN, BIC, Mandatsreferenz und Datum des Mandats. Die IBAN wird geprüft (Land, Länge, Prüfziffern), verschlüsselt gespeichert und verdeckt angezeigt; *IBAN anzeigen* zeigt sie ganz und wird im Prüfprotokoll vermerkt. Zum Ersetzen eine neue IBAN eintippen; *Bankdaten entfernen* löscht sie beim Speichern. Die Mandatsreferenz ist M-<Mitgliedsnummer>, wenn du keine eintippst; Referenzen sind eindeutig, auch ohne Rücksicht auf Groß- und Kleinschreibung.

**Austritt:** *Kündigung eingegangen am* und *Mitglied bis* eintragen. Bis zu diesem Tag steht das Mitglied mit *gekündigt* in der Liste, danach unter *Ehemalige*; seine Bereichsmitgliedschaften enden am selben Tag. Wer später eintritt, steht bis zu seinem ersten Tag unter *Tritt später ein*. **Löschen** ist für versehentlich angelegte Mitglieder oder wenn die Daten ganz weg müssen.

**Wiedereintritt:** ein ehemaliges Mitglied öffnen, *Wieder Mitglied ab* eintragen (nach dem letzten Austrittstag) und *Wieder eintreten*. Das Mitglied behält Datensatz und Mitgliedsnummer und bekommt eine neue Mitgliedschaft; die früheren stehen unter den Daten, mit ihren Beiträgen, Aufnahmegebühren und Zustimmungen. Die Bereiche danach im Formular wieder eintragen. Versehentlich? *Wiedereintritt zurücknehmen* zeigt, was entfällt (Bereiche und offene Aufnahmegebühren der neuen Mitgliedschaft), und macht nach Bestätigung die letzte Mitgliedschaft wieder zur aktuellen; das geht nicht mehr, sobald ein abgeschlossener Beitragslauf etwas für die neue Mitgliedschaft berechnet hat (erst den Lauf stornieren). Eine neue Mitgliedschaft beginnt frühestens am Tag nach dem Austritt. Daten einer früheren Mitgliedschaft korrigiert *Korrigieren* neben der Liste, danach *Speichern*.

### Familien

Eine Familie fasst Mitglieder zusammen, z. B. für einen Familienbeitrag; jede Person bleibt eigenes Mitglied. Unter *Familien* › *Neue Familie* die Mitglieder hinzufügen (Suche beim Tippen) und markieren, wer zahlt, oder *Noch niemand zahlt*. Ein Mitglied aus einer anderen Familie wechselt in diese; hat es dort gezahlt, hat jene Familie keinen Zahler mehr, bis du einen wählst. Wer aus der Familie entfernt wird, bleibt im Verein; auch wenn die Familie gelöscht wird.

### Struktur

Bereiche und Gruppen sind optional: beides, nur Gruppen, nur Bereiche oder keines. Unter *Struktur* legst du sie an, benennst sie um, verschiebst und löschst sie. Ein Bereich, der jemals Mitglieder hatte, lässt sich nicht löschen (stattdessen umbenennen); eine Gruppe schon, ihre Mitglieder bleiben im Verein.

**Ansprechpartner:** Der Verein, jeder Bereich und jede Gruppe haben einen Ansprechpartner und eine Vertretung. Was eine Ebene leer lässt, kommt von der Ebene darüber, angezeigt als „(vom Bereich)“ oder „(vom Verein)“. *Ändern* wählt ein Mitglied durch Tippen des Namens; *Von oben übernehmen* leert es wieder, dann gilt die Person von oben (kursiv, mit Herkunft). Ansprechpartner und Vertretung sind zwei verschiedene Personen.

## Beiträge und SEPA

*Beiträge* erscheint, wenn das Modul an ist (Einstellungen › Module).

### Einstellungen

- **Zeiträume:** Monat, Quartal, Halbjahr oder Jahr, und der Monat, in dem das Beitragsjahr beginnt. Eingezogen wird nach einem Zeitraum, wenn Ein- und Austritte feststehen.
- **Kündigungsfrist:** Wochen vor dem Ende eines Zeitraums. Am Mitglied füllt *Austrittsdatum aus der Kündigung berechnen* das Feld *Mitglied bis*: das Ende des Zeitraums, wenn die Kündigung rechtzeitig kam, sonst das Ende des nächsten.
- **Eintritt oder Austritt im Zeitraum:** je Monat zahlen (angefangener Monat voll) oder den ganzen Zeitraum.
- **Gläubiger:** Name, IBAN, BIC und Gläubiger-ID des Vereins (von der Deutschen Bundesbank) und der Verwendungszweck.

### Beitragssätze

Ein Satz ist ein Betrag je Zeitraum ab einem Datum; ein neuerer Satz derselben Art gilt ab seinem Tag, ältere bleiben in der Liste. Der **Grundbeitrag** gilt für jedes Mitglied; **Bereichsbeiträge** kommen für Mitglieder des Bereichs dazu. **Kategorien** ermäßigen: mit Altersspanne (z. B. Kinder 0–17) nach dem Alter am ersten Tag des Zeitraums, sonst am Mitglied gewählt. Ein **Familienbeitrag** ersetzt die Einzelbeiträge der Familienmitglieder, und alles, was eine Familie schuldet, wird bei ihrem Zahler eingezogen. Am Mitglied setzt *Beiträge* die Kategorie von Hand, macht es beitragsfrei (Ehrenmitglieder) oder markiert es als **Barzahler**: Was ein Barzahler schuldet, bleibt im Beitragslauf als offener Posten und kommt nie in die SEPA-Datei (die Quittung kommt mit der Zahlungsrückmeldung). In einer Familie zählt die Wahl des Zahlers: Bei den anderen Mitgliedern ist das Häkchen gesperrt, mit einem Link zum Zahler.

### Aufnahmegebühren

Ein Satz der Art *Aufnahmegebühr* wird einmal berechnet: der Grundbetrag des Vereins beim Eintritt in den Verein, der Betrag eines Bereichs beim Eintritt in diesen Bereich, jeweils optional je Kategorie (nach dem Alter am Eintrittstag). Unter *Einstellungen* › *Aufnahmegebühren* wählen, ab welchem Eintrittstag sie berechnet werden; frühere Eintritte wurden vor Vereinsheim abgerechnet, leer heißt: keine Aufnahmegebühren. Sie kommen in den nächsten Beitragslauf des Zahlers (oder werden bar bezahlt) und stehen bis dahin auf der Seite der Beitragsläufe. Wer wieder eintritt, schuldet sie wieder; die Rückkehr in einen Bereich innerhalb derselben Mitgliedschaft nicht, auch wenn die Bereichszeiten später korrigiert oder neu eingetragen werden. Am Mitglied lässt *Erlassen* sie ganz oder teilweise erlassen, immer mit Grund; *Erlass zurücknehmen* macht das rückgängig. Eine berechnete Aufnahmegebühr lässt sich nicht mehr erlassen; wird ihr Lauf storniert, ist sie wieder fällig. Beim Abschließen eines Laufs gelten die Aufnahmegebühren in der SEPA-Datei und die der Barzahler als abgerechnet; die von Zahlern mit Problem (kein Mandat o. ä.) bleiben für deren nächsten Lauf offen. Wird ein Eintrittsdatum korrigiert, wandert der Erlass mit.

### Ein Beitragslauf

1. *Beitragsläufe* › einen Tag im Zeitraum wählen › *Entwurf erstellen*. Noch wird nichts eingezogen. Unter *Einstellungen* › *Beitragsläufe* wählst du: **von Hand** (Vorgabe einer neuen Einrichtung: von selbst entsteht nichts) oder **automatisch als Entwurf erstellen**, ab dem Zeitraum, der an einem Tag deiner Wahl beginnt (vorgeschlagen ist der Beginn des laufenden Zeitraums; frühere Zeiträume wurden vor Vereinsheim abgerechnet und bekommen nie einen automatischen Entwurf). Dann **erstellt Vereinsheim in der Nacht nach dem Ende eines Zeitraums den Entwurf selbst** (wenn es für den Zeitraum noch keinen Lauf gibt und jemand etwas schuldet), markiert mit *automatisch erstellt*, mit einem Hinweis oben bei den Beitragsläufen und einer Zahl an *Beiträge* im Menü; *Später* blendet den Hinweis bis morgen aus. Ein gelöschter Entwurf wird nicht noch einmal erstellt.
2. Die Liste prüfen: wer zahlt wie viel für wen. Zahler ohne vollständiges SEPA-Mandat (IBAN, Mandatsreferenz, Datum) sind markiert; Daten ergänzen und *Neu berechnen*, oder anders kassieren.
3. Einzugsdatum wählen (ein Bankgeschäftstag, mindestens zwei Geschäftstage voraus; passt es nicht, wird der erste mögliche Tag eingesetzt) und *Abschließen und SEPA-Datei schreiben*. Haben sich Mitglieder, Sätze oder Bankdaten seit dem Berechnen geändert, bittet Vereinsheim, erst neu zu berechnen. *SEPA-Datei herunterladen* und im Online-Banking des Vereins hochladen (SEPA-Lastschrift, Datei-Upload).

**Gut zu wissen:** ein Hauptlauf je Zeitraum; für einen noch laufenden Zeitraum nur nach Rückfrage. Wer nach dem Hauptlauf eintritt, kommt in einen *Nachlauf* desselben Zeitraums (nur was noch nicht eingezogen ist). Ein abgeschlossener Lauf wird nie gelöscht: Lehnt die Bank die Datei ab, *Lauf stornieren* mit Grund, korrigieren und den Zeitraum neu machen; der stornierte Lauf bleibt zur Nachweisführung. Zahler, bei denen keine Lastschrift geht, bleiben im Lauf, markiert mit dem Grund (kein Mandat, Mandat 36 Monate nicht genutzt, IBAN außerhalb des EWR ohne Adresse und BIC, Familie ohne Zahler); Barzahler stehen getrennt. Ein Lauf nur mit Barzahlern wird mit *Abschließen (nur Barzahler, keine SEPA-Datei)* abgeschlossen, ohne Einzugsdatum. Die Liste der Läufe zeigt die Summe jedes Laufs und bei Barzahlern, wie viel davon bar und wie viel per Lastschrift ist. *Lauf stornieren* fragt den Grund direkt unter dem Knopf ab. Die SEPA-Datei enthält IBANs: Sie wird verschlüsselt gespeichert, und jeder Download steht im Prüfprotokoll.

## Anmeldungen

*Anmeldungen* erscheint, wenn das Modul an ist. **Neuer Anmeldelink:** eintragen, für wen er ist (nur für dich sichtbar), *Link erstellen*, kopieren und weitergeben, per E-Mail, Chat oder persönlich. Er funktioniert einmal, 30 Tage lang; die Person kann die Seite neu laden oder im selben Browser-Tab später weitermachen, ohne Eingaben zu verlieren. Die Person trägt ihre Daten ein (bei Kindern auch ein Elternteil), das Konto mit SEPA-Mandat (wenn der Verein Beiträge per Lastschrift einzieht) und beantwortet die Zustimmungstexte. Über die Seite kann niemand etwas lesen: Sie sendet nur.

**Eingegangene Anmeldungen:** öffnen, prüfen, Eintrittsdatum wählen und *Als Mitglied aufnehmen*: Das Mitglied entsteht mit Kontakten, Bankdaten, Mandat (erteilt am Tag der Anmeldung) und den Antworten zu den Texten. Ist die Person vielleicht schon Mitglied (gleicher Name und Geburtstag), sagt die Anmeldung das. Bei Kindern wird der Elternteil, der ausgefüllt hat, als derjenige festgehalten, der Zustimmungen und Mandat erteilt hat. Nach der Aufnahme behält die Anmeldung nur, was die Erklärungen belegt (Antworten, Mandat, Datum); wird das Mitglied gelöscht, verschwindet sie mit. *Anmeldung löschen* entfernt alles, was die Person eingegeben hat. Nicht angenommene Anmeldungen werden nach 90 Tagen gelöscht (änderbar unter *Einstellungen* auf derselben Seite), erledigte Links ebenso; unbenutzte Links lassen sich *zurückziehen* oder sofort löschen.

**Einstellungen:** wie lange Anmeldungen bleiben, und ob Bestätigungslinks den Mitgliedern ihre bisherigen Antworten zeigen (standardmäßig aus: die Seite begrüßt nur mit dem Vornamen). Der Server kann Letzteres mit `VH_CONSENT_PREFILL` festlegen.

## Zustimmungen

**Texte:** Datenschutzinformation, Vereinsregeln, Fotos und was Mitglieder sonst zustimmen oder zur Kenntnis nehmen, jeweils auf Englisch und Deutsch. *Pflicht*-Texte sind Voraussetzung für die Aufnahme. Ein geänderter Wortlaut wird als **neue Fassung** veröffentlicht; alte Fassungen bleiben als Nachweis, wem was zugestimmt wurde (*Fassungen*), und für die neue gelten alle als offen. Nur ein Tippfehler oder eine bessere Formulierung? *Nur eine Korrektur* ankreuzen: Die gegebenen Antworten bleiben gültig. Ein Text, der nicht mehr gebraucht wird, wird *nicht mehr gefragt* (die Antworten bleiben; *Wieder fragen* holt ihn zurück). Am Mitglied bleibt jede je gegebene Antwort mit ihrer Fassung erhalten.

**Offene Antworten:** welche heutigen Mitglieder die aktuellen Fassungen noch nicht beantwortet oder abgelehnt haben. Mitglieder wählen und *Bestätigungslinks erstellen*: Jedes bekommt einen persönlichen Link (60 Tage), um am Handy zu antworten; per E-Mail oder WhatsApp senden. Mitglieder ohne E-Mail fragt der Übungsleiter, und die Antwort wird am Mitglied eingetragen (*Auf Papier erhalten*, mit Namen, wer sie aufgenommen hat).

**Gut zu wissen:** Für die Mitgliederverwaltung selbst ist meist keine Einwilligung nötig (Vertragszweck), wohl aber die Information; Einwilligungen sind vor allem für Fotos und Veröffentlichungen wichtig. Keine Rechtsberatung.

## Einstellungen

### Aussehen

Name, Kurzname, zwei Farben und das Logo des Vereins. Sie erscheinen im Aufnahmeportal, in den Anwesenheitslisten, in E-Mails und auf der Homepage. Die Hauptfarbe färbt Knöpfe und Linien; Schrift darauf wird schwarz oder weiß, je nachdem, was besser lesbar ist.

- **Ändern:** bearbeiten und *Speichern*; gespeichert wird nur, was du geändert hast. **Logo entfernen:** *Logo entfernen*, dann *Speichern*.
- Das Logo darf höchstens 200 KB groß sein (PNG, JPEG, WebP oder SVG, SVG in UTF-8 gespeichert). Ein PNG-, JPEG- oder WebP-Bild über 1024 Pixel wird beim Auswählen verkleinert.
- **Dein Verein statt Vereinsheim:** Die App kommt als *Vereinsheim* mit eigenem Zeichen (ein Dach über drei Leuten). Name und Logo deines Vereins ersetzen es überall: Kopfzeile, Anmeldung, öffentliche Seiten, Seitentitel und Linkvorschau (etwa wenn ein Anmeldelink in WhatsApp geteilt wird), das Symbol im Browser-Tab und das App-Symbol auf dem Handy. Für die Symbole setzt Vereinsheim dein Logo auf ein weißes Quadrat, so wird auch aus einem breiten oder transparenten Logo ein ordentliches Symbol; in der Kopfzeile steht das Logo auf einem kleinen weißen Grund, damit ein dunkles Logo auch im dunklen Modus sichtbar bleibt. Ohne eigenes Logo bekommt der Verein das Vereinsheim-Zeichen in seinen beiden Farben: Die Zweitfarbe ist die Person in der Mitte; liegt sie nah an der Hauptfarbe, bekommt diese Person einen Rand. Die *Vorschau* zeigt Kopfzeile und Symbole so, wie sie erscheinen werden, schon vor dem Speichern, und sagt, ob das gespeicherte oder ein neu gewähltes Logo zu sehen ist. Sobald dein Verein eigenen Namen oder eigenes Logo hat, führt unten auf den Seiten ein kleiner Link „Erstellt mit Vereinsheim“ zum Quellcode von Vereinsheim.

### Module

Alles außer der Mitgliederliste ist ein Modul, das du ausschalten kannst, wenn dein Verein es nicht nutzt: Beiträge und SEPA, Aufnahmeportal, Anwesenheitslisten, Nachrichten. Ein ausgeschaltetes Modul verschwindet aus der App; seine Daten bleiben und sind beim Einschalten wieder da.

### Verwaltungsnutzer

Wer in der Verwaltung arbeitet, hat ein eigenes Login. Vorerst haben alle Verwaltungsnutzer dieselben Rechte.

- **Hinzufügen:** Benutzername, Name, E-Mail und ein erstes Passwort (mindestens 10 Zeichen, zweimal), dann *Hinzufügen*. Das Passwort der Person mitteilen; sie ändert es unter *Mein Konto*.
- Name oder E-Mail **ändern** oder ein **neues Passwort** vergeben, wenn jemand seins vergessen hat: *Bearbeiten* in seiner Zeile. Ein neues Passwort beendet seine Anmeldungen.
- Deine eigene Zeile führt zu *Mein Konto*: Dein eigenes Passwort änderst du dort, und dich selbst kannst du weder sperren noch entfernen.
- Jemanden zeitweise **sperren:** *Sperren*. Die Person ist sofort abgemeldet, ihre API-Tokens wirken nicht mehr; *Entsperren* stellt alles wieder her.
- **Entfernen:** *Löschen*. Anmeldungen und API-Tokens enden.

**Gut zu wissen:** Die letzte aktive Verwaltungsperson kann weder gesperrt noch entfernt werden, damit sich der Verein nie selbst aussperrt.

### API-Tokens

Mit einem API-Token kann ein Skript oder ein KI-Agent jede Funktion von Vereinsheim nutzen, im Namen der Person, die es angelegt hat. So werden Mitgliederdaten aus einer Excel-Datei einmalig übernommen: Eine KI liest die Datei und legt die Mitglieder über die API an.

- **Anlegen:** ein Name, der sagt, wofür es ist, dann *Token anlegen*. Das Token sofort kopieren; es wird nur dieses eine Mal angezeigt.
- Ein nicht mehr gebrauchtes Token **löschen:** Was es benutzt, funktioniert sofort nicht mehr.
- Alle Funktionen stehen unter *Einstellungen › API-Referenz*; Skripte lesen die vollständige Beschreibung aus `/api/openapi.json`.

### Mein Konto

Dein Name, deine E-Mail, deine Sprache und dein Passwort (zum Ändern wird das aktuelle gebraucht, das neue zweimal). Ein neues Passwort meldet dich auf deinen anderen Geräten ab.
