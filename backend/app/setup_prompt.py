"""The prompt a club gives an AI assistant to write its setup file (setup.py). The same text is in the guide
(docs/guide.md, docs/de/guide.md; a test keeps them equal) and on the setup page with a copy button.

It is a generated document in two languages, kept here as a whole rather than in sentences in i18n.py: the example
file inside it must stay one piece and match the schema (a test parses it with the setup file model). The AI cannot
download the schema, so the prompt carries a compact list of the fields. The example's bank data are refused and its
names flagged when a file holds them (setup.EXAMPLE_REFUSED, EXAMPLE_FLAGGED): an AI that copies them has not read the
club's material.
"""


def _example(documents: str, note: str, question: str, guess: str) -> str:
    return """{
  "format": "vereinsheim-setup",
  "version": 1,
  "source": {"website": "https://www.tsv-beispiel.de", "documents": [""" + documents + """]},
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
  "letterhead": {"sender": "Sportplatzweg 1\\n12345 Beispielstadt\\ninfo@tsv-beispiel.de",
                 "footer": ["Vorstand: Erika Mustermann, Max Mustermann", "Amtsgericht Beispielstadt VR 1234"]},
  "terms": {"privacy_url": "https://www.tsv-beispiel.de/datenschutz", "imprint_url": "https://www.tsv-beispiel.de/impressum"},
  "notes": [""" + note + """],
  "open_questions": [""" + question + """],
  "guesses": [{"path": "club.accent", "note": """ + guess + """}]
}"""


EXAMPLES = {
    "en": _example('"Flyer 2026.pdf", "Fee rules.pdf"', '"The fee rules of 2024 are the newest found."',
                   '"Since when does the department fee for Turnen apply?"', '"taken from the logo"'),
    "de": _example('"Flyer 2026.pdf", "Beitragsordnung.pdf"', '"Die Beitragsordnung von 2024 ist die neueste."',
                   '"Seit wann gilt der Bereichsbeitrag für Turnen?"', '"aus dem Logo abgelesen"'),
}

_FIELDS_EN = """format "vereinsheim-setup", version 1
source: website (https://…), documents [file names], made_on
club: name (≤ 120 characters), short_name (≤ 40), primary, accent (#rrggbb), logo_url (https://…),
      currency (ISO 4217: "EUR", "CHF", "GBP", "USD", …), address_form ("sie" or "du")
contacts: contact, deputy ("First Last")
departments[]: name, description (≤ 500), contact, deputy,
               groups[]: name, description (≤ 500), contact, deputy
groups[]: name, description, contact, deputy (groups without a department)
fees.settings: period_months (1, 3, 6 or 12), year_start_month (1–12), notice_weeks (0–52),
               proration ("month" or "period"), family_cap (true or false), creditor_name (≤ 70), creditor_iban,
               creditor_bic, creditor_id,
               remittance (≤ 140), admission_from (yyyy-mm-dd), direct_debit (true or false),
               account_details (≤ 200, the club's account when it has no IBAN)
fees.categories[]: name, age_from, age_to (whole years 0–120), sort
fees.rates[]: kind ("person", "family", "admission"), department, category, amount ("60.00"),
              per ("period", "month", "quarter", "half_year", "year"; admission: "once"), valid_from (yyyy-mm-dd)
consents[]: topic (lower case letters, digits, _), required (true or false),
            content {"de" / "en": {title (≤ 200), body (≤ 20 000)}}
letterhead: sender (≤ 8 lines, \\n between them), footer [≤ 3 columns, ≤ 4 lines each]
terms: terms_url, privacy_url, imprint_url (https://…)
modules: fees, portal, attendance, messages (true or false)
notes[], open_questions[] (≤ 1000 characters each), guesses[]: path, note"""

_FIELDS_DE = """format "vereinsheim-setup", version 1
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
letterhead: sender (≤ 8 Zeilen, \\n dazwischen), footer [≤ 3 Spalten, je ≤ 4 Zeilen]
terms: terms_url, privacy_url, imprint_url (https://…)
modules: fees, portal, attendance, messages (true oder false)
notes[], open_questions[] (je ≤ 1000 Zeichen), guesses[]: path, note"""

