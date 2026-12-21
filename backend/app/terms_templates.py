"""Neutral templates of the club's terms of use, privacy notice and imprint (terms.py), in Markdown, English and
German. They are starting points, clearly marked as templates and not legal advice: the board fills in the gaps
([…]), adapts them to the club and has them checked before publishing. `{club}` is replaced by the club's name.
"""

_MARK = {
    "en": "> **Template – not legal advice.** Adapt this text to the club, fill in every […] and have it checked "
          "before publishing. Then delete this note.\n\n",
    "de": "> **Vorlage – keine Rechtsberatung.** Diesen Text an den Verein anpassen, jedes […] ausfüllen und vor dem "
          "Veröffentlichen prüfen lassen. Danach diesen Hinweis löschen.\n\n",
}

_TERMS = {
    "en": """# Terms of use of the online services of {club}

## 1. Scope
These terms apply to the online services of {club} (the club): the sign-up portal, confirmation and cancellation
links, the coaches' page and the club's website.

## 2. Personal links
Personal links are meant for the person they were sent to. Please do not pass them on. A link works for a limited
time; the club can stop it at any time.

## 3. Correct information
Please enter correct and complete information. Changes (address, bank account) are made through the club.

## 4. Availability
The club runs the services as volunteers and cannot promise that they are always available.

## 5. Changes
The club may change these terms. Members are asked to agree to a new version; corrections of wording keep earlier
agreements valid.

## 6. Contact
[Name, address and e-mail of the board]
""",
    "de": """# Nutzungsbedingungen der Online-Dienste von {club}

## 1. Geltungsbereich
Diese Bedingungen gelten für die Online-Dienste von {club} (Verein): das Anmeldeportal, Bestätigungs- und
Kündigungslinks, die Übungsleiter-Seite und die Website des Vereins.

## 2. Persönliche Links
Persönliche Links sind für die Person bestimmt, an die sie geschickt wurden. Bitte nicht weitergeben. Ein Link gilt
eine begrenzte Zeit; der Verein kann ihn jederzeit sperren.

## 3. Richtige Angaben
Bitte richtige und vollständige Angaben machen. Änderungen (Anschrift, Bankverbindung) laufen über den Verein.

## 4. Verfügbarkeit
Der Verein betreibt die Dienste ehrenamtlich und kann nicht zusagen, dass sie jederzeit erreichbar sind.

## 5. Änderungen
Der Verein kann diese Bedingungen ändern. Mitglieder werden gebeten, einer neuen Fassung zuzustimmen; redaktionelle
Korrekturen lassen frühere Zustimmungen gelten.

## 6. Kontakt
[Name, Anschrift und E-Mail des Vorstands]
""",
}

_PRIVACY = {
    "en": """# Privacy notice of {club}

## Who is responsible
{club}, [address], represented by [board], [e-mail]. [Data protection officer, if the club has one.]

## What we process and why
- Membership data (name, address, date of birth, contact, membership, departments and groups) to run the membership
  (Art. 6(1)(b) GDPR).
- Bank data and fees to collect the fees ([direct debit / transfer]) (Art. 6(1)(b) GDPR; keeping records Art.
  6(1)(c) GDPR).
- Attendance lists of training groups [purpose, e.g. coach payments, insurance] ([legal basis]).
- Photos and publications only with consent (Art. 6(1)(a) GDPR), which can be withdrawn at any time.

## Who receives data
[Federation, bank, insurance …]. The club's software runs on [server, place]; no data is sold.

## How long
Data is deleted when it is no longer needed; bookkeeping records are kept as the law requires ([years]).

## Your rights
Access, correction, deletion, restriction, objection, data portability, withdrawal of consent, and complaint to a
supervisory authority ([authority]).
""",
    "de": """# Datenschutzerklärung von {club}

## Verantwortlich
{club}, [Anschrift], vertreten durch [Vorstand], [E-Mail]. [Datenschutzbeauftragte/r, falls vorhanden.]

## Was wir verarbeiten und wozu
- Mitgliedsdaten (Name, Anschrift, Geburtsdatum, Kontakt, Mitgliedschaft, Bereiche und Gruppen) zur Führung der
  Mitgliedschaft (Art. 6 Abs. 1 lit. b DSGVO).
- Bankdaten und Beiträge zum Einzug der Beiträge ([Lastschrift / Überweisung]) (Art. 6 Abs. 1 lit. b DSGVO;
  Aufbewahrung Art. 6 Abs. 1 lit. c DSGVO).
- Anwesenheitslisten der Trainingsgruppen [Zweck, z. B. Übungsleiter-Abrechnung, Versicherung] ([Rechtsgrundlage]).
- Fotos und Veröffentlichungen nur mit Einwilligung (Art. 6 Abs. 1 lit. a DSGVO), jederzeit widerrufbar.

## Wer Daten erhält
[Verband, Bank, Versicherung …]. Die Vereinssoftware läuft auf [Server, Ort]; Daten werden nicht verkauft.

## Wie lange
Daten werden gelöscht, wenn sie nicht mehr gebraucht werden; Buchhaltungsunterlagen so lange, wie das Gesetz es
verlangt ([Jahre]).

## Ihre Rechte
Auskunft, Berichtigung, Löschung, Einschränkung, Widerspruch, Datenübertragbarkeit, Widerruf von Einwilligungen und
Beschwerde bei einer Aufsichtsbehörde ([Behörde]).
""",
}

_IMPRINT = {
    "en": """# Imprint

{club}\\
[Street and number]\\
[Postcode and town]

Represented by the board: [names]

E-mail: [address] · Phone: [number]

Register of associations: [court], [number]

Responsible for the content: [name, address]
""",
    "de": """# Impressum

{club}\\
[Straße und Hausnummer]\\
[Postleitzahl und Ort]

Vertreten durch den Vorstand: [Namen]

E-Mail: [Adresse] · Telefon: [Nummer]

Vereinsregister: [Amtsgericht], [Nummer]

Verantwortlich für den Inhalt: [Name, Anschrift]
""",
}

TEMPLATES = {"terms": _TERMS, "privacy": _PRIVACY, "imprint": _IMPRINT}


def template(doc: str, lang: str, club: str) -> str:
    texts = TEMPLATES[doc]
    return _MARK.get(lang, _MARK["en"]) + texts.get(lang, texts["en"]).replace("{club}", club)
