# Handbuch

*English version: [../guide.md](../guide.md)*

## Erste Schritte

**Was du brauchst:** die Adresse der Verwaltung (z. B. `https://verein.example.org:8443/admin`) und ein Login. Die Verwaltung enthält Bankdaten und öffnet sich deshalb nur über das VPN des Vereins (WireGuard) oder im lokalen Netz. Anderswo sagt die Seite das: VPN einschalten und neu laden.

**Beim allerersten Mal** fragt die Seite nach dem ersten Verwaltungsnutzer: Benutzername, Name und Passwort (mindestens 10 Zeichen, zweimal). Weitere Verwaltungsnutzer kommen später unter *Einstellungen › Verwaltungsnutzer* dazu.

**Anmelden** mit Benutzername und Passwort. Du bleibst auf diesem Gerät 30 Tage angemeldet oder bis du dich abmeldest (oben rechts). Nach fünf falschen Passwörtern für einen Benutzernamen pausiert dessen Anmeldung 15 Minuten.

**Passwort vergessen?** Ein anderer Verwaltungsnutzer setzt ein neues (*Bearbeiten* in deiner Zeile). Bist du der einzige, führt der Betreiber des Servers `docker compose exec app python -m app.cli set-password <Benutzername>` aus.

**Eine Seite finden:** Das Menü oben zeigt die Seiten, die dein Konto öffnen darf, für die Teile, die dein Verein nutzt (*Einstellungen › Module*). Bis zu sechs Seiten stehen nebeneinander; sind es mehr, stehen sie in Gruppen: *Mitglieder*, *Geld*, *Sport*, *Verein* und *Kommunikation* (eine Gruppe mit nur einer Seite ist diese Seite selbst). Auf dem Handy oder in einem schmalen Fenster nennt ein Knopf die offene Seite und öffnet das ganze Menü, darunter Hilfe, Sprache und *Abmelden*. Eine Zahl sagt, dass dort etwas wartet. Das Symbol mit den Schiebereglern öffnet die *Einstellungen*.

**Sprache:** Der Umschalter oben wechselt die Sprache sofort und merkt sie sich für dein Konto.

## Abläufe

*Verein › Abläufe* führt Schritt für Schritt durch vier größere Aufgaben: **Ersteinrichtung**, **Neue Übungsleitung**, **Übungsleiterwechsel** und **Vorstandswechsel**. Der Vorstand kann alle vier starten, die Mitgliederverwaltung die beiden für Übungsleiter. Ist das erste Konto im Browser angelegt, öffnet sich die Ersteinrichtung von selbst.

### So funktioniert es

- Jeder Schritt sagt, worum es geht, was noch fehlt und woran außerhalb der App zu denken ist. Das passende Formular steht im Schritt oder ist einen Link entfernt; auf der anderen Seite führt eine Leiste oben zurück.
- Viele Schritte sind **von selbst abgehakt**, weil die App sieht, dass sie erledigt sind (eine Gruppe ist zugeordnet, die Schlüssel sind zurück, der alte Link gilt nicht mehr). Für die anderen gibt es *Erledigt, weiter*. *Nicht nötig* überspringt einen Schritt, *Später* lässt ihn offen, *Zurücknehmen* entfernt ein Häkchen, gleich von wem.
- Die Reihenfolge ist frei: In der Liste lässt sich jeder Schritt öffnen. Ist etwas Eingetipptes noch nicht gespeichert, fragt die Seite, bevor es weitergeht.
- Ein Ablauf lässt sich jederzeit verlassen. Er bleibt mit allen Häkchen unter *In Arbeit*, und wer dieselben Rechte hat, kann ihn weiterführen. Darf dein Konto einen Schritt nicht ausführen, steht das dort, ohne Einzelheiten; hat ihn jemand mit der passenden Rolle erledigt, kannst du ihn abhaken.
- Schritte zu ausgeschalteten Modulen erscheinen nicht.
- *Ablauf abschließen* ist der letzte Schritt, auch wenn noch etwas offen ist; *Wieder öffnen* nimmt das zurück. Abgeschlossene Abläufe werden nach einem Jahr gelöscht, zwei Jahre lang unberührte ebenso. Archivierte und gelöschte Mitglieder verschwinden aus den Abläufen; ein Ablauf, in dem es nur um diese Person geht (neu oder abgebend), wird mit gelöscht. Das Löschen eines Ablaufs macht nie rückgängig, was in den Schritten erledigt wurde.

### Ersteinrichtung

Einrichtungsdatei (siehe *Umstieg auf Vereinsheim*), Name und Aussehen, Module, Briefkopf, Bereiche und Gruppen, Mitglieder, Beiträge, E-Mail, Impressum und Datenschutz, Konten, Sicherung. Bei *Konten* werden zwei Personen mit der Rolle *Vorstand* erwartet, damit sich niemand aussperrt.

### Neue Übungsleitung

Das Mitglied wählen oder jemanden, der noch keines ist, mit wenigen Angaben anlegen; die Person ist dann sofort gewöhnliches Mitglied. Danach: Kontaktdaten, Nachweise und Lizenzen, Gruppen, Vergütung, Schlüssel und Material, persönlicher Link und eine Liste, was zu besprechen ist. *Gruppen zuordnen* trägt die Person ab dem ersten Tag ein und als Ansprechpartner dort, wo eine Gruppe noch keine hat. Der persönliche Link lässt sich ab dem ersten Tag erstellen.

### Übungsleiterwechsel

Wählen, wer abgibt und, wenn schon bekannt, wer übernimmt; die Nachfolge lässt sich später ergänzen. *Gruppen übergeben* setzt für die angehakten Gruppen den letzten Tag der einen und den ersten Tag der anderen Person zusammen. Bis zum letzten Tag behält die bisherige Übungsleitung die Listen. Danach kann sie als Teilnehmer oder Helfer in der Gruppe bleiben. Die weiteren Schritte: Ansprechpartner, Vergütung, die letzten Stunden, Schlüssel, neuer und alter Link, Nachricht an die Gruppe und das Gespräch zwischen beiden. Ohne Nachfolge werden die Gruppen erst einmal nur abgegeben; die Nachfolge unter *Personen ändern* ergänzen und die Gruppen noch einmal anhaken. Noch einmal anhaken berichtigt auch die Tage (Gruppen mit verschiedenen Tagen nacheinander). Sind Gruppen bei einer Nachfolge, bleiben die Personen fest: Für ein anderes Paar einen eigenen Ablauf starten.

### Vorstandswechsel

Wählen, wer ausscheidet und wer neu dazukommt; eine Seite darf leer bleiben. Die Schritte: Ämter, Vereinsregister (jede Änderung des vertretungsberechtigten Vorstands, mit öffentlich beglaubigten Unterschriften, in der Regel beim Notariat), Konten und Rollen, Sicherungsschlüssel, Bank, Handkasse, Ansprechpartner, Briefkopf und Impressum, Mail-Adressen, Schlüssel und alle, die es noch wissen müssen. Die Hinweise zum Register sind allgemein und keine Rechtsberatung. Konten sind nicht mit Mitgliedern verknüpft, deshalb lässt sich dieser Schritt nur von Hand abhaken.

## Mitglieder

### Die Mitgliederliste

*Mitglieder* zeigt die heutigen Mitglieder, auch die gekündigten. Im Suchfeld folgt die Liste beim Tippen: Namensteile in beliebiger Reihenfolge, Mitgliedsnummer, Ort, E-Mail, Telefon oder der Name eines Kontakts (eines Elternteils); Groß- und Kleinschreibung und Akzente spielen keine Rolle („muller“ findet Müller). Über der Liste wählst du Ehemalige, alle, oder einen Bereich bzw. eine Gruppe; die Adresse merkt sich den Filter, Zurück und Neuladen zeigen dieselbe Liste.

### Mitglied anlegen und ändern

*Neues Mitglied*: Vorname, Nachname und Eintrittsdatum genügen; die Mitgliedsnummer ist die nächste, wenn du keine eintippst (eine Nummer wird nie zweimal vergeben, auch nicht nach dem Löschen eines Mitglieds). Alles andere kann später folgen. Wer das Formular mit ungespeicherten Änderungen verlässt, wird vorher gefragt.

- **Bereiche** (wenn dein Verein welche hat) haben eigene Ab- und Bis-Daten innerhalb der Mitgliedschaft; die Beiträge folgen ihnen. Zwei Mitgliedschaften im selben Bereich dürfen sich nicht überschneiden.
- **Gruppen:** Ein Mitglied kann in mehreren Gruppen sein, in jeder als Teilnehmer, Übungsleiter oder Helfer, *seit* einem Tag (leer: ab Eintritt bei einem neuen Mitglied, sonst heute). *Austragen* beendet die Gruppenzugehörigkeit gestern, statt sie zu löschen; *Frühere Gruppen* zeigt die Geschichte, damit Statistik und Exporte für einen früheren Tag stimmen. Wer erst heute in eine Gruppe eingetragen wurde, verschwindet beim Austragen ganz (eine Korrektur).
- **Kontakte:** Eltern bzw. Erziehungsberechtigte von Kindern, Notfallkontakte und andere, jeweils mit Telefon und E-Mail. *Bekommt Vereinsnachrichten* heißt: Nachrichten an das Mitglied gehen auch an diesen Kontakt (bei Kindern: an die Eltern).
- **WhatsApp:** abhaken, wenn die Person Nachrichten per WhatsApp zugestimmt hat; das Datum der Zustimmung wird gespeichert.
- **Bank und SEPA-Mandat:** Kontoinhaber, IBAN, BIC, Mandatsreferenz und Datum des Mandats. Die IBAN wird geprüft (Land, Länge, Prüfziffern), verschlüsselt gespeichert und verdeckt angezeigt; *IBAN anzeigen* zeigt sie ganz und wird im Prüfprotokoll vermerkt. Zum Ersetzen eine neue IBAN eintippen; *Bankdaten entfernen* löscht sie beim Speichern. Die Mandatsreferenz ist M-<Mitgliedsnummer>, wenn du keine eintippst; Referenzen sind eindeutig, auch ohne Rücksicht auf Groß- und Kleinschreibung.

**Austritt:** *Kündigung eingegangen am* und *Mitglied bis* eintragen. Bis zu diesem Tag steht das Mitglied mit *gekündigt* in der Liste, danach unter *Ehemalige*; seine Bereichsmitgliedschaften enden am selben Tag. Wer später eintritt, steht bis zu seinem ersten Tag unter *Tritt später ein*. Ehemalige lassen sich **archivieren** (siehe *Das Archiv* unten). **Mitglied löschen** ist für versehentlich angelegte Mitglieder oder wenn die Daten ganz weg müssen: Nur der Vorstand löscht, nachdem er Vor- und Nachnamen eingetippt hat.

**Wiedereintritt:** ein ehemaliges Mitglied öffnen, *Wieder Mitglied ab* eintragen (nach dem letzten Austrittstag) und *Wieder eintreten*. Das Mitglied behält Datensatz und Mitgliedsnummer und bekommt eine neue Mitgliedschaft; die früheren stehen unter den Daten, mit ihren Beiträgen, Aufnahmegebühren und Zustimmungen. Bereiche und Gruppen enden mit der alten Mitgliedschaft; danach im Formular wieder eintragen. Ein archiviertes Mitglied kommt beim Wiedereintritt aus dem Archiv. Versehentlich? *Wiedereintritt zurücknehmen* zeigt, was entfällt (Bereiche und offene Aufnahmegebühren der neuen Mitgliedschaft), und macht nach Bestätigung die letzte Mitgliedschaft wieder zur aktuellen; das geht nicht mehr, sobald ein abgeschlossener Beitragslauf etwas für die neue Mitgliedschaft berechnet hat (erst den Lauf stornieren). Eine neue Mitgliedschaft beginnt frühestens am Tag nach dem Austritt. Daten einer früheren Mitgliedschaft korrigiert *Korrigieren* neben der Liste, danach *Speichern*.

**Ruhende Mitgliedschaft:** für ein Auslandsjahr, eine Elternzeit oder eine lange Pause auf der Seite des Mitglieds *Mitgliedschaft ruhen lassen*, *Ruht ab* und *Ruht bis* eintragen und speichern (leer: bis auf Weiteres; beide Tage zählen mit). Das Mitglied bleibt Mitglied, trägt in der Liste das Zeichen *ruht* und lässt sich dort über den Status *Ruhend* finden. In dieser Zeit gilt:

- **Beitrag:** Monate, in denen die Mitgliedschaft durchgehend ruht, sind beitragsfrei; angebrochene kosten den vollen Beitrag (Anteil einstellbar, siehe *Beiträge und SEPA*). Das gilt für den Grundbeitrag wie für die Bereichsbeiträge; die Zahlungsaufforderung nennt die ruhenden Monate. Ein Beitragslauf zahlt nichts zurück: Zeiten also eintragen, bevor der Zeitraum eingezogen wird. Endet das Ruhen früher als eingetragen, berechnet ein Nachlauf den Rest.
- **Stimmrecht:** ruht mit, je Gremium einstellbar; die Einladung zur Versammlung kommt trotzdem und sagt, dass es keine Stimme gibt. Wer ein Amt hat, behält dessen Stimme im Vorstand.
- **Arbeitsstunden:** für solche Monate keine (Einstellung). **Jubiläen:** Die Zeit zählt mit (Einstellung).
- **Statistik und Bestandserhebung:** Ruhende zählen als Mitglieder; die Statistik nennt ihre Zahl, die Bestandserhebung kann sie weglassen (Einstellung).
- **Anwesenheit:** Wer ruht, steht am Ende seiner Rolle auf der Liste mit dem Zeichen *ruht*; *Alle übrigen anwesend* lässt ihn aus. Nachrichten bekommen weiter alle.

Ein Grund wird nicht gespeichert. Wer austritt und wieder eintritt, beginnt ohne Ruhezeit: Eine offene endet mit der alten Mitgliedschaft, eine für später geplante bleibt (den Wiedereintritt zurückzunehmen öffnet sie nicht wieder). An eine Ruhezeit bis auf Weiteres erinnert niemand: die Liste *Ruhend* ab und zu durchsehen.

### Mitgliedschaftsbestätigung

Für das Bonusprogramm der Krankenkasse, den Arbeitgeber oder einen anderen Verein: das Mitglied öffnen, im Kasten *Mitgliedschaft* steht *Mitgliedschaftsbestätigung*. Darin steht, wer seit wann Mitglied ist, frühere Mitgliedschaften und die Bereiche, außerdem, ob die Mitgliedschaft gerade ruht oder an einem schon bekannten Tag endet. Beiträge, Gruppen und Notizen stehen nicht darin. Bei früheren Mitgliedern steht, von wann bis wann sie es waren.