_EN = """You help a sports club switch to Vereinsheim, its new club management software. Your task: collect what
the club has already published and write ONE setup file (JSON) that Vereinsheim imports. The board checks a preview
before anything is applied.

1. Ask me for the address of the club's website and for any material I can upload: flyers, brochures, the fee rules,
   the statutes, the privacy notice, the club rules, the membership form. Read all of it (also the website's pages
   about departments, training times, contact persons and fees). If you cannot open web pages, ask me to paste their
   text.
2. Take only what is in the material. Never invent anything and never copy a value of the example below: leave out a
   field you do not know, and put the question into "open_questions". If you conclude something that is not written
   plainly (a colour taken from the logo, a fee period worked out from amounts), add it to "guesses" with its path
   (e.g. "fees.rates[2].amount") and a short note. Every section and field is optional.
3. Club: name, short name and colours (#rrggbb). Ask me which currency the club charges its fees in if the material
   does not show it, and give it as "club.currency" (ISO 4217 code: EUR, CHF, GBP, USD, …). In "club.logo_url" the
   full address (https://…) of the best logo file you find (SVG or PNG, at most 200 KB); the board downloads it and
   uploads it in Vereinsheim. "club.address_form": "du" if the club's German texts address members informally (du,
   dein), "sie" if formally (Sie, Ihr); leave it out if the material does not show it.
4. Departments with their training groups; "groups" at the top level are groups without a department. Descriptions
   at most 500 characters (training times, place).
5. Fees ("fees"):
   - "settings": "period_months" is how often fees are collected: every 1, 3, 6 or 12 months. The club's creditor
     name, IBAN, BIC and creditor ID only if they are in the club's own documents (e.g. the membership form).
     "direct_debit": true only if the club collects fees by SEPA direct debit (euro only); otherwise false. Outside
     the euro and without an IBAN, the club's account for transfers goes into "account_details".
     "year_start_month", "notice_weeks", "proration", "remittance" and "admission_from" only if the material says so.
     "family_cap": true only if the material says a family never pays more than its members would pay alone (the
     family fee is capped at the sum of the single fees).
   - "categories": members with rates of their own. By age with "age_from" and "age_to" (whole years; the age on the
     first day of the fee period counts). Categories that are not about age, such as pensioners, students or passive
     members: give only the "name"; the board assigns them to the members.
   - "rates": "kind" is "person" (the fee of one member), "family" (one fee for a whole family instead of the single
     fees) or "admission" (a one-off fee on joining). Without "department" it is the club's base fee; with
     "department" it is the fee of that department, which comes on top of the base fee. "category" names a category
     of the file; without it, the rate is the standard rate. "amount" in the club's currency as written in the
     material, always as text with a decimal point ("60.00"), with "per": "period" (one fee period), "month",
     "quarter", "half_year" or
     "year"; admission fees "once". Vereinsheim converts the amount to the fee period. "valid_from" is the first day
     (yyyy-mm-dd); if the material does not say, leave it out (Vereinsheim then takes the start of the current fee
     period) and ask in "open_questions".
6. Contact persons ("contact", "deputy" of the club, a department or a group): only people the club names publicly,
   written "First Last". Vereinsheim finds them among the members after the member list is imported.
7. Consent texts ("consents"): take the club's privacy notice, club rules and photo consent as drafts, per language
   ("de", and "en" if there is an English version) with "title" and "body". "topic" is a short key such as
   "privacy", "rules", "photos" or "data_use"; left out, Vereinsheim makes it from the title. "required": true only if
   members must agree to it. The drafts are not published automatically; the board reads and publishes them. If the
   club has no text, you may write a short draft and list it in "guesses". This is no legal advice.
8. "letterhead": the club's postal address and contact as printed on its letters ("sender", one line each) and up
   to three footer columns ("footer": board, bank, register and tax number), only as the club publishes them (the
   imprint usually has them). "terms": the addresses of the club's own pages with terms of use, privacy notice and
   imprint, if it has them. "modules" only if I tell you which parts of Vereinsheim the club wants to use.
9. Member data does not belong here. Do not ask for member lists, addresses or bank data of members, and do not use
   them: the member list is imported in Vereinsheim itself (Settings › Setup, with a template for Excel or
   LibreOffice). If I paste personal data of members, remind me of that.
10. Write "notes", "open_questions" and the notes of "guesses" in English. Dates always as yyyy-mm-dd.
11. Answer with exactly one JSON code block that holds the setup file, then list the open questions in plain words.
    If you can make files, also give me the file as "vereinsheim-setup.json" to download. Tell me: "Upload the file
    in Vereinsheim under Settings › Setup, check the preview, then apply it."

The fields (all optional, keys in English):
""" + _FIELDS_EN + """

Example (only the shape: its club, people and bank data are made up and never belong in the file):
""" + EXAMPLES["en"]

_DE = """Du hilfst einem Sportverein beim Umstieg auf Vereinsheim, seine neue Vereinsverwaltung. Deine Aufgabe:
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
""" + _FIELDS_DE + """

Beispiel (nur die Form: Verein, Personen und Bankdaten sind erfunden und gehören nie in die Datei):
""" + EXAMPLES["de"]

PROMPTS = {"en": _EN, "de": _DE}


# what the desktop app has no place for: the addresses of the club's terms and the modules only a server has
_LEFT_OUT = (
    """  "terms": {"privacy_url": "https://www.tsv-beispiel.de/datenschutz", "imprint_url": "https://www.tsv-beispiel.de/impressum"},
""",
    """terms: terms_url, privacy_url, imprint_url (https://…)
""",
    """ "terms": the addresses of the club's own pages with terms of use, privacy notice and
   imprint, if it has them.""",
    """ "terms": die Adressen der eigenen Seiten des Vereins mit
   Nutzungsbedingungen, Datenschutzhinweisen und Impressum, wenn es sie gibt.""",
)
_SAID_OTHERWISE = (
    ("modules: fees, portal, attendance", "modules: fees, attendance"),
    ("""The drafts are not published automatically; the board reads and publishes them.""",
     """The drafts do not count automatically; the board reads them and puts them in force."""),
    ("""Die Entwürfe werden nicht automatisch veröffentlicht; der
   Vorstand liest und veröffentlicht sie.""", """Die Entwürfe gelten nicht automatisch; der
   Vorstand liest sie und legt sie fest."""),
)


def prompt(lang: str, *, local: bool = False) -> str:
    text = PROMPTS.get(lang, _EN)
    if local:
        for part in _LEFT_OUT:
            text = text.replace(part, "")
        for server, here in _SAID_OTHERWISE:
            text = text.replace(server, here)
    return text