- **Als PDF herunterladen:** auf dem Briefkopf des Vereins, in der Sprache des Mitglieds. *Hier unterschreiben* unterschreibt sie am Bildschirm mit Maus, Finger oder Stift, darunter stehen dein Name und das heutige Datum; ohne das bleibt Platz für die Unterschrift auf Papier.
- **Per E-Mail schicken:** dieselbe Bestätigung als Anhang, am Bildschirm unterschrieben oder mit dem Vermerk, dass sie ohne Unterschrift gilt, an das Mitglied, bei Minderjährigen an eine erziehungsberechtigte Person. Den Knopf gibt es mit dem Modul *Nachrichten*, eingerichtetem Mailserver und einer Adresse, für heutige Mitglieder. Den Text änderst du unter *Einstellungen › Texte*; unter *Gesendet* steht, wer eine bekommen hat.
- **Mitglieder selbst:** im [Mitgliederbereich](#mitgliederbereich) unter *Meine Daten*, auch für ihre Kinder unter 18. Abschalten lässt es sich unter *Mitgliederbereich › Einstellungen*.

Jede entsteht neu aus den heutigen Daten und wird nicht aufbewahrt, auch die Unterschrift nicht: Für eine E-Mail wartet sie verschlüsselt, bis diese verschickt ist, höchstens einen Tag, danach ist neu zu unterschreiben; im Änderungsprotokoll steht, wer für wen eine erstellt hat.

### Das Archiv

*Mitglieder* › *Archiv* blendet frühere Mitglieder aus: Sie stehen in keiner Liste, Zählung, Suche, Auswahl (auch auf der Homepage), Familie, Nachricht, keinem Verteiler und keinem Export. Ihre Daten bleiben, mit Unterlagen, Zustimmungen und Beitragsgeschichte, und Statistik und Bestandserhebung früherer Tage zählen sie weiter, denn damals waren sie Mitglieder. Archivieren lässt sich nur ein Mitglied nach dem Austrittstag oder nach einem Rücktritt vor Beginn: *Archivieren* unten auf seiner Seite. *Aus dem Archiv holen* bringt es unverändert zurück; *Wieder eintreten* auf seiner Seite ebenso. Die Seite eines archivierten Mitglieds lässt sich (aus dem Archiv) öffnen, aber nicht ändern. Das Archiv hat eine Suche und Filter (ausgetreten oder zurückgetreten, Tag des Endes, nur nach Ablauf der Frist) und geht auch am Handy. Vorstand und Mitgliederverwaltung archivieren und holen zurück; der Mitgliederexport bietet ihnen den Status *Archiviert*.

**Immer archivieren statt löschen:** Mit dieser Einstellung (im Archiv, nur Vorstand; anfangs aus) archiviert *Mitglied löschen* ein früheres Mitglied stattdessen und sagt das; ein früheres Mitglied endgültig löschen geht dann nur im Archiv. Ein heutiges Mitglied lässt sich nicht archivieren; ein versehentlich angelegtes kann der Vorstand weiter endgültig löschen (Namen eintippen), die Mitgliederverwaltung nicht. Wer für eine Familie zahlt, wird weder archiviert noch gelöscht, bis die Familie einen anderen Zahler hat.

**Aufbewahrung und endgültiges Löschen:** Die Aufbewahrungsfrist (vorgegeben 10 Jahre, im Archiv änderbar) zählt ab dem Ende des Jahres, in dem die Mitgliedschaft endete, oder in dem ihr letzter Beitrag eingezogen wurde, wenn das später war (die Beiträge eines Halbjahres werden nach seinem Ende eingezogen). Das deutsche Recht verlangt für Bücher und Aufzeichnungen 10 Jahre, für Buchungsbelege 8 Jahre (seit 2025); Mitglieder- und Beitragsdaten zählen als Aufzeichnungen, daher die Vorgabe 10. Bitte mit eurer Steuerberatung klären, was für euren Verein gilt; keine Rechtsberatung. Jede Nacht markiert Vereinsheim archivierte Mitglieder, deren Frist vorbei ist: Archiv und Mitgliederliste zeigen „N archivierte Mitglieder können endgültig gelöscht werden“. **Von selbst wird nichts gelöscht.** Schlägt ein Teil des nächtlichen Laufs fehl, sieht der Vorstand über der Mitgliederliste, welcher und seit wann; die anderen Teile laufen trotzdem, und er wird jede Nacht neu versucht. *Endgültig löschen* (nur Vorstand, Vor- und Nachnamen eintippen) entfernt das Mitglied mit Unterlagen und ihren Dateien, Zustimmungen, Kontakten, Anmeldungen und Links; das Nachrichtenprotokoll behält die Zeile, zeigt aber „(gelöschte Person)“, Funktionsadressen des Mailservers lassen die Person weg (ein Postfach bleibt gesperrt, bis du es unter *Mail* löschst), vorbereitete, nicht abgeholte Exporte werden gelöscht, und Foto-Markierungen auf der Homepage werden zur unbekannten Person (das Foto bleibt offline, bis die Markierung entfernt ist). Beitragsläufe behalten ihre Zeilen und SEPA-Datei, als Buchhaltung, bis die eigene Aufbewahrungsfrist des Laufs vorbei ist (dieselbe Zahl Jahre, ab dem Ende des Jahres, in dem sein Zeitraum endete); dann ersetzt die nächtliche Arbeit Name, IBAN, Mandatsreferenz, Anschrift und Verwendungszweck der gelöschten Person durch „(gelöschte Person)“, Beträge und Summen bleiben. Löschen vor Ablauf der Frist geht nach einer Warnung. Abgelehnt wird es, solange das Mitglied in einem Entwurf eines Beitragslaufs steht, für eine Familie zahlt oder (bei früheren Mitgliedern) ein Beitragszeitraum seiner Mitgliedschaft noch keinen abgeschlossenen Lauf hat, damit keine Beiträge verloren gehen. Die Seite eines archivierten Mitglieds lesen Vorstand, Mitgliederverwaltung und Kasse; die Rolle Nachrichten kann sie nicht öffnen. Sicherungen enthalten die Person noch, bis sie ablaufen (14 Tage und 12 Monate); zum Git-Repository siehe *Sicherungen*. **Eine ältere Sicherung zurückspielen bringt gelöschte Personen zurück**: danach erneut endgültig löschen.

### Familien

Eine Familie fasst Mitglieder zusammen, z. B. für einen Familienbeitrag; jede Person bleibt eigenes Mitglied. Unter *Familien* › *Neue Familie* die Mitglieder hinzufügen (Suche beim Tippen) und markieren, wer zahlt, oder *Noch niemand zahlt*. Ein Mitglied aus einer anderen Familie wechselt in diese; hat es dort gezahlt, hat jene Familie keinen Zahler mehr, bis du einen wählst. Wer aus der Familie entfernt wird, bleibt im Verein; auch wenn die Familie gelöscht wird.

### Struktur

Bereiche und Gruppen sind optional: beides, nur Gruppen, nur Bereiche oder keines. Unter *Struktur* legst du sie an, benennst sie um, verschiebst und löschst sie. Ein Bereich, der jemals Mitglieder hatte, lässt sich nicht löschen (stattdessen umbenennen); eine Gruppe schon, ihre Mitglieder bleiben im Verein.

**Ansprechpartner:** Der Verein, jeder Bereich und jede Gruppe haben einen Ansprechpartner und eine Vertretung. Was eine Ebene leer lässt, kommt von der Ebene darüber, angezeigt als „(vom Bereich)“ oder „(vom Verein)“. *Bearbeiten* wählt ein Mitglied durch Tippen des Namens; *Von oben übernehmen* leert es wieder, dann gilt die Person von oben (kursiv, mit Herkunft). Ansprechpartner und Vertretung sind zwei verschiedene Personen.

## Beiträge und SEPA

*Beiträge* erscheint, wenn das Modul an ist (Einstellungen › Module).

### Einstellungen

- **Zeiträume:** Monat, Quartal, Halbjahr oder Jahr, und der Monat, in dem das Beitragsjahr beginnt. Eingezogen wird nach einem Zeitraum, wenn Ein- und Austritte feststehen.
- **Kündigungsfrist:** Wochen vor dem Ende eines Zeitraums. Am Mitglied füllt *Austrittsdatum aus der Kündigung berechnen* das Feld *Mitglied bis*: das Ende des Zeitraums, wenn die Kündigung rechtzeitig kam, sonst das Ende des nächsten.
- **Eintritt oder Austritt im Zeitraum:** je Monat zahlen (angefangener Monat voll) oder den ganzen Zeitraum.
- **Beitrag bei ruhender Mitgliedschaft:** wie viel Prozent ein Monat kostet, in dem die Mitgliedschaft durchgehend ruht (Vorgabe 0, also nichts). Wird der ganze Zeitraum berechnet, muss sie den ganzen Zeitraum ruhen. In einer Familie ruht ein Monat nur, wenn er für alle ruht. Aufnahmegebühren ändern sich nicht. Ein geänderter Anteil gilt wie geänderte Beitragssätze auch für Nachläufe früherer Zeiträume.
- **Familienbeitrag höchstens so hoch wie die Einzelbeiträge:** standardmäßig aus; siehe *Familienbeiträge* unten.
- **Währung und Zahlung:** die Währung des Vereins (Euro, Schweizer Franken, Pfund, US-Dollar oder jeder andere ISO-4217-Code), ob Beiträge per **SEPA-Lastschrift** eingezogen werden (nur in Euro; abschaltbar) und wie viele Tage Zahlungsaufforderungen bis zur Zahlung geben. Siehe *Währungen und Zahlungsaufforderungen* unten.
- **Gläubiger** (mit Lastschrift) oder **Konto des Vereins** (ohne): Name, IBAN, BIC und Anschrift des Vereins, mit Lastschrift auch die Gläubiger-ID (von der Deutschen Bundesbank) und der Verwendungszweck. Ohne IBAN (etwa ein US-Konto) das Konto als Text eintragen; es steht auf den Zahlungsaufforderungen.

### Beitragssätze

Ein Satz ist ein Betrag je Zeitraum ab einem Datum; ein neuerer Satz derselben Art gilt ab seinem Tag, ältere bleiben in der Liste. Der **Grundbeitrag** gilt für jedes Mitglied; **Bereichsbeiträge** kommen für Mitglieder des Bereichs dazu. **Kategorien** ermäßigen: mit Altersspanne (z. B. Kinder 0–17) nach dem Alter am ersten Tag des Zeitraums, sonst am Mitglied gewählt. Ein **Familienbeitrag** ersetzt die Einzelbeiträge der Familienmitglieder, und alles, was eine Familie schuldet, wird bei ihrem Zahler eingezogen. Am Mitglied setzt *Beiträge* die Kategorie von Hand, macht es beitragsfrei (Ehrenmitglieder) und wählt, **wie es zahlt**: *SEPA-Lastschrift* (nur wenn der Verein per Lastschrift einzieht), *Überweisung* oder *bar*. Überweiser und Barzahler stehen nie in der SEPA-Datei; sie bekommen beim Abschließen des Laufs eine Zahlungsaufforderung (eine unter *Offene Posten* erfasste Barzahlung bekommt eine Quittung). In einer Familie zählt die Wahl des Zahlers: Bei den anderen Mitgliedern ist die Auswahl gesperrt, mit einem Link zum Zahler.

### Familienbeiträge

Ein Familienbeitrag (für den Grundbeitrag oder einen Bereich) ersetzt dort die Einzelbeiträge der Familienmitglieder, für jeden Monat, in dem mindestens eines von ihnen dazugehört. Es kann vorkommen, dass er mehr kostet, als die Mitglieder einzeln zahlen würden, etwa bei einer Familie mit nur einem Mitglied, mit einem ermäßigten Kind oder wenn nur ein Mitglied in einem Bereich ist. Ein **Entwurf zeigt jede solche Familie** („Familienbeitrag 120,00 € > einzeln 95,00 €“) und oben einen Hinweis mit *Familienbeiträge auf die Summe der Einzelbeiträge deckeln*. Die Schaltfläche fragt einmal in der Seite nach, schaltet dann die Einstellung **Familienbeitrag höchstens so hoch wie die Einzelbeiträge** ein (unter *Einstellungen* › *Zeiträume und Kündigung*, dort lässt sie sich wieder ausschalten) und berechnet den Entwurf neu.

Mit der Einstellung zahlt eine Familie den niedrigeren Betrag, getrennt verglichen für den Grundbeitrag und jeden Bereich. Die Summe der Einzelbeiträge ist, was jedes Mitglied dort allein zahlen würde: sein eigener Satz (zuerst die Kategorie, sonst der Standardsatz) für seine eigenen Monate, anteilig wie jeder Einzelbeitrag. Ob der Familienbeitrag höher ist, wird an den genauen Beträgen entschieden; ein Cent Unterschied durch Runden ist kein Grund zu deckeln. Beitragsfreie Mitglieder gehören gar nicht zum Familienbeitrag; Aufnahmegebühren sind nicht betroffen. Gibt es beim Grundbeitrag oder in einem Bereich keinen Einzelsatz, gibt es nichts zu vergleichen, und der Familienbeitrag bleibt dort. Würden die Mitglieder einzeln nichts zahlen (etwa alle in einer freien Kategorie), zahlt die gedeckelte Familie dort nichts: Der Entwurf sagt, wie viele Familienbeiträge auf nichts gedeckelt wurden. Ein gedeckelter Familienbeitrag steht so im Lauf, in Zahlungsaufforderungen und Vorabankündigungen („Familienbeitrag, 6 Monate, gedeckelt auf die Summe der Einzelbeiträge“), damit der Zahler den Betrag versteht. Ein Familienbeitrag, den die Deckelung gegenüber dem vorigen Zeitraum ändert (erster gedeckelter Lauf, anderer gedeckelter Betrag oder nicht mehr gedeckelt), zählt als geänderte Lastschrift: Der Zahler bekommt eine Vorabankündigung. Ein Nachlauf behandelt einen Familienbeitrag, den der abgeschlossene Lauf des Zeitraums gedeckelt hat, als erledigt und berechnet nur, was die Einzelbeiträge seitdem gewachsen sind (neues Mitglied), auch wenn die Deckelung inzwischen aus ist. Die Einstellung gilt für Entwürfe, die danach berechnet werden; abgeschlossene Läufe behalten ihre Beträge. Ein Entwurf, der mit der anderen Einstellung berechnet wurde, sagt es: *Neu berechnen*.

### Aufnahmegebühren

Ein Satz der Art *Aufnahmegebühr* wird einmal berechnet: der Grundbetrag des Vereins beim Eintritt in den Verein, der Betrag eines Bereichs beim Eintritt in diesen Bereich, jeweils optional je Kategorie (nach dem Alter am Eintrittstag). Unter *Einstellungen* › *Aufnahmegebühren* wählen, ab welchem Eintrittstag sie berechnet werden; frühere Eintritte wurden vor Vereinsheim abgerechnet, leer heißt: keine Aufnahmegebühren. Sie kommen in den nächsten Beitragslauf des Zahlers (oder werden bar bezahlt) und stehen bis dahin auf der Seite der Beitragsläufe. Wer wieder eintritt, schuldet sie wieder; die Rückkehr in einen Bereich innerhalb derselben Mitgliedschaft nicht, auch wenn die Bereichszeiten später korrigiert oder neu eingetragen werden. Am Mitglied lässt *Erlassen* sie ganz oder teilweise erlassen, immer mit Grund; *Erlass zurücknehmen* macht das rückgängig. Eine berechnete Aufnahmegebühr lässt sich nicht mehr erlassen; wird ihr Lauf storniert, ist sie wieder fällig. Beim Abschließen eines Laufs gelten seine Aufnahmegebühren als abgerechnet: die in der SEPA-Datei und die aller, die eine Zahlungsaufforderung bekommen (Überweiser, Barzahler und Zahler, die die Lastschrift nicht erreicht, denn die Aufforderung verlangt von ihnen den ganzen Betrag). Nur bei einer Familie ohne Zahler bleiben sie offen. Wird ein Eintrittsdatum korrigiert, wandert der Erlass mit.

### Ein Beitragslauf

1. *Beitragsläufe* › einen Tag im Zeitraum wählen › *Entwurf erstellen*. Noch wird nichts eingezogen. Unter *Einstellungen* › *Beitragsläufe* wählst du: **von Hand** (Vorgabe einer neuen Einrichtung: von selbst entsteht nichts) oder **automatisch als Entwurf erstellen**, ab dem Zeitraum, der an einem Tag deiner Wahl beginnt (vorgeschlagen ist der Beginn des laufenden Zeitraums; frühere Zeiträume wurden vor Vereinsheim abgerechnet und bekommen nie einen automatischen Entwurf). Dann **erstellt Vereinsheim in der Nacht nach dem Ende eines Zeitraums den Entwurf selbst** (wenn es für den Zeitraum noch keinen Lauf gibt und jemand etwas schuldet), markiert mit *automatisch erstellt*, mit einem Hinweis oben bei den Beitragsläufen und einer Zahl an *Beiträge* im Menü; *Später* blendet den Hinweis bis morgen aus. Ein gelöschter Entwurf wird nicht noch einmal erstellt.
2. Die Liste prüfen: wer zahlt wie viel für wen. Zahler ohne vollständiges SEPA-Mandat (IBAN, Mandatsreferenz, Datum) sind markiert; Daten ergänzen und *Neu berechnen*, oder anders kassieren.
3. Einzugsdatum wählen (ein Bankgeschäftstag, mindestens zwei Geschäftstage voraus; passt es nicht, wird der erste mögliche Tag eingesetzt), dazu den Tag, bis zu dem Zahlungsaufforderungen um Zahlung bitten, und *Abschließen und SEPA-Datei schreiben*. Ohne Lastschrift (oder wenn niemand im Lauf per Lastschrift zahlt) heißt es *Abschließen (Zahlungsaufforderungen, keine SEPA-Datei)*, ohne Einzugsdatum. Haben sich Mitglieder, Sätze oder Bankdaten seit dem Berechnen geändert, bittet Vereinsheim, erst neu zu berechnen. *SEPA-Datei herunterladen* und im Online-Banking des Vereins hochladen (SEPA-Lastschrift, Datei-Upload). Der Verein kann Läufe erst auf eine Freigabe oder eine Karenzzeit warten lassen (*Einstellungen › Freigabe*).

**Gut zu wissen:** ein Hauptlauf je Zeitraum; für einen noch laufenden Zeitraum nur nach Rückfrage. Wer nach dem Hauptlauf eintritt, kommt in einen *Nachlauf* desselben Zeitraums (nur was noch nicht eingezogen ist). Wird danach eine Familie angelegt oder aufgelöst, zahlt für diesen Zeitraum niemand doppelt: Wessen Beitrag ein abgeschlossener Lauf schon enthält, der wird nicht noch einmal belastet, die neue Aufteilung gilt ab dem nächsten Zeitraum. Hatte eine Familie im Lauf keinen Zahler, den Zahler eintragen und einen Nachlauf machen: Er fordert den Beitrag an, die alte Forderung gilt als übertragen. Ein abgeschlossener Lauf wird nie gelöscht: Lehnt die Bank die Datei ab, *Lauf stornieren* mit Grund, korrigieren und den Zeitraum neu machen; der stornierte Lauf bleibt zur Nachweisführung, seine Datei lässt sich nicht mehr herunterladen. Wurde die Datei schon heruntergeladen, lässt sich Vereinsheim bestätigen, dass die Bank sie nicht einzieht (nie hochgeladen, abgelehnt oder der Auftrag im Online-Banking gelöscht): Sonst zöge der nächste Lauf ein zweites Mal ein. Der nächste Entwurf des Zeitraums erinnert daran. Zahler, bei denen keine Lastschrift geht, bleiben im Lauf, markiert mit dem Grund (kein Mandat, Mandat 36 Monate nicht genutzt, IBAN außerhalb des EWR ohne Adresse und BIC, Familie ohne Zahler); Überweiser und Barzahler stehen getrennt. Die Liste der Läufe zeigt die Summe jedes Laufs und bei Barzahlern, wie viel davon bar und wie viel per Lastschrift ist. *Lauf stornieren* fragt den Grund direkt unter dem Knopf ab. Die SEPA-Datei enthält IBANs: Sie wird verschlüsselt gespeichert (außer das ist unter *Einstellungen › Sicherung* ausgeschaltet), und jeder Download steht im Prüfprotokoll.

### Währungen und Zahlungsaufforderungen

**Eine Währung je Verein**, unter *Beiträge › Einstellungen* (nur der Vorstand). Sie lässt sich ändern, bis der erste Beitragslauf abgeschlossen ist; Beträge behalten ihren Wert (60,00 bleibt 60,00, in Yen wird daraus 60), Entwürfe werden neu berechnet. Danach steht sie fest, weil die Beträge der abgeschlossenen Läufe in ihr sind. Beträge erscheinen in Währung und Sprache (`12,50 €`, `€12.50`); den Schweizer Franken schreibt Vereinsheim in jeder Sprache schweizerisch (`CHF 1'234.50`); Währungen ohne Cent (Yen) oder mit drei Stellen (Dinar) werden in ihren eigenen Einheiten gezählt.

**SEPA-Lastschrift nur in Euro**, und nur wenn eingeschaltet. Ohne sie gibt es kein Mandat am Mitglied, keine SEPA-Frage bei der Anmeldung (die Person stimmt der Zahlung per Überweisung nach Zahlungsaufforderung zu und kann eine IBAN aus jedem Land oder andere Kontoangaben nennen), keine Gläubiger-ID und keine SEPA-Datei: Alle zahlen per Überweisung oder bar. Kontoangaben, die keine IBAN sind, werden wie IBANs verschlüsselt gespeichert und maskiert gezeigt (`•••• 6789`); *IBAN zeigen* zeigt sie ganz (steht im Prüfprotokoll).

**Forderungen als Datei:** Jeder Beitragslauf (auch ein Entwurf) lässt sich als Excel (XLSX) oder CSV herunterladen: Zahler, Mitgliedsnummer, E-Mail, für wen, Betrag, Währung, Zahlungsweise, Referenz und Zahlungsziel. Texte, die eine Tabellenkalkulation als Formel ausführen würde, werden entschärft.

**Zahlungsaufforderungen** bekommen alle in einem abgeschlossenen Lauf, die nicht in der SEPA-Datei stehen: Überweiser, Barzahler und alle, die die Lastschrift nicht erreicht. Jede zeigt wofür, den Betrag, das Konto des Vereins, eine **Referenz** (eine RF-Gläubigerreferenz, für denselben Posten immer gleich, damit sich die Zahlung zuordnen lässt) und das Zahlungsziel, mit einem QR-Code, den Banking-Apps lesen:

- **Euro:** der EPC-QR-Code („GiroCode“); die App füllt die Überweisung aus;
- **Schweizer Franken, oder Euro von einem Schweizer oder Liechtensteiner Konto:** die Schweizer QR-Rechnung mit Empfangsschein und Zahlteil unten auf der Seite (braucht die vollständige Anschrift des Vereins; mit einer QR-IBAN ist die Referenz eine 27-stellige QR-Referenz, die mit der Kunden-ID der Bank beginnt, einzutragen unter *Beiträge › Einstellungen*);
- **andere Währungen:** kein QR-Code (es gibt keinen gängigen); die Aufforderung sagt das.

*Alle als PDF* erstellt im Hintergrund eine Seite je Zahler zum Drucken (eine Zeile zeigt den Fortschritt), danach holt *PDF speichern* sie einmal ab; jeder Zahler hat in der Liste auch sein eigenes PDF. *Per E-Mail oder WhatsApp senden* zeigt, wer sie bekommt (der Zahler und Kontakte, die Vereinsnachrichten erhalten), wer nicht erreichbar ist (dessen PDF drucken) und wer schon eine bekommen hat. Die E-Mails gehen wie Nachrichten im Hintergrund hinaus (Modul *Nachrichten* mit Mailserver und das Recht, Nachrichten zu senden), jede mit eigenem Betrag, eigener Referenz, dem PDF und dem QR-Code als Bild. Der erste Knopf jedes Wegs geht nur an die, die noch keine haben: Wer auf einem der Wege schon eine bekommen hat oder auf der Liste dafür steht, wird ausgelassen; der Knopf *Erneut* fragt vorher. Wer bezahlt hat, wird nicht aufgefordert, eine Teilzahlung wird abgezogen, und archivierte Mitglieder bekommen keine Nachrichten (deren PDF drucken). Wird der Lauf storniert, bleiben noch nicht gesendete Aufforderungen ungesendet. Sie gelten als Pflichtmitteilung: Wer Informationen abbestellt hat, bekommt sie trotzdem.

**Per WhatsApp** ist die Zahlungsaufforderung ein Text: Betrag, Zahlungsfrist, Vereinskonto und Referenz (bei Barzahlern ohne Konto), ohne PDF und QR-Code. Sie erreicht nur, wer WhatsApp-Nachrichten zugestimmt hat und eine Handynummer hat. Ohne Vereinsnummer legt *WhatsApp vorbereiten* eine Liste unter *Nachrichten* an: *WhatsApp öffnen* öffnet den Chat mit dem eigenen Text dieser Person, du sendest ihn und hakst ab. Wer inzwischen zahlt oder die Zustimmung widerruft oder wessen Lauf storniert wird, wird nicht mehr angeboten. Soll der Rest stattdessen per E-Mail gehen, zuerst die Nachricht löschen; ihre Haken gehen mit, die E-Mail geht dann also auch an die, die sie schon per WhatsApp haben. Öffnen, senden und abhaken kann nur, wer die Beiträge sehen und Nachrichten senden darf (Vorstand, oder Kasse und Rolle Nachrichten zusammen); die Rolle Nachrichten allein sieht die Liste ohne Beträge. Mit Vereinsnummer sendet der Server sie selbst; mit einer Vorlage kommt der Text in einer Zeile an, und einer, der für Meta zu lang ist, gilt als fehlgeschlagen (drucken). Stellst du inzwischen auf das eigene Handy um, macht *Weiter senden* aus dem Rest eine Liste.

### Zahlungen und Rücklastschriften

Jede Forderung eines abgeschlossenen Beitragslaufs (was ein Zahler darin schuldet) hat einen **Zahlungsstand**, zu sehen unter *Beiträge › Offene Posten*, auf der Seite des Mitglieds (*Beitragskonto*) und im Export:

- **erwartet:** eine SEPA-Lastschrift ist unterwegs. Einige TARGET-Geschäftstage nach dem Einzugsdatum (*Beiträge › Einstellungen › Zahlungen und Rücklastschriften*, Vorgabe 5) gilt sie von selbst als **bezahlt**, außer vorher wurde eine Rücklastschrift erfasst;
- **offen**, **teilweise bezahlt**, **bezahlt**, **Guthaben** (mehr erhalten als geschuldet), **zurückgegangen** (die Lastschrift kam zurück), **ausgebucht**, **übernommen** (in einen späteren Lauf, siehe unten). **Überfällig:** offen und nach dem Zahlungsziel (eine zurückgegangene Lastschrift sofort).

Ein Klick auf eine Forderung zeigt ihren Verlauf (Datum, Art, Betrag, wer, Vermerk) und erlaubt, von Hand zu erfassen:

- **Zahlung erfassen:** eine Überweisung, **bar** (mit nummerierter **Quittung** als PDF in der Sprache des Zahlers), eine Lastschrift, eine **Korrektur** (nach oben oder unten) oder eine **Erstattung** (zurückgezahltes Geld). Zurück geht Geld nur aus dem, was eingegangen ist: Eine Erstattung oder Korrektur bringt den Eingang nie unter null. Mehr als geschuldet ergibt ein Guthaben, weniger lässt sie teilweise bezahlt; *Guthaben umbuchen* legt ein Guthaben auf eine andere offene Forderung desselben Zahlers, und **der nächste Beitragslauf verrechnet ein Guthaben von selbst** (Lastschrift oder Aufforderung werden niedriger).
- **Rücklastschrift erfassen** mit dem SEPA-Rückgabegrund (AM04 Konto nicht gedeckt, MD06 Rückgabe auf Wunsch des Zahlers, AC04 Konto aufgelöst …). Die Forderung ist wieder offen. Eine **Rücklastschriftgebühr** (die Gebühr der Bank aus den Einstellungen oder aus dem Auszug, höchstens 100,00, dazu eine optionale zusätzliche Gebühr, **nur echte Kosten**) wird nur dann eine weitere Forderung, wenn der Zahler die Rückgabe verursacht hat (vorgegeben AM04, AC04 und AC06; MS02 und AC01 nicht, denn ein Widerspruch oder eine falsche Kontonummer liegt oft nicht beim Zahler; die Liste ist einstellbar) **und** sein unterschriebenes Mandat den Satz zu Rücklastschriftgebühren enthielt: Eine Anmeldung, deren Mandat den Satz zeigte, setzt das am Mitglied; bei von Hand angelegten oder importierten Mitgliedern unter *Beiträge* am Mitglied anhaken, wenn ihr Mandat ihn enthält. Die Gebühr kommt mit dem **nächsten Beitragslauf** des Zahlers oder wird **sofort angefordert** per Zahlungsaufforderung (ein eigener Lauf *Weitere Forderungen vom …* unter *Beitragsläufe*), wie die Einstellungen sagen; je Rücklastschrift lässt sich auch *berechnen* oder *nicht berechnen* wählen. Nach MD06, AC04, MS02, MD01 und ähnlichen Gründen wird der Zahler auf diesem Mandat nicht mehr eingezogen, bis ein **neues Mandat** eingetragen ist (*Neues Mandat unterschrieben* am Mitglied, siehe *Mandatsänderungen*): Sein nächster Lauf fordert per Zahlungsaufforderung. Eine geänderte Referenz oder IBAN desselben Mandats hebt den Stopp nicht auf.
- **Ausbuchen** mit Grund; dann zählt es nicht mehr als offen.
- **Stornieren** bucht eine **Gegenbuchung** (der Verlauf behält beide, nichts wird gelöscht): Eine Quittung zeigt dann *storniert*, ihre Nummer wird nie wieder vergeben; eine Buchung aus einem Kontoauszug bleibt einmal gebucht, ein erneutes Einlesen bucht also nichts. Das Storno einer Rücklastschrift storniert auch den mit ihr gebuchten Einzug. Nicht möglich bei Lastschriften, die als eingezogen gelten (stattdessen Rücklastschrift erfassen), bei Übernahmen und verrechneten Guthaben (den späteren Lauf stornieren) und bei einer Rücklastschrift, deren Gebühr ein Lauf schon berechnet hat.

**Kontoauszug:** Unter *Beiträge › Kontoauszug* eine Datei aus dem Online-Banking wählen: **CAMT** (camt.053 Auszug oder camt.054 Avis, XML, Versionen 02 bis 13), eine **ZIP-Datei** mit solchen Dateien (höchstens 400, entpackt 50 MB) oder **MT940**. Sie wird im Hintergrund gelesen; danach zeigt jede Buchung die Forderung, zu der sie gehört. **Sichere Treffer sind angehakt:** die Referenz der Zahlungsaufforderung (RF- oder QR-Referenz, strukturiert oder im Text, auch mit angehängtem Text), die Ende-zu-Ende-ID einer zurückgegangenen oder einzeln gebuchten Lastschrift und der Einzug einer ganzen SEPA-Datei, **wenn sein Betrag den noch erwarteten Lastschriften des Laufs entspricht** (sonst wird der Unterschied gezeigt, und die Lastschriften werden einzeln gebucht). **Vorschläge** (Name und Betrag, Mandat und Betrag, Summe des Laufs nahe seinem Datum) und Buchungen ohne Forderung bleiben bei dir: die Forderung über den Namen suchen oder eine Überweisung auf mehrere Forderungen desselben Zahlers **aufteilen** (die Teile müssen zusammen den Betrag ergeben). Eine Rücklastschrift, deren Bankgebühr über der in den Einstellungen liegt, ist nicht angehakt. *Buchen* schreibt die Einträge; vorher passiert nichts. Jede Buchung der Bank wird **nur einmal** gebucht, auch wenn derselbe Auszug noch einmal eingelesen wird (bei MT940 erkennt sie ihr Inhalt: zwei gleiche Buchungen an einem Tag erscheinen als *zweimal in der Datei*); Beträge in einer anderen Währung werden gezeigt, aber nicht gebucht; Geld, das der Verein ausgezahlt hat, geht nicht auf Forderungen. Eine Datei, die sich nicht sicher lesen lässt (ein Betrag mit mehr Nachkommastellen als die Währung, eine Dokumenttyp-Deklaration, viel zu viele Elemente), wird ganz abgelehnt. Die Datei selbst wird nach dem Lesen gelöscht; die Vorschau bleibt 30 Tage. In der Demo liefert *Beispiel-Auszug* eine erfundene Datei, die zum Demoverein passt.

**Zahlungserinnerungen:** Offene Forderungen anhaken (oder *Fällige wählen*: länger überfällig als die Tage in den Einstellungen), **Stufe 1 oder 2** (Stufe 2 erst, nachdem Stufe 1 hinausging), das Zahlungsziel und den Weg wählen: **per E-Mail** (im Hintergrund wie eine Nachricht, als Vereinspflicht, jede mit eigenem Betrag, eigener Referenz und PDF; braucht das Modul *Nachrichten* und das Recht, Nachrichten zu senden), **per WhatsApp** (als Text wie die Zahlungsaufforderung, mit demselben Modul und denselben Rechten) oder **zum Drucken** (ein PDF, einmal abholbar). Eine Erinnerung verlangt, was noch offen ist; sie zählt, sobald sie hinausging (Nachricht gesendet, vom eigenen Handy: abgehakt; PDF abgeholt), und eine wartende Nachricht entfällt, wenn die Forderung inzwischen bezahlt ist. Solange eine Erinnerung auf den Versand wartet, entsteht keine zweite derselben Stufe; für ein anderes Zahlungsziel zuerst die Nachricht löschen. Ein Haken lässt sich zurücknehmen, bis die Forderung erledigt ist oder eine weitere Erinnerung folgte. Eine Mahngebühr gibt es nicht. Ein einzelnes Erinnerungs-PDF gibt es in der Ansicht der Forderung. Der Export der offenen Posten (Excel oder CSV) entsteht im Hintergrund und ist einmal abholbar.

**Übernehmen** (*Einstellungen*, Vorgabe aus): Der nächste Beitragslauf nimmt je Zahler auch die offenen Beträge früherer Läufe mit; beim Abschließen gelten die früheren Forderungen als *übernommen*, geschuldet ist dann die neue. Ändern offene Beträge, ein Guthaben oder eine weitere Forderung eine Lastschrift, bekommt der Zahler beim Abschließen eine **Vorabankündigung** per E-Mail (Tag, Betrag, Mandat, was er enthält; Vereinspflicht), und *Vorabankündigungen als PDF* am Lauf liefert die Briefe für alle ohne E-Mail. SEPA verlangt sie rechtzeitig vor dem Einzugsdatum (meist 14 Tage, wenn nichts anderes vereinbart ist): das Einzugsdatum danach wählen. Wird der spätere Lauf storniert, sind die früheren Forderungen wieder offen.

**Gut zu wissen:** Ein Lauf, auf dessen Forderungen Geld gebucht ist (oder die übernommen wurden), lässt sich nicht stornieren; erst die Einträge stornieren. Gelten Lastschriften des Laufs schon als eingezogen, fragt *Lauf stornieren* noch einmal nach und storniert ihren Einzug. Ein Mitglied mit nicht erledigten Forderungen (offen, ein Guthaben) oder einer wartenden weiteren Forderung lässt sich nicht endgültig löschen; ebenso nicht, solange eine Lastschrift noch nicht bestätigt ist (die Meldung nennt den Tag, ab dem sie als eingezogen gilt). Zahlungen gelöschter Mitglieder behalten ihre Beträge; der Name aus dem Kontoauszug, der Vermerk und die Vermerke weiterer Forderungen gehen, wenn die Beitragsläufe nach ihrer Aufbewahrungsfrist anonymisiert werden, Vorschauzeilen von Auszügen, die sie nennen, sofort. Das Prüfprotokoll vermerkt, wer was erfasst hat, nie Beträge oder Namen.

### Mandatsänderungen

Ändern sich IBAN oder Mandatsreferenz eines Mitglieds mit Mandat oder wird ein späterer Tag der Unterschrift eingetragen, fragt die Mitgliedsseite, **was sich geändert hat**:

- **Gleiches Mandat, andere Angaben:** Das Mitglied hat ein anderes Konto (bei derselben oder einer anderen Bank) oder die Referenz wurde geändert; das unterschriebene Mandat gilt weiter. Die **nächste Lastschrift des Mitglieds teilt der Bank die Änderung mit** (SEPA-Änderungsangaben): die frühere Referenz, die frühere IBAN, wenn das neue Konto bei derselben Bank ist, sonst *SMNDA* (neues Konto, wie es die SEPA-Regeln seit November 2016 verlangen). Die Lastschrift bleibt *wiederkehrend* (RCUR). Mitgliedsseite und Entwurf des Laufs zeigen, welche Lastschriften solche Angaben tragen. Mehrere Änderungen vor der nächsten Lastschrift werden einmal mitgeteilt, gemessen an dem, was die Bank zuletzt gesehen hat; eine Rückänderung braucht keine Angaben.
- **Neues Mandat unterschrieben:** Das Mitglied hat ein neues Mandat unterschrieben. Eine **neue Referenz** (die das Mitglied noch nie hatte) und den **Tag der Unterschrift** eintragen. Ein neues Mandat ist keine Änderung: Es gehen keine Angaben an die Bank, offene entfallen, und nur es hebt einen Stopp nach einer Rücklastschrift auf. Steht noch der Tag der Unterschrift des alten Mandats da, fragt die Seite einmal, ob er stimmt. Wurde das alte Mandat am Mitglied vorher entfernt, zählt eine Referenz, die das Mitglied noch nie hatte, nur zusammen mit dem Tag der Unterschrift als neues Mandat, und zwar nicht vor der alten Unterschrift und nicht vor der Rücklastschrift, die den Zahler gestoppt hat; sonst ist es das alte Mandat mit anderer Referenz, und ein Stopp bleibt.

Eine Änderung der **Gläubiger-ID oder des Gläubigernamens** des Vereins (*Beiträge › Einstellungen*) wird der Bank mit der nächsten Lastschrift jedes Mandats mitgeteilt, das sie schon gesehen hat. Ändert sich in der Gläubiger-ID nur die Geschäftsbereichskennung (Stellen 5 bis 7, meist *ZZZ*), braucht es keine Angaben. Die Angaben gelten als übermittelt, sobald ein Lauf abgeschlossen ist; wird der Lauf storniert, trägt sie der nächste Lauf erneut, auch wenn inzwischen ein späterer Lauf ohne Angaben hinausging. Änderungen vor der ersten Lastschrift eines Mandats brauchen keine Angaben.

Eine Mandatsreferenz steht für **genau ein Mandat**: Eine, die ein anderes Mitglied hat oder hatte oder die zu einem ersetzten Mandat desselben Mitglieds gehört, wird abgelehnt.

**Was gespeichert bleibt:** Die frühere IBAN bleibt verschlüsselt am Mitglied, bis die Änderung mitgeteilt ist und das Mitglied danach zweimal ohne Änderung eingezogen wurde. Sie verschwindet sofort, wenn IBAN und Mandatsreferenz entfernt werden oder das Mitglied archiviert wird; wird das Mandat später doch wieder benutzt, nennt die nächste Lastschrift *SMNDA*. Die früheren Referenzen bleiben, damit ein Stopp nach einer Rücklastschrift weiter gilt.

## Anmeldungen

*Anmeldungen* erscheint, wenn das Modul an ist. **Neuer Anmeldelink:** eintragen, für wen er ist (nur für dich sichtbar), *Link erstellen*, kopieren und weitergeben, per E-Mail, Chat oder persönlich. Er funktioniert einmal, 30 Tage lang; die Person kann die Seite neu laden oder im selben Browser-Tab später weitermachen, ohne Eingaben zu verlieren. Die Person trägt ihre Daten ein (bei Kindern auch ein Elternteil), das Konto mit SEPA-Mandat (wenn der Verein Beiträge per Lastschrift einzieht; sonst stimmt sie der Zahlung per Überweisung zu und kann ihr Konto angeben) und beantwortet die Zustimmungstexte. Über die Seite kann niemand etwas lesen: Sie sendet nur.

**Eingegangene Anmeldungen:** öffnen, prüfen, Eintrittsdatum wählen und *Als Mitglied aufnehmen*: Das Mitglied entsteht mit Kontakten, Bankdaten, Mandat (erteilt am Tag der Anmeldung) und den Antworten zu den Texten. Ist die Person vielleicht schon Mitglied (gleicher Name und Geburtstag), sagt die Anmeldung das. Bei Kindern wird der Elternteil, der ausgefüllt hat, als derjenige festgehalten, der Zustimmungen und Mandat erteilt hat. Nach der Aufnahme behält die Anmeldung nur, was die Erklärungen belegt (Antworten, Mandat, Datum); wird das Mitglied gelöscht, verschwindet sie mit. *Anmeldung löschen* entfernt alles, was die Person eingegeben hat. Nicht angenommene Anmeldungen werden nach 90 Tagen gelöscht (änderbar unter *Einstellungen* auf derselben Seite), erledigte Links ebenso; unbenutzte Links lassen sich *zurückziehen* oder sofort löschen.

**Einstellungen:** wie lange Anmeldungen bleiben, und ob Bestätigungslinks den Mitgliedern ihre bisherigen Antworten zeigen (standardmäßig aus: die Seite begrüßt nur mit dem Vornamen). Der Server kann Letzteres mit `VH_CONSENT_PREFILL` festlegen.

**Bestätigung per E-Mail:** Ist *Anmeldungen bestätigen* eingeschaltet (*Nachrichten › Einstellungen*, siehe [Automatische E-Mails](#automatische-e-mails)), bekommt die Person eine E-Mail, wenn ihre Anmeldung eingeht, und eine zweite beim Aufnehmen, mit Mitgliedsnummer und Mandatsreferenz.

**Unterschrift und PDF:** Die Person unterschreibt auf dem Bildschirm (Finger, Stift oder Maus) und trägt den Namen der unterschreibenden Person ein: Erwachsene ihren eigenen (vorausgefüllt), bei Kindern ein Elternteil bzw. eine erziehungsberechtigte Person. Wer nicht zeichnen kann, tippt den Namen und bestätigt ihn; das PDF vermerkt das. Ist die unterschreibende Person nicht Kontoinhaber/in, wählt sie *Ich bin Kontoinhaber/in* ab, und die Kontoinhaberin bzw. der Kontoinhaber unterschreibt das Mandat im selben Formular (zweites Unterschriftsfeld). Das WhatsApp-Kästchen erscheint nur mit dem Modul Nachrichten; die Zustimmung gilt für die unterschreibende Person und deren Nummer (Erwachsene: eigene, Erziehungsberechtigte: aus dem Formular). Beim Aufnehmen legt Vereinsheim den Antrag als PDF unter *Unterlagen* am Mitglied ab, in der Sprache, in der die Person ihn ausgefüllt hat: die Erklärungen, das Mandat mit Name, Anschrift und Gläubiger-ID des Zahlungsempfängers, *wiederkehrende Zahlung*, Mandatsreferenz, Datum und Ort der Unterschrift, den WhatsApp-Text wie gezeigt mit der Nummer, die Antworten, die Unterschriften und wann (Zeitzone des Vereins) und über welchen persönlichen Link unterschrieben wurde. Die Anschrift des Vereins unter *Beiträge › Einstellungen* (Zahlungsempfänger) eintragen; sie steht im Mandat. Namen in einer Schrift, die die PDF-Schrift nicht hat (Chinesisch, Arabisch, Hebräisch, Emoji), stehen in Umschrift in [eckigen Klammern]; die Liste der Unterlagen markiert ein solches PDF, bitte mit den Daten des Mitglieds vergleichen. Der Mandatstext sagt, dass Bankgebühren für eine vom Mitglied verschuldete Rücklastschrift weiterberechnet werden (abschaltbar unter *Einstellungen* des Portals).

**Eine Unterschrift auf dem Bildschirm ist keine eigenhändige Unterschrift auf Papier** (keine Schriftform nach § 126 BGB). Ob die Bank auf dem Bildschirm unterschriebene Mandate annimmt, regelt die Inkassovereinbarung: bei der Bank nachfragen. Besteht sie auf Papier, das Mandat ausdrucken und unterschreiben lassen. Die Texte im PDF sind die Lesart eines Entwicklers, was ein solcher Nachweis enthalten sollte, keine Rechtsberatung.

## Kündigungen

Eine Kündigung stößt immer der Verein an: am Mitglied *Kündigung eintragen* (per Brief, E-Mail oder mündlich eingegangen, nicht in der Zukunft; ohne letzten Tag gilt der frühestmögliche nach der Frist – ohne Modul Beiträge das Monatsende; ein früherer letzter Tag als nach der Frist muss bestätigt werden) oder *Kündigungslink für das Mitglied*: Das Mitglied öffnet ihn, trägt den Namen der unterschreibenden Person ein (bei Kindern ein Elternteil bzw. eine erziehungsberechtigte Person), unterschreibt auf dem Bildschirm und sendet ab. Beides setzt Kündigungs- und Austrittstag, beendet die Bereichsmitgliedschaften am selben Tag und legt die Kündigung als PDF unter *Unterlagen* ab. Der Link gilt 30 Tage und einmal; er erlischt, sobald das Mitglied anders gekündigt wird, und das Mitgliedsformular zeigt einen offenen Link mit *Sperren*. Einen neuen Link mit dem Knopf kopieren; er wird nur einmal gezeigt.

**Vor Beginn:** Eine Kündigung, bevor die Mitgliedschaft begonnen hat, ist ein Rücktritt. Die Mitgliedschaft wird nie wirksam: keine Beiträge, keine Aufnahmegebühr, das Mitglied zählt nirgends mit (Status *Vor Beginn zurückgetreten*, eigener Filter in der Liste). Der Datensatz bleibt für die Unterlagen.

**Kündigung zurücknehmen:** Solange eine unterschriebene Kündigung vorliegt, sind Kündigungseingang und letzter Tag im Formular schreibgeschützt. *Kündigung zurücknehmen* leert sie (bzw. den Rücktritt), lässt die Bereichsmitgliedschaften, die mit ihr endeten, weiterlaufen und markiert das Dokument als zurückgenommen. Ist der letzte Tag vorbei, stattdessen *Wieder eintreten* nehmen.

**Bestätigung per E-Mail:** Ist *Kündigungen bestätigen* eingeschaltet ([Automatische E-Mails](#automatische-e-mails)), bekommt das Mitglied sofort eine E-Mail mit Eingangstag und letztem Tag, auch bei einer Kündigung über den Link. Beim Eintragen steht dort, an wen sie geht; das Häkchen lässt sich wegnehmen.

## Zustimmungen

**Texte:** Datenschutzinformation, Vereinsregeln, Fotos und was Mitglieder sonst zustimmen oder zur Kenntnis nehmen, jeweils auf Englisch und Deutsch, auf Wunsch mit Überschriften, Fettem, Listen, Links und Tabellen. *Pflicht*-Texte sind Voraussetzung für die Aufnahme. Ein geänderter Wortlaut wird als **neue Fassung** veröffentlicht; alte Fassungen bleiben als Nachweis, wem was zugestimmt wurde (*Fassungen*), und für die neue gelten alle als offen. Nur ein Tippfehler oder eine bessere Formulierung? *Nur eine Korrektur* ankreuzen: Die gegebenen Antworten bleiben gültig. Ein Text, der nicht mehr gebraucht wird, wird *nicht mehr gefragt* (die Antworten bleiben; *Wieder fragen* holt ihn zurück). Am Mitglied bleibt jede je gegebene Antwort mit ihrer Fassung erhalten.

**Offene Antworten:** welche heutigen Mitglieder die aktuellen Fassungen noch nicht beantwortet oder abgelehnt haben. Mitglieder wählen und *Per E-Mail fragen* (mit eingerichtetem Mailserver): Jedes bekommt seinen persönlichen Link (60 Tage), um am Handy zu antworten, bei Minderjährigen eine erziehungsberechtigte Person. Oder *Bestätigungslinks erstellen* und selbst weitergeben, etwa per WhatsApp. Ein neuer Link beendet den früheren. Neue Fassungen fragt Vereinsheim auf Wunsch von selbst ab ([Automatische E-Mails](#automatische-e-mails)). Mitglieder ohne E-Mail fragt der Übungsleiter beim Training ([Fehlende Zustimmungen in der Liste](#fehlende-zustimmungen-in-der-liste)), oder die Antwort wird am Mitglied eingetragen (*Auf Papier erhalten*, mit Namen, wer sie aufgenommen hat).

**Gut zu wissen:** Für die Mitgliederverwaltung selbst ist meist keine Einwilligung nötig (Vertragszweck), wohl aber die Information; Einwilligungen sind vor allem für Fotos und Veröffentlichungen wichtig. Keine Rechtsberatung.

## Nachrichten

*Nachrichten* erscheint, wenn das Modul eingeschaltet ist. Es sendet E-Mails und WhatsApp-Nachrichten an Mitglieder und an ihre Kontakte, die Vereinsnachrichten bekommen (Eltern von Kindern; *Bekommt Vereinsnachrichten* am Kontakt).

### Eine Nachricht schreiben

1. *Neue Nachricht* › wählen, an wen: **Gruppen** oder **Bereiche** (Suche beim Tippen, mehrere möglich), **ausgewählte Mitglieder** oder den **ganzen Verein**. Gruppen, Bereiche und der Verein meinen die heutigen Mitglieder; namentlich ausgewählte Mitglieder bekommen sie unabhängig vom Status. *Auch an Kontakte* abwählen, um die Eltern wegzulassen.
2. Den **Weg** wählen: *Nur E-Mail*, *Nur WhatsApp*, *E-Mail und WhatsApp* (beides an jeden) oder *WhatsApp, sonst E-Mail* (WhatsApp, wo es die Person erreicht, E-Mail für die anderen).
3. Die **Art** wählen: *Information* (Neuigkeiten, Training fällt aus …) oder *Vereinspflicht* (Beiträge, Einladungen zur Mitgliederversammlung, alles, was Mitglieder bekommen müssen). Mitglieder und Kontakte, die Informationen abbestellt haben, bekommen keine Informationen; Pflichtmitteilungen erreichen alle. *Vereinspflicht* nur wählen, wenn es wirklich eine ist.
4. Betreff und Text schreiben; *Text*, *Visuell* und *Vorschau* wechseln zwischen Tippen, Gestalten mit Knöpfen und dem fertigen Aussehen. Möglich sind Überschriften, Fettes, Listen, Links und Tabellen. *Bilder oder PDF hinzufügen* setzt Bilder in den Text, an die Stelle des Cursors, und hängt PDFs an (höchstens 10 Dateien, zusammen 6,5 MB; Bilder werden verkleinert). E-Mails zeigen das alles, mit einer einfachen Fassung für Programme ohne Gestaltung; die Bilder stecken in der E-Mail, nichts wird von anderswo geladen. Über WhatsApp geht nur der Text, mit Fett und Kursiv. Ein Text für alle, es wird nichts übersetzt; E-Mails bekommen eine kurze Fußzeile in der Sprache des Empfängers (die Sprache des Mitglieds, sonst deine), warum sie die Nachricht bekommen, und Informations-E-Mails einen persönlichen Abmeldelink. Betreff und Namen sind je eine Zeile (keine Zeilenumbrüche).
5. *Empfänger zeigen*: Die Liste zeigt, wer sie über welchen Weg bekommt und wer nicht erreichbar ist, mit Grund (keine E-Mail-Adresse, keine WhatsApp-Zustimmung, keine Telefonnummer, keine Handynummer, Nummer ohne Ländervorwahl, Informationen abbestellt). Wer Kontakt von zwei Kindern ist, steht einmal da, und eine Adresse, die mehrere teilen, bekommt eine Nachricht, die alle nennt („Auch für: …“). Den Text danach ändern behält die Liste; wer, Weg oder Art ändern braucht noch einmal *Empfänger zeigen*. *Senden* bleibt aus, solange ein roter Punkt offen ist (kein Betreff für E-Mails, Text zu lang für die WhatsApp-Vorlage, ein Weg nicht eingerichtet).
6. *Senden* (*Einreichen*, wenn Nachrichten an viele erst auf eine Freigabe oder Karenzzeit warten: *Einstellungen › Freigabe*). E-Mails gehen im Hintergrund hinaus; die Seite zeigt den Fortschritt und etwa, wie lange der Rest dauert, man kann sie währenddessen verlassen. Bis zum Senden bleibt der Entwurf im Browser-Tab (auch nach dem Neuladen), nicht aber seine Bilder und Dateien.

Unmittelbar bevor eine Nachricht hinausgeht, prüft Vereinsheim noch einmal, ob die Person weiter einverstanden ist (WhatsApp-Zustimmung, *Bekommt Vereinsnachrichten*, nicht abbestellt) und ob die Adresse noch dieselbe ist; sonst steht sie auf *nicht gesendet* mit Grund.

**Abbestellen:** Eine Informations-E-Mail endet mit einem persönlichen Link (*Keine Informationen des Vereins mehr …*). Er öffnet eine Seite, die nur den Vornamen und einen Knopf zeigt; ein Klick bestellt für das Mitglied oder den Kontakt die Informationen ab (für alle, die diese Adresse teilen). Der Link braucht die öffentliche Adresse der Seite (`VH_PUBLIC_URL`); ohne sie bittet die E-Mail um eine Antwort. Der Vorstand kann es im Mitgliedsformular wieder einschalten (*Hat Informationen abbestellt*, auch je Kontakt).

**Wer WhatsApp bekommt:** nur, wer ein Datum der WhatsApp-Zustimmung hat (am Mitglied oder am Kontakt) und eine Handynummer. National geschriebene Nummern (0170 …) bekommen die Ländervorwahl des Landes des Mitglieds; für andere Länder die Nummer mit + und Ländervorwahl eintragen. „+49 (0)170 …“, „+49 0170 …“, „0049 …“ und „49 170 …“ werden alle verstanden; viel zu kurze oder zu lange Nummern und Ziffern einer anderen Schrift gelten als unbrauchbar.

### WhatsApp ohne Vereinsnummer (Vorgabe)

Übungsleiter und Vorstand senden aus dem eigenen WhatsApp; Vereinsheim schickt nichts an Meta. Nach *Senden* listet die Nachricht alle, die per WhatsApp zu erreichen sind, mit **WhatsApp öffnen**: Auf dem Handy öffnet sich WhatsApp mit dem fertigen Text, nur noch senden. Beim Zurückkommen fragt die Seite *An … gesendet?*: *Ja, abhaken* hakt ab. *Nur noch offene* blendet die erledigten aus. Ein sehr langer Text passt nicht in den Link: dann erst kopieren (*Text kopieren*) und in jeden Chat einfügen. Für die eigene WhatsApp-Gruppe *Text kopieren* und dort einfügen.

**Übungsleiter** kommen nicht in die Verwaltung (sie ist nur über VPN erreichbar). Sie senden über ihren persönlichen Übungsleiter-Link an ihre eigenen Gruppen (siehe *Anwesenheit*), nach denselben Regeln: WhatsApp nur an Mitglieder und Eltern, die WhatsApp-Nachrichten zugestimmt haben, Informationen nicht an Abbestellte.

### WhatsApp über die eigene Vereinsnummer

Unter *Nachrichten › Einstellungen* *Über die eigene Vereinsnummer* wählen und die **Telefonnummer-ID** und das **Zugriffstoken** des WhatsApp-Business-Kontos des Vereins eintragen (Meta Business Suite › WhatsApp › API-Einrichtung). Der Server sendet dann jede Nachricht selbst, im Hintergrund wie E-Mails. Eine Nachricht „an eine Gruppe“ ist eine einzelne Nachricht an jede Person; WhatsApp-Gruppen gibt es nicht.

Das Zugriffstoken wird beim Speichern geprüft (nur Buchstaben, Ziffern und `_ - . |`); es wird verschlüsselt gespeichert und nie angezeigt oder protokolliert.

**Gut zu wissen:** Freien Text stellt Meta nur innerhalb von 24 Stunden zu, nachdem die Person der Vereinsnummer zuletzt geschrieben hat. Sonst nimmt Meta nur **genehmigte Vorlagen**: eine Vorlage mit einem Textparameter im Text anlegen (zum Beispiel „Neues aus dem Verein: {{1}}“), genehmigen lassen und ihren Namen **und ihre Sprache** genau wie bei Meta freigegeben eintragen (zum Beispiel `de` oder `en_US`; Meta führt eine Vorlage je Sprache, darum ist die Sprache mit Vorlage Pflicht). Die Nachricht geht dann als dieser Parameter hinein; Zeilenumbrüche werden zu „ · “, Grenze sind 900 Zeichen mit Betreff (ein längerer Text lässt sich nicht senden). Meta berechnet Gespräche, siehe Metas Preisliste.

Fehler, die jeden weiteren Empfänger träfen, halten die Nachricht an (Token oder Nummer falsch, Vorlage fehlt oder in anderer Sprache, Metas Mengenbegrenzung, Meta antwortet nicht); der Rest bleibt offen für *Weiter senden*. Wer WhatsApp auf *Vom eigenen Handy* zurückstellt, hält das Senden über die Vereinsnummer ebenfalls an. Die Graph-API-Version ist eingebaut und steigt mit den Versionen von Vereinsheim; das Feld *Graph-API-Version* überschreibt sie nur.

### Das Protokoll

*Gesendet* listet jede Nachricht mit ihrem Stand, 50 je Seite (*Ältere*, *Neuere*). Eine Nachricht öffnen zeigt jeden Empfänger mit Weg und Status (gesendet, fehlgeschlagen mit Grund, nicht gesendet mit Grund, von Hand zu senden, in WhatsApp geöffnet, von Hand gesendet). **Weiter senden** versucht es noch einmal bei allen, bei denen es fehlschlug oder die beim Abbrechen übrig blieben; **Senden abbrechen** hält eine laufende Nachricht beim nächsten Empfänger an, **Aus dem Protokoll löschen** entfernt sie (nach dem Abbrechen, sobald der letzte Empfänger fertig ist). Werden mehrere Nachrichten gleichzeitig gesendet, kommen sie abwechselnd dran.

Wurde der Server während des Sendens angehalten oder neu gestartet, steht die Nachricht auf *unterbrochen*; von Hand weiter senden (so bekommt sie niemand doppelt). Empfänger, an die der Server gerade übergab, als er anhielt, stehen auf *unklar*: Sie haben die Nachricht vielleicht schon. *Weiter senden* fragt dann: *als gesendet zählen* oder *noch einmal senden*.

**Aufbewahrung:** Der Text einer Nachricht, die Adressen und die Fehlertexte werden nach 90 Tagen gelöscht (*Einstellungen › Aufbewahrung*), geprüft beim Start und stündlich; wer sie wann bekommen hat, bleibt im Protokoll.

### Einstellungen

- **E-Mail (SMTP):** Server, Port und Verschlüsselung (STARTTLS auf Port 587 oder TLS auf 465), Benutzername und Passwort des Vereinspostfachs, Absenderadresse und -name, eine optionale Antwortadresse und wie viele E-Mails pro Minute (die meisten Anbieter begrenzen das). Das Passwort wird verschlüsselt gespeichert und nie wieder angezeigt; das Feld leer lassen, um es zu behalten. Eine Anmeldung ohne Verschlüsselung wird abgelehnt, außer der Mailserver läuft auf demselben Rechner (localhost). Adressen mit Sonderzeichen in der Domain (bücher.de) gehen; Sonderzeichen vor dem @ nur, wenn der Mailserver sie kann (SMTPUTF8), sonst schlägt dieser Empfänger mit diesem Grund fehl.
- **Test senden** an die eigene Adresse vor der ersten Nachricht (Änderungen erst speichern; höchstens fünf Tests in zehn Minuten). Verbindungsprobleme erscheinen als „keine Verbindung zum Server“, ohne den Wortlaut des fremden Servers.
### Automatische E-Mails

Unter *Nachrichten › Einstellungen* schaltet der Vorstand ein, was von selbst hinausgeht. Am Anfang ist alles aus, und ohne eingerichteten Mailserver bleibt es beim Verschicken von Hand.

- **Anmeldungen bestätigen:** sofort, wenn eine Anmeldung eingeht, und noch einmal, wenn du sie annimmst.
- **Nach neuen Texten fragen:** nach dem Veröffentlichen einer neuen Fassung, spätestens in der nächsten Nacht. Wer noch nicht geantwortet hat, bekommt eine E-Mail mit persönlichem Link, auch wenn mehrere Texte neu sind. Gefragt wird einmal und nur zu Texten, die ab dem Einschalten erscheinen; eine Korrektur fragt niemanden erneut. Nach Texten, die ohne eingerichteten Mailserver erschienen sind, fragst du von Hand. Wer nach dem neuesten Text schon einen Link von dir hat, bekommt keinen zweiten. Braucht die öffentliche Adresse der Seite (`VH_PUBLIC_URL`).
- **Kündigungen bestätigen:** sofort, mit Eingangstag und letztem Tag; vor Beginn der Mitgliedschaft als Rücktritt. Nimmst du sie danach zurück, sagt das eine zweite E-Mail.

**An wen:** an das Mitglied; bei Minderjährigen an eine erziehungsberechtigte Person mit E-Mail-Adresse, die Vereinsnachrichten bekommt (die erste, oder wer die Anmeldung unterschrieben hat), nie an das Kind. Ohne solche Adresse geht nichts hinaus, auch nicht, wenn der Name in einer Anmeldung wie eine Internetadresse aussieht (gegen Werbung über deinen Server). Es sind Pflichtmitteilungen; wer Informationen abbestellt hat, bekommt sie trotzdem.

Die Texte änderst du unter *Einstellungen › Texte*. Unter *Gesendet* steht, wer eine E-Mail bekommen hat; was nicht ankam, sendest du dort weiter. Fällt der Mailserver aus oder startet Vereinsheim zwischendurch neu, versucht es das 30 Tage lang jede Nacht von selbst erneut, und die Startseite sagt es dem Vorstand. Das Abschalten hält auch an, was noch wartet. Die erzeugte Datenschutzerklärung (*Einstellungen › Datenschutzerklärung*) nennt diese E-Mails: Veröffentliche sie nach einer Änderung neu. Wird eine Anmeldung gelöscht, ohne dass die Person Mitglied wurde, verschwindet auch ihr Eintrag dort.

## Mailserver

Mit dem Modul *Mail* betreibt der Verein einen eigenen Mailserver (Stalwart, in einem eigenen Container). Was darauf ist, bestimmt Vereinsheim: **Funktionsadressen** (vorstand@, kasse@, tennis@, u12@), die den erreichen, der das Amt heute hat, **Postfächer** für Ehrenamtliche (aufs Handy per IMAP), **Verteiler** (gruppe-u12@ erreicht alle Mitglieder der Gruppe und ihre Eltern; schreiben dürfen nur erlaubte Absender) und ein **eigenes Versandkonto** für Vereinsheim. Ohne das Modul läuft alles wie bisher mit einem SMTP-Konto.

### Einrichten

1. **Domain:** Der Verein braucht eine eigene Domain (z. B. `tsv-beispiel.de`) und einen Namen für den Mailserver (z. B. `mail.tsv-beispiel.de`, nicht der Name der Website), der auf diesen Server zeigt. **Der MX-Eintrag schickt alle Mails der Domain an diesen Server.** Hat der Verein schon Postfächer woanders (etwa beim Webhoster), entweder alle hierher umziehen oder für diesen Server eine Subdomain nehmen (`post.tsv-beispiel.de`, die Adressen enden dann auf `@post.tsv-beispiel.de`).
2. **Auf dem Server** in `.env`: `VH_MAIL_DOMAIN`, `VH_MAIL_HOST`, ein zufälliges `VH_MAIL_ADMIN_PASSWORD` mit mindestens 24 Zeichen und `COMPOSE_FILE=compose.yaml:compose.mail.yaml` (unter Windows `;` statt `:`). Dann `docker compose up -d` (nach jeder Änderung an `.env` wieder). Die Ports 25, 465 und 993 müssen aus dem Internet erreichbar sein; Port 80 bleibt bei Caddy, der die Zertifikatsprüfung für den Mailserver weiterreicht.
3. In Vereinsheim: *Einstellungen › Module* › *Mailserver* einschalten. Im Menü erscheint *Mail*.
4. *Mail › Überblick* meldet *wartet auf seine erste Einrichtung*: *Mailserver einrichten*, dann den Mail-Container einmal neu starten (`docker compose restart mail`) und *Jetzt abgleichen*. Der erste Abgleich legt die Domain, ihre Signaturschlüssel (DKIM) und die Zertifikatsanfrage an.
5. *Mail › Einstellungen › Zugang › Eigenes Konto anlegen*: Vereinsheim bekommt ein Konto auf dem Mailserver mit nur den nötigen Rechten. Danach `VH_MAIL_ADMIN_PASSWORD` aus `.env` entfernen und `docker compose up -d` ausführen.
6. *Mail › Einstellungen › Ausgehende Mails*: **über den Anbieter** (empfohlen zu Hause, auf einem NAS oder ohne feste IP-Adresse: SMTP-Server, Benutzer und Passwort des Mail- oder Hosting-Anbieters) oder **direkt** (gemieteter Server mit fester IP, Reverse DNS und offenem Port 25).
7. *Mail › DNS*: die gezeigten Einträge beim Anbieter der Domain setzen (Kopierknöpfe, abhaken): A-Eintrag und MX, SPF (mit einem vorhandenen SPF-Eintrag zusammenführen: nur ein `v=spf1` je Domain), DKIM (nach dem ersten Abgleich), DMARC, autoconfig und SRV für Handys, bei direkter Zustellung den PTR-Eintrag (Reverse DNS, setzt der Hoster des Servers). Änderungen brauchen bis zu einem Tag; prüfen mit `nslookup -type=mx <domain>` oder einem Online-DNS-Check.

Danach gleicht Vereinsheim selbst ab, innerhalb einer Minute nach einer Änderung und stündlich; nach Fehlern wartet es 5, 15, dann 60 Minuten. *Jetzt abgleichen* zeigt den Fortschritt; der Überblick zeigt, was der nächste Abgleich ändern würde, und jede Warnung, das Protokoll, was getan wurde.

### Funktionsadressen, Verteiler und Postfächer

- **Funktionsadressen:** *Neue Adresse* für den Verein, einen Bereich oder eine Gruppe (Ansprechpartner, Vertreter oder beide) oder ein Vorstandsamt mit gewählten Personen (z. B. kasse@ → der Kassenwart). *Für alle Bereiche und Gruppen anlegen* legt auch postmaster@ und abuse@ an (jede Domain braucht sie; sie gehen an den Ansprechpartner des Vereins). Wechselt der Ansprechpartner unter *Struktur*, folgt die Adresse. Mails bekommen nur heutige Mitglieder; wer ausgetreten ist, wird in einer Warnung genannt. Bei vorstand@ *Vorstand* ankreuzen: diese Personen dürfen an jeden Verteiler schreiben. Eine Adresse, die niemanden erreicht, wird nicht eingerichtet (Mails daran kommen zurück, statt verloren zu gehen). Funktionsadressen erreichen ihre Personen auch, wenn diese Informationsnachrichten abbestellt haben.
- **Weiterleitung an private Adressen:** Eine Funktionsadresse leitet an die eigene E-Mail der Person weiter (gmail, web.de …), wenn sie kein Vereinspostfach hat. Manche Anbieter lehnen weitergeleitete Mails ab, weil der SPF-Eintrag des ursprünglichen Absenders nicht zum Server des Vereins passt (der Mailserver kann den Absender beim Weiterleiten nicht umschreiben, es gibt kein SRS). Vom Absender signierte Mails (DKIM, die meisten Anbieter) kommen meist trotzdem an. Wo es darauf ankommt, der Person ein Vereinspostfach geben; die Adressliste warnt bei jeder Adresse, die nach außen weiterleitet.
- **Verteiler:** *Neuer Verteiler* für eine Gruppe (Teilnehmer, Übungsleiter, Helfer), einen Bereich oder den ganzen Verein, mit den Kontakten, die Vereinsnachrichten bekommen (Eltern). Verteiler sind Information: Wer Informationsnachrichten abbestellt hat (Modul Nachrichten), bleibt außen vor, außer der Verteiler ist als *Pflicht* angekreuzt. Festlegen, wer schreiben darf: Ansprechpartner, Vorstand, alle auf dem Verteiler, weitere Adressen. Mails von anderen werden abgewiesen (`550 5.7.1`). Absender aus der eigenen Domain müssen am Mailserver angemeldet sein. Ein Verteiler wird nur eingerichtet, wenn der Mailserver seine Absender prüfen kann; sonst sagt es der Überblick, und der Verteiler bleibt weg.
- **Postfächer:** *Neues Postfach* › Mitglied wählen › Adresse › *Postfach anlegen*. Das Passwort wird **einmal** gezeigt; Vereinsheim behält es nicht. Persönlich weitergeben — oder besser einen **Passwort-Link** schicken (7 Tage, einmal): Die Person wählt das Passwort auf ihrem Handy. Leicht zu erratende Passwörter lehnt der Mailserver ab; die Seite sagt es. Die Handy-Einstellungen stehen auf derselben Seite: Server `mail.<domain>`, IMAP 993 (SSL/TLS), SMTP 465 (SSL/TLS), Benutzername die ganze Adresse; die meisten Apps finden sie selbst. Das Passwort in der Mail-App zu ändern geht nicht; dafür einen neuen Link schicken. *Sperren* wirkt sofort auf dem Server (die Liste zeigt, was der Server hat), verhindert die Anmeldung und behält die Mails. Tritt ein Mitglied aus (oder wird gelöscht), wird sein Postfach von selbst gesperrt (abschaltbar). *Löschen* entfernt das Postfach **mit allen Mails**; zur Bestätigung die Adresse eintippen. Ein Abgleich löscht nie ein Postfach. Postfächer, die Vereinsheim angelegt hat, aber nicht mehr führt, stehen unter *Auf dem Server, nicht in Vereinsheim*: mit einem Postfach derselben Adresse übernehmen oder löschen.

### Vereinsheim verschickt über den eigenen Server

*Mail › Einstellungen › Vereinsheim verschickt seine Mails über diesen Server*: Vereinsheim bekommt ein eigenes Konto (Absender `vereinsheim@<domain>`, änderbar) für Links und Nachrichten statt eines fremden SMTP-Kontos. Nachrichten gehen dann darüber hinaus; die SMTP-Einstellungen unter *Nachrichten › Einstellungen* bleiben gespeichert und gelten wieder, wenn der Schalter aus ist.

**Gut zu wissen:**
- **Zustellbarkeit:** Ob andere Anbieter die Mails des Vereins annehmen, hängt an SPF, DKIM, DMARC und bei direkter Zustellung am Reverse DNS und am Ruf der Serveradresse. Heimanschlüsse und viele günstige Server stehen auf Sperrlisten: dort das Relay des Anbieters nutzen. DMARC mit `p=none` beginnen.
- **Sicherung:** Die Mails liegen in den Docker-Volumes `mail-data` und `mail-etc`, nicht in der Datenbank von Vereinsheim. Sie wie das Volume `data` sichern (Mail-Container anhalten oder Snapshot); die Sicherung von Vereinsheim enthält die Mails nicht.
- **Domain wechseln:** `VH_MAIL_DOMAIN` (und `VH_MAIL_HOST`) in `.env` ändern, `docker compose up -d`, die neuen DNS-Einträge setzen, abgleichen. Alle Adressen ändern sich mit; die alte Domain bleibt auf dem Mailserver, bis sie dort entfernt wird.
- **Updates:** `docker compose pull && docker compose up -d --force-recreate`. Vereinsheim ist für Stalwart 1.x gebaut und warnt im Überblick, wenn der Server eine andere Hauptversion meldet (Stalwart 1.3 nennt dort keine; `docker compose logs mail` zeigt sie). Sagt der Überblick, dass dem Konto von Vereinsheim Rechte fehlen, einmal die Schritte dort ausführen ([Mailserver](ops/mail.md)); bis dahin lässt sich kein Postfach sperren. Nach einem Update des Mailservers den Mail-Container einmal mit `STALWART_UPDATE_ROLE_PERMISSIONS=1` starten (neue Rechte für Rollen), danach ohne.
- Was Vereinsheim auf dem Mailserver angelegt hat, ist mit `[vereinsheim]` markiert; was dort von Hand eingerichtet wurde, bleibt unberührt. Die Verwaltungs-API des Mailservers ist nur in seinem eigenen Container-Netz erreichbar, und dieses Netz erreicht nie die Verwaltung von Vereinsheim.
## Homepage

Das Modul *Homepage* (Einstellungen › Module, anfangs aus) gibt dem Verein seine Homepage unter der öffentlichen Adresse: eine Startseite, Seiten für die Bereiche und alles Weitere, einen Kalender, Neuigkeiten mit Fotos, Impressum und Datenschutz. Bearbeitet wird alles unter *Homepage* in der Verwaltung. Außer dem Vorstand dürfen das Konten mit der Rolle *Homepage*; sie sehen Namen von Mitgliedern nur, um Fotos zu markieren und Kontakte zu wählen.

### Einrichten

1. Das Modul unter *Einstellungen › Module* einschalten.
2. *Homepage › Fotos › Einwilligungen, nach denen sich die Homepage richtet*: die Einwilligung für Fotos auf der Homepage und die für die Nennung als Kontakt wählen, oder sie mit einem Klick aus den Vorlagen anlegen. Ohne sie wird kein Foto mit Personen gezeigt und kein Mitglied als Kontakt genannt. Dann unter *Zustimmungen* die Mitglieder danach fragen.
3. *Homepage › Seiten*: *Startseite anlegen* (die Vorstellung des Vereins), *Kalenderseite anlegen* und *Blog-Seite anlegen*, eine Seite je Bereich (mit einem Klick angeboten) und die freien Seiten. Bei Impressum und Datenschutz *In der Fußzeile* ankreuzen.
4. *Homepage › Gestaltung*: Aufbau (*Klassisch*, *Magazin*, *Kompakt*), Schriften, Startbild mit Titel und Text, eine Beschreibung für Suchmaschinen. Farben und Logo kommen aus *Einstellungen › Aussehen*.
5. Was fertig ist, veröffentlichen: *Speichern und veröffentlichen*. Entwürfe sind nie öffentlich.

### Adressen

Die Adressen ergeben sich aus eurer Seitenstruktur: Die Startseite ist `/`, eine Seite `/fussball`, eine Seite darunter `/fussball/u12`. Ein Beitrag steht unter seiner Seite (`/fussball/u12/derby-gewonnen`), ein Termin unter der Kalenderseite (`/kalender/sommerfest-2027-07-01`). Der Teil der Adresse entsteht aus dem Titel und lässt sich ändern (*Adresse*); er ist unter nebeneinanderliegenden Seiten eindeutig. Einige Namen gehören der App selbst (etwa `admin`, `editor`, `join`, `p`) und sind oben nicht möglich.

- **Umbenannt oder verschoben:** Die alte Adresse funktioniert weiter und leitet zur neuen, auch für die Seiten und Beiträge darunter. *Homepage › Seiten › Alte Adressen* zeigt sie; *Löschen* beendet eine Weiterleitung. Eine neue Seite, die eine alte Adresse bekommt, hat Vorrang.
- **Kurzlinks:** Jede Seite, jeder Beitrag und jeder Termin hat zusätzlich einen dauerhaften Kurzlink `/p/<code>`, der sich nie ändert; in der Verwaltung mit *Kopieren*, bei jedem Termin hinter *Teilen*. Gut für gedruckte Flyer und QR-Codes.
- Gelöscht oder nicht veröffentlicht: Die Adresse antwortet „nicht gefunden“; ein Kurzlink zeigt nie Unveröffentlichtes.

### Seiten in zwei Ebenen

Seiten im Menü können Seiten darunter haben (die Seite eines Bereichs mit den Seiten seiner Gruppen, oder „Über uns“ mit „Vorstand“ und „Geschichte“). *Unter der Seite* setzt eine Seite auf die zweite Ebene; die Pfeile ändern die Reihenfolge. Auf dem Handy öffnet *Menü* das Menü mit beiden Ebenen.

Jede Seite hat ihren Inhalt und kann darunter einen Blog zeigen (*Unter dem Inhalt einen Blog zeigen*): die Beiträge, die unter ihr stehen oder ihr zugeordnet sind, und auf der Seite eines Bereichs alle Beiträge des Bereichs, die neuesten zuerst. Die Blog-Seite zeigt alle Beiträge.

### Texte bearbeiten

Texte entstehen in Markdown oder im visuellen Editor; *Text*, *Visuell* und *Vorschau* wechseln. Möglich sind Überschriften, Listen, Zitate, Links, Tabellen und die eigenen Fotos des Vereins (*In den Text einfügen* unter einem Foto). Derselbe Editor schreibt Nachrichten, Zustimmungstexte, Satzung und Impressum, die Übungen des Trainingsplans, die Texte der Versammlungen (Tagesordnung, Anträge, Protokoll) und die eigenen Texte der automatischen E-Mails. HTML im Text erscheint als Text und wird nie ausgeführt; Bilder von anderen Seiten werden nicht geladen.

### Kalender

*Homepage › Kalender › Neuer Termin*: Titel, Datum, Uhrzeit (ohne Uhrzeit ganztägig), letzter Tag bei mehrtägigen Terminen, Ort (wird zum Link auf OpenStreetMap; es wird keine Karte eingebettet), Bereich, Beschreibung und Kontakt.

- **Fotos in der Beschreibung:** den Termin einmal speichern, dann darunter *Fotos hinzufügen*. Jedes neue Foto kommt gleich in die Beschreibung; danach den Termin speichern. Es gelten die Regeln für Fotos in Beiträgen: Es erscheint, wenn alle darauf zugestimmt haben oder niemand darauf ist.
- **Anhänge:** bis zu 10 Dateien (PDF oder Bild, je 5 MB), z. B. Einladung und Anmeldebogen. Wer den Termin sieht, kann sie herunterladen; Hinzufügen und Entfernen gelten sofort.

- **Kontakt:** Ein Mitglied als Kontakt erscheint auf der Homepage (Name, E-Mail, Telefon) nur, wenn es der Nennung als Kontakt zugestimmt hat; sonst nur der Text unter *Kontakt für alle*, z. B. die Funktionsadresse des Vereins.
- **Nur für Mitglieder:** Solche Termine erscheinen nie auf der Homepage und nie im Kalender-Abo. Mitglieder sehen sie nach der Anmeldung im [Mitgliederbereich](#mitgliederbereich); ohne dieses Modul sieht sie nur die Verwaltung.
- **Abonnieren:** Die Kalenderseite zeigt *Abonnieren* mit Link und QR-Code; der Kalender des Handys zeigt dann die Termine des Vereins und hält sie aktuell. Die Adresse ist `/calendar.ics` (ein Bereich: `/calendar.ics?department=<Adresse seiner Seite>`).
- **Ein Termin:** *In den Kalender* gibt eine Datei für den eigenen Kalender; *Teilen* zeigt seinen Kurzlink und QR-Code.

### Neuigkeiten und Fotos

*Homepage › Blog › Neuer Beitrag*: Titel, Kurzfassung, Datum, Bereich, die Seite, unter der er steht (automatisch: Seite seines Bereichs, sonst die Blog-Seite), weitere Seiten, die ihn zeigen, und der Text. Speichern, dann darunter Fotos hinzufügen.

- Der Server macht jedes Foto neu: höchstens 2600 Pixel, ein Vorschaubild, ohne Ort, Zeit und Kameradaten. iPhone-Fotos im HEIC-Format über die Fotos-App des Handys wählen (sie gibt JPEG weiter), sonst sagt die App, was zu tun ist.
- **Alle markieren, die man erkennt**: Die Zeile *N markiert* öffnet die Liste (Häkchen weg entfernt), Namen eintippen oder eine ganze Gruppe hinzufügen (ihre heutigen Mitglieder). Vor dem Hochladen angegebene Personen werden auf jedem dann hinzugefügten Foto markiert; *Diese Personen auf allen Fotos des Beitrags markieren* überträgt sie.
- Ein Foto erscheint nur, wenn alle Markierten Fotos auf der Homepage erlaubt haben (oder *Niemand darauf* angekreuzt ist) **und** eine veröffentlichte Seite oder ein Beitrag es zeigt. Widerruft jemand, verschwinden seine Fotos sofort (Browser behalten eine Kopie höchstens zehn Minuten).
- *Homepage › Fotos* zeigt die Bilder für Seiten (Startbild, Bilder von Seiten) und jedes Foto in einem Beitrag oder Termin, das nicht gezeigt wird, mit dem Grund.

### Übungsleiter schreiben mit

Ansprechpartner von Bereichen und Übungsleiter oder Helfer von Gruppen können am Handy Neuigkeiten und Termine für ihre eigenen Bereiche schreiben:

1. *Homepage › Übungsleiter*: Person wählen, Bereiche ankreuzen (nur die, in denen sie Ansprechpartner oder Übungsleiter ist), *Speichern*. Geschrieben wird über den persönlichen **Übungsleiter-Link** (derselbe Link wie für die Anwesenheitslisten, siehe *Anwesenheit*): Gibt es noch keinen, erzeugen ihn Vorstand oder Mitgliederverwaltung (darunter *Link erstellen* oder unter *Anwesenheit › Übungsleiter-Links*); schicken oder den QR-Code zeigen, er ist nur einmal sichtbar.
2. Der Übungsleiter öffnet den Link (`/coach`), tippt auf *Website*, schreibt einen Beitrag oder Termin, fügt Fotos hinzu, markiert die Personen seiner Gruppen und tippt *Zur Prüfung senden*.
3. *Homepage › Übersicht* zeigt, was wartet: *Veröffentlichen* oder *Zurückgeben* mit einem Hinweis, den der Übungsleiter sieht. Eine Entscheidung gilt für den Stand, den ihr gesehen habt: Hat der Übungsleiter inzwischen etwas geändert, neu laden und noch einmal entscheiden.

Solange ein Beitrag wartet, kann der Übungsleiter ihn nicht ändern; *Zum Ändern zurückholen* macht ihn wieder zum Entwurf. Nach dem Veröffentlichen ändert nur noch die Redaktion. Der Website-Teil schließt sich, wenn die Person austritt oder in diesen Bereichen nicht mehr Ansprechpartner oder Übungsleiter ist; *Schreibt nicht mehr* beendet ihn sofort (der Link selbst öffnet weiter die Anwesenheitslisten; *Sperren* beendet ihn ganz). Ein Link hat Grenzen (offene Beiträge, Fotos je Beitrag, Fotos je Tag), damit ein verlorener Link wenig anrichten kann.

### Eigenes CSS

Für Fortgeschrittene ändert *Homepage › Gestaltung › Eigenes CSS* das Aussehen weiter. Es gilt nur für die öffentliche Homepage: Jede Regel steht unter `.hp-site`; `@import`, `@font-face`, Verschachtelung, Adressen außer den eigenen Fotos der Homepage und Escapes mit Backslash werden abgelehnt. Verwaltung, Aufnahmeportal und Zustimmungsseiten bleiben immer unberührt.

**Gut zu wissen:** Suchmaschinen und Link-Vorschauen bekommen Titel, Beschreibung und Bild jeder Seite und jedes Beitrags; maßgeblich ist die lesbare Adresse. Öffentlich ist nur Veröffentlichtes; Termine nur für Mitglieder und Fotos ohne Einwilligung verlassen nie die Verwaltung.

## Einstellungen

### Aussehen

Name, Kurzname, zwei Farben und das Logo des Vereins. Sie erscheinen im Aufnahmeportal, in den Anwesenheitslisten, in E-Mails und auf der Homepage. Die Hauptfarbe färbt Knöpfe und Linien; Schrift darauf wird schwarz oder weiß, je nachdem, was besser lesbar ist.

- **Ändern:** bearbeiten und *Speichern*; gespeichert wird nur, was du geändert hast. **Logo entfernen:** *Logo entfernen*, dann *Speichern*.
- Das Logo darf höchstens 200 KB groß sein (PNG, JPEG, WebP oder SVG, SVG in UTF-8 gespeichert). Ein PNG-, JPEG- oder WebP-Bild über 1024 Pixel wird beim Auswählen verkleinert.
- **Dein Verein statt Vereinsheim:** Die App kommt als *Vereinsheim* mit eigenem Zeichen (ein Dach über drei Leuten). Name und Logo deines Vereins ersetzen es überall: Kopfzeile, Anmeldung, öffentliche Seiten, Seitentitel und Linkvorschau (etwa wenn ein Anmeldelink in WhatsApp geteilt wird), das Symbol im Browser-Tab und das App-Symbol auf dem Handy. Für die Symbole setzt Vereinsheim dein Logo auf ein weißes Quadrat, so wird auch aus einem breiten oder transparenten Logo ein ordentliches Symbol; in der Kopfzeile steht das Logo auf einem kleinen weißen Grund, damit ein dunkles Logo auch im dunklen Modus sichtbar bleibt. Ohne eigenes Logo bekommt der Verein das Vereinsheim-Zeichen in seinen beiden Farben: Die Zweitfarbe ist die Person in der Mitte; liegt sie nah an der Hauptfarbe, bekommt diese Person einen Rand. Die *Vorschau* zeigt Kopfzeile und Symbole so, wie sie erscheinen werden, schon vor dem Speichern, und sagt, ob das gespeicherte oder ein neu gewähltes Logo zu sehen ist. Sobald dein Verein eigenen Namen oder eigenes Logo hat, führt unten auf den Seiten ein kleiner Link „Erstellt mit Vereinsheim“ zum Quellcode von Vereinsheim.

### Texte: Sie oder Du und eigene Worte

*Einstellungen › Texte* legt fest, wie die deutschen Texte von Vereinsheim Mitglieder, Eltern und Übungsleiter ansprechen: mit *Sie* (Vorgabe) oder mit *Du*. Das gilt für alles, was sie lesen: die E-Mails des Vereins (Zahlungsaufforderungen, Erinnerungen, Vorabankündigungen, Übungsleiter-Abrechnungen, die Fußzeile jeder E-Mail), die PDFs, die Seiten des Portals (Anmeldung, Bestätigungs- und Kündigungslinks, Abmelden, Postfach-Passwort), die Übungsleiter-Seite und die Fehlermeldungen dort. Die Verwaltung behält ihren eigenen Ton, englische Texte bleiben unberührt.

Darunter kann der Verein Texte durch eigene Worte ersetzen, je Sprache:

- **E-Mails:** Betreff, Anrede und Text von Zahlungsaufforderung, beiden Erinnerungen und Vorabankündigung, die Übungsleiter-Abrechnung, die automatischen E-Mails (Anmeldung, Zustimmungsanfrage, Kündigung) und die Fußzeile, die sagt, warum jemand eine E-Mail bekommt.
- **PDFs:** die kleine Zeile am Fuß jedes PDFs.
- **Seiten des Portals:** Einleitung und Dank der Anmeldung und der Bestätigungslinks.
- **Texte zu persönlichen Links:** was zu einem Anmelde-, Bestätigungs-, Kündigungs-, Postfach- oder Übungsleiter-Link geschrieben wird. Wo die App einen solchen Link zeigt, kopiert *Text mit Link kopieren* diesen Text mit eingesetztem Link, fertig für E-Mail oder Chat.

Text und Sprache wählen; die Vorgabe steht über dem Feld. Platzhalter in geschweiften Klammern (*{club}*, *{name}*, *{amount}*, *{due}*, *{link}* …) werden ausgefüllt; die Knöpfe unter dem Feld fügen sie ein. Manche sind Pflicht (eine Zahlungsaufforderung braucht *{amount}*, ein Linktext *{link}*); ein Platzhalter, den der Text nicht kennt, wird abgelehnt, ebenso Klammern um anderes. *Vorschau* zeigt den Text mit erfundenen Werten; *Zurück zur Vorgabe* entfernt den eigenen Text. Längere Texte lassen sich gestalten: fett, Überschriften, Listen, Tabellen, Links (*[Hier zahlen]({link})*). Die E-Mails zeigen das so; WhatsApp und Texte zum Kopieren bekommen, was sie darstellen können. Betreff, Anrede, die Fußzeile der PDFs und das Kleingedruckte unter den E-Mails sind einfacher Text. Was eingesetzt wird, etwa ein Name, wird nie als Gestaltung gelesen.

### Briefkopf

*Einstellungen › Briefkopf* ist Kopf und Fuß jedes PDFs: Zahlungsaufforderungen und Erinnerungen, Quittungen, Vorabankündigungen, Übungsleiter-Abrechnungen, Kassenbuch, Belege der Handkasse, Zuwendungsbestätigungen, Aufnahmeanträge und Kündigungen.

- **Logo** rechts, links oder ohne (das Logo aus dem Aussehen; ein SVG- oder WebP-Logo wird durch das quadratische Symbol ersetzt).
- **Anschrift und Kontakt** des Vereins, je Zeile eins; leer gilt die Anschrift aus den Beitragseinstellungen.
- **Briefe im Fensterumschlag:** Mit *DIN 5008 Form B* (oder *Form A*) setzt jeder Brief mit Empfänger (Zahlungsaufforderungen, Erinnerungen, Vorabankündigungen) die Anschrift ins Fensterfeld (20 mm von links, 45 bzw. 27 mm von oben), die Rücksendeangabe klein darüber, die Anschrift des Vereins in den Informationsblock rechts und Falz- und Lochmarken an den linken Rand. Papiere ohne Empfänger behalten den einfachen Kopf.
- **Fußzeile:** bis zu drei Spalten, z. B. Vorstand, Bank, Vereinsregister und Steuernummer. Sie stehen auf jeder Seite außer der Seite mit einer Schweizer QR-Rechnung (deren Zahlteil frei bleiben muss).
- **Fußzeilentext:** Die kleine Zeile darunter ist der eigene Text *Fußzeile der PDFs* (*Einstellungen › Texte*); Kassenbuch und Übungsleiter-Abrechnung hängen an, was sie sind. Eine lange Zeile bricht um und läuft nie in die Seitenzahl; auch lange Zeilen in den Spalten brechen um.
- **Seitenzahlen** („Seite 1 von 3“) und **Titel und Linien in der Hauptfarbe** (schwarz, wenn die Farbe zu hell zum Lesen ist).
- **Belegnummern:** Belege werden wie bisher lückenlos nummeriert; das Format sagt, wie die Nummer aussieht, z. B. ergibt *Q-{year}-{number}* mit mindestens vier Ziffern *Q-2027-0042*. Ein Beleg behält die Nummer, wie sie vergeben wurde: Ein neues Format gilt ab dem nächsten Beleg. Das Kassenbuch (Liste, PDF, Excel/CSV) zeigt Buchungen der Handkasse mit derselben Nummer wie ihre Belege. Quittungen über Beiträge können *{year}* nutzen, Belege der Handkasse auch *{box}*.

*Beispielbrief (PDF)* zeigt den gespeicherten Briefkopf. Der Zahlteil der Schweizer QR-Rechnung behält seinen eigenen Aufbau und ist in Liberation Sans gesetzt, einer der Schriften, die der Schweizer Style Guide erlaubt.

### Nutzungsbedingungen, Datenschutzerklärung und Impressum

*Einstellungen › Bedingungen* veröffentlicht Nutzungsbedingungen, Datenschutzerklärung und Impressum des Vereins. Jedes ist entweder ein eigener Text (Markdown, je Sprache) oder ein Link (auf die Website des Vereins, *https://…*, oder eine Seite dieser Website, */…*). Links dahin stehen am Fuß der Seiten des Portals, der Übungsleiter-Seite und der Website; ein eigener Text öffnet als eigene Seite (*/terms/terms*, */terms/privacy*, */terms/imprint*).

- **Vorlagen:** *Vorlage laden* setzt eine neutrale Vorlage in jeder Sprache ein, deutlich als Vorlage gekennzeichnet. Sie ist ein Anfang, keine Rechtsberatung: anpassen, jedes […] ausfüllen und vor dem Veröffentlichen prüfen lassen.
- **Datenschutzerklärung:** *Einstellungen › Datenschutzerklärung* schreibt sie aus den genutzten Modulen und einem Fragebogen und veröffentlicht sie hier (Abschnitt unten).
- **Fassungen:** Jedes *Neue Fassung veröffentlichen* zählt die Fassung hoch und hält den Tag fest; die Seiten zeigen „Fassung 3 vom …“, die Nutzungsbedingungen listen alle ihre Fassungen.
- **Zustimmung zu den Nutzungsbedingungen:** Wer sich anmeldet, stimmt immer der aktuellen Fassung zu; die Zustimmung hält die Fassung fest wie jede Zustimmung (*Zustimmungen*, Thema *terms*). Bei einem Link statt eines Textes stehen im Nachweis nur Adresse und Fassung, nicht der Wortlaut dahinter: Jede Fassung selbst aufbewahren oder den Text hier veröffentlichen. Für ein Kind stimmen die Erziehungsberechtigten zu, wie bei den anderen Zustimmungen.
- **Bestehende Mitglieder:** Bei jeder Fassung, der ersten wie jeder späteren, wählst du, wer gefragt wird. *Nur neue Anmeldungen* (Vorgabe): Niemand, der schon Mitglied ist, gilt als offen; frühere Zustimmungen gelten weiter für die Fassung, zu der sie gegeben wurden. *Auch bestehende Mitglieder fragen*: Alle ohne Zustimmung zu dieser Fassung sind unter *Zustimmungen* offen; dort die Bestätigungslinks erzeugen und verschicken, wann es dem Verein passt (von selbst geht nur etwas hinaus, wenn *Nach neuen Texten fragen* eingeschaltet ist). Auf dem Link lassen sich die Nutzungsbedingungen offenlassen und die anderen Texte trotzdem beantworten; wer nicht antwortet, bleibt Mitglied. Eine Korrektur des Wortlauts lässt frühere Zustimmungen gelten und behält, wenn du nichts änderst, die Wahl der Fassung, die sie korrigiert. *Fassungen* zeigt die Wahl jeder Fassung. Die Seite zeigt, wie viele Mitglieder einer gültigen Fassung zugestimmt haben.
- **Entfernen** nimmt einen Text von den Seiten; die Fassungen der Nutzungsbedingungen und alle Zustimmungen bleiben als Nachweis.

### Freigabe und Karenzzeit

*Einstellungen › Freigabe* (nur Vorstand) lässt die beiden Dinge warten, die sich nicht zurückholen lassen: **Beitragsläufe mit Lastschriften** und **Nachrichten an viele**. Für beide getrennt wählbar:

- **Sofort** (Vorgabe): Es geht raus, sobald es bestätigt ist.
- **Karenzzeit:** Es geht nach einer Zeit von selbst raus (bei Beitragsläufen zu Beginn 24 Stunden, bei Nachrichten eine Stunde; höchstens 14 Tage).
- **Freigabe:** Es wartet, bis jemand es freigibt.
- **Freigabe und Karenzzeit:** Jemand gibt es frei, dann beginnt die Karenzzeit.

Bis dahin ist nichts geschehen: keine SEPA-Datei, keine Vorabankündigung, keine E-Mail. Wer *Beiträge* oder *Nachrichten* nutzen darf, kann es dort **zurückziehen** oder **freigeben**; eine Zahl im Menü zeigt, dass etwas wartet.

- **Beitragsläufe:** *Zurückziehen* macht den Lauf wieder zum einfachen Entwurf, zum Ändern, Neuberechnen oder Löschen. Das Einzugsdatum muss nach der Karenzzeit noch möglich sein. Haben sich inzwischen Mitglieder, Sätze, Bankdaten oder das Vereinskonto geändert, wird der Lauf nicht abgeschlossen; er nennt den Grund und ist wieder ein Entwurf. Läufe ohne Lastschriften warten nicht, ihre Zahlungsaufforderungen gehen in einem eigenen Schritt raus.
- **Nachrichten:** Ab wie vielen Adressen, ist einstellbar (zu Beginn 20). Es zählt alles, was von Hand aus der Verwaltung gesendet wird, auch Zahlungsaufforderungen, Mahnungen und Einladungen. Solange die Nachricht wartet, lässt sich ihr Text ändern (nicht bei Zahlungsaufforderungen und anderen E-Mails mit eigenem Text je Empfänger): Ein geänderter Text braucht eine neue Freigabe, und die Karenzzeit beginnt neu. Zurückgezogen bleibt die Nachricht als *nicht gesendet* im Protokoll.
- **Immer sofort:** automatische E-Mails, Anmeldelinks, eine am Bildschirm unterschriebene Bestätigung, Nachrichten der Übungsleiter an ihre Gruppen und Vorabankündigungen (sie gehen mit der Freigabe des Laufs raus).
- **Jemand anderes gibt frei:** Eingeschaltet kann, wer den Lauf gemacht oder die Nachricht geschrieben hat, sie nicht selbst freigeben. Dafür braucht es ein zweites Konto mit dem Recht.
- Ein Programm mit **API-Token** kann einreichen und zurückziehen, aber nie freigeben.
- War der Server aus, als eine Karenzzeit endete, geht es innerhalb eines Tages noch raus; danach, und bei allem aus einer zurückgespielten Sicherung, fragt Vereinsheim noch einmal nach der Freigabe. Die Einladung zu einer Versammlung zählt ab dem Tag, an dem sie wirklich rausgeht.

### Module

Alles außer der Mitgliederliste ist ein Modul, das du ausschalten kannst, wenn dein Verein es nicht nutzt: Beiträge und SEPA, Aufnahmeportal, Anwesenheitslisten, Nachrichten. Ein ausgeschaltetes Modul verschwindet aus der App; seine Daten bleiben und sind beim Einschalten wieder da.

### Datenschutzerklärung

*Einstellungen › Datenschutzerklärung* schreibt eine Datenschutzerklärung für deinen Verein auf Deutsch und Englisch (Art. 13 und 14 DSGVO). Sie ist eine **Vorlage und keine Rechtsberatung**: Lass sie vor der Veröffentlichung von einer fachkundigen Person prüfen (Datenschutzbeauftragte, Rechtsanwalt, Landessportbund).

- **Was Vereinsheim selbst weiß:** welche Module an sind und was sie verarbeiten (Mitgliederverwaltung, Einwilligungen, Beiträge und Bankdaten, Aufnahmeanträge, Anwesenheitslisten und Übungsleiter-Links, Nachrichten per E-Mail und WhatsApp, die Postfächer des Vereins, die Website, Handkasse, Übungsleiter-Abrechnung, Wettkämpfe), wie lange Daten bleiben (Aufbewahrungsjahre des Archivs, Aufnahmeanträge, Versandprotokoll, Sicherungen, sobald ein Sicherungsschlüssel gesetzt ist), ob E-Mails über einen Anbieter gehen und wer die Post des eigenen Mailservers zustellt, ob WhatsApp über die Cloud API läuft (Meta als Auftragsverarbeiter, Übermittlung in die USA) und auf welchem Git-Server Sicherungen liegen. Ein ausgeschaltetes Modul hat keinen Absatz; schaltest du es ein, steht er im Entwurf.
- **Was du angibst:** den Verantwortlichen (Name, Anschrift, E-Mail), wer den Verein vertritt, einen Datenschutzbeauftragten, falls es einen gibt, wo der Server läuft, wer Mail-, Zustell- und Sicherungsserver betreibt, ob ihr Mitgliedern auch über WhatsApp schreibt (ohne den Haken kommt WhatsApp nicht vor), Verbände und Versicherung, die Daten erhalten, und das Bundesland des Vereinssitzes: Vereinsheim nennt dann die Aufsichtsbehörde (für Vereine in Bayern das Landesamt für Datenschutzaufsicht). Bei jedem Empfänger außerhalb der EU bzw. des EWR den Haken setzen und die *Grundlage der Übermittlung* nennen, sonst bleibt dort ein Platzhalter in […] stehen. Außerhalb Deutschlands *Ein anderes Land* wählen und die Behörde selbst eintragen. *Weitere Hinweise* kommen so ans Ende, wie du sie schreibst (Markdown). Was du eintippst, erscheint als Text: Eine Anschrift kann keinen Link und keine Überschrift einfügen.
- **Entwurf:** zeigt die Erklärung in beiden Sprachen, wie sie jetzt ist. Der deutsche Text spricht die Leser so an wie der Verein (*Einstellungen › Texte*: Sie oder Du). *Fehlt noch* nennt, was eine Fassung braucht; auch Platzhalter und ein zu langer Text werden angezeigt. Sind Antworten nicht gespeichert, geht *Als Fassung speichern* erst nach dem Speichern.
- **Formulierung mit einer KI verbessern:** *Prompt kopieren* kopiert einen Prompt mit den Fakten der App, deinen Angaben und dem Entwurf; er bittet einen KI-Assistenten, die Formulierung zu verbessern, nichts zu erfinden und offene Fragen aufzulisten. Er enthält keine Daten aus der Mitgliederliste, aber eure Angaben (z. B. die Namen im Feld *Vertreten durch*). Die Antwort unter *Text bearbeiten* einfügen; *Vorschau* zeigt sie wie auf der Seite.
- **Fassungen:** *Als Fassung speichern* behält den Text (erzeugt oder bearbeitet, mit Notiz) und woraus er entstand. *Vergleichen* zeigt die hinzugekommenen und entfernten Zeilen zweier Fassungen in der oben gewählten Sprache. *Bearbeiten* öffnet eine Fassung, um sie als neue zu speichern. Eine nie veröffentlichte Fassung lässt sich löschen; veröffentlichte bleiben als Nachweis, worüber die Mitglieder informiert wurden.
- **Veröffentlichen:** macht die Fassung zur Datenschutzerklärung des Vereins, als nächste Version des Datenschutz-Dokuments, das Aufnahmeportal, Übungsleiter-Seite und Website in ihrer Fußzeile verlinken. Sie steht dann unter *Einstellungen › Bedingungen* als veröffentlichte Datenschutzerklärung und öffnet unter */terms/privacy*. Höchstens 30.000 Zeichen je Sprache. Mit dem Haken, dass eine fachkundige Person sie geprüft hat, entfällt der Hinweis „Vorlage – keine Rechtsberatung“ in beiden Sprachen; ohne ihn bleibt er stehen. Eine Fassung mit Platzhaltern lässt sich nicht veröffentlichen, und jede Fassung nur einmal: Um eine frühere wieder zu veröffentlichen, *Bearbeiten* und als neue speichern.

Gut zu wissen: Die Erklärung beschreibt, was die App tut. Mitglieder löscht sie nie von selbst: Nach der Aufbewahrungsfrist erinnert sie an archivierte Mitglieder, löschen muss der Vorstand. Archiviere deshalb, wer ausgetreten ist. Dass die Verwaltung nur aus dem Vereinsnetz oder über VPN erreichbar ist und der Server keine Zugriffsprotokolle führt, gilt für die mitgelieferte Installation; wer sie anders betreibt, ändert diese Sätze. Die Erklärung ändert sich, wenn du ein Modul ein- oder ausschaltest oder eine Einstellung änderst, die sie nennt; speichere und veröffentliche dann eine neue Fassung.

### Verwaltungsnutzer

Wer in der Verwaltung arbeitet, hat ein eigenes Login und eine oder mehrere **Rollen**. Die Rollen bestimmen, was das Konto sieht und ändern darf; der Server prüft jede Anfrage, die App blendet nur aus, was abgelehnt würde.

| Rolle | Darf |
|---|---|
| Vorstand | alles außer Sicherungen: Mitglieder (endgültig löschen nur der Vorstand), Beiträge, Vereinseinstellungen, Module, Verwaltungskonten |
| Kasse | Beiträge, Beitragsläufe und SEPA-Dateien; ändert Bankdaten (IBAN, Kontoinhaber, Mandat); liest Mitglieder, Familien und Struktur; alle Handkassen mit Auswertung |
| Mitgliederverwaltung | Mitglieder (archivieren, nicht endgültig löschen), Familien, Struktur, Aufnahmeportal, Zustimmungen (später Dokumente), Anwesenheitslisten und Übungsleiter-Links |
| Nachrichten | E-Mails und WhatsApp (in Listen von Zahlungsaufforderungen und Erinnerungen die Namen, keine Beträge); liest die Mitgliederliste, keine Bankdaten |
| Homepage | die Homepage des Vereins: Seiten, Kalender, Neuigkeiten mit Fotos, Links für Übungsleiter; Namen von Mitgliedern nur zum Markieren und für Kontakte |
| Handkasse | nur die Kassen, die das Konto führt: buchen, stornieren, Kasse zählen, ihr Kassenbuch als PDF oder Excel; sonst nichts |
| Schriftführung | führt Sitzungen im Modul *Versammlungen*: Anwesenheit, Abstimmungen, ausgezählte Wahlen, Protokoll und Unterschriften; liest Gremien und Sitzungen; sonst nichts (keine Mitgliederliste) |
| Hallen und Material | Hallen und Plätze, Belegung, Buchungen und Anfragen der Übungsleiter, Leihgaben, Schlüssel; sonst nichts (Modul *Hallen und Inventar*) |
| Kinderschutz | Qualifikationen und die Vermerke zu erweiterten Führungszeugnissen von Übungsleitern und Helfern, die Aufforderungsschreiben und die Einstellungen des Moduls; sonst nichts (Modul *Qualifikationen*; die Mitgliederverwaltung pflegt die Lizenzen mit, ohne die Vermerke) |
| Sicherung | Sicherungen, Download aller Daten, Zurückspielen, Sicherungsschlüssel und Repository |

- **Hinzufügen:** Benutzername, Name, E-Mail und ein erstes Passwort (mindestens 10 Zeichen, zweimal), Rollen ankreuzen, dann *Hinzufügen*. Das Passwort der Person mitteilen; sie ändert es unter *Mein Konto*.
- Name, E-Mail oder **Rollen ändern** oder ein **neues Passwort** vergeben, wenn jemand seins vergessen hat: *Bearbeiten* in seiner Zeile. Ein neues Passwort beendet seine Anmeldungen. Rollenänderungen wirken sofort und stehen mit den vergebenen Rollen im Prüfprotokoll.
- Deine eigene Zeile führt zu *Mein Konto*: Dein eigenes Passwort änderst du dort, und dich selbst kannst du weder sperren noch entfernen.
- Jemanden zeitweise **sperren:** *Sperren*. Die Person ist sofort abgemeldet, ihre API-Tokens wirken nicht mehr; *Entsperren* stellt alles wieder her.
- **Entfernen:** *Löschen*. Anmeldungen und API-Tokens enden.

**Gut zu wissen:**
- Das letzte aktive Vorstandsmitglied kann die Rolle Vorstand nicht verlieren und weder gesperrt noch entfernt werden, damit sich der Verein nie selbst aussperrt.
- Die erste Verwaltungsperson (beim ersten Start angelegt) hat alle Rollen. Vorstand umfasst Sicherungen absichtlich **nicht**: Eine Sicherung enthält alle Daten, und Zurückspielen ersetzt sie; die Rolle Sicherung daher nur den ein, zwei Personen geben, die sich darum kümmern (der Vorstand kann sie sich selbst geben: *Meine Rollen* in der eigenen Zeile).
- Ein Konto ohne Rolle kann nur *Mein Konto* öffnen.

### API-Tokens

Mit einem API-Token kann ein Skript oder ein KI-Agent Vereinsheim über die API nutzen, im Namen der Person, die es angelegt hat, mit ihren Rollen oder weniger. Eine Mitgliederliste aus Excel wird unter *Einstellungen › Einrichten* eingelesen (siehe *Umstieg auf Vereinsheim*), nicht über einen KI-Dienst: Mitgliederdaten gehören nicht in eine öffentliche KI.

- **Anlegen:** ein Name, der sagt, wofür es ist, die Rollen, die es bekommt (nie mehr als deine), dann *Token erstellen*. Das Token sofort kopieren; es wird nur dieses eine Mal angezeigt.
- Verliert die Person später eine Rolle, verlieren ihre Tokens sie auch.
- Ein nicht mehr gebrauchtes Token **löschen:** Was es benutzt, funktioniert sofort nicht mehr. Du siehst und löschst deine eigenen Tokens; der Vorstand sieht alle.
- Alle Funktionen stehen unter *Einstellungen › API-Referenz*; Skripte lesen die vollständige Beschreibung aus `/api/openapi.json`.

### Sicherungen

*Einstellungen › Sicherung* sehen nur Konten mit der Rolle **Sicherung**.

**Was eine Sicherung enthält:** die ganze Datenbank (Mitglieder, Familien, Beiträge und Beitragsläufe, Zustimmungen, Einstellungen, das Logo, Verwaltungskonten, das Prüfprotokoll) und den Dateiordner (SEPA-Dateien und andere Unterlagen, die mit dem Datenschlüssel verschlüsselt bleiben, auch in der unverschlüsselten Sicherung, außer das ist ausgeschaltet, siehe *Unterlagen verschlüsselt oder nicht* unten). Sie enthält **nicht** den Datenschlüssel `VH_DATA_KEY` aus der `.env` des Servers: Ohne ihn sind IBANs und verschlüsselte Dateien einer Sicherung nicht lesbar. Eine Sicherungsdatei endet auf `.vhbak`.

**Zuerst: der Sicherungsschlüssel.** Unter *Sicherungsschlüssel* eine Passphrase setzen (mindestens 12 Zeichen) oder von Vereinsheim erzeugen lassen. Ohne sie entstehen keine Sicherungen. Aufschreiben und **außerhalb des Servers** aufbewahren – im Passwortmanager oder versiegelt beim Vorstand – **zusammen mit `VH_DATA_KEY`**. Zum Zurückspielen braucht man beide. Ein späterer Schlüsselwechsel verschlüsselt frühere Sicherungen nicht neu: den alten Schlüssel aufheben, solange es sie gibt.

**Jede Nacht** (ab 02:00 Vereinszeit, wenn keine andere Stunde gewählt ist) legt Vereinsheim eine Sicherung im Sicherungsordner an und prüft sie sofort (entschlüsseln, jeden Teil prüfen, Datenbank öffnen). Nur wenn die Prüfung bestanden ist, räumt es auf: Behalten wird die neueste bestandene Sicherung jedes der letzten **14 Tage** und jedes der letzten **12 Monate**, von Hand erstellte mindestens 30 Tage lang und jede mit *Behalten* markierte. Scheitert eine Nacht (oder war der Server zu der Stunde aus), wird es eine Stunde später erneut versucht. Der Ordner ist `/data/backups` im Datenvolume, außer der Betreiber setzt `VH_BACKUP_DIR` (z. B. ein in den Container eingebundenes NAS); fehlt dieser Ordner (das NAS ist nicht eingebunden), wird nichts geschrieben und die Seite sagt es. Die Liste zeigt jede Sicherung mit Größe und Prüfergebnis; *Prüfen* prüft erneut (mit einem früheren Sicherungsschlüssel, wenn sie damit erstellt wurde), *Behalten* schützt vor dem Aufräumen, *Löschen* entfernt sie. Ist die letzte gelungene Sicherung älter als zwei Tage, sehen alle Verwaltungsnutzer oben in der Verwaltung einen Hinweis.

**Git-Repository (wahlweise):** Die Sicherungen können zusätzlich in ein privates Repository auf GitHub, Gitea oder einem anderen Git-Server gehen, nach jeder nächtlichen Sicherung oder mit *Jetzt übertragen*. Der Zugang richtet sich nach der Adresse (`https://…` mit Benutzername und Token, `ssh://…` oder `git@host:…` mit dem Deploy-Schlüssel); eine Adresse mit Passwort darin wird abgelehnt.
- Ein **leeres privates Repository** anlegen. Mit **SSH** (empfohlen): *Deploy-Schlüssel erstellen*, dann den angezeigten öffentlichen Schlüssel in den Deploy-Keys des Repositorys eintragen, **mit Schreibrecht**. Mit **HTTPS**: Benutzername und ein Zugriffstoken, das nur in dieses Repository schreiben darf; es wird verschlüsselt gespeichert und nie wieder angezeigt.
- Adresse eintragen (`git@github.com:verein/sicherung.git` oder `https://…`), *Speichern*, dann *Verbindung prüfen*.
- Das Repository enthält genau die Sicherungen des Server-Ordners, als Dateien unter `backups/` (große in Teilen zu 50 MB). Jede Übertragung ersetzt den Zweig `vereinsheim-backup` durch einen neuen Commit, mit Absicht (entschieden: ohne Historie): Verschlüsselte Dateien lassen sich nicht gegeneinander komprimieren, eine vollständige Historie würde jede Nacht um eine ganze Sicherung wachsen. Den Zweig nicht gegen erzwungene Übertragungen (force push) schützen. Weil eine Übertragung ersetzt, was dort liegt, hält sie an, wenn der Zweig eine Übertragung enthält, die nicht von diesem Server stammt, oder wenn es viel weniger Sicherungen gibt als bei der letzten Übertragung; prüfen, dann *Zweig ersetzen*. *Verbindung prüfen* zeigt bei SSH den Fingerabdruck des Host-Schlüssels: mit dem vergleichen, den dein Git-Anbieter veröffentlicht.
- **Ein Repository mit Historie:** Weil jede Übertragung den Zweig ersetzt, verschwinden endgültig gelöschte Mitglieder aus dem Repository, sobald ihre Sicherungen aus dem Ordner sind. Ein Repository mit älteren Commits (andere Zweige, eine Historie von früher oder Kopien aus einem anderen Werkzeug) behält sie: dieses Repository beim Git-Anbieter löschen, ein neues, leeres anlegen und erneut übertragen. Manche Anbieter heben ersetzte Commits eine Weile auf; auch dagegen hilft ein neues Repository.

**Jetzt herunterladen:** *Verschlüsselte Sicherung herunterladen* bereitet im Hintergrund eine frische Sicherung vor und lädt sie dann herunter (sie bleibt nicht auf dem Server). Unter *Unverschlüsselte Downloads* gibt es, nach dem Häkchen „Verstanden“, eine **unverschlüsselte Sicherung** (`.tar.gz` mit Datenbank und Dateien; die Unterlagen darin bleiben mit `VH_DATA_KEY` verschlüsselt, außer das ist ausgeschaltet), die **Unterlagen** (ZIP) und einen **lesbaren Export**: eine CSV-Datei je Tabelle in einer Zip-Datei, IBANs im Klartext, ohne die Dateien (SEPA-Dateien, Unterlagen), zum Weiterverwenden in einer Tabellenkalkulation oder einem anderen Programm. Zellen, die mit `=`, `+`, `-` oder `@` beginnen, bekommen ein Apostroph davor, damit eine Tabellenkalkulation sie nie als Formel ausführt. Die ZIP-Datei **Unterlagen** enthält alle Unterlagen des Vereins entschlüsselt: Anträge, Kündigungen, Belege, Protokolle, Spendenbestätigungen, Qualifikationen, SEPA-Dateien und Bilder, in einem Ordner je Jahr und Art (`2026/Barkasse/2026-03-12 Beleg 0012 Bälle.pdf`), dazu eine Liste `index.csv`. Sie öffnet sich ohne Vereinsheim und ohne Schlüssel; zurückspielen lässt sie sich nicht. Eine Datei, die sich nicht lesen lässt, nennen der Hinweis und die ZIP-Datei. Auf dem Server macht `docker compose exec app python -m app.cli export-documents /data/unterlagen.zip de` dieselbe ZIP-Datei; abholen mit `docker compose cp app:/data/unterlagen.zip .`, danach dort löschen mit `docker compose exec app rm /data/unterlagen.zip`. Keiner dieser Downloads braucht einen Sicherungsschlüssel; jeder, auch der auf der Kommandozeile, steht im Prüfprotokoll. Ein vorbereiteter Download lässt sich einmal abholen; einer, der nicht abgeholt wird, ist nach einer Stunde weg.

**Zurückspielen auf diesem Server:** *Zurückspielen* in der Liste, zur Bestätigung den Tag der Sicherung eingeben (und ihren Sicherungsschlüssel, falls sie mit einem früheren erstellt wurde). Vereinsheim prüft die Sicherung zuerst vollständig, sichert dann den aktuellen Stand (behalten, Art „vor dem Zurückspielen“) und ersetzt Datenbank und Dateien. Die Sicherungseinstellungen dieses Servers (Schlüssel, Zeitplan, Repository, ob Unterlagen verschlüsselt sind), die Einträge im Prüfprotokoll seit der Sicherung und deine eigene Anmeldung bleiben. Scheitert das Zurückspielen mittendrin, kommen die Dateien zurück an ihren Platz und die Meldung nennt die Sicherung des Stands davor. Eine Sicherung aus einem neueren Vereinsheim wird abgelehnt (erst aktualisieren), eine unverschlüsselte Datei spielt nur die Befehlszeile zurück.

**Zurückspielen auf einem neuen Server** (nach Plattenschaden, Umzug):
1. Vereinsheim wie üblich installieren, aber vor dem ersten Start den **alten** `VH_DATA_KEY` in die `.env` eintragen.
2. Die Sicherungsdatei auf den Server kopieren (aus dem Repository: `git clone`, Teile zusammenfügen mit `cat name.vhbak.part* > name.vhbak`).
3. App anhalten und zurückspielen: `docker compose stop app`, dann `docker compose run --rm -v "$PWD/name.vhbak:/restore.vhbak:ro" app python -m app.cli restore /restore.vhbak` (mit `--replace`, wenn die neue Installation schon Daten hat; deren Stand wird vorher gesichert). Es fragt nach dem Sicherungsschlüssel.
4. `docker compose up -d` und mit einem Konto aus der Sicherung anmelden.

`python -m app.cli test-restore <Datei>` prüft eine Sicherung nur, `python -m app.cli backup` erstellt eine von der Befehlszeile.

**Ohne Vereinsheim:** Das Format ist offen. Nach dem Kopf (36 Bytes: `VHBACKUP`, Version, scrypt-Parameter, Salz, Nonce-Präfix) folgen Blöcke mit AES-256-GCM, jeweils mit 4 Bytes Länge davor; der Schlüssel ist scrypt des Sicherungsschlüssels. Dieses Skript macht aus einer `.vhbak` das enthaltene `.tar.gz` (Datenbank `db/vereinsheim.sqlite3`, die Dateien, `manifest.json`):

```python
# decrypt.py: python decrypt.py backup.vhbak backup.tar.gz   (needs: pip install cryptography)
import getpass, hashlib, struct, sys
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
src, dst = open(sys.argv[1], "rb"), open(sys.argv[2], "wb")
header = src.read(36)
magic, version, kdf, log2n, r, p, salt, prefix = struct.unpack(">8sBBBBB16s7s", header)
key = hashlib.scrypt(getpass.getpass("Backup key: ").encode(), salt=salt, n=2**log2n, r=r, p=p, dklen=32,
                     maxmem=256 * 1024 * 1024)
aead, i = AESGCM(key), 0
while True:
    sealed = src.read(struct.unpack(">I", src.read(4))[0])
    for last in (0, 1):
        try:
            dst.write(aead.decrypt(prefix + struct.pack(">I", i) + bytes([last]), sealed, header)); break
        except Exception:
            if last: sys.exit("wrong key or damaged file")
    i += 1
    if last: break
```

**Unterlagen verschlüsselt oder nicht:** Auf einem Server liegen Anträge, Belege, Protokolle, SEPA-Dateien und Bilder mit `VH_DATA_KEY` verschlüsselt. Unter *Unterlagen auf dem Server* kann die Rolle *Sicherung* das ausschalten (Häkchen bei *Unterlagen verschlüsselt ablegen* entfernen, *Speichern*), etwa wenn die Festplatte des Servers ohnehin verschlüsselt ist und die Dateien ohne Vereinsheim lesbar sein sollen. Wer an die Festplatte des Servers, eine Kopie davon oder eine unverschlüsselte Sicherung kommt, kann sie dann lesen, auch Bankdaten und Unterschriften darin. Vorhandene Dateien werden im Hintergrund umgestellt, in beide Richtungen; die Seite zeigt, wie viele noch fehlen. Bankdaten und Passwörter in der Datenbank bleiben in jedem Fall verschlüsselt, und eine verschlüsselte Sicherung ist als Ganzes verschlüsselt. Eine fehlende oder beschädigte Datei bleibt mitgezählt; das Protokoll des Servers nennt ihre Nummer. Wer die Datenschutzerklärung aus Vereinsheim veröffentlicht, veröffentlicht sie nach einer Änderung neu, sobald keine Datei mehr umzustellen ist: Ihr Text richtet sich nach dem Schalter. Die Desktop-App hat diesen Schalter nicht, dort sind die Dateien immer verschlüsselt.

**Einzelne Unterlagen ohne Vereinsheim:** Die Unterlagen im Ordner `files` (Anträge, Belege, Protokolle, SEPA-Dateien, Bilder) sind mit `VH_DATA_KEY` verschlüsselt, auch in einer Sicherung, ob diese verschlüsselt ist oder nicht, außer das ist ausgeschaltet (dann kopiert das Skript sie nur unter lesbaren Namen). Solange Vereinsheim läuft, ist *Unterlagen (ZIP)* oben der einfache Weg: entschlüsselt und mit lesbaren Namen. Ohne Vereinsheim entschlüsselt dieses Skript eine ausgepackte Sicherung (`tar -xzf backup.tar.gz`) oder eine Kopie des Datenordners; es fragt nach `VH_DATA_KEY` und schreibt sie mit Nummer und gespeichertem Namen in einen Ordner je Jahr (`2026/12 application-7-2026-03-12.pdf`):

```python
# decrypt_files.py: python decrypt_files.py <folder> <target folder>   (needs: pip install cryptography)
import getpass, os, re, sqlite3, sys
from pathlib import Path
from cryptography.fernet import Fernet, InvalidToken, MultiFernet
os.umask(0o077)  # what it writes is for you only
source, target = Path(sys.argv[1]), Path(sys.argv[2])
database = [p for p in (source / "db/vereinsheim.sqlite3", source / "vereinsheim.sqlite3") if p.is_file()]
if not database:
    sys.exit("no vereinsheim.sqlite3 in this folder")
try:
    keys = MultiFernet([Fernet(k.strip()) for k in getpass.getpass("VH_DATA_KEY: ").split(",") if k.strip()])
except ValueError:
    sys.exit("this is not a VH_DATA_KEY (44 characters)")
good = bad = 0
for number, name, place, encrypted in sqlite3.connect(database[0]).execute(
        "SELECT id, name, location, encrypted FROM stored_file WHERE store = 'folder' AND location NOT LIKE '.%'"):
    try:
        content = (source / "files" / place).read_bytes()
        content = keys.decrypt(content) if encrypted else content
    except (OSError, InvalidToken):
        print("missing, damaged or another key:", place)
        bad += 1
        continue
    new = target / place[:4] / (str(number) + " " + re.sub(r"[^\w.-]+", "_", name))
    new.parent.mkdir(parents=True, exist_ok=True)
    new.write_bytes(content)
    good += 1
print(good, "files decrypted,", bad, "not")
```

Jede verschlüsselte Datei ist ein [Fernet](https://cryptography.io/en/latest/fernet/)-Token, ein offenes Format, das Bibliotheken vieler Sprachen lesen. Ohne `VH_DATA_KEY` kann sie niemand lesen, auch nicht mit dem Sicherungsschlüssel. Bei der Desktop-App steht der Schlüssel in der Datei `data.key` neben der Datenbank, und ihre verschlüsselten Sicherungen enthalten ihn in `manifest.json` (`data_key`).

### Docs

*Einstellungen › Docs* (nur Vorstand) verbindet **Docs**, die eigene Dokumentenablage des Vereins. Das ist freiwillig: Ohne Docs arbeitet Vereinsheim wie bisher. Die Desktop-App nutzt es nicht.

**Was es tut.** Vereinsheim legt lesbare Kopien der Arten von Unterlagen, die du auswählst, in Docs ab. Docs liest ihren Text, und so lassen sie sich hier unter *Verein › Unterlagen* durchsuchen. Das Original bleibt in Vereinsheim; die Kopie folgt ihm: Wird eine Unterlage ersetzt, wird auch die Kopie ersetzt, wird sie gelöscht, geht auch die Kopie.

**Was dorthin geht,** wählst du je Art einzeln. Anfangs eingeschaltet: Kassenbelege, Protokolle, Zuwendungsbestätigungen. Anfangs aus: Anhänge von Sitzungen, Aufnahmeanträge und andere Unterlagen der Mitglieder, Erklärungen der Übungsleiter, Nachweise und Lizenzen. SEPA-Dateien, Kontoauszüge, Mitgliederlisten und Fotos für die Website gehen nie an Docs.

!!! warning "Lesbar heißt lesbar"
    Docs speichert die Kopien unverschlüsselt, damit man sie durchsuchen kann. Wer an den Server oder an die Sicherungen von Docs kommt, kann sie lesen. Schalte nur ein, wofür das in Ordnung ist.

**Verbinden:**

1. Auf dem Server dafür sorgen, dass Vereinsheim Docs erreicht ([Docs](../ops/docs.md) unter Betrieb).
2. In Docs unter *Administration › Apps* ein Dienst-Token für die App `vereinsheim` erstellen. Es wird einmal gezeigt.
3. Hier unter *Einstellungen › Docs* die Arten auswählen, das Token einfügen, die Adresse prüfen, *Docs verbinden*. Die vorgegebene Adresse passt, wenn beide auf demselben Server laufen. Schon vorhandene Unterlagen gehen im Hintergrund mit; die Seite zählt sie. Unterlagen eines ausgeschalteten Moduls werden nicht gesendet.

**Suchen und öffnen.** *Verein › Unterlagen* sucht Wörter in den Unterlagen und in ihren Namen. Jede Person findet nur, was sie hier öffnen darf: die Kasse die Belege, eine Kassenführung nur die der eigenen Kasse und so weiter. *Öffnen* speichert das Original aus Vereinsheim. Ein Konto in Docs braucht dafür niemand, und ein Konto dort mit demselben Anmeldenamen öffnet nichts. Das Menü zeigt die Seite denen, für die etwas dabei sein kann. Je Art stehen die ersten 20 da, aus den 500 besten Treffern; mit mehr Wörtern wird es genauer. Im Protokoll steht, dass jemand gesucht hat, nicht wonach. Neue Unterlagen sind nach einigen Minuten auffindbar. Läuft Docs nicht, fehlt nur die Suche; jede Unterlage lässt sich weiter dort öffnen, wo sie hingehört.

**Belege auslesen.** Solange *Kassenbelege* an Docs gehen, liest Docs auch den Beleg einer neuen Buchung im Kassenbuch sofort und schlägt Betrag und Datum vor ([Handkasse](#handkasse), *Buchen*). Dafür speichert es nichts; die Kopie geht erst dorthin, wenn gebucht ist. Wer die Datenschutzerklärung aus Vereinsheim veröffentlicht, veröffentlicht sie neu: Ihr Text nennt das.

**In Docs selbst lesen.** Die Administratoren von Docs können dort einer Gruppe das Leserecht auf die Unterlagen von Vereinsheim geben (in Docs *Administration › Personen › Gruppen*). Anfangs hat es niemand. Die Mitglieder der Gruppe finden und lesen in Docs alle Kopien, gleich welche Rolle sie hier haben: alle Arten zusammen, auch Unterlagen Archivierter und ausgeschalteter Module. Ändern oder löschen können sie nichts. Hier im Protokoll steht nicht, was sie dort öffnen. Das Recht nur Leuten geben, die all das sehen dürfen.

**Läuft Docs gerade nicht,** geht nichts verloren: Vereinsheim versucht es wieder, zuerst nach einer Minute, später jede halbe Stunde, und die Seite sagt es. *Jetzt abgleichen und senden* versucht es sofort. Unterlagen, die Docs nicht annimmt (zum Beispiel, weil seine Prüfung aktive Inhalte findet), stehen mit dem Grund in einer Liste und bleiben nur hier; einmal am Tag wird es noch einmal versucht, höchstens zehnmal. Ein geänderter Text oder Name kommt innerhalb eines Tages im Titel in Docs an.

**Ausschalten und trennen.** Eine ausgeschaltete Art, eine gelöschte Unterlage und *Trennen* bringen die Kopien in den Papierkorb von Docs, wo sie niemand öffnen kann und der sich nach 30 Tagen selbst leert. Mit *Trennen* endet auch das Leserecht, das Gruppen in Docs haben. Gibt es Docs nicht mehr, vergisst *Docs gibt es nicht mehr* die Verbindung, ohne darauf zu warten.

**Nach dem Einspielen einer Sicherung** hält die Verbindung an, weil der eingespielte Stand älter sein kann als Docs. Ist es nur eine Probe-Installation, *Verbindung hier vergessen* wählen: Docs bleibt, wie es ist. *Fortsetzen* ist für die Installation, mit der der Verein weiterarbeitet; es nennt zuerst, wie viele Unterlagen in Docs hier nicht bekannt sind, bevor es sie dort in den Papierkorb bringt.

**Datenschutzerklärung:** Ist Docs verbunden, nennt die erzeugte Erklärung die Ablage und die Arten. Bitte eine neue Fassung veröffentlichen. Läuft Docs bei einem Anbieter und nicht auf dem eigenen Server des Vereins, den Anbieter bei den weiteren Empfängern nennen.

### VPN

*Einstellungen › VPN* (nur Vorstand) lässt Leute die Verwaltung von überall erreichen. Wegen der Bankdaten lässt sie sich aus dem Internet nicht öffnen; das VPN ist der geschlossene Weg dorthin für alle, die du einlädst. Wer den Server betreut, schaltet es einmal ein ([VPN](../ops/vpn.md) unter Betrieb). Die Desktop-App braucht es nicht.

**Jemanden einladen:**

1. Konto wählen, das Gerät benennen („Annas Handy“), *QR-Code erstellen*. Das Konto muss es schon geben (*Einstellungen › Verwaltungsnutzer*).
2. Auf dem Handy: die kostenlose App **WireGuard** installieren, auf „+“ tippen, den QR-Code wählen, scannen, die Verbindung einschalten.
3. Die Adresse der Verwaltung im Browser öffnen und wie gewohnt anmelden. Die Seite sagt *Verbunden*, sobald das Handy das VPN erreicht hat.

Für einen Rechner gibt *Als Datei speichern* dasselbe als Datei für WireGuard unter Windows, macOS oder Linux. Die Datei nach dem Importieren löschen.

**Ein Code je Gerät,** nur einmal gezeigt und nirgends gespeichert. Wer ihn hat, kommt ins VPN, aber noch in kein Konto: Anmelden muss man sich trotzdem. Lass die Person ihn deshalb von deinem Bildschirm scannen und verschicke kein Foto davon. Ging er verloren oder gibt es ein neues Handy, erstellt *Neuer QR-Code* einen anderen, und der alte gilt nicht mehr.

**Sperren.** *Sperren* trennt das Gerät nach wenigen Sekunden, zum Beispiel, wenn ein Handy verloren ging; *Wieder zulassen* nimmt das zurück, mit demselben QR-Code. *Löschen* ist endgültig. Ein deaktiviertes Konto oder eines ohne Rolle nimmt seine Zugänge mit, ein gelöschtes auch; wer den Vorstand verlässt, aber eine andere Rolle behält, behält auch den Zugang, bis du ihn sperrst. Der erste Zugang, auf dem Server erstellt, gehört zu keinem Konto: Ordne ihn in der Liste zu, sonst bleibt er, wenn die Person geht. *Neuer QR-Code* lässt einen gesperrten Zugang mit dem neuen Code wieder zu. Sperrst du den Zugang, über den du gerade verbunden bist, verlierst du selbst die Verbindung.

**Gut zu wissen:** Das VPN darf eingeschaltet bleiben: Nur Vereinsheim geht hindurch, alles andere auf dem Handy nimmt seinen gewohnten Weg. Die Liste zeigt nur dem Vorstand, wann jedes Gerät zuletzt verbunden war; was jemand tut, wird dort nicht festgehalten.

### Mein Konto

Dein Name, deine E-Mail, deine Sprache und dein Passwort (zum Ändern wird das aktuelle gebraucht, das neue zweimal). Ein neues Passwort meldet dich auf deinen anderen Geräten ab.

## Umstieg auf Vereinsheim

*Einstellungen › Einrichten* hilft einem Verein beim Umstieg und beim Anpassen an sich selbst: Name, Farben und Logo, Bereiche und Gruppen mit Ansprechpartnern, Beitragseinstellungen und -sätze, Entwürfe der Zustimmungstexte und die Mitgliederliste. Jeder Teil ist optional; nimm, was hilft, und lass den Rest.

### Die Einrichtungsdatei von einem KI-Assistenten

1. Auf *Einstellungen › Einrichten* den Prompt kopieren (*Prompt kopieren*) oder unten nehmen.
2. In einen KI-Assistenten deiner Wahl einfügen. Er fragt nach der Vereinsseite und nach eurem Material: Flyer, Broschüren, Beitragsordnung, Satzung, Datenschutzhinweise. Lade hoch oder füge ein, was du hast.
3. Der Assistent antwortet mit einer Einrichtungsdatei (JSON), als Codeblock und, wo er kann, als Datei `vereinsheim-setup.json` zum Herunterladen. Was er nicht weiß, lässt er weg und nennt es als offene Frage; was er selbst abgeleitet hat, steht unter den Vermutungen.
4. Die Antwort als Datei speichern (oder kopieren), dann in Vereinsheim *Einrichtungsdatei wählen* (oder einfügen) und *Prüfen*. Die Vorschau zeigt, was angelegt, geändert, unverändert gelassen oder übersprungen würde, und jeden Wert, der nicht verstanden wurde. Noch wird nichts geschrieben. Vor dem Übernehmen prüfen:
   - Schritte, die der Assistent vermutet hat, sind als *vermutet* markiert, mit seiner Begründung; seine offenen Fragen, Hinweise und die Logo-Adresse stehen ebenfalls da;
   - die IBAN des Vereins steht vollständig da: Ziffer für Ziffer mit dem Kontoauszug vergleichen;
   - Werte aus dem Beispiel im Prompt werden abgelehnt (seine IBAN und Gläubiger-ID) oder markiert (seine Namen): Der Assistent hat abgeschrieben statt gelesen.
5. *Übernehmen* übernimmt, was die Vorschau zeigt, mit denselben Prüfungen wie die Formulare. Ein falscher Wert (etwa eine vertippte IBAN) wird ausgelassen und genannt; der Rest wird übernommen. Ein Beitragssatz oder Zustimmungstext mit einem falschen Wert wird ganz ausgelassen (ohne seinen Bereich würde ein Bereichsbeitrag zum Grundbeitrag); bei Beschreibungen und Ansprechpartnern nur der Wert. Eine Datei leert nie einen Wert: `null` wird nicht beachtet. Auch eine Datei nur mit Hinweisen oder der Logo-Adresse lässt sich übernehmen.

**Danach**

- **Logo:** Der Assistent nennt nur, wo das Logo liegt (*Logo gefunden unter*). Herunterladen und unter *Einstellungen › Aussehen* hochladen (höchstens 200 KB).
- **Zustimmungstexte** gehen nie aus der Datei direkt live: Sie warten als Entwürfe auf der Einrichtungsseite. Jeden lesen und korrigieren, dann *Veröffentlichen*, oder *Verwerfen*. Veröffentlichen macht eine neue Fassung, der die Mitglieder zustimmen sollen (*Zustimmungen*); über einem schon veröffentlichten Text fragt Vereinsheim vorher, denn dann müssen alle Mitglieder erneut zustimmen. Ohne `topic` wird der Schlüssel aus dem Titel gebildet. Ein Link auf die **Nutzungsbedingungen** des Vereins (`terms.terms_url`) wartet genauso als Entwurf, mit der Wahl, ob bestehende Mitglieder gefragt werden; die Links auf Datenschutzhinweise und Impressum gelten sofort.
- **Ansprechpartner** werden unter den heutigen Mitgliedern per Name gesucht und mit Mitgliedsnummer und Geburtsjahr gezeigt. Nicht gefundene Namen und Namen, die mehrere Mitglieder tragen, stehen als offen in einer Liste; die Mitgliederliste einlesen und dieselbe Datei noch einmal übernehmen, oder die Person unter *Struktur* wählen.
- **Beitragssätze ohne Beginn** gelten ab dem laufenden Abrechnungszeitraum; die Vorschau sagt es.
- **Hinweise und offene Fragen** des Assistenten bleiben auf der Einrichtungsseite, bis du sie ausblendest. Eine spätere Datei ersetzt nur, was sie selbst enthält: Ihre Hinweise ersetzen die Hinweise, aber Logo-Adresse und Fragen der früheren Datei bleiben, wenn sie keine hat; einen ersetzten Entwurf nennt die Vorschau.
- **Ändern oder rückgängig machen:** Alles, was die Datei gesetzt hat, wird wie gewohnt geändert oder entfernt (*Struktur*, *Beiträge*, *Einstellungen*). Dieselbe Datei noch einmal übernommen ändert nichts; eine korrigierte Datei ändert nur, was abweicht (Bereiche, Gruppen und Kategorien werden am Namen erkannt, Sätze an Art, Bereich, Kategorie und Beginn).

**Der Prompt** (derselbe Text steht auf der Einrichtungsseite, deutsch und englisch):

```text
Du hilfst einem Sportverein beim Umstieg auf Vereinsheim, seine neue Vereinsverwaltung. Deine Aufgabe:
sammle, was der Verein schon veröffentlicht hat, und schreibe daraus EINE Einrichtungsdatei (JSON), die Vereinsheim
einliest. Der Vorstand prüft eine Vorschau, bevor etwas übernommen wird.

1. Frag mich nach der Adresse der Vereinsseite und nach allem, was ich hochladen kann: Flyer, Broschüren,
   Beitragsordnung, Satzung, Datenschutzhinweise, Vereinsregeln, Aufnahmeantrag. Lies alles (auch die Seiten der
   Website zu Abteilungen, Trainingszeiten, Ansprechpartnern und Beiträgen). Wenn du keine Webseiten öffnen kannst,
   bitte mich, den Text einzufügen.
2. Übernimm nur, was im Material steht. Erfinde nichts und übernimm nie einen Wert aus dem Beispiel unten: Lass ein
   Feld weg, das du nicht kennst, und schreib die Frage in "open_questions". Wenn du etwas ableitest, das nicht
   ausdrücklich dasteht (eine Farbe aus dem Logo, ein Abrechnungszeitraum aus Beträgen), trag es mit seinem Pfad
   (z. B. "fees.rates[2].amount") und kurzer Begründung in "guesses" ein. Jeder Teil und jedes Feld ist optional.
3. Verein: Name, Kurzname und Farben (#rrggbb). Frag mich, in welcher Währung der Verein seine Beiträge erhebt,
   wenn das Material es nicht zeigt, und gib sie als "club.currency" an (ISO-4217-Code: EUR, CHF, GBP, USD, …). In
   "club.logo_url" die vollständige Adresse (https://…) der besten Logo-Datei, die du findest (SVG oder PNG,
   höchstens 200 KB); der Vorstand lädt sie herunter und in Vereinsheim hoch. "club.address_form": "du", wenn die
   Texte des Vereins Mitglieder duzen (du, dein), "sie", wenn sie siezen (Sie, Ihr); weglassen, wenn das Material es
   nicht zeigt.
4. Bereiche (Abteilungen) mit ihren Trainingsgruppen; "groups" auf oberster Ebene sind Gruppen ohne Bereich.
   Beschreibungen höchstens 500 Zeichen (Trainingszeiten, Ort).
5. Beiträge ("fees"):
   - "settings": "period_months" sagt, wie oft Beiträge eingezogen werden: alle 1, 3, 6 oder 12 Monate. Name, IBAN,
     BIC und Gläubiger-ID des Vereins nur, wenn sie in den eigenen Unterlagen des Vereins stehen (z. B. im
     Aufnahmeantrag). "direct_debit": true nur, wenn der Verein Beiträge per SEPA-Lastschrift einzieht (nur in
     Euro); sonst false. Außerhalb des Euro und ohne IBAN kommt das Vereinskonto für Überweisungen in
     "account_details". "year_start_month", "notice_weeks", "proration", "remittance" und "admission_from" nur, wenn
     das Material es sagt. "family_cap": true nur, wenn das Material sagt, dass eine Familie nie mehr zahlt als ihre
     Mitglieder einzeln (Familienbeitrag gedeckelt auf die Summe der Einzelbeiträge).
   - "categories": Mitglieder mit eigenen Beiträgen. Nach Alter mit "age_from" und "age_to" (ganze Jahre; es zählt
     das Alter am ersten Tag des Abrechnungszeitraums). Kategorien, die nicht vom Alter abhängen, etwa Rentner,
     Studenten oder passive Mitglieder: nur den "name" angeben; der Vorstand ordnet die Mitglieder zu.
   - "rates": "kind" ist "person" (Beitrag eines Mitglieds), "family" (ein Beitrag für die ganze Familie statt der
     Einzelbeiträge) oder "admission" (einmalige Aufnahmegebühr). Ohne "department" ist es der Grundbeitrag des
     Vereins; mit "department" der Beitrag dieses Bereichs, der zum Grundbeitrag dazukommt. "category" nennt eine
     Kategorie aus der Datei; ohne sie ist es der Standardsatz. "amount" in der Währung des Vereins wie im Material,
     immer als Text mit Dezimalpunkt ("60.00"), mit "per": "period" (ein Abrechnungszeitraum), "month", "quarter",
     "half_year" oder
     "year"; Aufnahmegebühren "once". Vereinsheim rechnet den Betrag auf den Abrechnungszeitraum um. "valid_from" ist
     der erste Tag (JJJJ-MM-TT); sagt das Material nichts, lass es weg (Vereinsheim nimmt dann den Beginn des
     laufenden Abrechnungszeitraums) und frag in "open_questions" nach.
6. Ansprechpartner ("contact", "deputy" des Vereins, eines Bereichs oder einer Gruppe): nur Personen, die der Verein
   öffentlich nennt, geschrieben „Vorname Nachname“. Vereinsheim findet sie unter den Mitgliedern, sobald die
   Mitgliederliste eingelesen ist.
7. Zustimmungstexte ("consents"): Übernimm Datenschutzhinweise, Vereinsregeln und Foto-Einwilligung des Vereins als
   Entwürfe, je Sprache ("de", und "en", wenn es eine englische Fassung gibt) mit "title" und "body". "topic" ist ein
   kurzer Schlüssel wie "privacy", "rules", "photos" oder "data_use"; fehlt er, bildet Vereinsheim ihn aus dem Titel.
   "required": true nur, wenn Mitglieder zustimmen müssen. Die Entwürfe werden nicht automatisch veröffentlicht; der
   Vorstand liest und veröffentlicht sie. Hat der Verein keinen Text, darfst du einen kurzen Entwurf schreiben und
   ihn in "guesses" aufführen. Das ist keine Rechtsberatung.
8. "letterhead": Anschrift und Kontakt des Vereins, wie sie auf seinen Briefen stehen ("sender", je Zeile eins), und
   bis zu drei Spalten für die Fußzeile ("footer": Vorstand, Bank, Registergericht und Steuernummer), nur wie der
   Verein sie veröffentlicht (meist im Impressum). "terms": die Adressen der eigenen Seiten des Vereins mit
   Nutzungsbedingungen, Datenschutzhinweisen und Impressum, wenn es sie gibt. "modules" nur, wenn ich dir sage, welche
   Teile von Vereinsheim der Verein nutzen will.
9. Mitgliederdaten gehören nicht hierher. Frag nicht nach Mitgliederlisten, Adressen oder Bankdaten von Mitgliedern
   und verwende sie nicht: Die Mitgliederliste wird in Vereinsheim selbst eingelesen (Einstellungen › Einrichten, mit
   einer Vorlage für Excel oder LibreOffice). Füge ich personenbezogene Daten von Mitgliedern ein, erinnere mich
   daran.
10. Schreib "notes", "open_questions" und die Begründungen in "guesses" auf Deutsch. Daten immer als JJJJ-MM-TT.
11. Antworte mit genau einem JSON-Codeblock, der die Einrichtungsdatei enthält, und nenne danach die offenen Fragen
    in einfachen Worten. Wenn du Dateien erstellen kannst, gib mir die Datei zusätzlich als „vereinsheim-setup.json“
    zum Herunterladen. Sag mir: „Lade die Datei in Vereinsheim unter Einstellungen › Einrichten hoch, prüfe die
    Vorschau und übernimm sie dann.“

Die Felder (alle optional, Schlüssel englisch):
format "vereinsheim-setup", version 1
source: website (https://…), documents [Dateinamen], made_on
club: name (≤ 120 Zeichen), short_name (≤ 40), primary, accent (#rrggbb), logo_url (https://…),
      currency (ISO 4217: "EUR", "CHF", "GBP", "USD", …), address_form ("sie" oder "du")
contacts: contact, deputy („Vorname Nachname“)
departments[]: name, description (≤ 500), contact, deputy,
               groups[]: name, description (≤ 500), contact, deputy
groups[]: name, description, contact, deputy (Gruppen ohne Bereich)
fees.settings: period_months (1, 3, 6 oder 12), year_start_month (1–12), notice_weeks (0–52),
               proration ("month" oder "period"), family_cap (true oder false), creditor_name (≤ 70), creditor_iban,
               creditor_bic, creditor_id,
               remittance (≤ 140), admission_from (JJJJ-MM-TT), direct_debit (true oder false),
               account_details (≤ 200, das Konto des Vereins, wenn es keine IBAN hat)
fees.categories[]: name, age_from, age_to (ganze Jahre 0–120), sort
fees.rates[]: kind ("person", "family", "admission"), department, category, amount ("60.00"),
              per ("period", "month", "quarter", "half_year", "year"; Aufnahme: "once"), valid_from (JJJJ-MM-TT)
consents[]: topic (Kleinbuchstaben, Ziffern, _), required (true oder false),
            content {"de" / "en": {title (≤ 200), body (≤ 20 000)}}
letterhead: sender (≤ 8 Zeilen, \n dazwischen), footer [≤ 3 Spalten, je ≤ 4 Zeilen]
terms: terms_url, privacy_url, imprint_url (https://…)
modules: fees, portal, attendance, messages (true oder false)
notes[], open_questions[] (je ≤ 1000 Zeichen), guesses[]: path, note

Beispiel (nur die Form: Verein, Personen und Bankdaten sind erfunden und gehören nie in die Datei):
{
  "format": "vereinsheim-setup",
  "version": 1,
  "source": {"website": "https://www.tsv-beispiel.de", "documents": ["Flyer 2026.pdf", "Beitragsordnung.pdf"]},
  "club": {"name": "TSV Beispielstadt 1898 e. V.", "short_name": "TSV Beispielstadt",
           "primary": "#1f5fa8", "accent": "#f2b632", "logo_url": "https://www.tsv-beispiel.de/logo.png",
           "currency": "EUR", "address_form": "du"},
  "contacts": {"contact": "Erika Mustermann", "deputy": "Max Mustermann"},
  "departments": [
    {"name": "Turnen", "description": "Kinder- und Erwachsenenturnen", "contact": "Erika Mustermann",
     "groups": [{"name": "Kinderturnen 4-6", "description": "Mo 16:00, Halle 1", "contact": "Max Mustermann"}]}
  ],
  "groups": [{"name": "Lauftreff", "description": "Sa 9:00, Parkplatz am Stadion"}],
  "fees": {
    "settings": {"period_months": 6, "creditor_name": "TSV Beispielstadt 1898 e. V.",
                 "creditor_iban": "DE02120300000000202051", "creditor_id": "DE98ZZZ09999999999"},
    "categories": [{"name": "Kinder", "age_from": 0, "age_to": 17}, {"name": "Passiv"}],
    "rates": [
      {"kind": "person", "amount": "60.00", "per": "period", "valid_from": "2027-01-01"},
      {"kind": "person", "category": "Kinder", "amount": "5.00", "per": "month", "valid_from": "2027-01-01"},
      {"kind": "person", "department": "Turnen", "amount": "24.00", "per": "year"},
      {"kind": "family", "amount": "120.00", "per": "period", "valid_from": "2027-01-01"},
      {"kind": "admission", "amount": "20.00", "per": "once", "valid_from": "2027-01-01"}
    ]
  },
  "consents": [
    {"topic": "privacy", "required": true,
     "content": {"de": {"title": "Datenschutzhinweise", "body": "Wir verarbeiten …"}}},
    {"topic": "photos", "required": false,
     "content": {"de": {"title": "Fotos", "body": "Ich bin einverstanden, dass …"}}}
  ],
  "letterhead": {"sender": "Sportplatzweg 1\n12345 Beispielstadt\ninfo@tsv-beispiel.de",
                 "footer": ["Vorstand: Erika Mustermann, Max Mustermann", "Amtsgericht Beispielstadt VR 1234"]},
  "terms": {"privacy_url": "https://www.tsv-beispiel.de/datenschutz", "imprint_url": "https://www.tsv-beispiel.de/impressum"},
  "notes": ["Die Beitragsordnung von 2024 ist die neueste."],
  "open_questions": ["Seit wann gilt der Bereichsbeitrag für Turnen?"],
  "guesses": [{"path": "club.accent", "note": "aus dem Logo abgelesen"}]
}
```

Das Format beschreibt sein JSON-Schema genau: *Schema herunterladen* auf der Einrichtungsseite (`GET /api/v1/setup/schema`).

### Die Mitgliederliste

Mitgliederdaten werden in Vereinsheim eingelesen, nie über die KI: Namen, Adressen oder Bankdaten von Mitgliedern nicht in einen öffentlichen KI-Dienst einfügen.

1. Wer eine neue Liste anfängt: *Vorlage herunterladen* (Excel, öffnet auch in LibreOffice und OpenOffice; oder CSV). Das Blatt *Hinweise* erklärt jede Spalte und zeigt ein Beispiel; das Blatt *Mitglieder* ist leer, und jede ausgefüllte Zeile wird eingelesen. In der CSV-Vorlage beginnt die Beispielzeile mit `#Beispiel (wird übersprungen)`; nur genau diese Zeile wird übersprungen. Beim Kopieren aus einer anderen Liste *Inhalte einfügen › Nur Werte* nehmen, damit führende Nullen (PLZ, Telefon) bleiben.
2. Eine vorhandene Liste oder der Export der bisherigen Vereinssoftware geht auch: CSV (UTF-8, UTF-16 oder Windows-1252, getrennt durch Semikolon, Komma oder Tab; die Excel-Zeile `sep=;` wird verstanden) oder Excel (.xlsx), bis 10 000 Zeilen. Alte .xls- und .ods-Dateien vorher als .xlsx oder CSV speichern.
3. *Mitgliederliste wählen*. Vereinsheim errät jede Spalte aus ihrer Überschrift (deutsch oder englisch); eine Spalte mit ihrer Auswahl korrigieren oder *(nicht übernehmen)* wählen. Nötig sind Vor- und Nachname (oder eine Spalte mit dem ganzen Namen) und der Eintritt; für Zeilen ohne Eintritt lässt sich ein Tag für alle angeben.
4. Die Vorschau zeigt die ersten Zeilen so, wie sie eingelesen werden, und jede Zeile, die nicht einfach passt: Probleme (Name oder Eintritt fehlt, ein Datum ist keins, ein zweistelliges Jahr, eine falsche IBAN, eine Mitgliedsnummer oder Mandatsreferenz, die vergeben ist oder zweimal in der Datei steht, ein nicht geschlossenes Anführungszeichen) und mögliche Doppelte (gleicher Name und Geburtstag wie ein Mitglied oder eine frühere Zeile; ein fehlender Geburtstag zählt als „vielleicht dieselbe Person“). Zeilen mit Problemen werden übersprungen; in der Datei korrigieren und noch einmal einlesen.
5. **Bereiche und Gruppen**, die die Liste nennt, Vereinsheim aber nicht kennt, werden gezählt („Fußball: 212 Zeilen“). *Anlegen* legt sie an; *Ohne sie einlesen* übernimmt die Zeilen ohne diese Bereiche. Eine Zelle wie „Reha, Herz“ wird zuerst als ein Name gesucht, dann an Kommas und Schrägstrichen geteilt.
6. **Familien:** Zeilen mit gleichem Text in *Familie* werden eine Familie, aber nur aus Mitgliedern dieses Imports (oder vorhandenen Mitgliedern mit gleichem Geburtstag oder gleicher Mitgliedsnummer), und mindestens zwei. Den Text eindeutig wählen, z. B. „Mustermann, Musterweg 1“. Die Vorschau zeigt jede Familie mit Mitgliedern und Zahler (wer zuerst eine IBAN hat) und sagt, wenn dann die eigene IBAN einer Person nicht genutzt wird.
7. *Einlesen* legt die guten Zeilen an, schrittweise mit Fortschrittsbalken. Es lässt sich nicht als Ganzes rückgängig machen; die eingelesenen Mitglieder sind mit dem Import markiert, *Eingelesene Mitglieder zeigen* listet sie. Bricht der Import ab (Verbindung weg), macht *Fortsetzen* dort weiter; schon eingelesene Zeilen werden nie doppelt angelegt.

**Gut zu wissen**

- Dieselbe Datei noch einmal einlesen verdoppelt niemanden: Wer schon da ist, zählt als doppelt und wird übersprungen. Auch mit *Mögliche Doppelte auch einlesen* wird eine Zeile mit gleichem Namen, Geburtstag und gleicher Mitgliedsnummer wie ein Mitglied nie doppelt angelegt.
- Daten als `20.12.2026` oder `2026-12-20`, Jahre 1900 bis 2100. Ohne Kontoinhaber wird der Name des Mitglieds eingetragen; bei Kindern prüfen. Eine IBAN ohne Mandatsdatum wird übernommen, aber erst eingezogen, wenn das Datum des unterschriebenen Mandats eingetragen ist; die Vorschau zählt diese Zeilen.
- Mit Handy und Festnetz wird das Handy die Telefonnummer (WhatsApp, SMS), das Festnetz kommt in die Bemerkungen.
- Zellen, die mit `=`, `+`, `-` oder `@` beginnen, bleiben, wie sie sind; jeder Export von Vereinsheim entschärft sie (siehe *Auswertungen*).
- Ein versehentlich eingelesenes Mitglied auf seiner Seite löschen (*Löschen*).

## Auswertungen

Unter **Auswertungen** (Modul *Exporte und Statistik*, unter Einstellungen › Module standardmäßig eingeschaltet) stehen die Mitgliederstatistik, die Bestandserhebung und der Mitgliederexport. Statistik und Bestandserhebung lesen Vorstand, Kasse und Mitgliederverwaltung; Mitgliederlisten exportieren und Altersgruppen ändern Vorstand, Kasse und Mitgliederverwaltung; Bankspalten nur Vorstand und Kasse.

### Statistik

Den Tag wählen (*Stichtag*, vorgegeben heute). Die Seite zeigt die Mitglieder an diesem Tag, das Durchschnittsalter, die durchschnittlichen Mitgliedsjahre (alle Zeiten zusammen) und die durchschnittlichen Jahre der laufenden Mitgliedschaft, dann:

- **Ein- und Austritte pro Jahr** als Diagramm und Tabelle, mit den Mitgliedern am 1. Januar jedes Jahres. Eine Mitgliedschaft zählt als Eintritt im Jahr ihres Beginns und als Austritt im Jahr ihres letzten Tags.
- **Abteilungen, Gruppen, Geschlecht, Beitragskategorien, Altersgruppen und Mitgliedsjahre**, jeweils als Tabelle mit Balken. Wer in zwei Abteilungen ist, zählt in beiden. Mitgliedsjahre zählen alle Zeiten zusammen (wer zwei Jahre weg war und wiederkam, behält die Jahre davor); *Jahre der laufenden Mitgliedschaft* zählt nur die Zeit seit dem letzten Eintritt.
- **Altersverteilung** in Fünf-Jahres-Schritten (*Als Tabelle* zeigt die Zahlen).

Zahlen für einen früheren Tag stimmen: Vereinsheim zählt die Mitgliedschaftszeiten, wer ausgetreten und wieder eingetreten ist, zählt also nur in den Zeiten seiner Mitgliedschaft, Abteilungen und Gruppen nach ihren eigenen Daten. Ein Rücktritt vor Beginn zählt nie. *Excel* und *CSV* laden die Tabellen herunter (nur Zahlen, keine Namen).

**Altersgruppen:** unten unter *Altersgruppen* (Vorstand und Kasse), als Untergrenzen durch Kommas getrennt, beginnend mit 0. Vorgegeben sind `0, 7, 15, 19, 27, 41, 61`, die Gruppen der Sportverbände: bis 6, 7–14, 15–18, 19–26, 27–40, 41–60, 61 und älter.

### Bestandserhebung

Die Tabelle, die die meisten Verbände einmal im Jahr abfragen (Bestandserhebung des Landessportbunds): Mitglieder nach Altersgruppe und Geschlecht, für den Gesamtverein und jede Abteilung, vorgegeben zum 1. Januar. Das Alter zählt als *Jahr des Stichtags minus Geburtsjahr*, wie bei den Verbänden (wer 2020 geboren ist, ist in der Erhebung 2027 sieben); unter *Altersgruppen und Alterszählung der Bestandserhebung* lässt sich auf das genaue Alter am Stichtag umstellen und lassen sich eigene Gruppen für die Erhebung setzen. Mitglieder ohne Geburtstag stehen in einer eigenen Zeile, Mitglieder ohne Geschlecht in der Spalte *ohne Angabe*. Herunterladen als Excel (ein Blatt je Abteilung) oder CSV.

### Mitgliederexport

1. **Wer:** dieselben Filter wie in der Mitgliederliste (Suche, Status, Abteilung, Gruppe) und mehr: Beitragskategorie, Geschlecht, Alter von/bis, ein *Stichtag* (sonst heute), Eintritt oder Austritt zwischen zwei Tagen, die Antwort auf eine Zustimmung (*zugestimmt* oder *nicht zugestimmt*, auch ohne Antwort; braucht die Rolle Mitgliederverwaltung) und die Reihenfolge. Eine Datei zeigt einen Tag: Status, Abteilungen, Gruppen, Alter und Beitragskategorie sind die des Stichtags (wer später geboren ist, hat kein Alter). *Exportieren* in der Mitgliederliste öffnet diese Seite mit den Filtern der Liste (auch dem Filter eines Listenimports). Die Zahl der Mitglieder steht sofort da.
2. **Spalten:** die Spalten ankreuzen. Eine **Vorlage** setzt sie auf einmal; *Meldung Landessportbund* (Jahrgang, Geschlecht, Abteilung) und *Kontaktliste* sind dabei. Die eigene Auswahl lässt sich unter einem Namen speichern, eine Vorlage löschen. Bankspalten können nur Vorstand und Kasse exportieren. Die **IBAN** ist maskiert (`DE89 •••• 3000`), außer *Vollständige IBANs* ist angehakt; das können nur Vorstand und Kasse.
3. **Datei:** Excel (.xlsx) oder CSV mit UTF-8 (Excel ab 2016, LibreOffice) oder Windows-1252 (ältere Programme; Zeichen, die es nicht kennt, werden zu `?`), getrennt durch Semikolon (deutsches Excel), Komma oder Tabulator. Daten sind in Excel echte Datumswerte, in CSV `2026-12-20`.
4. *Exportieren* bereitet die Datei im Hintergrund vor (bei langen Listen mit Fortschritt); dann holt *Datei speichern* sie ab. Die Datei liegt nur bis zum Abholen verschlüsselt auf dem Server (nie in einer Sicherung), und nur wer sie angefordert hat, kann sie abholen; *Noch einmal speichern* speichert sie erneut, solange die Seite offen ist. Nach einem Neuladen zeigt *Noch nicht gespeicherte Exporte* die eigenen Dateien der letzten Stunde; eine nicht abgeholte Datei wird nach einer Stunde gelöscht.

**Gut zu wissen**

- Keine Zelle wird je als Formel ausgeführt (ein im Aufnahmeportal als `=HYPERLINK(…)` eingetippter Name bleibt Text): In Excel-Dateien ist jeder Text eine Textzelle; in CSV-Dateien, die keine Typen kennen, bekommt eine Zelle, die mit `=`, `+`, `-`, `@` (auch in voller Breite), einem Tabulator oder Zeilenumbruch beginnt, ein Apostroph davor. Das gilt auch für Telefonnummern wie `'+49 170 …`, die Excel sonst ausrechnen würde.
- Steuerzeichen (aus alten Daten) werden in Excel-Dateien weggelassen; neue Eingaben in Adress- und Kontofeldern lehnen sie ab.
- Jeder Export steht im Prüfprotokoll mit den Namen der Filter und Spalten (und ob vollständige IBANs angefordert wurden), nie mit Werten oder Namen von Mitgliedern.
- Eine Datei mit vollständigen IBANs enthält Bankdaten: auf einem verschlüsselten Laufwerk aufbewahren und löschen, wenn sie nicht mehr gebraucht wird.

## Anwesenheit

Unter **Anwesenheit** (Modul *Anwesenheitslisten*, standardmäßig an) hält der Verein fest, wer bei welchem Training war. Übungsleiter tragen am Handy über ihren persönlichen **Übungsleiter-Link** ein; Vorstand und Mitgliederverwaltung legen den Plan an, korrigieren Einträge und sehen Monat und Statistik.

### Trainingszeiten

*Anwesenheit › Trainingszeiten*: je Gruppe *Wöchentliche Einheit hinzufügen* mit Wochentag, Uhrzeit von–bis, Ort und erstem Tag (wahlweise dem letzten). Jede Woche hat dann eine geplante Einheit; von Hand muss nichts angelegt werden. **Pausen** (Ferien, gesperrte Halle) nehmen die geplanten Einheiten dieser Tage heraus, für eine Gruppe oder alle. Zeiten sind Uhrzeiten des Vereins: Eine Einheit um 18:00 bleibt um 18:00, wenn die Sommerzeit beginnt oder endet.

### Wer auf einer Liste steht

Auf der Liste einer Einheit stehen die Mitglieder der Gruppe **an diesem Tag**: zuerst Übungsleiter und Helfer, dann die Teilnehmer. Wer am 10. in die Gruppe kommt, steht ab dem 10. auf den Listen; wessen Gruppenzugehörigkeit endete, steht auf späteren Listen nicht mehr, bleibt aber auf den Listen der Tage, an denen er da war. Ausgetretene stehen nur bis zu ihrem letzten Tag auf Listen. Wessen Mitgliedschaft an dem Tag ruht, steht am Ende seiner Rolle mit dem Zeichen *ruht*: *Alle übrigen anwesend* lässt ihn aus, wer trotzdem kommt, wird von Hand eingetragen.

### Der Übungsleiter-Link

*Anwesenheit › Übungsleiter-Links* zeigt die Übungsleiter und Helfer von heute (und wer für die Website schreibt). *Link erstellen* macht den persönlichen Link, wahlweise mit einer **PIN** aus 4 bis 8 Ziffern, die das Handy bei jedem neuen Start abfragt; QR-Code zeigen oder Link schicken, er ist nur einmal sichtbar. Ein Link gilt für alle Gruppen, die die Person **heute** leitet: Endet ihre Rolle als Übungsleiter oder Helfer, gilt der Link nicht mehr, und er gilt wieder, wenn sie wieder eine Rolle bekommt. *Neuer Link* ersetzt den Link (der alte gilt nicht mehr), *Sperren* beendet ihn sofort, *PIN* setzt, ändert oder entfernt die PIN. Nach fünf falschen PINs wartet der Link 15 Minuten; nach **20 falschen PINs in Folge** ist er **gesperrt** (in der Liste zu sehen), bis ihr eine neue PIN setzt oder einen neuen Link erzeugt. Links und PINs erzeugen nur Vorstand und Mitgliederverwaltung, auch wenn das Modul Anwesenheit aus ist (ein Link öffnet ganze Gruppen, sobald es an ist); die Website-Redaktion wählt unter *Homepage › Übungsleiter*, wer über welche Abteilung schreibt.

Am Handy öffnet der Übungsleiter den Link einmal und legt die Seite auf den Startbildschirm: Sie öffnet dann wie eine App. Das Handy behält den Link; ein anderer funktionierender Link fragt, bevor er ihn ersetzt, ein Link, der nicht funktioniert, lässt den behaltenen in Ruhe, und ein Link, der *im Moment* nicht funktioniert (gesperrt, Rolle ruht), bleibt und funktioniert wieder, sobald der Vorstand es erlaubt. Nur *Von diesem Gerät entfernen* entfernt ihn, mit den Einträgen, die auf dem Handy warten. Die Teile:

- **Anwesenheit:** die Einheiten von heute und den letzten Tagen, dazu die kommende Woche. Einheit antippen, dann je Person *A* (anwesend), *E* (entschuldigt) oder *F* (gefehlt); *Alle übrigen anwesend* füllt den Rest; *Speichern*. Übungsleiter tragen für **heute und 3 Tage zurück** ein (Einstellung); Älteres korrigiert nur der Vorstand. *Einheit absagen* markiert eine Einheit als ausgefallen, auch bis zu einer Woche im Voraus; Eingetragenes bleibt und kommt zurück, falls sie doch stattfindet. Eine vom Vorstand abgesagte Einheit (oder eine in einer Pause) setzt nur der Vorstand wieder an. Eine Einheit über Mitternacht lässt sich noch am nächsten Morgen eintragen. *Einheit hinzufügen* legt ein Spiel oder Zusatztraining für heute an, wenn der Verein es erlaubt (Einstellung, vorgegeben höchstens 2 je Gruppe und Tag); solche Einheiten sind im Monat als „von Übungsleiter angelegt“ markiert, zum Bestätigen vor der Übungsleiter-Abrechnung.
- **Kein Netz** in der Halle: *Speichern* behält den Eintrag auf dem Handy und sendet ihn, sobald es geht (die Seite zeigt, wie viele Einträge warten, *Noch einmal versuchen* sendet sofort). Einträge warten auch, solange der Server beschäftigt ist oder die PIN neu fragt; verworfen wird nur ein Eintrag, den der Server endgültig ablehnt (inzwischen zu alt, nicht mehr die eigene Gruppe), und die Seite sagt das. Auf dem Handy liegen nur Gruppe, Tag, Mitgliedsnummern und die Häkchen, nie Namen; doppelt gesendet schadet nicht. Ehrlich gesagt: Ohne Verbindung zeigt die Seite nur, was wartet, nicht die Gruppen und Listen – eine installierte und einmal mit Verbindung geöffnete Seite startet auch ohne Netz und bietet *Noch einmal versuchen*; die Listen selbst brauchen das Netz. Kommt die Seite wieder nach vorn, und nach Mitternacht, fragt sie den Tag neu ab.
- **Kontakte:** das Adressbuch der eigenen Gruppen. Namen sehen Übungsleiter immer; **Telefon und E-Mail** (auch von Erziehungsberechtigten und Notfallkontakten, nicht von sonstigen Kontakten) nur von Mitgliedern, die der Zustimmung *Kontaktdaten für Übungsleiter* zugestimmt haben (unter *Anwesenheit › Einstellungen* wählen oder veröffentlichen; ohne sie: nur Namen). *Aufs Handy* speichert eine Person, *Alle aufs Handy* die Gruppe als Kontaktdatei (vCard). Adressen, Geburtstage und Bankdaten werden nie gezeigt.
- **Nachricht:** an die eigenen Gruppen (und deren Eltern), per E-Mail und/oder WhatsApp, als *Information*; *Vereinspflicht* nur, wenn der Verein es erlaubt (Einstellung, vorgegeben aus). Helfer senden nur, wenn der Verein es erlaubt (Einstellung, vorgegeben aus). Es gelten dieselben Regeln wie für den Vorstand: WhatsApp nur an die, die zugestimmt haben, Informationen nicht an Abbestellte. Der Übungsleiter sieht Namen und wer nicht erreicht wird, nicht die Adressen. Ohne WhatsApp-Nummer des Vereins sendet er vom eigenen Handy, ein Tippen je Person – dann landet die Nummer auf seinem Handy, deshalb nur bei Mitgliedern, die *Kontaktdaten für Übungsleiter* zugestimmt haben (und deren Kontakten); die übrigen gelten als „nicht erreicht“ (das Nachrichtenprotokoll sagt, warum) und brauchen E-Mail oder den Vorstand. Höchstens 10 Nachrichten je Übungsleiter in 24 Stunden (ein neuer Link setzt das nicht zurück); jede Nachricht steht im Nachrichtenprotokoll des Vorstands.
- **Statistik:** die eigenen Einheiten und Stunden je Monat und je Gruppe, wie oft jedes Mitglied der heutigen Liste da war, gezählt ab dem Tag, an dem der Übungsleiter die Gruppe übernahm.
- **Website:** wenn die Person für die Website schreibt (siehe *Homepage › Übungsleiter schreiben mit*).

### Ein Training vorab absagen

Ist das Modul *Mitgliederbereich* an, sehen Mitglieder und Eltern dort die nächsten Trainings und tippen bis zum Beginn auf *Kann nicht kommen*; bis dahin lässt es sich auch zurücknehmen. Nach einem Grund wird nicht gefragt. In der Liste des Übungsleiters und im Monat steht dann **kommt nicht** bei der Person, und *Alle übrigen anwesend* trägt sie als entschuldigt ein. Eine Absage ist noch keine Anwesenheit: Wer da war, trägt weiter der Übungsleiter ein. Unter *Anwesenheit › Einstellungen* lässt sich das abschalten. Absagen werden 90 Tage nach dem Training gelöscht.

### Fehlende Zustimmungen in der Liste

Wer einen aktuellen Text unter *Zustimmungen* noch nicht beantwortet hat, trägt in der Liste des Übungsleiters das Zeichen **Zustimmung fehlt**. Antippen zeigt die offenen Texte: Der Übungsleiter erklärt sie oder lässt sie lesen, wählt je Text *stimmt zu* oder *stimmt nicht zu* und speichert. Bei Minderjährigen antwortet ein Elternteil oder eine erziehungsberechtigte Person, deren Name dazugehört. Am Mitglied steht die Antwort mit dem Weg *Übungsleiter*, dessen Namen und dem Zeitpunkt.

- Das Zeichen sehen nur **Übungsleiter** der Gruppe, nicht Helfer, und nur bei Personen, die heute in der Gruppe sind.
- Wer schon geantwortet hat, auch mit Nein, wird nicht noch einmal gefragt; eine gegebene Antwort ändert der Übungsleiter nicht. Das macht der Vorstand am Mitglied oder das Mitglied über seinen Link.
- Einen *Pflicht*-Text kann der Übungsleiter nur als zugestimmt eintragen. Stimmt jemand nicht zu, bleibt er offen, und der Vorstand klärt es.
- Die Zustimmung, die **Telefon und E-Mail im Adressbuch** der Übungsleiter öffnet, fragen Übungsleiter nicht ab, denn sie würden sich den Zugang selbst freischalten. Sie kommt über den Bestätigungslink oder den Vorstand.
- Eintragen geht nur mit Netz. Unter *Anwesenheit › Einstellungen* lässt sich das Ganze abschalten.

### Monat, Korrekturen und Export

*Anwesenheit › Monat*: Gruppe und Monat wählen. Die Tabelle zeigt Personen mal Einheiten (✓ anwesend, e entschuldigt, ✗ gefehlt, · an dem Tag nicht in der Gruppe) mit Summen; *Excel* und *CSV* laden sie herunter. Eine Einheit antippen, um sie an jedem Tag zu korrigieren, Zeiten oder Ort zu ändern, sie abzusagen oder doch stattfinden zu lassen; *Einheit hinzufügen* legt eine einzelne an. Wird eine erfasste Einheit gelöscht, erscheint eine geplante wieder als geplant.

### Statistik

*Anwesenheit › Statistik*: je Jahr die Stunden jedes Übungsleiters und Helfers je Monat (Einheiten, in denen er als anwesend eingetragen ist; Grundlage der späteren Übungsleiter-Abrechnung; die Stunden gelöschter Übungsleiter bleiben, als „(gelöschte Person)“) und je Gruppe die gehaltenen und ausgefallenen Einheiten (Einheiten in einer Pause zählen nicht als ausgefallen), die durchschnittlich Anwesenden und die Anwesenheit jedes Mitglieds.

### Gut zu wissen

- **Wird ein Mitglied endgültig gelöscht**, bleibt seine Anwesenheit ohne Namen („(gelöschte Person)“), damit Zählungen und Stunden vergangener Einheiten stimmen. **Archivieren** beendet den Übungsleiter-Link und die Website-Abteilungen des Mitglieds; Anwesenheit archivierter Mitglieder lässt sich weder eintragen noch ändern (erst aus dem Archiv holen). **Eine Gruppe mit Anwesenheit** lässt sich nicht löschen; beendet stattdessen die Gruppenzugehörigkeiten ihrer Mitglieder.
- Jeder Eintrag steht im Prüfprotokoll mit dem, der ihn gemacht hat (Verwaltung oder Übungsleiter-Link), nie mit Namen.
- Das Modul lässt sich unter *Einstellungen › Module* ausschalten; seine Daten bleiben. Ist es aus, öffnen Übungsleiter-Links nur die Teile der anderen Module, die an sind (Website, Wettkämpfe, Hallen).

## Handkasse

Das Modul *Handkasse* (Einstellungen › Module, anfangs ausgeschaltet) führt einfache Kassenbücher: Einnahmen, Ausgaben und den Bestand jeder Kasse, mit dem Beleg als Foto oder PDF. Ein Verein kann mehrere Kassen haben (Hauptkasse, die eines Bereichs, den Kiosk, ein Sommerfest), jede geführt von einer oder mehreren Personen.

**Wer macht was**

- **Vorstand** und **Kasse** sehen alle Kassen, legen Kassen, Kassenführung und Kategorien an und ändern sie und bekommen die Auswertung und die Dateien.
- **Kassenführung mit Konto** bucht in den eigenen Kassen. Gib ihr die Rolle *Handkasse*: Sie sieht dann nur ihre eigenen Kassen (nicht einmal die Mitgliederliste). Wer eine andere Rolle hat (Kasse, Vorstand), bucht ebenfalls; ein Konto, dessen Rollen nicht buchen dürfen, wird nicht als Kassenführung angenommen. Die Kassenführung arbeitet auf der Verwaltungsseite, ihr Handy braucht also wie jede Verwaltung das VPN oder LAN des Vereins.
- **Kassenführung ohne Konto** (ein Mitglied, das den Kiosk macht) steht als verantwortlich an der Kasse; gebucht werden die abgegebenen Belege von jemandem mit Konto. Wird so ein Mitglied archiviert oder endgültig gelöscht, wird es aus der Kassenführung genommen.
- Eine Kasse ohne Kassenführung ist in der Liste mit *keine Kassenführung* markiert: mindestens eine nennen.

### Kassen

*Handkasse › Kassen › Neue Kasse*: Name, Bereich, wenn sie zu einem gehört, der Anfangsbestand (was heute in der Kasse ist) und der Tag, die Kassenführung. Die erste Kasse legt auch eine Liste von Kategorien für den Anfang an; ändern unter *Einstellungen*.

- Eine Kasse **ändern:** *Bearbeiten*. Anfangsbestand und Tag ändern sich nur, solange die Kasse keine Buchungen und keine Zählung hat.
- **Unter null:** Normalerweise kann eine Kasse nicht mehr ausgeben, als darin ist (Bargeld wird nicht negativ, auch nicht für einen Moment: Eine Ausgabe wird abgelehnt, wenn das Buch nach ihr, in der Reihenfolge des Buchs, unter null fiele; erst die Einnahme buchen). Für eine Kasse, deren Kassenführung erst aus eigener Tasche vorstreckt, *Der Bestand darf unter null fallen* ankreuzen.
- Eine Kasse, die nicht mehr gebraucht wird, **schließen:** den Rest erst in eine andere Kasse oder zur Bank bringen, dann *Schließen*; ihr Buch bleibt lesbar, *Wieder öffnen* holt sie zurück. Eine Kasse mit Buchungen wird nie gelöscht; eine versehentlich angelegte (ohne Buchungen) schon.
- **Eine verlorene oder gestohlene Kasse:** mit 0 zählen (*Kasse zählen*: der fehlende Betrag wird als Kassendifferenz gebucht), dann schließen.

### Buchen

*Handkasse › Kassenbuch*, fürs Handy gemacht: *Ausgabe* oder *Einnahme* wählen, Betrag und Zweck eintippen, Kategorie wählen, den Beleg fotografieren (oder ein PDF wählen) und *buchen*. Das Datum ist heute, wenn du es nicht änderst.

- **Datum und Betrag aus dem Beleg:** Nutzt der Verein *Docs* und gehen Kassenbelege dorthin, stehen Betrag und Datum kurz nach dem Auswählen des Fotos oder PDFs im Formular, aber nur in Feldern, die du noch nicht ausgefüllt oder geändert hast (das Datum steht anfangs auf heute). **Vor dem Buchen mit dem Beleg vergleichen:** Ein zerknitterter oder schräg fotografierter Beleg kann falsch gelesen werden, etwa mit dem Nettobetrag statt der Summe. Du kannst jederzeit weitertippen und buchen. Wird nichts gefunden oder läuft Docs nicht, füllst du die Felder selbst aus. Ein später hinzugefügter Beleg wird nicht ausgelesen.
- **Belege:** Ein Beleg ist freiwillig, aber jede Buchung ohne Beleg (auch eine Einnahme) wird markiert und in der Auswertung gezählt. Fotos werden auf dem Server neu erzeugt (kleiner, richtig herum, ohne Ort und Kameradaten); PDFs bleiben, wie sie sind, und werden nur als schlichtes Dokument angenommen: ohne Passwort, höchstens 50 Seiten, ohne Skripte, Aktionen oder angehängte Dateien. Höchstens 10 MB. Belege werden verschlüsselt abgelegt, außer das ist unter *Einstellungen › Sicherung* ausgeschaltet. Ein später abgegebener Beleg: Buchung antippen, *Beleg hinzufügen*. Ein falsches Foto lässt sich am Tag des Buchens ersetzen (*Anderer Beleg …*); danach bleibt ein Beleg, und entfernt wird er nie.
- **In andere Kasse:** *In andere Kasse* bucht den Betrag aus dieser Kasse aus und in die andere ein, miteinander verbunden. Die Kassenführung bewegt Geld nur zwischen Kassen, die sie führt; anderswohin bewegen es Vorstand oder Kasse.
- **Bank:** Bargeld, das auf das Vereinskonto eingezahlt oder davon abgehoben wird, unter *Zur oder von der Bank* buchen.
- Die Liste zeigt den Monat (oder das ganze Jahr) mit dem Bestand davor und danach und dem **laufenden Bestand** nach jeder Buchung; eine Buchung antippen für ihre Aktionen. Darunter erstellen *Kassenbuch als PDF* und *Kassenbuch als Excel* das Buch dieser Kasse für den gewählten Zeitraum (auch die Kassenführung, für ihre eigenen Kassen).

### Korrigieren

Buchungen werden nie gelöscht, Datum und Betrag ändern sich nie, wie in jedem Buch eines Vereins. Einige Tage nach dem Buchen (*Einstellungen › Tage für Änderungen*, Vorgabe 7) lassen sich Text und Kategorie noch ändern, bis die Kasse gezählt oder die Buchung storniert ist. Es zählen die Tage, die beim Buchen eingestellt waren: Werden sie später erhöht, öffnet das keine ältere Buchung. Jede Änderung bleibt erhalten (*geändert* an der Buchung und im PDF).

Eine falsche Buchung wird **storniert:** antippen, *Stornieren*, Grund angeben. Das Storno bucht denselben Betrag in die Gegenrichtung, mit dem heutigen Datum; beide bleiben durchgestrichen im Buch. Danach richtig neu buchen. Ein Übertrag wird in beiden Kassen storniert, deshalb kann das nur, wer beide Kassen führt (oder Vorstand und Kasse).

### Kasse zählen

*Kasse zählen*: eintippen, was in der Kasse ist und wer gezählt hat. Weicht es vom Buch ab, wird die Differenz als eigene Buchung erfasst (*Kassendifferenz*). Alles bis zur Zählung ist danach festgeschrieben, und an einem früheren Tag lässt sich nichts mehr buchen. Mindestens am Ende jedes Jahres zählen und immer, wenn die Kasse übergeben wird.

Eine **falsche Zählung** wird nicht storniert: noch einmal zählen. Die neue Zählung bucht die Differenz zur falschen, beide bleiben im Buch.

### Auswertung und Dateien

**Beleg einer Buchung:** im Kassenbuch eine Buchung antippen und *Beleg (PDF)*: ein Kassenbeleg für eine Einnahme oder ein Auszahlungsbeleg für eine Ausgabe, mit dem Briefkopf des Vereins, der Nummer im Format des Vereins (*Einstellungen › Briefkopf*) und Linien zum Unterschreiben, etwa wenn ein Laden keinen Beleg gegeben hat.

*Handkasse › Auswertung* (Vorstand und Kasse): ein Monat oder ein Jahr, eine Kasse oder alle, mit dem Bestand davor und danach, Einnahmen und Ausgaben je Kategorie (Überträge, Bank und Kassendifferenzen getrennt) und den Buchungen ohne Beleg. Die Summe aller Kassen lässt Überträge zwischen Kassen aus Einnahmen und Ausgaben heraus und zeigt sie in einer eigenen Zeile.

Die Dateien werden im Hintergrund erstellt (ein Jahr Belege dauert einen Moment): Der Knopf zeigt den Fortschritt, dann holt *Speichern* die Datei. Sie lässt sich einmal abholen, nur von dem, der sie angefordert hat, innerhalb einer Stunde; in Sicherungen ist sie nicht enthalten.

- **Kassenbuch als Excel oder CSV:** jede Buchung mit Kasse, Nummer, Datum, Art, Text, Kategorie, Einnahme, Ausgabe, laufendem Bestand und Beleg, Beträge mit den Stellen der Vereinswährung. Die CSV ist auf Deutsch mit Semikolons getrennt, auf Englisch mit Kommas. Texte, die eine Tabellenkalkulation als Formel ausführen würde, werden wie in jedem Export entschärft.
- **Kassenbuch als PDF:** eine Kasse mit dem Briefkopf des Vereins, Übertrag, jeder Buchung (der Tabellenkopf auf jeder Seite), Summen und den Zählungen; für die Ablage oder die Kassenprüfung.
- **Belege als ZIP:** die Belege des Zeitraums, ein Ordner je Kasse (ihre Nummer und ihr Name), benannt nach Nummer und Datum, mit einem Verzeichnis.

**Gut zu wissen**

- **Aufbewahrung:** In Deutschland werden Kassenbücher 10 Jahre und Belege 8 Jahre ab dem Ende des Jahres aufbewahrt (§ 147 AO, seit 2025). Vereinsheim löscht Buchungen und Belege nie von selbst. Bitte mit der Steuerberatung klären; keine Rechtsberatung.
- **Eine Sicherung zurückspielen** setzt den ganzen Verein auf den Stand von damals zurück, die Kassenbücher eingeschlossen: Buchungen nach dieser Sicherung fehlen dann und müssen neu gebucht werden.
- Die Währung ist die des Vereins (*Beiträge › Einstellungen*). Sobald in der Handkasse etwas gebucht oder gezählt ist, lässt sie sich nicht mehr ändern; vorher gehen die Anfangsbestände mit.
- Jede Buchung, Änderung, jedes Storno, jede Zählung und jeder Download (jeder Beleg, jede Datei) steht mit den Namen der Felder im Prüfprotokoll, nie mit Beträgen oder Texten.

## Übungsleiter-Abrechnung

Das Modul *Übungsleiter-Abrechnung* (Einstellungen › Module, anfangs aus) bezahlt Übungsleiter und Helfer nach den Anwesenheitslisten per Überweisung und behält die Jahrespauschalen im Blick. Es ist für den **Vorstand** und die **Kasse**; Übungsleiter sehen ihre eigenen Zahlungen über ihren Übungsleiter-Link.

**Was bezahlt wird:** jede gehaltene (nicht abgesagte) Einheit des Zeitraums für jede Person, die als **Übungsleitung** oder **Helfer** *anwesend* eingetragen ist, an einem Tag, an dem sie Mitglied des Vereins war. Eine Person steht einmal auf der Liste einer Einheit, in der Rolle dieses Tages: Wer in einer Gruppe Übungsleitung und Helfer ist, wird einmal bezahlt, als Übungsleitung. Eine Einheit, die ein Übungsleiter **auf dem Handy angelegt** hat (ein Spiel, ein Zusatztraining: nicht im Plan), wird erst bezahlt, wenn der Vorstand sie bestätigt hat. Einheiten **endgültig gelöschter** Personen werden nicht bezahlt (die Abrechnung nennt ihre Zahl).

### Sätze

*Übungsleiter › Sätze › Satz hinzufügen*: für wen (den Verein, einen Bereich, eine Gruppe oder eine Person), die Rolle (Übungsleitung oder Helfer), je **Einheit** oder je **Stunde**, der Betrag und der Tag, ab dem er gilt.

- **Der genaueste Satz gilt an einem Tag:** der der Person vor dem der Gruppe, der der Gruppe vor dem des Bereichs, der des Bereichs vor dem des Vereins. Zuerst den des Vereins anlegen, andere nur, wo sie abweichen.
- **Ein neuer Satz ab einem Tag** ersetzt den älteren desselben Geltungsbereichs und derselben Rolle von da an; Einheiten davor behalten den alten. Ändert sich ein Satz mitten im Zeitraum, zahlt jede Einheit den Satz ihres Tages.
- **Je Stunde** zahlt eine Einheit ihre Länge laut Uhr mal den Satz, auf den Cent gerundet je Einheit (45 Minuten zu 12,50 € = 9,38 €).
- Ein Satz, mit dem eine abgeschlossene Abrechnung gezahlt hat, bleibt, wie er ist (*damit gezahlt: bleibt*); einen neuen ab einem späteren Tag anlegen. Andere lassen sich ändern oder löschen; Entwürfe folgen sofort.

### Abrechnungen

*Übungsleiter › Abrechnungen › Entwurf erstellen* rechnet den nächsten Zeitraum ab (Monat, Quartal, Halbjahr oder Jahr: *Einstellungen*): den letzten beendeten ohne Abrechnung, sonst den laufenden. Eine Abrechnung je Zeitraum.

- Eine Person antippen zeigt ihre Einheiten mit Datum, Gruppe, Rolle, Dauer, Satz und Betrag. **Hinweise** sagen, wohin man schauen sollte: kein Bankkonto, kein Satz, nahe an oder über der Jahrespauschale, keine Erklärung für das Jahr.
- **Korrigieren** fügt einen Betrag von Hand hinzu, plus oder minus (Fahrtkosten, eine bar bezahlte Einheit), immer mit Grund. *Korrektur für jemanden, der nicht in der Liste steht* bezahlt jemanden, der keine Einheit geleitet hat.
- Der Entwurf wird neu berechnet, sobald sich Sätze, Bestätigungen, Pauschalen oder seine Korrekturen ändern; ändert sich die Anwesenheit, sagt die Abrechnung es: *Neu berechnen*. Neu berechnen ergibt bei gleichen Listen immer dasselbe.
- **Abschließen**, sobald der Zeitraum vorbei ist (eine Abrechnung des laufenden Zeitraums sagt *Der Zeitraum läuft bis …*: Anwesenheit kann noch kommen). Den Zahltag wählen: vorgegeben ist der nächste Bankarbeitstag; in Euro nur ein TARGET-Geschäftstag (kein Wochenende, 1. Januar, Karfreitag, Ostermontag, 1. Mai, 25./26. Dezember), höchstens 15 Tage voraus. Die Abrechnung wird noch einmal berechnet; weicht ab, wer was bekommt, kommt die Bitte, noch einmal hinzusehen. Jede bezahlte Person braucht ein Bankkonto am Mitglied (bei Euro-Vereinen eine per SEPA erreichbare IBAN); ein Konto außerhalb des EWR (Schweiz, Großbritannien …) braucht zusätzlich Ort, Land und BIC der Person und die Anschrift des Vereins unter *Beiträge › Einstellungen*. Einheiten, die noch auf Bestätigung warten oder keinen Satz haben, brauchen das Häkchen *Abschließen, obwohl …*; jede Person über der Jahrespauschale ihr eigenes Häkchen. Danach ist die Abrechnung gesperrt; sie behält die Konten, wie sie waren (eine spätere Änderung am Mitglied ändert weder Liste noch Datei).
- **Nachgetragene Einheiten:** Anwesenheit, die nach dem Abschluss eines Zeitraums eingetragen oder bestätigt wird (ein Eintrag, den ein Handy ohne Netz später sendet, eine später bestätigte Einheit), wird mit der nächsten Abrechnung bezahlt, als eigene Zeilen mit ihrem Datum (*aus einem früheren Zeitraum*). Übernommen werden nur Zeiträume mit abgeschlossener Abrechnung; nichts wird doppelt bezahlt.
- **An dem Tag kein Mitglied:** Einheiten an Tagen, an denen die Person nicht Mitglied war (ein später eingetragener Austrittstag), werden nicht bezahlt; die Abrechnung listet sie mit Person und Tag. Falls richtig, per Korrektur bezahlen.
- **Entwurf löschen** entfernt einen Entwurf. Eine abgeschlossene Abrechnung wird nicht gelöscht: **Abrechnung stornieren** (mit Grund) nur, wenn ihre Überweisungen nicht ausgeführt oder zurückgeholt wurden; sie zählt dann nicht mehr, und der Zeitraum lässt sich neu abrechnen.

### Von Übungsleitern angelegte Einheiten bestätigen

*Übungsleiter › Zu bestätigen* zeigt Einheiten, die Übungsleiter auf dem Handy angelegt haben, mit wer sie angelegt und wer sie geleitet hat. Der **Vorstand** kreuzt an und **bestätigt** oder **lehnt ab** (die Kasse sieht die Liste, zahlt aber nur). *Entschieden* zeigt frühere Entscheidungen; eine Entscheidung lässt sich zurücknehmen, solange keine abgeschlossene Abrechnung die Einheit bezahlt hat. Eine bezahlte Einheit lässt sich auch nicht löschen (erst die Abrechnung stornieren), sonst würde sie, neu eingetragen, noch einmal bezahlt. Eine Entscheidung gilt für die Einheit, wie sie war: Ändern sich später Zeiten oder die Leitenden, steht sie auf *Seit der Entscheidung geändert* und wartet wieder.

### Zahlen

- Jede Abrechnung zeigt, wann und von wem ihre Überweisungsdatei zuletzt heruntergeladen wurde. Die Datei einer stornierten Abrechnung gibt es nur ausdrücklich (Häkchen, Name *CANCELLED-…*): Sie darf nicht zur Bank.
- **SEPA-Überweisungsdatei** (Euro-Vereine): eine Datei je abgeschlossener Abrechnung (pain.001.001.09, das Format der deutschen Banken seit 2023) zum Hochladen ins Online-Banking. Sie zahlt vom Konto unter *Einstellungen* oder, leer gelassen, vom Vereinskonto unter *Beiträge › Einstellungen*. Verwendungszweck: *Einstellungen › Verwendungszweck* mit den Platzhaltern {club}, {period} und {name}.
- **Liste als Excel oder CSV** (jede Währung): Name, Kontoinhaber, IBAN oder Konto, Betrag, Verwendungszweck und Zahltag, zum Zahlen von Hand, für andere Währungen oder die Buchhaltung. Die Liste eines Entwurfs zeigt die heutigen Bankdaten, die einer abgeschlossenen Abrechnung die Konten beim Abschließen.
- **Abrechnungen:** ein PDF je Person mit jeder Einheit, jedem Satz, jeder Korrektur und der Pauschale des Jahres, mit dem Briefkopf des Vereins; *Alle Abrechnungen* als ein PDF zum Drucken; *Abrechnungen per E-Mail senden* (abgeschlossene Abrechnungen, Modul *Nachrichten* mit Mailserver und das Recht, Nachrichten zu senden): Jede Person bekommt ihre eigene als Pflichtmitteilung, auch wer Informationen abbestellt hat. Personen ohne E-Mail-Adresse werden gezählt: deren Abrechnung ausdrucken.

### Pauschalen

*Übungsleiter › Pauschalen*: Das deutsche Steuerrecht lässt Vergütungen für Übungsleitung und Betreuung in einem gemeinnützigen Verein bis zur **Übungsleiterpauschale** steuerfrei (§ 3 Nr. 26 EStG: 3.000 € im Jahr bis 2025, 3.300 € ab 2026), anderes Ehrenamt bis zur **Ehrenamtspauschale** (§ 3 Nr. 26a: 840 €, ab 2026 960 €). Beide Beträge sind für Euro-Vereine vorgegeben und lassen sich je Jahr ändern (einen Betrag anklicken; *Vorgabe* stellt zurück).

- Je Person wählen, welche Pauschale gilt (oder *Keine Pauschale*, etwa wenn der Verein über einen Minijob zahlt). Die Liste zeigt, was abgeschlossene Abrechnungen im Jahr gezahlt haben, was Entwürfe planen und was frei ist, mit einem Balken; ein Entwurf warnt ab dem Anteil unter *Einstellungen* (Vorgabe 90 %) und wenn er die Pauschale überschreiten würde.
- Das Jahr einer Zahlung ist das Jahr des Zahltags. Endet der Zeitraum in einem anderen Jahr als der Zahltag (Dezember, im Januar gezahlt), lässt sich unter *Zählt für die Pauschale von* das Jahr wählen; Zahlen und Hinweise folgen der Wahl, bevor etwas angekreuzt wird. Welches Jahr richtig ist, bitte mit der Steuerberatung klären.
- Die vorgegebenen Beträge sind deutsches Steuerrecht; Vereine anderswo tragen eigene oder keine ein.
- **Erklärung:** Die Pauschale gilt einmal im Jahr für alle solchen Tätigkeiten zusammen, darum lassen Vereine jede Person erklären, dass sie sie nicht anderswo in Anspruch nimmt. *Erklärung erfassen* hält den Tag, eine Notiz und, freiwillig, das unterschriebene Blatt fest (Foto oder PDF, verschlüsselt gespeichert, außer das ist ausgeschaltet). Sobald eine abgeschlossene Abrechnung unter der Pauschale dieses Jahres gezahlt hat, ist die Erklärung ihr Beleg und lässt sich nicht mehr entfernen.

### Auf dem Übungsleiter-Link

Mit eingeschaltetem Modul hat der Übungsleiter-Link einen Reiter **Zahlungen**: die eigenen Einheiten eines Jahres mit ihrem Stand (*wartet auf Bestätigung*, *nicht bestätigt*, *wird abgerechnet*, *bezahlt*, *noch nicht abgerechnet*), die eigenen Zahlungen und wie viel der Pauschale genutzt ist. Er zeigt nur; ändern lässt sich dort nichts. Beträge erscheinen, sobald eine Abrechnung abgeschlossen ist. **Ehemalige Übungsleiter** (die keine Gruppe mehr leiten oder ausgetreten sind) behalten diesen Reiter, solange sie Einheiten oder Zahlungen aus diesem oder dem letzten Jahr haben: Ihr Link öffnet dann nur ihn.

### Gut zu wissen

- **Buchhaltung:** Abgeschlossene Abrechnungen behalten ihre Beträge, Sätze und Namen. Wer in einem **Entwurf** steht, lässt sich nicht endgültig löschen (den Entwurf erst löschen oder abschließen). Nach dem endgültigen Löschen behalten abgeschlossene Abrechnungen den Namen, bis ihre eigene Aufbewahrung endet (die Jahre des Archivs, ab dem Ende des Jahres der Abrechnung); dann entfernt der tägliche Lauf Name, Kontoinhaber und Konto aus der Abrechnung und ihrer Überweisungsdatei, die Beträge bleiben. Die Sätze der Person gehen mit ihr; Erklärungen, auf die eine abgeschlossene Abrechnung gebaut hat, bleiben (ohne Person) bis zum Ende von deren Aufbewahrung, andere gehen.
- Die **Währung** ist die des Vereins. Sobald eine Abrechnung abgeschlossen ist, lässt sie sich nicht mehr ändern; vorher folgen ihr die Sätze und die Tabelle der Pauschalen. In anderen Währungen als Euro gibt es keine SEPA-Datei und keine vorgegebenen Pauschalen.
- **Sätze eines Bereichs** folgen dem Bereich, zu dem die Gruppe heute gehört (eine Gruppe in einen anderen Bereich verschieben ändert den Satz in Entwürfen).
- Alles, was etwas ändert, und jeder Download einer Datei oder Abrechnung steht mit den Namen der Felder im Prüfprotokoll, nie mit Beträgen, Gründen oder Konten.
- Keine Steuerberatung: Pauschalen und Erklärung bitte mit der Steuerberatung klären.

## Wettkämpfe

Das Modul *Wettkämpfe* (Einstellungen › Module, anfangs aus) hält fest, wer bei welchem Wettkampf gestartet ist und wie es ausging: Ligaspiele, Turniere, Meisterschaften, Läufe. Es zählt Platzierungen und persönliche Bestleistungen, führt die Vereinsrekorde und wertet eine Saison für den Verein, einen Bereich oder eine Gruppe aus. Übungsleiter tragen Starts und Ergebnisse ihrer Gruppen über ihren Übungsleiter-Link ein. Alles andere machen **Vorstand** und **Mitgliederverwaltung**.

### Disziplinen

*Wettkämpfe › Disziplinen › Neue Disziplin*: Name, was gemessen wird und was besser ist:

- **Zeit** (weniger ist besser), eingegeben als `12,34`, `1:02,35` oder `1:02:03`; die Nachkommastellen (0 bis 3) sagen, wie genau.
- **Weite/Höhe**, **Punkte** oder eine **Zahl** mit Einheit (`m`, `P`, `kg`) und Nachkommastellen; mehr ist besser, wenn nicht anders gewählt. *Werte unter null* erlaubt Abzüge (nur Punkte und Zahlen).
- **Nur Platz** (Turnier, Spiel): kein Wert, nur der Platz.
- **Mannschaftsdisziplin** (Staffel, Spiel): darin starten nur Mannschaften.

Ergebnisse gehen mit Komma oder Punkt; mehr Nachkommastellen als die Disziplin hat, werden abgelehnt, nie gerundet. Nach einem Doppelpunkt kommen zwei Ziffern (`1:02,35`, nicht `1:2,35`); eine Zeit von null wird abgelehnt. Drei Ziffern nach dem Tausendertrenner der Sprache werden als unklar abgelehnt (`1.234` auf Deutsch, `1,234` auf Englisch): `1,234` oder `1234` eingeben. Eine Disziplin mit Ergebnissen behält, wie sie misst; statt sie zu löschen, abschalten (*In Gebrauch*).

### Ein Wettkampf und seine Ergebnisse

*Wettkämpfe › Neuer Wettkampf*: Name, erster Tag (und letzter bei mehreren), Ort, Art und Ebene (die Listen der Einstellungen), die Gruppe, deren Übungsleiter ihn betreuen (ihr Bereich folgt), und eine Notiz. Dann *Start eintragen*: wer startet (ein Mitglied der Gruppe an diesem Tag, oder *Mitglied suchen* für jedes Mitglied, das am ersten Tag im Verein ist; archivierte werden nicht angeboten), Disziplin, eine Kategorie nach Wahl („Frauen“, „offen“, eine Gewichtsklasse), Status (*geplant*, *gemeldet*, *gestartet*, *nicht angetreten*, *disqualifiziert*) und bei einem Start Platz und Ergebnis. Das **Startgeld** dient nur der Information (es geht in keinen Beitragslauf). Kategorien gelten unabhängig von Groß- und Kleinschreibung („Frauen“ und „frauen“ sind eine; das Feld schlägt die bisherigen vor). Die Liste ist nach Disziplin, Kategorie und Ergebnis sortiert; Plätze 1 bis 3 sind markiert (geteilte Plätze zählen für jeden), **PB** markiert eine persönliche Bestleistung.

- **Altersklasse:** aus dem Geburtstag am ersten Tag, nach der Regel der Verbände „Wettkampfjahr minus Geburtsjahr“ (wer U12 ist, bleibt es das ganze Jahr, gleich wann der Geburtstag ist) oder nach dem genauen Alter (Einstellung). Sie folgt, wenn sich der erste Tag verschiebt, und für Wettkämpfe ab heute auch, wenn sich die Liste der Klassen, die Zählweise oder der Geburtstag eines Mitglieds ändert (frühere Wettkämpfe behalten die Klassen, in denen sie stattfanden); mit *Altersklasse von Hand setzen* bleibt eine eigene. Ohne Geburtstag gibt es keine.
- **Mannschaften:** *Neue Mannschaft* mit Namen, den Teilnehmern der Gruppe an diesem Tag (*Die Teilnehmer von … aufnehmen*) und/oder einzeln angekreuzten Mitgliedern. Eine Mannschaft startet wie ein Mitglied; ihre Plätze zählen in der Rangliste für jedes ihrer Mitglieder.
- **Persönliche Bestleistung:** ein Ergebnis, das besser ist als jedes frühere des Mitglieds in dieser Disziplin (ein gleiches ist keine neue; auch das allererste Ergebnis zählt als Bestleistung); Mannschaften haben keine.

### Übungsleiter

Im Übungsleiter-Link sieht ein Übungsleiter unter *Wettkämpfe* die Wettkämpfe der Gruppen, die er heute leitet (die letzte Saison und alles Kommende), trägt Starts, Ergebnisse und Mannschaften von Mitgliedern ein, die am Wettkampftag in der Gruppe waren, und darf Wettkämpfe für seine Gruppen anlegen (Einstellung). Einträge ändert er bis 30 Tage nach einem Wettkampf (Einstellung); ältere korrigiert der Vorstand; die Tage eines begonnenen Wettkampfs bleiben, wie sie sind. Übungsleiter sehen Namen, Altersklassen und Ergebnisse, nie Geburtstage; **Startgelder und Notizen** gehören dem Vorstand (Übungsleiter sehen und ändern sie nicht), ebenso Ergebnisse auf der Website und der Kalender. Ist *Übungsleiter tragen Starts und Ergebnisse ein* aus, fehlt der Teil im Link. Sind die Anwesenheitslisten aus, entstehen die Links unter *Wettkämpfe › Übungsleiter-Links*. *Statistik* im selben Teil zeigt die Saison jeder eigenen Gruppe: Wettkämpfe, Starts, Plätze, Bestleistungen und die Rangliste der heutigen Mitglieder. Ein Übungsleiter-Link funktioniert auch, wenn nur dieses Modul an ist.

### Auswertung und Vereinsrekorde

*Wettkämpfe › Auswertung*: eine Saison (Kalenderjahr oder ab dem Monat der Einstellungen, „2026/27“) für den ganzen Verein, einen Bereich oder eine Gruppe: Wettkämpfe, Starts, gestartete Mitglieder, Plätze 1/2/3, Bestleistungen und die **Rangliste der Mitglieder** (nach ersten, zweiten, dritten Plätzen, dann Starts). Ein Name öffnet die Geschichte des Mitglieds mit seiner Bestleistung je Disziplin. *Ergebnisse als Excel*, *Rangliste als Excel* und *CSV* machen die Dateien (Texte, die eine Tabellenkalkulation als Formel ausführen würde, werden entschärft).

*Wettkämpfe › Vereinsrekorde*: je Disziplin und Kategorie das beste Ergebnis **gesamt** und je Altersklasse (Einträge ohne Altersklasse zählen nur gesamt), wer es aufgestellt und wer es später eingestellt hat; als Excel oder CSV. Die Dateien entstehen im Hintergrund: Der Knopf zeigt den Fortschritt, dann holt *Speichern* die Datei einmal ab (innerhalb einer Stunde).

### Auf der Website

Mit dem Modul *Homepage* bekommt ein Wettkampf seinen **Termin im Kalender der Website**: *Termin daraus anlegen* legt einen Entwurf an, den die Redaktion veröffentlicht (ein Termin mit gleichem Titel am gleichen Tag wird stattdessen verknüpft; nie ein zweiter; hat der Kalender an diesen Tagen andere Termine, werden sie zuerst angeboten, und *Trotzdem neuen Termin anlegen* legt einen an). *Vorhandenen Termin wählen* verknüpft einen; ein Termin, der mehr als 7 Tage vom Wettkampf entfernt liegt, erst nach *Trotzdem verknüpfen*. Ein Termin gehört zu einem Wettkampf; Verknüpfung lösen nimmt *Ergebnisse auf der Website zeigen* zurück. Die Mitgliederverwaltung kann solche Entwürfe anlegen; öffentlich wird nichts, bevor die Redaktion den Termin veröffentlicht **und** die Ergebnisse angekreuzt sind. Unter *Bearbeiten* *Ergebnisse auf der Website zeigen* ankreuzen: Die Seite des Termins zeigt dann die Ergebnisse aller Gestarteten (Disqualifikationen nicht). **Mitglieder stehen dort nur mit ihrer Einwilligung namentlich** in das Thema, das unter *Wettkämpfe › Einstellungen* gewählt ist (der mitgelieferte Text *Wettkampfergebnisse auf der Website*, mit Vor- und Nachnamen); alle anderen, auch archivierte und gelöschte Mitglieder, erscheinen als „Teilnehmer“. Eine **Mannschaft** erscheint mit ihrem Namen nur, wenn alle ihre Mitglieder zugestimmt haben, sonst als „Mannschaft“; Altersklassen nur, wenn es Klassen der Einstellungen sind. In einem kleinen Feld kann auch ein Ergebnis ohne Namen auf eine Person zeigen; dann die Ergebnisse nicht auf die Website stellen.

### Gut zu wissen

- **Endgültig gelöschte Mitglieder** behalten ihre Ergebnisse ohne Namen („(gelöschte Person)“) und ohne Notiz, damit Ergebnislisten, Platzierungen und Vereinsrekorde stimmen; ein solches Ergebnis lässt sich korrigieren, aber niemand anderem geben; aus Mannschaften fallen sie heraus. **Archivierte** behalten ihre Ergebnisse, lassen sich aber nicht neu eintragen.
- Wird eine Gruppe oder ein Bereich gelöscht, bleiben ihre Wettkämpfe (ohne die Gruppe).
- Jeder Eintrag steht im Prüfprotokoll mit dem, der ihn gemacht hat (ein Verwaltungskonto oder ein Übungsleiter-Link), und den Namen der Felder, nie mit Ergebnissen oder Namen.
- Das Modul lässt sich unter *Einstellungen › Module* abschalten; seine Daten bleiben.

## Trainingsplan

Das Modul *Trainingsplan* (Einstellungen › Module, anfangs aus) plant die Einheiten der Anwesenheitslisten: welche Übungen in welchem Abschnitt, wie lange, und danach, wie es gelaufen ist. Übungsleiter planen und melden die Einheiten ihrer Gruppen über ihren Übungsleiter-Link zurück; alles andere machen **Vorstand** und **Mitgliederverwaltung**.

### Übungen

*Trainingsplan › Übungen › Neue Übung*: Titel, Kategorie (die Liste der Einstellungen), übliche Minuten, Intensität, Alter (ab, bis), Bereich, Material, eine Beschreibung in Markdown (**fett**, Listen, Links; kein HTML, keine Bilder von anderen Seiten), Schlagwörter, Links (nur `http://` oder `https://`; Videos werden **verlinkt, nie eingebettet**, damit keine andere Seite erfährt, wer den Plan liest) und ein Bild. Das Bild wird auf dem Server neu erstellt (höchstens 1200 Pixel, ohne Metadaten); am besten eine Skizze des Aufbaus, Personen sollten nicht erkennbar sein. Mit dem Modul *Wettkämpfe* kann eine Übung eine Disziplin nennen. Die Suche findet Wörter in Titel, Material, Kategorie und Schlagwörtern (Akzente, Umlautpunkte und Großschreibung sind egal) und filtert nach Kategorie und Schlagwort; *Abgeschaltete Übungen zeigen* listet die übrigen. Eine Übung, die ein Plan oder eine Vorlage nutzt, wird abgeschaltet (*In Gebrauch* abhaken) statt gelöscht; Pläne behalten sie.

### Pläne einer Woche

*Trainingsplan › Pläne* zeigt die Einheiten einer Woche (aus den Anwesenheitslisten, mit Pausen und Absagen) für eine Gruppe oder alle, jede mit dem Stand ihres Plans. Eine Einheit antippen, um sie zu planen:

- *Übung suchen* und *„…“ hinzufügen* setzt eine Übung in den Abschnitt, der unter *Hinzufügen zu* gewählt ist (Aufwärmen, Hauptteil, Ausklang oder die Abschnitte der Einstellungen), mit ihren üblichen Minuten; *Freier Teil* fügt einen Teil ohne Übung hinzu (Trinkpause, Besprechung). Minuten und Notiz jedes Teils ändern, mit ↑ ↓ innerhalb seines Abschnitts verschieben, mit der Auswahl vor dem Titel in einen anderen Abschnitt setzen, mit ✕ entfernen. Die Summe wird gezeigt; ein Hinweis erscheint, wenn die Teile länger dauern als die Einheit.
- *Letzte Woche übernehmen* holt die Teile desselben wöchentlichen Termins eine Woche vorher (sonst den Plan der Gruppe an dem Tag); *Vorlage übernehmen* die Teile einer Vorlage. Ein Plan mit Teilen, gespeichert oder nur auf dem Bildschirm, wird erst nach *Ersetzen* ersetzt. Die Kopie ist eigenständig: Ändern lässt die Quelle, wie sie ist.
- *Leitung*: wer die Einheit leitet (Übungsleiter und Helfer der Gruppe an dem Tag); wer über den Link plant, leitet seine Pläne.
- Oben stehen die Ziele der **Saison** (unten) für diesen Tag.
- *Andere Zeit planen* plant eine Zeit, die nicht in den Anwesenheitslisten steht (ein Spiel, eine Zusatzeinheit), mit Gruppe, Tag und Uhrzeiten; ohne Anwesenheitslisten ist das der einzige Weg. Vorlagen und *Letzte Woche übernehmen* gehen auch dort.
- Wer einen nicht gespeicherten Plan verlässt, wird erst gefragt. Hat jemand anders die Einheit geplant, während sie leer offen war, sagt das Speichern es, statt dessen Plan zu ersetzen.
- *Plan löschen* fragt nach und nennt, was mitgeht: Die Rückmeldung der Übungsleitung und die Antworten der Teilnehmenden lassen sich nicht wiederherstellen.

Eine abgesagte Einheit bekommt keinen neuen Plan; ein Plan von vor der Absage bleibt, bekommt keine Rückmeldung und zählt als nicht gehalten. Zeiten sind Uhrzeiten des Vereins: Die Sommerzeit verschiebt nichts, und „letzte Woche“ heißt sieben Kalendertage zurück.

### Vorlagen

*Trainingsplan › Vorlagen*: Eine Vorlage hat Namen, Teile und Notiz und gilt für jede Gruppe. Mit einem **wöchentlichen Termin** ist sie dessen Vorlage: Seine Einheiten bieten sie zuerst an. *Als Vorlage speichern* (unter *Pläne*, in einem Plan) speichert einen Plan als neue Vorlage. Wird eine Vorlage gelöscht, bleiben die Pläne daraus.

### Saison

*Trainingsplan › Saison*: je Gruppe **Makrozyklen** (eine Saison, ein Halbjahr) und **Mesozyklen** darin (einige Wochen mit einem Schwerpunkt), jeweils mit Tagen und Zielen. Makrozyklen einer Gruppe überschneiden sich nicht, Mesozyklen eines Makrozyklus auch nicht; ein Makrozyklus lässt sich nicht über seine Mesozyklen hinaus kürzen. Wird ein Makrozyklus gelöscht, gehen seine Mesozyklen mit.

### Rückmeldung

Ab dem Tag der Einheit nimmt *Wie ist es gelaufen?* eine Bewertung von 1 (schlecht) bis 5 (sehr gut), was gut lief und Notizen. Unter *Gemachte Minuten je Teil* nur die Minuten eintragen, die vom Plan abwichen; leer heißt wie geplant. *Rückmeldung zurücknehmen* entfernt sie wieder.

**Rückmeldung der Teilnehmenden** (Einstellung, anfangs aus): *Teilnehmende fragen* (ab dem Tag der Einheit, nicht bei einer abgesagten) erstellt einen kurzen Link für die Einheit, einmal gezeigt zum Kopieren und Teilen mit der Gruppe (Teilnehmende ab dem eingestellten Alter oder ihre Eltern, wie die Einstellung sagt). Die Seite fragt nach einer Bewertung und einem freiwilligen Kommentar, **nicht nach dem Namen**; sie ist anonym: Weder die Adresse des Absenders noch die Uhrzeit werden gespeichert (auch das Prüfprotokoll nennt Antworten nicht), und jedes Gerät antwortet einmal (erneutes Senden ändert seine Antwort). Kommentare mit Webadressen werden abgelehnt, mehr als 100 Antworten aus einem Netz innerhalb einer Stunde müssen warten. Der Link bleibt bis zum Ende des letzten der eingestellten Tage nach der Einheit offen (und schließt, wenn die Einheit abgesagt wird); *Neuer Link* beendet den früheren, *Link schließen* beendet ihn (Antworten bleiben). Schnitt und Kommentare erscheinen erst ab der eingestellten Zahl von Antworten (Vorgabe 3), die Kommentare nach ihrem Text sortiert, nicht nach Eingang. In einer kleinen Gruppe kann ein Kommentar trotzdem auf eine Person zeigen: Das beim Teilen des Links sagen.

### Übungsleiter

Im Übungsleiter-Link listet der Reiter *Training* die Einheiten der Gruppen, die die Person heute leitet, von den eingestellten Tagen zurück bis zu den Tagen voraus (Vorgabe 7 und 14). Übungsleiter planen sie wie der Vorstand (Sammlung, freie Teile, Vorlagen, letzte Woche; eine andere Zeit innerhalb derselben Tage), geben nach der Einheit Rückmeldung und öffnen, wenn der Verein es erlaubt, den Link für die Teilnehmenden. Planen geht **nur mit Netz**: Ohne Netz wird der Plan nicht gespeichert und bleibt auf dem Bildschirm (anders als bei der Anwesenheit gibt es keine Warteschlange). Die Texte für Übungsleiter und Teilnehmende folgen der Anrede des Vereins (Sie oder Du). Wird *Übungsleiter planen … über ihren Link* abgeschaltet, verschwindet der Teil. Ein Übungsleiter-Link funktioniert auch, wenn nur dieses Modul an ist; sind die Anwesenheitslisten aus, entstehen die Links unter *Trainingsplan › Übungsleiter-Links*.

### Statistik

*Trainingsplan › Statistik* für einen Zeitraum, eine Gruppe und eine Übungsleitung:

- **Minuten je Kategorie, Schlagwort und Abschnitt**, geplant und gemacht. Ein Plan zählt, sobald sein Tag gekommen und die Einheit nicht abgesagt ist; *gemacht* zählt nur Pläne mit Rückmeldung. Kategorien und Schlagwörter sind die der Übungen, wie sie jetzt sind; eine Übung mit mehreren Schlagwörtern zählt für jedes; freie Teile zählen als „sonstiges“.
- **Je Monat**: Pläne, Minuten, die durchschnittliche Bewertung der Übungsleiter und der Teilnehmenden mit der Zahl der Antworten. Hier zählen nur Einheiten mit mindestens der eingestellten Zahl von Antworten; die Tabelle zeigt also nie die Bewertung einer einzelnen Person.
- **Anwesenheit je Gruppe** (mit eingeschalteten Anwesenheitslisten): Einheiten mit eingetragener Anwesenheit, durchschnittlich Anwesende mit und ohne Plan und der Zusammenhang der Bewertung mit der Zahl der Anwesenden (ab 5 Einheiten mit beidem; er zeigt ein Miteinander, keine Ursache).
- **Je Übungsleiter**: Pläne, mit Rückmeldung, Minuten, durchschnittliche Bewertung.

### Gut zu wissen

- Wird ein Mitglied endgültig **gelöscht**, bleiben die Pläne, die es geleitet hat, mit „(gelöschte Person)“; die Statistik behält sie.
- Wird eine Gruppe gelöscht, gehen ihre Pläne und ihre Saison mit; wird ein wöchentlicher Termin gelöscht, bleiben seine Pläne: die von Einheiten mit eingetragener Anwesenheit bei diesen (als einzelne Einheiten), die übrigen als Pläne einer freien Zeit. Ein Plan, dessen Termin auf einen anderen Tag verlegt wurde, bleibt an seinem Tag.
- Jede Änderung steht im Prüfprotokoll mit dem, der sie gemacht hat, und den Namen der Felder, nie mit Texten oder Bewertungen; die anonymen Antworten der Teilnehmenden stehen nicht darin.
- Notizen, Rückmeldungen und Kommentare bleiben, bis ihr Plan gelöscht wird: besser nichts über Verletzungen oder andere private Dinge einer Person schreiben.
- Das Modul lässt sich unter *Einstellungen › Module* abschalten; seine Daten bleiben.

## Sportabzeichen

Das Modul *Sportabzeichen* (Einstellungen › Module, anfangs aus) begleitet Mitglieder zum **Deutschen Sportabzeichen**: wer dieses Jahr was geschafft hat, was noch fehlt und wie viele Abzeichen der Verein je Jahr vergeben hat. Prüfkarte, Leistungstabellen und die Bestätigung bleiben beim Sportbund und seinen Prüferinnen und Prüfern.

### So funktioniert das Abzeichen

- Es gibt vier Bereiche: **Ausdauer, Kraft, Schnelligkeit und Koordination**. Je Bereich reicht eine Übung. Die offizielle Leistungstabelle für Alter und Geschlecht sagt, ob ein Ergebnis Bronze (1 Punkt), Silber (2) oder Gold (3) ist.
- Jeder Bereich braucht mindestens einen Punkt. Zusammen sind 4 bis 7 Punkte Bronze, 8 bis 10 Silber, 11 und 12 Gold.
- Dazu kommt ein **Schwimmnachweis**. Bei Kindern gilt er bis Ende des Jahres, in dem sie 17 werden, bei Erwachsenen für sein Jahr und die vier danach. Beim ersten Abzeichen muss er aus demselben Jahr sein.
- Möglich ist es ab dem Kalenderjahr, in dem jemand 6 wird. Es zählt das Alter, das in dem Jahr erreicht wird.

### Eintragen

*Sportabzeichen › Personen* zeigt alle mit einem Eintrag in dem Jahr oder eine ganze Gruppe. Ein Klick auf einen Namen öffnet die Person; *Person hinzufügen* findet alle anderen.

- *Ergebnis eintragen*: Bereich, Übung (die offiziellen werden vorgeschlagen, freier Text geht auch), das Ergebnis so, wie es notiert wurde, und wofür es reicht. Die Leistungstabellen sind nicht in der App: Das Ergebnis dort nachsehen. Mehrere Versuche sind möglich, der beste je Bereich zählt; *reicht noch nicht* hält einen Versuch ohne Punkte fest.
- *Schwimmen eintragen*: der Tag und womit es nachgewiesen wurde.
- *Abzeichen eintragen*: sobald die Prüfkarte bestätigt ist. Auch Abzeichen früherer Jahre, selbst aus anderen Vereinen, lassen sich mit ihrem Jahr eintragen, damit die Zahl stimmt.

**Übungsleiter** tragen im Übungsleiter-Link unter *Sportabzeichen* Ergebnisse und Schwimmen für die Gruppen ein, die sie heute leiten, für dieses und das letzte Jahr. Abzeichen tragen nur der Vorstand und die Rolle *Mitglieder* ein. Die Einstellung *Übungsleiter tragen … ein* schaltet den Teil der Übungsleiter ab.

### Was Mitglieder sehen

Im Mitgliederbereich erscheint der Reiter *Sportabzeichen*, sobald es einen Eintrag gibt: die Punkte je Bereich, was bis zum nächsten Abzeichen fehlt, wie lange das Schwimmen gilt und frühere Abzeichen. Eltern sehen das für ihre Kinder unter 18. Andere Personen sieht niemand, und veröffentlicht wird nichts.

### Gut zu wissen

- Nur Personen eintragen, die mitmachen möchten.
- Übungsleiter sehen Stand und Alter aller Personen ihrer Gruppen, weil sich die Anforderungen nach dem Alter richten.
- Archivierte Mitglieder bleiben, wie sie sind, und sind hier ausgeblendet; wird ein Mitglied endgültig gelöscht, gehen Ergebnisse, Nachweise und Abzeichen mit.
- Das Modul lässt sich unter *Einstellungen › Module* abschalten; seine Daten bleiben.

## Spenden

Das Modul *Spenden* (Einstellungen › Module, anfangs aus) hält fest, wer dem Verein was gegeben hat, und stellt die Zuwendungsbestätigungen aus, die Spender für die Steuererklärung brauchen (nach den amtlichen Mustern des Bundesfinanzministeriums). **Vorstand** und **Kasse** arbeiten damit. Die Bestätigungen sind deutsche Steuervordrucke: Sie werden in jeder Sprache der App auf Deutsch gedruckt und nur in Euro (ein Verein in anderer Währung kann Spenden erfassen, aber keine Bestätigungen ausstellen). Keine Steuerberatung; im Zweifel den Steuerberater fragen.

### Die steuerlichen Angaben des Vereins

*Spenden › Einstellungen*, einmal, genau so, wie es im neuesten Bescheid des Finanzamts steht:

- **Aussteller**: Name des Vereins (leer: der Name aus Einstellungen › Aussehen) und Anschrift.
- **Finanzamt** (der Ort, wie er nach „Finanzamt“ gedruckt wird), **Steuernummer**, die **Art des neuesten Bescheids** und sein **Datum**: der *Freistellungsbescheid* (oder die Anlage zum Körperschaftsteuerbescheid) mit dem **letzten Veranlagungszeitraum** („2021 bis 2023“), oder bei einem neuen Verein der *Feststellungsbescheid nach § 60a AO* über die Satzungsmäßigkeit.
- **Geförderte Zwecke**, so wie sie „zur Förderung …“ auf der Bestätigung ergänzen und wie es die Satzung sagt, z. B. „des Sports (§ 52 Abs. 2 Satz 1 Nr. 21 AO)“. Beim Bescheid nach § 60a AO fragt ein zweites Feld nach denselben Zwecken in einem anderen Fall, weil sie dort auch „Wir fördern nach unserer Satzung …“ ergänzen: „den Sport (§ 52 Abs. 2 Satz 1 Nr. 21 AO)“.
- **Mitgliedsbeiträge sind nicht abziehbar**: bei einem Sportverein immer angehakt. Mitgliedsbeiträge eines Vereins, der den Sport fördert, sind keine Spenden (§ 10b Abs. 1 Satz 8 EStG); jede Bestätigung bestätigt dann, dass es kein Mitgliedsbeitrag ist, und das Modul kann gar keinen bescheinigen.
- **Ort der Ausstellung**, wer unterschreibt und in welcher Funktion.

Oben auf der Seite steht, **bis wann Bestätigungen ausgestellt werden dürfen**: fünf Jahre nach dem Datum eines Freistellungsbescheids, drei Jahre nach einem Bescheid nach § 60a AO, taggenau gerechnet (§ 63 Abs. 5 AO). Ab der Zahl von Tagen in den Einstellungen (180) davor erscheint eine Warnung; danach wird das Ausstellen abgelehnt, bis der neuere Bescheid eingetragen ist. Ein Bescheid mit Datum in der Zukunft wird abgelehnt, ebenso eine Bestätigung mit einem Datum vor dem Bescheid, auf den sie sich beruft.

**Maschinell erstellte Bestätigungen:** Bestätigungen über Geldzuwendungen dürfen eine gedruckte Unterschrift tragen, sobald der Verein seinem Finanzamt angezeigt hat, dass er sie so erstellt (R 10b.1 Abs. 4 EStR). Den Tag der Anzeige eintragen und die Unterschrift einmal zeichnen (*Unterschrift zeichnen*); dann *Bestätigungen über Geldzuwendungen maschinell erstellen* anhaken. Solche Bestätigungen tragen die Unterschrift und den Hinweis, dass sie maschinell erstellt und ohne eigenhändige Unterschrift gültig sind. Bestätigungen über Sachzuwendungen und Aufwandsverzichte werden immer von Hand unterschrieben.

### Spender und Spenden

*Spenden › Neue Spende*: wer gegeben hat – ein **Mitglied** (Name und Anschrift kommen aus der Mitgliederliste), ein **bekannter Spender** oder ein **neuer externer Spender** (eine Person oder Firma, die kein Mitglied ist: nur Name und Anschrift, das Wenigste, was eine Bestätigung braucht; *Spender* listet und ändert sie) – dann die Art:

- **Geld**: Tag, Betrag und wie es kam (Überweisung, bar, Lastschrift, anders). Bis 300 € genügt dem Spender bei Zahlung über die Bank (Überweisung, Lastschrift) für die Steuererklärung ein vereinfachter Nachweis: die Buchungsbestätigung der Bank und ein vom Verein hergestellter Beleg, der den Zweck, die Freistellung des Vereins und „Spende“ oder „Mitgliedsbeitrag“ nennt (§ 50 Abs. 4 EStDV). Die Liste markiert solche Spenden; eine Bestätigung lässt sich trotzdem ausstellen. Eine Barspende braucht eine Bestätigung.
- **Sachzuwendung**: die **genaue Bezeichnung** (was, Alter, Zustand, Kaufpreis), der **Wert**, die **Herkunft** (Privatvermögen: was die Sache heute bei einem Verkauf brächte; Betriebsvermögen: der Entnahmewert plus Umsatzsteuer; oder der Spender hat trotz Aufforderung nichts gesagt), wie der Wert ermittelt wurde und ob Unterlagen (Rechnung, Gutachten) vorliegen. Nur Sachen zählen, nie Arbeitszeit oder Nutzungen.
- **Aufwandsverzicht** (*Aufwandsspende*): jemand verzichtet auf die Erstattung, die ihm der Verein schuldet, etwa für Fahrten. Das zählt nur, wenn der Anspruch **vorher durch Satzung oder Vertrag** (oder Vorstandsbeschluss) eingeräumt wurde, **ernsthaft und nicht unter der Bedingung des Verzichts**, der **Verein ihn hätte zahlen können** und der Verzicht **zeitnah nach der Fälligkeit** kam: innerhalb von drei Monaten, bei regelmäßiger Tätigkeit innerhalb eines Jahres (BMF-Schreiben vom 24. August 2016). Das Formular fragt danach; Tag der Zuwendung ist der Tag des Verzichts. Die Bestätigung sagt „Verzicht auf Erstattung von Aufwendungen: Ja“.

Eine Spende, die eine Bestätigung bescheinigt, lässt sich weder ändern noch löschen: erst die Bestätigung stornieren.

**Aus dem Kontoauszug:** Unter *Beiträge › Kontoauszug* zeigt eine eingegangene Überweisung, die keine Beitragszahlung ist, *Als Spende buchen*. Das Spendenformular öffnet sich mit Tag und Betrag der Bank (sie bleiben, wie gebucht) und schlägt den Spender oder das Mitglied vor, dessen Namen alle im Namen des Absenders stehen; das ist eine Vermutung, also prüfen. Passen mehrere, nennt das Formular sie und man wählt. Die Zeile zeigt dann „als Spende gebucht“ und wird nie zusätzlich als Beitragszahlung gebucht, auch nicht, wenn derselbe Auszug noch einmal eingelesen wird; Löschen der Spende bietet die Zeile wieder an. Eine Zeile, die über ihre Referenz zu einem Mitgliedsbeitrag gehört, wird abgelehnt; eine, die nur wie ein Beitrag aussieht (ein Wort mit „Beitrag“ darin oder das Wort „fee“, oder Name und Betrag eines offenen Beitrags), braucht das Häkchen *Es ist eine freiwillige Spende, kein Mitgliedsbeitrag*.

### Bestätigungen

- **Eine Spende:** *Bestätigung ausstellen* in der Liste (Geld, Sachzuwendung, Aufwandsverzicht). Die Seite fragt vor dem Ausstellen nach: Die Nummer ist endgültig vergeben, eine Bestätigung lässt sich nur stornieren.
- **Ein Jahr eines Spenders:** *Ohne Bestätigung im Jahr …* listet die Spender, deren Geldzuwendungen und Aufwandsverzichte des Jahres noch keine Bestätigung haben; *Sammelbestätigung* bescheinigt alle auf einer Bestätigung mit einer Anlage, die jede Zuwendung mit Tag, Betrag und Verzicht ja/nein aufführt. Eine Sammelbestätigung umfasst genau ein Kalenderjahr (eine Spende vom 31. Dezember kommt auf die Bestätigung dieses Jahres, eine vom 1. Januar auf die des nächsten). Wird sie noch im selben Jahr ausgestellt, reicht ihr Zeitraum vom 1. Januar bis zum Tag der Ausstellung; eine spätere desselben Jahres beginnt wieder am 1. Januar und enthält nur die noch nicht bestätigten Spenden. Sachzuwendungen bekommen immer eine eigene Bestätigung.

Bestätigungen werden **je Ausstellungsjahr lückenlos nummeriert** („2026-0001“). Jede wird einmal aus den Angaben dieses Augenblicks erstellt und als Doppel des Vereins **abgelegt** (verschlüsselt, außer das ist ausgeschaltet), das der Verein aufbewahren muss (§ 50 Abs. 7 EStDV); *Doppel des Vereins (PDF)* holt es. Die Texte folgen wörtlich den amtlichen Mustern; gedruckt werden nur die zutreffenden Passagen (die Art des Bescheids, die Herkunft einer Sachzuwendung). Eine Spende wird **nur einmal** bestätigt: Solange eine Bestätigung gilt, wird eine zweite dafür abgelehnt (auch von der Datenbank).

Eine Bestätigung trägt Logo, Farbe, Fußzeilen-Spalten und Seitenzahlen des Briefkopfs (*Einstellungen › Briefkopf*); über dem Titel steht der Aussteller aus den Einstellungen der Spenden, und die Fußzeile nennt die Bestätigung statt der eigenen Fußzeile des Vereins. Eine amtliche Bestätigung darf höchstens **eine DIN-A4-Seite** lang sein und auf der Vorderseite weder Danksagung noch Werbung tragen: Solche Texte gehören nicht in die Fußzeilen-Spalten. Lange Texte werden kleiner gesetzt, dann entfallen die Fußzeilen-Spalten; passt es immer noch nicht, wird das Ausstellen abgelehnt, bis Zwecke, Bezeichnung oder Anschrift kürzer sind.

- **Duplikat:** Ein Spender hat die Bestätigung verloren: *Duplikat für den Spender* gibt das abgelegte Doppel mit dem Vermerk „DUPLIKAT … ausgestellt am …“ auf jeder Seite; die Bestätigung zählt ihre Duplikate.
- **Stornieren:** Eine Bestätigung war falsch (Betrag, Spender): *Bestätigung stornieren* mit Grund. Sie behält Nummer und Doppel und ist als storniert markiert; ihre Spenden lassen sich korrigieren und mit neuer Nummer neu bestätigen. Den Spender um Rückgabe des Originals bitten: Wer eine unrichtige Bestätigung ausstellt, haftet für die entgangene Steuer (§ 10b Abs. 4 EStG).

### Gut zu wissen

- **Aufbewahrung:** Bestätigungen und Spenden sind Unterlagen. Sie bleiben so viele Jahre wie in den Archiv-Einstellungen (Vorgabe 10, ab Ende des Jahres); danach entfernt der tägliche Lauf das abgelegte Doppel, Name und Anschrift des Spenders und den Grund eines Stornos (Beträge und Nummern bleiben); externe Spender und endgültig gelöschte Mitglieder ohne jüngere Spenden verlieren Name und Anschrift ebenfalls.
- **Endgültiges Löschen eines Mitglieds** behält den Spender mit Name und Anschrift von damals, damit die Bestätigungen bis zum Ende der Aufbewahrung vollständig bleiben; ein Mitglied ohne Spenden geht einfach.
- **Währung:** Sobald Spenden erfasst sind, wird die Währung des Vereins nicht mehr geändert.
- Jede Änderung steht im Prüfprotokoll mit wer und den Namen der Felder, nie Beträge oder Namen; das Abrufen eines Doppels oder Duplikats wird ebenfalls protokolliert.
- Das Modul lässt sich unter *Einstellungen › Module* abschalten; seine Daten bleiben.

## Arbeitsstunden

Das Modul *Arbeitsstunden* (Einstellungen › Module, anfangs aus) führt die Stunden, die Mitglieder dem Verein jedes Jahr schulden: Feste und Arbeitseinsätze mit **Schichtplänen**, in die sich Mitglieder am Handy eintragen, die geleisteten Stunden und am Jahresende einen **Ersatzbeitrag** für fehlende Stunden, den der nächste Beitragslauf einzieht. **Vorstand** und **Mitgliederverwaltung** machen alles; den Jahresabschluss (das Geld) nur der Vorstand.

### Was Mitglieder schulden

*Arbeitsstunden › Einstellungen*: die Stunden je Mitglied und Jahr (Vorgabe 10), das Alter (es zählt das im Jahr erreichte: Jahr minus Geburtsjahr, wer 18 wird, schuldet also das ganze Jahr; ohne Geburtsdatum schuldet ein Mitglied Stunden, und die Jahresübersicht sagt es), eigene Stunden je Beitragsgruppe (0 für keine), ob beitragsfreie Mitglieder (Ehrenmitglieder) nichts schulden und ob wer im Jahr ein- oder austritt nur für seine Monate schuldet (jeder angefangene Monat zählt, wie bei den Beiträgen). **Familien** leisten ihre Stunden als Vorgabe gemeinsam: Die Familie schuldet, was ihre Mitglieder zusammen schulden, höchstens die *Grenze je Familie*, und jede Stunde, die eines von ihnen geleistet hat, zählt, auch die eines Kindes. *Befreiungen* (Reiter *Jahr*) legen fest, was ein Mitglied in einem Jahr statt nach den Regeln schuldet (0 für befreit), mit Grund: Krankheit, ein Amt im Verein. Archivierte Mitglieder sind nicht dabei. Monate, in denen eine Mitgliedschaft durchgehend ruht, zählen nicht (abschaltbar).

### Aufgaben und Schichtpläne

*Arbeitsstunden › Aufgaben und Schichten › Neue Aufgabe*: Name, Tag (und letzter Tag), Ort, ein Hinweis für Helfer, eine **Leitung** und ob sich Mitglieder über ihren Link eintragen. Dann die **Schichten**: was (Grill, Kuchenstand, Abbau), Tag, von und bis (eine Schicht darf über Mitternacht gehen), wie viele Helfer sie braucht und wie viele Stunden sie je Helfer zählt (Vorgabe: ihre Dauer). Die Liste zeigt je Schicht, wer eingetragen ist, wer wartet und wie voll sie ist. *Mitglied eintragen* setzt jemanden in eine Schicht; ist sie voll, kommt er auf die **Warteliste**, außer *Auch wenn voll* ist angekreuzt (die Schicht zeigt dann „überbucht“). Weniger Plätze lassen alle drin; mehr Plätze oder eine Absage lassen den ersten Wartenden nachrücken, bis die Schicht beginnt. *Schicht bearbeiten* berichtigt was, Tag, Zeiten, Plätze und angerechnete Stunden (Eintragungen bleiben, die angerechneten Stunden folgen den neuen Zeiten, außer sie sind von Hand gesetzt) und gibt einer Schicht eine eigene Leitung; ist schon jemand bestätigt, bleiben Tag und Zeiten (erst die Bestätigung zurücknehmen). *Schicht löschen* fragt nach. *Schichtplan als PDF* druckt die Liste zum Aushängen, mit leeren Zeilen für freie Plätze.

Nach einer Schicht sagt die Leitung (oder der Vorstand unter *Wer geholfen hat*), wer **geholfen** hat und wer **nicht gekommen** ist; die Stunden der Helfer werden mit dem Tag der Schicht gebucht, genau einmal, gleich wer bestätigt. Zurücknehmen nimmt die Stunden zurück.

### Helfer-Links

*Arbeitsstunden › Helfer-Links*: ein persönlicher Link je Mitglied (`/helper#…`, nur einmal angezeigt; ein neuer stoppt den älteren; *Sperren* bei verlorenem Handy). Damit kann ein Mitglied am Handy und ohne Konto:

- sich und jeden aus seiner Familie in Schichten offener Aufgaben eintragen; ist eine Schicht voll, auf die Warteliste;
- bis zu den Stunden vor der Schicht absagen, die die Einstellungen nennen (Vorgabe 24); danach sagt es dem Verein Bescheid. Von der Warteliste geht es bis zum Beginn der Schicht. Das geht auch, wenn die Aufgabe keine Eintragungen mehr annimmt;
- das Jahreskonto (Pflicht, geleistet, fehlend) und die Stunden sehen: der Familie zusammen oder jeder Person, wo Familien ihre Stunden nicht gemeinsam leisten. Das letzte Jahr bleibt auf der Seite, bis der Vorstand es abschließt (wenn der Verein darin Stunden geführt hat);
- Stunden ohne Schicht melden (wo die Einstellungen es erlauben); sie zählen, sobald der Vorstand sie unter *Stunden* (*Gemeldet, zu bestätigen*) bestätigt. Höchstens 50 Meldungen je Person warten gleichzeitig, und nur Tage der Mitgliedschaft zählen;
- als Leitung einer Aufgabe oder Schicht bestätigen, wer geholfen hat.

Jeder Link nimmt höchstens 30 Änderungen in 15 Minuten an. Ein Übungsleiter, der eine Aufgabe leitet, bestätigt ihre Schichten auch in seinem **Übungsleiter-Link** (Teil *Schichten*).

Die Liste der Links zeigt *nicht mehr Mitglied* bei wer ausgetreten ist: Der Link funktioniert dann nicht mehr.

### Stunden

*Arbeitsstunden › Stunden*: die Stunden des Jahres mit wer, was und wie lange; *Stunden buchen* für alles ohne Schicht (Stunden als `2`, `1,5` oder `1:30`). *Bearbeiten* berichtigt Tag, Zeit und Notiz, *Löschen* fragt nach; Stunden aus einer Schicht werden bei der Schicht geändert. Stunden zählen im Jahr ihres Tages: Eine Schicht am 31. Dezember zählt für dieses Jahr, auch wenn sie im Januar bestätigt wird.

### Jahresabschluss

*Arbeitsstunden › Jahr* zeigt je Mitglied oder Familie, was sie schulden, geleistet haben und was fehlt, und was die fehlenden Stunden kosten (fehlende Stunden × Satz der Einstellungen, auf den Cent gerundet); *Wer* zeigt die Personen einer Familie mit dem Grund ihrer Pflicht. *Abrechnungen als PDF* und *PDF* in der Zeile machen die Abrechnung eines Kontos; *Excel* (Stunden und Beträge als Zahlen) und *CSV* das Jahr.

Ist das Jahr vorbei, schließt der Vorstand es ab: *Jahr abschließen…* zeigt, wie viele Nachforderungen entstehen und ihre Summe, *Abschließen und berechnen* legt sie an. Jede geht an den Zahler der Familie (ohne Zahler: wer am meisten schuldet) oder das Mitglied und wird mit seinem nächsten Beitragslauf eingezogen (*Beiträge*, Nachforderungen) oder dort sofort angefordert. Das Modul *Beiträge* muss an sein. Ein Jahr wird einmal abgeschlossen; haben sich die Stunden seit dem Öffnen der Seite geändert, wird der Abschluss abgelehnt (neu ansehen). In einem abgeschlossenen Jahr ändert sich nichts mehr (Stunden, Bestätigungen von Schichten, Befreiungen); seine Abrechnungen behalten, wer zu jedem Konto gehörte, was jeder schuldete und geleistet hat, und die damalige Währung. *Jahr wieder öffnen…* löscht seine Nachforderungen, aber nur, solange kein Beitragslauf sie berechnet hat. Mehr Stunden als geschuldet gehen nicht ins nächste Jahr über.

### Gut zu wissen

- Archivieren eines ehemaligen Mitglieds stoppt seinen Helfer-Link und nimmt es aus kommenden Schichten (wer austritt, verliert schon in der Nacht nach dem letzten Tag seine Schichten danach); ein abgeschlossenes Jahr zeigt es auf der Seite, in Abrechnungen und Exporten als „(ehemaliges Mitglied)“, bis es aus dem Archiv geholt wird. **Endgültiges Löschen** löscht seine Schichten und Stunden; ein abgeschlossenes Jahr behält sein Konto, seine Pflicht und seine Stundensumme ohne Namen. Eine Nachforderung, die noch auf einen Beitragslauf wartet, hält das Löschen auf (wie jede Nachforderung).
- Alles, was etwas ändert, und jede Datei steht im Prüfprotokoll mit den Namen der Felder, nie mit Stunden, Namen oder Beträgen.
- Das Modul lässt sich unter *Einstellungen › Module* abschalten; seine Daten bleiben.

## Ehrungen

Das Modul *Ehrungen* (Einstellungen › Module, anfangs aus) zeigt die **Vereinsjubiläen** und **runden Geburtstage** eines Jahres, führt die vergebenen Ehrungen (Ehrennadeln, Ehrenmitgliedschaft) und macht **Urkunden** und die **Liste für die Mitgliederversammlung**. **Vorstand** und **Mitgliederverwaltung** nutzen es; Geburtstage sieht nur der Vorstand.

### Arten von Ehrungen

*Ehrungen › Arten*: Name, Art (Ehrennadel, Ehrenmitgliedschaft, sonstige), das Jubiläum, für das sie ist (25 für die silberne Ehrennadel: die Jubiläumsliste schlägt sie vor), und Reihenfolge. *Beitragsfreiheit anbieten* kennzeichnet Ehrenmitgliedschaften: Beim Ehren setzt *Ab jetzt beitragsfrei* die Beitragsfreiheit des Mitglieds (nur für wer die Beiträge verwaltet, mit eingeschaltetem Modul *Beiträge*). Eine vergebene Art wird abgeschaltet (*In Gebrauch*) statt gelöscht.

### Jubiläen und Geburtstage

*Ehrungen › Jubiläen* zeigt je Jahr die Mitglieder, die eines der Jubiläen der Einstellungen erreichen (Vorgabe 10, 25, 40, 50, 60, 70). **Alle Mitgliedschaften zählen zusammen**, wie in der Statistik: Wer ein Jahr ausgetreten war und wieder eingetreten ist, feiert ein Jahr später (das Jubiläum verschiebt sich um die Tage der Pause); an dem Tag muss die Mitgliedschaft noch laufen. Eingetreten am 29. Februar: In anderen Jahren ist das Jubiläum am 28. Februar. Jede Zeile sagt, ob das Mitglied öffentlichen Glückwünschen zugestimmt hat (das Einwilligungsthema der Einstellungen). *Ehren* öffnet das Formular mit dem Jubiläum und der vorgeschlagenen Art; ein Jubiläum gleicher Jahre wird nur einmal geehrt. Zeiten einer ruhenden Mitgliedschaft zählen mit; ist das in den Einstellungen abgewählt, verschieben sie das Jubiläum wie eine Unterbrechung. Die Statistik zählt die Zeit in jedem Fall mit.

Der **Vorstand** sieht außerdem die **runden Geburtstage** des Jahres (die Alter der Einstellungen, mit *Jeder Geburtstag ab Alter* jeder danach; geboren am 29. Februar: in anderen Jahren am 28. Februar) der heutigen Mitglieder, mit der vergebenen Ehrung; auch ein Geburtstag wird nur einmal geehrt.

### Ehrungen, Urkunden und Mitgliederversammlung

*Ehrungen › Ehrungen*: die Ehrungen eines Jahres oder aller Jahre; *Mitglied ehren* auch für andere Anlässe (ein Geburtstag mit dem Alter, ein anderer Grund); *Bearbeiten* berichtigt eine Ehrung. *Urkunde* macht das PDF: Titel und Text des Anlasses aus den Einstellungen (Jubiläen, Geburtstage, sonstige Anlässe; für jeden gibt es einen mitgelieferten Text) mit `{name}`, `{honour}`, `{years}`, `{date}`, `{club}` und `{reason}` (eine Leerzeile beginnt einen Absatz; einer, der leer bleibt, etwa ohne Begründung, entfällt; andere Platzhalter werden abgelehnt, `{years}` auch im Text für sonstige Anlässe, die keine Jahre haben), Name und Logo des Vereins und Linien für die Unterschriften mit Ort und Datum. *Liste für die Mitgliederversammlung* (PDF oder Excel) enthält die Ehrungen des Jahres und die noch nicht geehrten Jubiläen des Jahres.

### Öffentliche Glückwünsche

Geburtstage und Jubiläen sind intern. Ob der Verein jemandem am Aushang, in der Vereinszeitung oder auf der Website gratulieren darf, folgt dem Einwilligungsthema unter *Ehrungen › Einstellungen*; *Mitgelieferten Text veröffentlichen* veröffentlicht die fertige Einwilligung *Glückwünsche zu Geburtstagen und Jubiläen* (das Thema wählen darf, wer Zustimmungen verwaltet).

### Gut zu wissen

- **Endgültiges Löschen** eines Mitglieds löscht seine Ehrungen; archivierte Mitglieder fallen aus den Listen, und ihre Urkunden werden nicht mehr erstellt.
- Alles, was etwas ändert, und jede Urkunde und Liste steht im Prüfprotokoll mit den Namen der Felder, nie mit Namen oder Begründungen.
- Das Modul lässt sich unter *Einstellungen › Module* abschalten; seine Daten bleiben.

## Versammlungen

Das Modul *Versammlungen* (Einstellungen › Module, anfangs aus) führt die Sitzungen der Gremien des Vereins, wie es die Satzung sagt: Mitgliederversammlung, Vorstand, Abteilungs- oder Jugendversammlung, Ausschüsse. Es lädt fristgerecht ein, führt am Tag die Anwesenheitsliste, zählt Beschlussfähigkeit, Abstimmungen und Wahlen, schreibt das Protokoll mit den eingefügten Ergebnissen, lässt es unterschreiben und legt es als PDF ab; dazu die Ämter des Vereins mit Inhabern und Amtszeiten. Der **Vorstand** macht alles; die Rolle **Schriftführung** führt die Sitzung und schreibt und unterschreibt das Protokoll. Es gilt Ihre Satzung: Vereinsheim setzt um, was Sie einstellen; keine Rechtsberatung.

### Gremien und Ämter

*Versammlungen › Gremien und Ämter › Neues Gremium*: Name, Art, Bereich und die Regeln der Satzung:

- **Wer stimmt ab:** die Mitglieder des Vereins, die Mitglieder eines Bereichs oder die Inhaber der Ämter des Gremiums (der Vorstand). Dazu: **ab Alter** und **bis Alter** (am Tag der Sitzung: Wer an dem Tag 18 wird, stimmt ab; eine neue Mitgliederversammlung beginnt mit 18, andere Gremien mit 16, leer heißt ohne Grenze), **Monate Mitgliedschaft**, **nur aktive Mitglieder** (am Tag in einer Gruppe). Mitglieder ohne Geburtstag gelten als alt genug; die Einladung sagt, wie viele. Mitglieder, deren Mitgliedschaft am Tag ruht, werden wie die anderen eingeladen, stimmen aber nicht ab (die Einladung sagt es ihnen; wird das Ruhen nach dem Einladen eingetragen oder beendet, schickt *Noch Fehlende einladen* ihnen die richtige), außer *Auch Mitglieder mit ruhender Mitgliedschaft stimmen ab* ist angekreuzt; bitte mit der Satzung vergleichen. Wer kommt, wird als Gast eingetragen.
- **Minderjährige:** nicht eingeladen, **Erziehungsberechtigte mit eingeladen** (eine Kopie an die Erziehungsberechtigten von Mitgliedern unter 18, ohne eigene Stimme) oder **Erziehungsberechtigte stimmen für sie** (Mitglieder unter dem Alter stimmen über einen Erziehungsberechtigten ab; die Erziehungsberechtigten bekommen die Einladung). Erziehungsberechtigte sind die Kontakte des Mitglieds der Art *Erziehungsberechtigte(r)*, die Vereinsnachrichten bekommen.
- **Einladung:** Tage der Frist, Formen (E-Mail, Brief, Website), die Frist für Anträge in Tagen vor der Sitzung.
- **Vollmachten** erlaubt und wie viele ein anwesendes Mitglied tragen darf; **Beschlussfähigkeit** (keine, eine Zahl Anwesender oder Prozent der Stimmberechtigten, aufgerundet); ob **Enthaltungen** als abgegebene Stimmen **zählen** (meist nicht); ob die Sitzungen in den **Kalender** der Website kommen (Mitglieder- und Abteilungsversammlungen ja, Vorstand nein).

Jedes Gremium hat **Ämter** (Vorsitz, Stellvertretung, Kasse, Schriftführung, Jugendwart, Kassenprüfung …) mit Sitzen, den Jahren einer Amtszeit (0: offen) und ob jemand **bis zur Nachfolge im Amt bleibt**. *Inhaber hinzufügen* trägt jemanden von Hand ein (bestellt, nachgewählt, aus der Zeit vor Vereinsheim); *Bearbeiten* zeigt, was ein Amt und seine Amtszeiten ändert: *Amtszeit beenden* bei Rücktritt oder Abberufung; *Berichtigen* ändert die Tage einer Amtszeit, *Entfernen* nimmt eine versehentlich eingetragene weg; *Verlauf* zeigt, wer das Amt wann hatte und warum es endete (versehentlich beendet: *Ende zurücknehmen*). **Bald endende Amtszeiten** (in 90 Tagen, Einstellung) und abgelaufene stehen oben.

### Eine Sitzung und ihre Einladung

*Sitzungen › Neue Sitzung*: Gremium, Titel, ordentlich oder außerordentlich, Tag, Zeiten, Ort und/oder ein Online-Link, ein Hinweis für die Einladung. Unter *Vorbereitung*: die **Tagesordnung** (Information, Beschluss, Satzungsänderung, Wahl mit Amt und Sitzen; die Mehrheit, die jeder Punkt braucht: einfach, absolut (mehr als die Hälfte der anwesenden Stimmen, Enthaltungen wirken also wie *Nein*), zwei Drittel, drei Viertel, womit eine Satzungsänderung beginnt; geheim), Unterlagen zur Tagesordnung (PDF oder Bild, je bis 10 MB) und die **Anträge** mit dem Tag ihres Eingangs (nach der Frist: als *verspätet* markiert). Der **Text** eines Punkts und der Antrag dazu stehen in der Einladung: Der neue Wortlaut der Satzung gehört dorthin. Der Hinweis, die Texte der Punkte, die Anträge und das Protokoll lassen sich gestalten, mit Tabellen und Links, in der E-Mail und im PDF. *Bild hinzufügen* unter einem Text hängt ein Bild an die Sitzung und zeigt es dort, wo der Cursor steht; ein schon vorhandenes wird über seinen Namen eingefügt. Bilder, die in der Einladung zu sehen sind, hängen nicht noch einmal als Datei an; in PDFs sind sie höchstens so breit wie der Text.

*Einladung* zeigt den **letzten Tag** je Form und wie viele eine E-Mail oder einen Brief bekommen. Die Frist wird vorsichtig gezählt: „14 Tage“ heißt 14 volle Tage zwischen dem Tag, an dem die Einladung rausgeht, und dem Tag der Sitzung, beide nicht mitgezählt; ein Brief kommt um seine Laufzeit dazu (Einstellung, 3). Ein letzter Tag an einem Samstag, Sonntag oder Feiertag rückt auf den Werktag davor (bundesweite Feiertage; unter *Einstellungen* die Ihres Bundeslands, jedes Jahr, und eigene einzelne Tage). Es zählen die Tage des Vereinskalenders, die Sommerzeit ändert nichts. *Jetzt einladen* schickt die E-Mails über den Nachrichten-Ausgang (Vereinspflicht: auch an alle, die Informationen abbestellt haben; jeder in seiner Sprache mit Tagesordnung und der Einladung als PDF) und führt die anderen als **Briefe zum Drucken** (*Briefe zum Drucken*: ein PDF mit Ihrem Briefkopf, jeder in der Sprache des Mitglieds, als gedruckt markiert; es enthält nur die noch nicht gedruckten, *Alle Briefe noch einmal* den ganzen Stapel). Unterlagen gehen bis zusammen etwa 6,5 MB mit der E-Mail, weil viele Mailserver mehr ablehnen; die E-Mail nennt, was fehlt. Die Vorschau zählt Briefe ohne vollständige Adresse. Nach dem letzten Tag warnt Vereinsheim und lädt erst nach *Trotzdem einladen* ein: Eine verspätete Einladung kann die Sitzung anfechtbar machen. *Noch Fehlende einladen* erreicht inzwischen eingetretene Mitglieder und alle, deren E-Mail nicht ankam (per Brief oder an eine inzwischen berichtigte Adresse). Wer eine eingeladene Sitzung verlegt, lädt neu ein; die neue Einladung sagt, welchen Tag sie ersetzt. Mit der Website bekommt die Sitzung einen **Termin-Entwurf** in deren Kalender (die Redaktion veröffentlicht ihn); eine Absage nimmt einen Entwurf weg. **Absagen** hält noch wartende E-Mails zurück; wer schon eingeladen war, erfährt es, wenn Sie *Eingeladenen per E-Mail absagen* drücken und die *Briefe mit der Absage* drucken.

### Am Tag

*Sitzung eröffnen* (vor ihrem Tag fragt die App nach, denn danach kann niemand mehr eingeladen werden; aus Versehen eröffnet? *Eröffnung zurücknehmen* geht, solange noch nichts festgehalten ist): Die am Tag Stimmberechtigten werden für die Beschlussfähigkeit gezählt, und die **Regeln des Gremiums von diesem Moment** (Name, Stimmrecht, Vollmachten, Beschlussfähigkeit, Enthaltungen) stehen für diese Sitzung fest: Wer das Gremium später ändert, ändert keine schon eröffnete Sitzung. Die **Anwesenheit** ist fürs Handy gemacht: oben die anwesenden Stimmen gegen die Beschlussfähigkeit, eine Suche, ein Tipp auf *Da*. *Vollmacht* gibt die Stimme eines Abwesenden einem Anwesenden (über die Grenze des Gremiums hinaus abgelehnt); für Minderjährige, für die Erziehungsberechtigte stimmen, *Erziehungsberechtigte(r) da* mit dem Namen; *Geht* nimmt die Stimme (und getragene Vollmachten) weg; Gäste haben keine Stimme. Wer eingecheckt ist und sich als nicht stimmberechtigt erweist (ein berichtigter Geburtstag), steht gesondert und lässt sich herausnehmen.

**Abstimmungen:** Ja, Nein, Enthaltungen und ungültige als Zahlen (nie, wer wie gestimmt hat) und der beschlossene Wortlaut; das Ergebnis folgt der Mehrheit des Punkts. Stimmengleichheit ist abgelehnt; mehr Stimmen als Anwesende werden abgelehnt, auch wenn niemand eingecheckt ist: Ein Gremium ohne Anwesenheitsliste trägt die Zahl bei *Anwesende Stimmen* ein. Ohne **Beschlussfähigkeit** warnt die Seite, und eine Abstimmung wird erst nach *Trotzdem erfassen* übernommen; das Protokoll nennt es dann. Ist gezählt, steht die Mehrheit des Punkts fest; zum Ändern das Ergebnis *zurücknehmen*. **Wahlen:** Kandidaten (Mitglieder oder ein Name), Stimmen je Kandidat, bei mehreren Sitzen die Zahl gültiger Stimmzettel; gleiche Stimmen um den letzten Sitz wählen niemanden: *Weiterer Wahlgang* behält den ersten im Protokoll, und *Weiterer Wahlgang zwischen …* lässt nur die mit gleichen Stimmen übrig. Wer schon gewählt ist, behält den Sitz und steht im weiteren Wahlgang nicht zur Wahl: Er besetzt die noch offenen Sitze, und nur seine eigenen Stimmen zählen. Gewählte *nehmen an*; dann zeigt *Ins Amt übernehmen …* die neuen Amtszeiten (ab dem Tag der Sitzung für die Jahre des Amts) und die Amtszeiten, die am Tag davor enden (bei mehreren Sitzen die am längsten laufende oder die Sie auswählen), und *Übernehmen* trägt sie ein, auch nach den Unterschriften unter dem Protokoll. Übernehmen kann nur der Vorstand.

### Protokoll

*Protokoll*: Versammlungsleitung und Protokollführung, Eröffnung, Notizen je Punkt, beschlossener Wortlaut, Schluss; Anwesenheit (mit Vollmachten, Erziehungsberechtigten, Gästen und wer gegangen ist), Beschlussfähigkeit, Abstimmungen und Wahlen kommen von selbst ins PDF. *Entwurf (PDF)* jederzeit. *Sitzung schließen* macht das Unterschreiben möglich; Anwesenheit, Stimmen und Texte lassen sich berichtigen, bis beide unterschrieben haben. Dann **unterschreiben** Versammlungsleitung und Protokollführung auf dem Bildschirm (oder tippen ihren Namen). Sobald beide unterschrieben haben, ist das PDF abgelegt (in der Sprache der Person, die als zweite unterschreibt) und die Sitzung **gesperrt**: Nichts daran ändert sich mehr; eine Berichtigung ist ein Beschluss der nächsten Sitzung. Eine Änderung vor der zweiten Unterschrift, auch an Stimmen, Anwesenheit oder Tagesordnung, nimmt die erste zurück. Danach schickt der Vorstand das Protokoll per E-Mail (an die Anwesenden oder alle Stimmberechtigten, für Minderjährige an die Erziehungsberechtigten, nicht an alle, die Informationen abbestellt haben; ein zweites Mal nur nach Rückfrage; braucht das Modul *Nachrichten*) und erstellt eine **Zusammenfassung für die Website** (ein Beitragsentwurf mit den Beschlüssen im Wortlaut, ohne die Bilder der Sitzung; Namen der Gewählten nur mit Häkchen).

### Gut zu wissen

- Mitglieder, die **austreten**, beenden ihre Amtszeiten an ihrem letzten Tag (nachts), **archivierte** am Tag der Archivierung. Endgültiges Löschen eines Mitglieds behält seinen Namen in Ämtern, Kandidaturen, Anträgen und der Anwesenheit abgehaltener Sitzungen: Das sind Unterlagen des Vereins; Einladungen gehen.
- Eine Sitzung mit Einladungen oder eine abgehaltene bleibt: absagen (mit Grund); wartende Einladungen einer abgesagten Sitzung gehen nicht mehr raus.
- Das Prüfprotokoll nennt Befehl und Felder, nie Namen, Texte oder Ergebnisse.
- Das Modul lässt sich unter *Einstellungen › Module* abschalten; seine Daten bleiben.

## Hallen und Inventar

Das Modul *Hallen und Inventar* (Einstellungen › Module, anfangs aus) führt die Hallen, Plätze und Räume des Vereins mit ihrer Belegung, Buchungen von Spielen, Veranstaltungen und Fremdmietern, Anfragen der Übungsleiter, das Inventar mit Ausleihe und die Schlüssel mit ihren Inhabern. Alles macht der **Vorstand** und die neue Rolle **Hallen und Material** (Hallenwart, Materialwart); diese Rolle sieht Namen von Mitgliedern nur zum Verleihen und für Schlüssel.

### Hallen und ihre Teile

*Hallen › Hallen › Neue Halle/Fläche*: Name, Art (Halle, Platz, Raum, Bahn), Eigentümer (vereinseigen oder kommunal), Kapazität, Adresse und die **Öffnungszeiten** je Wochentag (oder *Immer offen*; für Mitternacht 00:00 als Ende eingeben, **+** fügt eine zweite Öffnungszeit nach der Mittagspause hinzu). *Teil hinzufügen* teilt eine Halle, z. B. in *Drittel A*, *Drittel B* und *Drittel C*. Ein Teil kann andere Teile **umfassen** (*Drittel A+B*) und überschneidet sich dann mit ihnen. Zwei Buchungen stehen sich im Weg, wenn ihre Flächen einen Teil teilen: die ganze Halle und jedes Drittel, zwei Drittel und das Drittel, das sie umfassen; zwei verschiedene Drittel nicht. Teile folgen den Öffnungszeiten und Schließungen der Halle. Eine Halle mit Buchungen wird nicht gelöscht: stattdessen *In Gebrauch* abwählen. Sie nimmt dann keine neuen Buchungen an und ihr Kalender-Link ruht; was gebucht ist, bleibt und lässt sich noch ändern oder stornieren. Ein Teil, den ein anderer Teil umfasst, lässt sich nicht in eine andere Halle verschieben.

### Schließungen und Schulferien

*Schließungen* schließen eine Halle (mit ihren Teilen) oder alle an einigen Tagen (Boden wird versiegelt, kommunale Schließung). **Schulferien** sind eine änderbare Liste je Bundesland: jeden Ferienzeitraum mit seinem Bundesland (BW, BY, BE … oder ein eigenes Kürzel) eintragen. Sie schließen die Hallen mit *In den Schulferien geschlossen*, solange unter *Hallen › Einstellungen* dieses Bundesland gewählt ist. Vereinsheim bringt keine Ferientermine mit: einmal im Jahr vom Kultusministerium des Landes übernehmen.

### Trainings der Gruppen

Die wöchentlichen Trainings der Gruppen kommen aus dem **Trainingsplan** (Modul *Anwesenheit*), mit abgesagten Einheiten und Pausen. Ihre Halle wird über den Ort im Plan gefunden (*Halle Schulstraße* findet die Halle dieses Namens, Groß- und Kleinschreibung und Akzente zählen nicht; ein Teil über seinen vollen Namen *Halle Schulstraße – Drittel A* oder den eigenen, wenn kein anderer Teil ihn hat). Unter *Hallen › Trainings der Gruppen* lässt sich jedes Training stattdessen mit einer Halle oder einem Teil **verknüpfen**; der Ort bleibt für die Anwesenheitslisten. *Nach Ort gefundene verknüpfen* verknüpft alle auf einmal, wenn das Modul neu ist.

### Belegung

*Hallen › Belegung* zeigt eine **Woche** (sieben Spalten auf breitem Bildschirm, die Tage untereinander auf dem Telefon) oder einen **Monat** (einen Tag antippen für seine Liste) für eine Halle, mit den Teilen und Hallen, die einen Teil mit ihr teilen, oder für alle. Gezeigt werden Trainings, Buchungen, Anfragen (gestrichelt) und Schließungen; ein **Konflikt** (⚠) ist derselbe Teil zur selben Zeit, ein geschlossener Tag oder eine Zeit außerhalb der Öffnungszeiten.

### Buchungen

*Hallen › Buchungen › Neue Buchung*: Halle, Art (Spiel, Veranstaltung, Vermietung, Zusatztraining), Titel, Gruppe, ein Fremdmieter mit Kontakt, der Tag (oder mehrere Tage), die Zeiten und **Wiederholung** jede Woche oder alle zwei Wochen bis zu einem letzten Tag (höchstens etwa zwei Jahre; eine einmalige Buchung höchstens 31 Tage). Die Zeiten sind die Uhrzeit des Vereins: eine Buchung um 18:00 bleibt um 18:00, wenn die Sommerzeit beginnt oder endet. Eine wiederkehrende Buchung lässt geschlossene Tage (Ferien, Schließungen) aus, außer man wählt das ab; *Prüfen* zeigt die Tage, an denen sie stattfindet, und was im Weg ist. Speichern wird abgelehnt, solange etwas im Weg ist; *Trotzdem speichern* anhaken, wenn eine gemeinsame Nutzung abgesprochen ist. *Tag herausnehmen* gibt einen einzelnen Tag einer wiederkehrenden Buchung frei (den Tag unter *Herausgenommene Tage* antippen, um ihn wieder aufzunehmen). *Buchung stornieren* fragt nach und lässt sie als storniert in der Liste; das lässt sich nicht zurücknehmen.

### Anfragen der Übungsleiter

Im Übungsleiter-Link sehen Übungsleiter unter *Hallen* die Woche einer Halle (Gruppen, Buchungen und Schließungen; die eigenen Gruppen und Anfragen markiert) und **fragen eine Halle an** für eine der Gruppen, die sie heute leiten: einmal oder wöchentlich, ab heute bis zu den Tagen der Einstellungen im Voraus (Vorgabe 180; das gilt auch für den letzten Tag einer wöchentlichen Anfrage), höchstens 20 offene Anfragen. *Prüfen* zeigt, was im Weg ist. Die Anfrage wartet unter *Hallen › Buchungen › Anfragen der Übungsleiter* (und als Zahl an *Hallen* im Menü); *Entscheiden …* zeigt die Konflikte, dann *Zusagen* (abgelehnt, solange etwas im Weg ist, außer mit *Trotzdem speichern*) oder *Ablehnen* mit einem Grund, den der Übungsleiter sieht. Übungsleiter können offene Anfragen zurückziehen. *Übungsleiter dürfen über ihren Link Hallen anfragen* in den Einstellungen abzuwählen blendet den Teil aus. Ist das Modul *Anwesenheit* aus, macht der Vorstand die Links der Übungsleiter unter *Hallen › Übungsleiter-Links*.

### Kalender und Website

*Kalender-Link* bei jeder Halle macht einen Link zum Abonnieren in einem Kalenderprogramm (Buchungen und Trainings mit Titel, Schließungen; 30 Tage zurück bis ein Jahr voraus). Er wird einmal gezeigt und nur als Prüfwert gespeichert; ein neuer Link beendet den alten, *Kalender-Link beenden* beendet ihn. Der Link führt auf die öffentliche Adresse, so erreichen ihn auch Telefone außerhalb des Vereinsnetzes; eine Änderung erscheint dort nach einigen Minuten, sobald das Kalenderprogramm wieder fragt.

Mit dem Modul *Website* eingeschaltet bei einer Halle *Belegung auf der Website zeigen* anhaken: Die Kalenderseite der Website zeigt dann ihre Woche (und die ihrer Teile) nur mit **belegt** und **geschlossen**, nie wer sie nutzt, dazu ein Kalender-Abo derselben.

### Inventar und Ausleihe

*Hallen › Inventar*: ein **Einzelstück** mit Inventarnummer (eindeutig) oder ein **Bestand** mit Anzahl (Bälle, Leibchen), mit Kategorie, Halle und Ort, Bereich, Wert je Stück, Kaufdatum und Zustand. *Verleihen* gibt Stücke an ein Mitglied von heute (nicht archiviert; über den Namen gesucht) oder eine Gruppe, zurück nach den Ausleihtagen der Einstellungen (14), außer man wählt einen Tag. *Zurücknehmen* schließt eine Ausleihe ab: fehlende Stücke (beim Einzelstück: *Nicht zurückgegeben*) werden ein Verlust (der Bestand wird kleiner, ein Einzelstück verloren), ein Schaden wird notiert (ein Einzelstück ist dann beschädigt). *Details* zeigen Ausleihen und Notizen eines Gegenstands; dort Schaden, Verlust, Reparatur oder Notizen eintragen. **Überfällige** Ausleihen stehen oben; *Per E-Mail erinnern* schickt je überfälliger Ausleihe eine E-Mail an das Mitglied (Modul *Nachrichten* mit Mailserver; Gruppen und Mitglieder ohne Adresse persönlich erinnern, sie zählen nicht als erinnert). Ein versehentlich angelegter Gegenstand verschwindet mit *Bearbeiten › Gegenstand löschen* (mit Ausleihen und Notizen, nur solange nichts verliehen ist); sonst besser auf *ausgemustert* setzen, dann bleibt der Verlauf. *Excel*, *CSV* und *PDF* (mit dem Briefkopf des Vereins) erstellen die Inventarliste im Hintergrund; der Knopf speichert sie dann einmal.

### Schlüssel

*Hallen › Schlüssel*: jeder Schlüssel mit Nummer, den Türen, die er schließt, einer Halle und dem üblichen **Pfand** (nur zur Information; es wird nichts gebucht). Ein neuer Schlüssel beginnt mit dem üblichen Pfand der Einstellungen. *Ausgeben* gibt einen Schlüssel an ein Mitglied von heute, das **auf dem Bildschirm unterschreibt** (oder seinen Namen tippt und bestätigt); Pfand und ob es bezahlt wurde werden notiert (leeres Feld: kein Pfand). *Zurücknehmen* wird wieder unterschrieben und notiert, ob das Pfand zurückgezahlt wurde. *Als verloren melden* beendet die Ausgabe und markiert den Schlüssel als verloren, auch auf der Quittung (wieder *in Gebrauch* setzen, wenn er auftaucht). *Bearbeiten › Schlüssel löschen* entfernt einen Schlüssel, den niemand hat, mit seinem Verlauf; sonst besser auf *ausgemustert* setzen. *Verlauf* zeigt jeden, der einen Schlüssel hatte, mit einer **Quittung als PDF** (Bedingungen und Unterschriften). *Liste als PDF* oder Excel zeigt, wer welchen Schlüssel hat.

**Mitglieder, die austreten:** Schlüssel von Mitgliedern, die gekündigt haben, ausgetreten, zurückgetreten oder archiviert sind, stehen unter *Schlüssel einsammeln* (und zählen an *Hallen* im Menü); *Per E-Mail um Rückgabe bitten* schreibt ihnen (archivierte Mitglieder bekommen keine E-Mails: persönlich fragen). Ein Mitglied, das noch einen Schlüssel hat, **lässt sich nicht endgültig löschen**: erst den Schlüssel zurücknehmen oder als verloren melden.

### Gut zu wissen

- Endgültiges Löschen eines Mitglieds lässt seine Ausleihen und Schlüsseleinträge als „(gelöschte Person)“ stehen; Unterschriften und Notizen verschwinden.
- Die Währung ist die des Vereins (*Beiträge › Einstellungen*). Wechselt sie, behalten Werte und Pfand ihren Betrag (20,00 bleibt 20,00, in Yen wird daraus 20).
- Jede Änderung steht im Prüfprotokoll mit den Namen der Felder, nie mit Titeln, Mietern, Nummern oder Namen.
- Das Modul lässt sich unter *Einstellungen › Module* abschalten; seine Daten bleiben.

## Qualifikationen

Das Modul *Qualifikationen* (Einstellungen › Module, anfangs aus) hält die Lizenzen, Karten und Kurse von Übungsleitung und Helfern mit ihrem Ablauftag fest und die **erweiterten Führungszeugnisse**, die die Arbeit mit Kindern und Jugendlichen braucht (§ 72a SGB VIII). Es erinnert rechtzeitig, zeigt eine Übersicht mit Ampeln und prüft, wenn jemand Übungsleitung oder Helfer einer Gruppe mit Minderjährigen wird. **Vorstand**, **Mitgliederverwaltung** und die neue Rolle **Kinderschutz** pflegen Qualifikationen; die Vermerke zu Führungszeugnissen sehen nur **Vorstand** und **Kinderschutz** (ein kleiner, fester Kreis).

### Arten von Qualifikationen

*Qualifikationen › Arten*: *Übliche Arten hinzufügen* legt die Trainerlizenzen C, B und A des DOSB an (gültig vier, vier und zwei Jahre, 15 Fortbildungsstunden je Verlängerung), die Jugendleiter-Card Juleica (drei Jahre), Erste Hilfe und Rettungsschwimmer (zwei Jahre) und Schiedsrichter (unbefristet), benannt in der Sprache der Verwaltung. An die Regeln der eigenen Verbände anpassen (die Jahre sind die Höchstwerte des DOSB: Basketball und Badminton etwa geben der B-Lizenz drei; manche zählen bis zum Quartalsende, den Tag dann von Hand eintragen) oder eigene anlegen: Name, Gruppe, Gültigkeit in Jahren (leer: unbefristet), Fortbildungsstunden je Verlängerung und *Trainerlizenz*, damit sie bei der Übungsleiter-Abrechnung erscheint. Eine Art, die jemand hat, wird abgeschaltet statt gelöscht.

### Die Qualifikationen einer Person

*Qualifikationen › Übersicht* zeigt die heutige Übungsleitung und Helfer und alle mit einer Qualifikation, jeweils mit Ampel: **grün** in Ordnung, **gelb** ab den Tagen im Voraus (Einstellung, 60) vor dem letzten gültigen Tag bis zu diesem Tag, **rot** ab dem Tag danach oder wenn ein Nachweis fehlt. Eine Person antippen oder für jemand Neues *Person suchen*.

- *Qualifikation hinzufügen*: Art, erworben am, Nummer, ausgestellt von, geleistete Fortbildungsstunden, eine Notiz und ein **Scan** (Foto oder PDF; Fotos werden ohne Metadaten neu erzeugt, PDFs streng geprüft und unverändert behalten; verschlüsselt gespeichert, außer das ist ausgeschaltet, jeder Abruf im Prüfprotokoll). *Gültig bis* ergibt sich aus der Art: erworben am 1. März 2024 für vier Jahre gilt bis 29. Februar 2028 (bis zum Vortag; der Tag auf der Karte lässt sich auch eintragen).
- *Verlängern*: ein neuer Eintrag ab dem Tag der Verlängerung. **Rechtzeitig** verlängert (am oder vor dem letzten gültigen Tag), läuft die neue Gültigkeit ab dem bisherigen Ende weiter, es geht nichts verloren (eine Trainerlizenz endet höchstens ihre Jahre und 92 Tage nach der Verlängerung, mehr lässt der DOSB nicht zu); **zu spät** zählt sie ab dem Tag der Verlängerung. Die frühere bleibt als Verlauf. Wird eine Verlängerung gelöscht, gilt wieder die frühere. *Frühere* zeigt den Verlauf; auch dort lassen sich Einträge ändern und löschen; die Art bleibt innerhalb eines Verlaufs gleich, und seine Tage bleiben in der Reihenfolge.

### Erweitertes Führungszeugnis

Wer eine Gruppe als Übungsleitung oder Helfer leitet, in der mindestens eine teilnehmende Person **heute unter 18** ist, braucht den Nachweis, den die Einstellungen verlangen (Übungsleitung und Helfer: vorgegeben das Führungszeugnis; für Helfer lässt sich eine **Selbstverpflichtung** einstellen). Wer keine Gruppe hat, etwa der Jugendwart, wird unter *Was diese Person braucht* von Hand eingestellt.

Der Verein vermerkt **nur**, was § 72a Abs. 5 SGB VIII erlaubt: dass ein Führungszeugnis eingesehen wurde, sein **Ausstellungsdatum**, wann und **von wem** es eingesehen wurde und ob es **einschlägige Eintragungen** enthält. Das Führungszeugnis wird zurückgegeben; Vereinsheim hat kein Feld für seinen Inhalt und kein Hochladen dafür. Bei der Vorlage darf es höchstens **drei Monate** alt sein und gilt **fünf Jahre** ab dem Ausstellungsdatum (beides Einstellungen, wie es die meisten Vereinbarungen mit dem Jugendamt verlangen). Die Vermerke verschwinden von selbst **sechs Monate** nach der letzten Tätigkeit als Übungsleitung oder Helfer (Einstellung, höchstens sechs; § 72a Abs. 5); auch ein Austritt beendet die Tätigkeit. Von Hand verschwinden sie sofort, wenn jemand die Tätigkeit nicht aufnimmt. Später eingesehene Vermerke (jemand kommt wieder) und Vermerke von Personen, die nie eine Gruppe geleitet haben, verschwinden dieselbe Zeit nach dem Tag der Einsichtnahme. Wer unter *Was diese Person braucht* von Hand eingestellt ist, behält seine Vermerke, solange er im Verein ist. Gelöscht wird rechtzeitig auch, während das Modul abgeschaltet ist.

*Aufforderung zum Führungszeugnis (PDF)* erstellt die Aufforderung, die das Bürgeramt braucht (§ 30a Abs. 2 BZRG): die Person, die Tätigkeit mit Minderjährigen, die Bestätigung des Vereins und bei ehrenamtlicher Tätigkeit die Bitte um Gebührenbefreiung. Sie ist immer auf Deutsch, gleich welche Sprache Verwaltung oder Person eingestellt haben, weil eine deutsche Behörde sie liest. Der Tag der letzten Aufforderung wird angezeigt.

### Wenn jemand Übungsleitung oder Helfer wird

Wird ein Mitglied ohne gültigen Nachweis Übungsleitung oder Helfer einer Gruppe mit Minderjährigen, warnt die Mitgliederseite und fragt nach (*Trotzdem speichern*). Mit der Einstellung *Ablehnen* wird das Speichern abgelehnt, bis der Nachweis vermerkt ist: zuerst das Führungszeugnis vermerken, dann die Gruppe eintragen. Gruppen von Erwachsenen und bestehende Aufgaben werden nie abgelehnt. Die Warnung sagt nur, dass ein Nachweis fehlt, nichts aus den Vermerken.

### Erinnerungen

Mit dem Modul *Nachrichten* und einem Mailserver schickt der tägliche Lauf jeder Person zu ihrer **eigenen** Qualifikation oder ihrem Führungszeugnis einmal eine E-Mail, wenn sie fällig wird (Tage im Voraus), und einmal, wenn sie abgelaufen ist; die Verwaltungsnutzer mit diesem Modul bekommen eine **Übersicht** (Zeilen zu Führungszeugnissen nur für Vorstand und Kinderschutz; ein fehlendes Führungszeugnis nur dort). Jede Sache wird je Stufe und Gültig-bis-Tag einmal erinnert; eine Verlängerung beginnt neu. Personen ohne eigene Sprache bekommen die Sprache der Einstellungen.

### Übungsleiter, Abrechnung, Übriges

- Im **Übungsleiter-Link** zeigt *Qualifikationen* die eigenen Qualifikationen und wann das Führungszeugnis wieder fällig ist (nur lesen; nichts von anderen, keine Vermerke; bei einschlägigen Eintragungen steht dort nur, dass etwas mit dem Vorstand zu klären ist).
- Ist die **Übungsleiter-Abrechnung** an, stehen gültige Trainerlizenzen neben der Person und ihrem eigenen Satz, damit sich ein Satz „mit Lizenz“ prüfen lässt.
- Wird ein **Mitglied endgültig gelöscht**, gehen seine Qualifikationen mit den Scans, die Vermerke und seine Erinnerungen mit. Archivierte Mitglieder sind hier ausgeblendet.
- Jede Änderung steht im Prüfprotokoll mit den Namen der Felder, nie mit Nummern, Notizen oder Namen. Das Modul lässt sich unter *Einstellungen › Module* abschalten; seine Daten bleiben, außer Vermerken zu Führungszeugnissen, deren Zeit um ist.

## Mitgliederbereich

Mit dem Modul *Mitgliederbereich* (Einstellungen › Module, anfangs aus) melden sich Mitglieder und Eltern auf der öffentlichen Seite des Vereins unter `/my` an. Sie sehen ihre eigenen Daten, die ihrer Kinder und die Termine des Vereins, auch die nur für Mitglieder. Eintragen lässt sich dort nur, dass jemand nicht zu einem Training kommt; Bankdaten, Beiträge und Notizen erscheinen nicht. Jede öffentliche Seite führt dann unten zum Mitgliederbereich.

### Wer was sieht

- **Mitglieder** ab einem einstellbaren Alter (Vorgabe 14 Jahre) sehen ihre eigenen Daten.
- **Eltern** sehen die Daten ihrer Kinder **unter 18**. Eltern sind die Kontaktpersonen der Art *Erziehungsberechtigt* auf der Mitgliedsseite des Kindes und das Mitglied, das für die Familie zahlt. Wer mit gleichem Namen und gleicher E-Mail-Adresse (oder in derselben Familie) bei mehreren Kindern steht, hat einen Zugang für alle. Wer selbst Mitglied ist, hat einen Zugang für sich und die Kinder, wenn an beiden Stellen dieselbe E-Mail-Adresse steht und man mindestens 16 Jahre älter ist als das Kind; der Name allein zählt nicht, weil Vater und Sohn gleich heißen können. Wird der Name eines Elternteils berichtigt oder ändert er sich durch Heirat, bleibt der Zugang, solange Vorname, E-Mail-Adresse und Kind gleich bleiben.
- Von anderen Kontaktpersonen des Kindes sehen Eltern nur Name und Beziehung, nicht Telefon und E-Mail: Eltern leben manchmal getrennt.
- Ein Kind ohne Geburtstag wird Eltern nicht gezeigt: bitte den Geburtstag eintragen.
- Das alles wird jedes Mal neu bestimmt: Am 18. Geburtstag des Kindes, wenn eine Kontaktperson entfernt wird oder wenn eine Mitgliedschaft endet, endet der Zugang von selbst.

### Training, Ergebnisse, Sportabzeichen

Weitere Reiter erscheinen von selbst, wenn ihr Modul an ist und es für eine Person etwas zu zeigen gibt. Jeder zeigt nur diese Person, nie andere.

- **Training** (Modul *Anwesenheitslisten*): die Trainings der eigenen Gruppen in den nächsten vier Wochen mit Ausfällen und Ferien, *Kann nicht kommen* bis zum Beginn, die letzten vier Wochen mit dem, was der Übungsleiter eingetragen hat, und wie oft jemand dieses und letztes Jahr dabei war. Das nächste Training steht auch auf der Startseite. Notizen zu einer Einheit sind nie zu sehen.
- **Trainingsplan** (Modul *Trainingsplan*): Unter *Training* öffnet *Plan ansehen* den Plan eines Trainings, und zwar nur Pläne, die ein Übungsleiter oder der Vorstand mit *Teilnehmende dürfen diesen Plan im Mitgliederbereich sehen* freigegeben hat. Zu sehen sind Teile und Übungen, nie Notizen, Bewertungen oder Rückmeldungen.
- **Wettkämpfe**: kommende Starts, Bestleistungen, alle Ergebnisse und ab zwei Ergebnissen in einer Disziplin eine Linie, die den Verlauf zeigt. Startgelder und Notizen sind nie zu sehen.
- **Sportabzeichen**: siehe Kapitel *Sportabzeichen*.

### Wege zur Anmeldung

*Mitgliederbereich › Einstellungen* legt die Wege fest, mindestens einen der ersten beiden:

- **Persönlicher Link:** öffnet den Bereich ohne Passwort, immer wieder, so viele Tage wie eingestellt (365). Gut für alle, die kein Passwort möchten. Wer den Link hat, sieht die Daten; er gehört nur in die Hände der Person.
- **Passwort:** Nach der ersten Anmeldung wählen Mitglieder unter *Zugang* selbst Anmeldename und Passwort. Ohne persönliche Links enthält die Einladung dafür einen einmaligen Link.
- **Anmelde-Link per E-Mail:** Mit dem Modul *Nachrichten*, einem E-Mail-Konto und der öffentlichen Adresse des Vereins schickt die Anmeldeseite auch einen Link, der einmal und eine Stunde lang gilt, an die Adresse, die der Verein hat. So geht es auch nach einem vergessenen Passwort weiter. Anfangs darf ihn jeder anfordern, dessen Adresse der Verein hat; abgeschaltet nur noch, wer eingeladen wurde, einen Link bekommen hat oder den Bereich schon nutzt. Nach 20 solchen E-Mails an eine Adresse an einem Tag gibt es nur noch eine je Stunde. Die Seite verrät nie, ob eine Adresse bekannt ist.

### Einladungen, Links, Sperren

*Mitgliederbereich › Zugänge* zeigt alle, die sich anmelden dürfen, mit dem Stand ihres Zugangs.

- *Alle ohne Zugang einladen* schickt jeder Person eine E-Mail mit ihrem eigenen Link; *Einladen* macht es für eine. Links, die jemand schon hat, gelten weiter.
- *Link erstellen* zeigt einen Link einmal, zum Ausdrucken oder selbst Verschicken. Bisherige Links funktionieren dann nicht mehr, alle Geräte werden abgemeldet, und ein gewähltes Passwort gilt nicht mehr: Das ist der Weg, wenn ein Link in falsche Hände geraten ist.
- *Sperren* meldet alle Geräte ab und beendet Link und Passwort; auch ein neuer Link lässt sich nicht anfordern. *Wieder erlauben* hebt das auf; die Person braucht dann einen neuen Link. Eine Sperre bleibt, auch wenn ein Mitglied archiviert wird und zurückkommt.

Vorstand und die Rolle *Mitgliederverwaltung* verwalten den Bereich. Wer archiviert oder gelöscht wird, verliert den Zugang; ein Zugang, der seit 90 Tagen nichts mehr zeigt, wird entfernt. Nach fünf falschen Passwörtern von einem Anschluss wartet die Anmeldung bis zu 15 Minuten; der Link per E-Mail geht währenddessen weiter.
