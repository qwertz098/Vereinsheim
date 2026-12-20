"""Texts the server makes itself: error messages and, later, e-mails and generated documents (conventions, section 1).

English is the base, German the first translation and always complete (`tests/test_basics.py`). The web app shows
these texts as they come (the request's Accept-Language picks the language), so they exist only here. A missing
language falls back to English. Another language is one more key per entry, nothing else.
"""

import re
from typing import Any

from .dates import shown
from .i18n_mail import MAIL_MESSAGES

LANGUAGES = ("en", "de")
DEFAULT = "en"

MESSAGES: dict[str, dict[str, str]] = {
    "not_found": {"en": "Not found.", "de": "Nicht gefunden."},
    "invalid_input": {"en": "Please check the input: {0}", "de": "Bitte die Eingaben prüfen: {0}"},
    "unauthenticated": {"en": "Please sign in.", "de": "Bitte anmelden."},
    "bad_login": {"en": "Username or password is wrong.", "de": "Benutzername oder Passwort falsch."},
    "wrong_password": {"en": "The current password is wrong.", "de": "Das aktuelle Passwort stimmt nicht."},
    "too_many_attempts": {
        "en": "Too many failed attempts. Please try again in {0} minutes.",
        "de": "Zu viele Fehlversuche. Bitte in {0} Minuten erneut versuchen.",
    },
    "csrf": {
        "en": "Request refused. Reload the page and try again.",
        "de": "Anfrage abgelehnt. Seite neu laden und erneut versuchen.",
    },
    "weak_password": {
        "en": "The password needs at least {0} characters.",
        "de": "Das Passwort braucht mindestens {0} Zeichen.",
    },
    "login_taken": {"en": "The username “{0}” is taken.", "de": "Der Benutzername „{0}“ ist schon vergeben."},
    "last_admin": {
        "en": "The last active administrator cannot be removed or disabled.",
        "de": "Der letzte aktive Verwaltungsnutzer kann nicht entfernt oder gesperrt werden.",
    },
    "use_own_account": {
        "en": "Change your own password under My account; you cannot disable or remove yourself.",
        "de": "Das eigene Passwort unter Mein Konto ändern; sich selbst sperren oder entfernen geht nicht.",
    },
    "already_set_up": {
        "en": "There is already an administrator. Please sign in.",
        "de": "Es gibt schon einen Verwaltungsnutzer. Bitte anmelden.",
    },
    "bad_logo": {
        "en": "The logo must be a PNG, JPEG, WebP or SVG picture.",
        "de": "Das Logo muss ein PNG-, JPEG-, WebP- oder SVG-Bild sein.",
    },
    "logo_too_large": {"en": "The logo may be at most {0}.", "de": "Das Logo darf höchstens {0} groß sein."},
    "module_off": {
        "en": "The module “{0}” is switched off (Settings › Modules).",
        "de": "Das Modul „{0}“ ist ausgeschaltet (Einstellungen › Module).",
    },
    # --- setup file and member import (setup.py, member_import.py) ---
    "setup_not_json": {
        "en": "This is not a setup file in JSON (line {0}, column {1}). Ask the AI for the file again, as JSON only.",
        "de": "Das ist keine Einrichtungsdatei im JSON-Format (Zeile {0}, Spalte {1}). Die KI um die Datei nur als "
              "JSON bitten.",
    },
    "setup_not_object_file": {
        "en": "The setup file must be one JSON object ({…}).",
        "de": "Die Einrichtungsdatei muss ein JSON-Objekt ({…}) sein."},
    "setup_wrong_format": {
        "en": "This is no Vereinsheim setup file (format “{0}”).",
        "de": "Das ist keine Einrichtungsdatei für Vereinsheim (Format „{0}“).",
    },
    "setup_version": {
        "en": "Setup file version {0} is not supported; this Vereinsheim reads version {1}. Update Vereinsheim or "
              "ask the AI for version {1}.",
        "de": "Einrichtungsdatei-Version {0} wird nicht unterstützt; dieses Vereinsheim liest Version {1}. "
              "Vereinsheim aktualisieren oder die KI um Version {1} bitten.",
    },
    "setup_no_version": {
        "en": "No version given; read as version {0}.", "de": "Keine Version angegeben; gelesen als Version {0}."},
    "setup_unknown_section": {"en": "Unknown part, left out.", "de": "Unbekannter Teil, ausgelassen."},
    "setup_not_object": {
        "en": "Expected an object ({…}); left out.", "de": "Hier gehört ein Objekt ({…}) hin; ausgelassen."},
    "setup_not_list": {
        "en": "Expected a list ([…]); left out.",
        "de": "Hier gehört eine Liste ([…]) hin; ausgelassen."},
    "setup_too_many": {
        "en": "More than {0} entries; the rest is left out.", "de": "Mehr als {0} Einträge; der Rest ist ausgelassen."},
    "setup_value_left_out": {"en": "Left out: {0}", "de": "Ausgelassen: {0}"},
    "setup_unknown_module": {
        "en": "Unknown module, left out (known: {0}).", "de": "Unbekanntes Modul, ausgelassen (bekannt: {0})."},
    "setup_not_bool": {
        "en": "Expected true or false; left out.",
        "de": "Hier gehört true oder false hin; ausgelassen."},
    "setup_the_club": {"en": "Club", "de": "Verein"},
    "setup_rate_person": {"en": "Fee", "de": "Beitrag"},
    "setup_rate_family": {"en": "Family fee", "de": "Familienbeitrag"},
    "setup_rate_admission": {"en": "Admission fee", "de": "Aufnahmegebühr"},
    "setup_unknown_department": {
        "en": "The department “{0}” does not exist and is not in the file.",
        "de": "Den Bereich „{0}“ gibt es nicht, und er steht nicht in der Datei.",
    },
    "setup_unknown_category": {
        "en": "The fee category “{0}” does not exist and is not in the file.",
        "de": "Die Beitragskategorie „{0}“ gibt es nicht, und sie steht nicht in der Datei.",
    },
    "setup_department_failed": {
        "en": "The department “{0}” could not be made.", "de": "Der Bereich „{0}“ konnte nicht angelegt werden."},
    "setup_per_month": {
        "en": "{0} € per month × {1} months per period", "de": "{0} € im Monat × {1} Monate je Zeitraum"},
    "setup_per_quarter": {
        "en": "{0} € per quarter, for a period of {1} months",
        "de": "{0} € im Vierteljahr, für einen Zeitraum von {1} Monaten"},
    "setup_per_half_year": {
        "en": "{0} € per half year, for a period of {1} months",
        "de": "{0} € im Halbjahr, für einen Zeitraum von {1} Monaten"},
    "setup_item_left_out": {
        "en": "The whole entry is left out, because a value of it is invalid (left out, it would mean something "
              "else).",
        "de": "Der ganze Eintrag ist ausgelassen, weil ein Wert darin ungültig ist (ohne ihn hieße er etwas anderes).",
    },
    "setup_example_refused": {
        "en": "This is the value of the example in the prompt, not the club's: left out.",
        "de": "Das ist der Wert aus dem Beispiel im Prompt, nicht der des Vereins: ausgelassen.",
    },
    "setup_example_flagged": {
        "en": "“{0}” looks like the example in the prompt: please check.",
        "de": "„{0}“ sieht nach dem Beispiel im Prompt aus: bitte prüfen.",
    },
    "setup_text_cut": {
        "en": "Longer than {0} characters; cut.", "de": "Länger als {0} Zeichen; gekürzt."},
    "setup_member_no": {"en": "no. {0}", "de": "Nr. {0}"},
    "setup_born": {"en": "born {0}", "de": "geb. {0}"},
    "setup_valid_from_default": {
        "en": "No start day in the file: from {0}, the start of the current fee period.",
        "de": "Kein Beginn in der Datei: ab {0}, dem Beginn des laufenden Abrechnungszeitraums.",
    },
    "setup_draft_replaced": {
        "en": "Replaces the draft of an earlier file.", "de": "Ersetzt den Entwurf einer früheren Datei."},
    "setup_draft_over_live": {
        "en": "Version {0} is live; publishing this draft makes it a new version, and every member has to agree "
              "again.",
        "de": "Fassung {0} ist veröffentlicht; dieser Entwurf würde eine neue Fassung, und alle Mitglieder müssten "
              "erneut zustimmen.",
    },
    "setup_per_year": {
        "en": "{0} € per year, for a period of {1} months", "de": "{0} € im Jahr, für einen Zeitraum von {1} Monaten"},
    "import_too_large": {"en": "The file may be at most {0}.", "de": "Die Datei darf höchstens {0} groß sein."},
    "import_empty": {"en": "The file is empty.", "de": "Die Datei ist leer."},
    "import_xls_old": {
        "en": "Old Excel files (.xls) cannot be read. Save the list as .xlsx or .csv.",
        "de": "Alte Excel-Dateien (.xls) lassen sich nicht lesen. Die Liste als .xlsx oder .csv speichern.",
    },
    "import_ods": {
        "en": "OpenDocument files (.ods) cannot be read. In LibreOffice: File › Save as › Excel 2007-365 (.xlsx) "
              "or CSV.",
        "de": "OpenDocument-Dateien (.ods) lassen sich nicht lesen. In LibreOffice: Datei › Speichern unter › "
              "Excel 2007-365 (.xlsx) oder CSV.",
    },
    "import_bad_file": {
        "en": "The file cannot be read. Use CSV or Excel (.xlsx).",
        "de": "Die Datei lässt sich nicht lesen. Bitte CSV oder Excel (.xlsx) verwenden.",
    },
    "import_too_many_rows": {
        "en": "The file has more than {0} rows; please split it.",
        "de": "Die Datei hat mehr als {0} Zeilen; bitte aufteilen.",
    },
    "import_bad_column": {"en": "There is no column {0}.", "de": "Eine Spalte {0} gibt es nicht."},
    "import_unknown_field": {"en": "Unknown field “{0}”.", "de": "Unbekanntes Feld „{0}“."},
    "import_field_twice": {
        "en": "The field “{0}” is chosen for two columns.", "de": "Das Feld „{0}“ ist für zwei Spalten gewählt."},
    "import_no_names": {
        "en": "Choose the columns with first and last name (or the full name) first.",
        "de": "Zuerst die Spalten mit Vor- und Nachname (oder dem ganzen Namen) wählen.",
    },
    "import_required": {"en": "{0} is missing.", "de": "{0} fehlt."},
    "import_short_year": {
        "en": "{0}: “{1}” has a two-digit year; please write it with four digits.",
        "de": "{0}: „{1}“ hat ein zweistelliges Jahr; bitte vierstellig schreiben.",
    },
    "import_bad_date": {
        "en": "{0}: “{1}” is not a date (dd.mm.yyyy or yyyy-mm-dd).",
        "de": "{0}: „{1}“ ist kein Datum (TT.MM.JJJJ oder JJJJ-MM-TT).",
    },
    "import_kept_in_notes": {
        "en": "{0} “{1}” not understood; kept in the notes.",
        "de": "{0} „{1}“ nicht verstanden; in die Bemerkungen übernommen.",
    },
    "import_holder_default": {
        "en": "No account holder: {0} is taken; check it for children.",
        "de": "Kein Kontoinhaber: {0} wird eingetragen; bei Kindern prüfen.",
    },
    "import_mandate_without_iban": {
        "en": "Mandate data without IBAN.", "de": "Mandatsangaben ohne IBAN."},
    "import_no_mandate_date": {
        "en": "IBAN without mandate date: no direct debit until the date of the signed mandate is entered.",
        "de": "IBAN ohne Mandatsdatum: kein Lastschrifteinzug, bis das Datum des unterschriebenen Mandats "
              "eingetragen ist.",
    },
    "import_no_mandate_date_count": {
        "en": "{0} rows have an IBAN but no mandate date; they are not debited until the date is entered.",
        "de": "{0} Zeilen haben eine IBAN, aber kein Mandatsdatum; sie werden erst nach Eintragen des Datums "
              "eingezogen.",
    },
    "import_landline_in_notes": {
        "en": "Mobile and landline: the mobile is taken as phone (WhatsApp, text messages), the landline {0} goes "
              "into the notes.",
        "de": "Handy und Festnetz: Das Handy wird als Telefon übernommen (WhatsApp, SMS), das Festnetz {0} kommt in "
              "die Bemerkungen.",
    },
    "import_notes_cut": {
        "en": "The notes are longer than {0} characters and are cut.",
        "de": "Die Bemerkungen sind länger als {0} Zeichen und werden gekürzt.",
    },
    "import_quote": {
        "en": "Line {0}: a quotation mark is not closed; the cell runs into the next lines. Close it in the file.",
        "de": "Zeile {0}: Anführungszeichen nicht geschlossen; die Zelle läuft in die nächsten Zeilen. In der Datei "
              "schließen.",
    },
    "import_bad_csv": {
        "en": "Line {0} cannot be read, probably a quotation mark that is not closed.",
        "de": "Zeile {0} lässt sich nicht lesen, vermutlich ein nicht geschlossenes Anführungszeichen.",
    },
    "import_unpacked_too_large": {
        "en": "The Excel file is too large once unpacked. Delete empty rows and columns, or save it as CSV.",
        "de": "Die Excel-Datei ist entpackt zu groß. Leere Zeilen und Spalten löschen oder als CSV speichern.",
    },
    "import_one_column": {
        "en": "Only one column was found: the file may use another separator. Save it as CSV with ; or , or as .xlsx.",
        "de": "Es wurde nur eine Spalte gefunden: Die Datei hat vielleicht einen anderen Trenner. Als CSV mit ; oder "
              ", oder als .xlsx speichern.",
    },
    "import_examples_skipped": {
        "en": "{0} example row(s) of the template skipped.", "de": "{0} Beispielzeile(n) der Vorlage übersprungen."},
    "import_no_twice": {
        "en": "The member number {0} is in line {1} too.", "de": "Die Mitgliedsnummer {0} steht auch in Zeile {1}."},
    "import_ref_twice": {
        "en": "The mandate reference {0} is in line {1} too.",
        "de": "Die Mandatsreferenz {0} steht auch in Zeile {1}."},
    "import_already_there": {
        "en": "Already in Vereinsheim (same name, birthday and member number); never imported twice.",
        "de": "Schon in Vereinsheim (gleicher Name, Geburtstag und Mitgliedsnummer); wird nie doppelt eingelesen.",
    },
    "import_unknown_department_left_out": {
        "en": "Unknown department “{0}” left out.", "de": "Unbekannter Bereich „{0}“ weggelassen."},
    "import_unknown_group_left_out": {
        "en": "Unknown group “{0}” left out.", "de": "Unbekannte Gruppe „{0}“ weggelassen."},
    "import_family_single": {
        "en": "Only one member of this import: no family is made.",
        "de": "Nur ein Mitglied dieses Imports: Es entsteht keine Familie."},
    "import_family_too_big": {
        "en": "{0} members, a family may have at most {1}: not made. Is the text in the column “Family” unique?",
        "de": "{0} Mitglieder, eine Familie hat höchstens {1}: nicht angelegt. Ist der Text in der Spalte „Familie“ "
              "eindeutig?",
    },
    "import_family_no_payer": {
        "en": "Nobody has an IBAN: the family has no payer yet.",
        "de": "Niemand hat eine IBAN: Die Familie hat noch keinen Zahler."},
    "import_family_other_iban": {
        "en": "{0} pays for the whole family, also for {1}, whose own IBAN is then not used for fees.",
        "de": "{0} zahlt für die ganze Familie, auch für {1}, dessen eigene IBAN dann nicht für Beiträge genutzt "
              "wird.",
    },
    "import_family_elsewhere": {
        "en": "Not made: already in another family: {0}.",
        "de": "Nicht angelegt: schon in einer anderen Familie: {0}."},
    "import_unknown_department": {
        "en": "Unknown department “{0}”: add it under Structure (or with the setup file) first.",
        "de": "Unbekannter Bereich „{0}“: zuerst unter Struktur (oder mit der Einrichtungsdatei) anlegen.",
    },
    "import_unknown_group": {
        "en": "Unknown group “{0}”: add it under Structure (or with the setup file) first.",
        "de": "Unbekannte Gruppe „{0}“: zuerst unter Struktur (oder mit der Einrichtungsdatei) anlegen.",
    },
    "import_group_ambiguous": {
        "en": "There are several groups called “{0}”; assign this one by hand.",
        "de": "Es gibt mehrere Gruppen „{0}“; diese von Hand zuordnen.",
    },
    "import_invalid": {"en": "{0}: {1}", "de": "{0}: {1}"},
    "import_example": {"en": "Example (skipped)", "de": "Beispiel (wird übersprungen)"},
    "import_sheet_members": {"en": "Members", "de": "Mitglieder"},
    "import_sheet_notes": {"en": "Notes", "de": "Hinweise"},
    "import_template_file": {"en": "member-list", "de": "mitgliederliste"},
    "import_hint_date": {
        "en": "Dates as yyyy-mm-dd (2026-12-20) or dd.mm.yyyy (20.12.2026), with a four-digit year.",
        "de": "Daten als TT.MM.JJJJ (20.12.2026) oder JJJJ-MM-TT (2026-12-20), mit vierstelligem Jahr.",
    },
    "import_notes_title": {"en": "Member list for Vereinsheim", "de": "Mitgliederliste für Vereinsheim"},
    "import_notes_intro": {
        "en": "One row per person (also every person of a family). Only first name, last name and joining date "
              "are needed; leave the rest empty if you do not know it. Do not rename the headers.",
        "de": "Eine Zeile je Person (auch jede Person einer Familie). Nötig sind nur Vorname, Nachname und "
              "Eintritt; den Rest leer lassen, wenn er nicht bekannt ist. Die Überschriften nicht ändern.",
    },
    "import_notes_example": {
        "en": "The sheet starts empty below the headers: every row you fill in is imported. The last column of the "
              "table below shows an example.",
        "de": "Unter den Überschriften ist die Tabelle leer: Jede Zeile, die Sie ausfüllen, wird eingelesen. Die "
              "letzte Spalte der Tabelle unten zeigt ein Beispiel.",
    },
    "import_notes_family": {
        "en": "Families: write the same text in the column “Family” for everyone of one household, and make it unique, "
              "e.g. “Mustermann, Musterweg 1” (two families called Mustermann stay apart). Only members of the same "
              "import, at least two, become a family; the first of them with an IBAN pays for everyone.",
        "de": "Familien: In der Spalte „Familie“ für alle eines Haushalts denselben Text eintragen, und zwar "
              "eindeutig, z. B. „Mustermann, Musterweg 1“ (zwei Familien Mustermann bleiben getrennt). Nur Mitglieder "
              "desselben Imports, mindestens zwei, werden eine Familie; wer zuerst eine IBAN hat, zahlt für alle.",
    },
    "import_notes_example_value": {"en": "Example", "de": "Beispiel"},
    "import_notes_paste": {
        "en": "Copying from another list: paste with “Paste special › Values only” (Excel: Ctrl+Alt+V, "
              "LibreOffice: Ctrl+Shift+V), so the formats of this sheet stay and leading zeros (postcode, phone) "
              "survive.",
        "de": "Aus einer anderen Liste kopieren: mit „Inhalte einfügen › Nur Werte“ einfügen (Excel: Strg+Alt+V, "
              "LibreOffice: Strg+Umschalt+V), damit die Formate dieser Tabelle bleiben und führende Nullen (PLZ, "
              "Telefon) erhalten bleiben.",
    },
    "import_notes_column": {"en": "Column", "de": "Spalte"},
    "import_notes_needed": {"en": "Needed", "de": "Pflicht"},
    "import_notes_meaning": {"en": "What goes in", "de": "Was hineingehört"},
    "import_required_yes": {"en": "yes", "de": "ja"},
    "import_required_no": {"en": "no", "de": "nein"},
    "import_col_member_no": {"en": "Member number", "de": "Mitgliedsnummer"},
    "import_col_first_name": {"en": "First name", "de": "Vorname"},
    "import_col_last_name": {"en": "Last name", "de": "Nachname"},
    "import_col_full_name": {"en": "Full name", "de": "Vollständiger Name"},
    "import_col_birth_date": {"en": "Date of birth", "de": "Geburtsdatum"},
    "import_col_gender": {"en": "Gender", "de": "Geschlecht"},
    "import_col_street": {"en": "Street", "de": "Straße"},
    "import_col_postcode": {"en": "Postcode", "de": "PLZ"},
    "import_col_city": {"en": "City", "de": "Ort"},
    "import_col_country": {"en": "Country", "de": "Land"},
    "import_col_phone": {"en": "Phone", "de": "Telefon"},
    "import_col_mobile": {"en": "Mobile", "de": "Mobil"},
    "import_col_email": {"en": "E-mail", "de": "E-Mail"},
    "import_col_joined_on": {"en": "Joined", "de": "Eintritt"},
    "import_col_left_on": {"en": "Left", "de": "Austritt"},
    "import_col_departments": {"en": "Departments", "de": "Bereiche"},
    "import_col_groups": {"en": "Groups", "de": "Gruppen"},
    "import_col_family": {"en": "Family", "de": "Familie"},
    "import_col_account_holder": {"en": "Account holder", "de": "Kontoinhaber"},
    "import_col_iban": {"en": "IBAN", "de": "IBAN"},
    "import_col_bic": {"en": "BIC", "de": "BIC"},
    "import_col_mandate_ref": {"en": "Mandate reference", "de": "Mandatsreferenz"},
    "import_col_mandate_signed_on": {"en": "Mandate date", "de": "Mandatsdatum"},
    "import_col_notes": {"en": "Notes", "de": "Bemerkungen"},
    "import_help_member_no": {
        "en": "Keep the numbers of the old list; empty: Vereinsheim gives the next free number.",
        "de": "Nummern der bisherigen Liste behalten; leer: Vereinsheim vergibt die nächste freie Nummer.",
    },
    "import_help_first_name": {"en": "First name.", "de": "Vorname."},
    "import_help_last_name": {"en": "Last name.", "de": "Nachname."},
    "import_help_birth_date": {
        "en": "For reduced fees by age and the statistics.",
        "de": "Für ermäßigte Beiträge nach Alter und die Statistik."},
    "import_help_gender": {"en": "f, m or d.", "de": "w, m oder d."},
    "import_help_street": {"en": "Street and house number.", "de": "Straße und Hausnummer."},
    "import_help_postcode": {
        "en": "Kept as text, so leading zeros stay (01067).", "de": "Als Text, damit führende Nullen bleiben (01067)."},
    "import_help_city": {"en": "City.", "de": "Ort."},
    "import_help_country": {
        "en": "Two letters (DE, AT, CH …); empty: DE.", "de": "Zwei Buchstaben (DE, AT, CH …); leer: DE."},
    "import_help_phone": {"en": "Landline or mobile.", "de": "Festnetz oder Handy."},
    "import_help_mobile": {
        "en": "Used as phone if Phone is empty, else kept in the notes.",
        "de": "Wird Telefon, wenn Telefon leer ist, sonst in die Bemerkungen übernommen.",
    },
    "import_help_email": {"en": "E-mail address.", "de": "E-Mail-Adresse."},
    "import_help_joined_on": {
        "en": "Day of joining the club (needed; the import can also take one day for all rows without one).",
        "de": "Tag des Vereinseintritts (nötig; beim Import lässt sich auch ein Tag für alle Zeilen ohne Eintritt "
              "angeben).",
    },
    "import_help_left_on": {
        "en": "Last day of membership, for members who have left or gave notice.",
        "de": "Letzter Tag der Mitgliedschaft, bei Ausgetretenen oder Gekündigten.",
    },
    "import_help_departments": {
        "en": "Names of the departments, several separated by commas. They must exist (Structure or setup file).",
        "de": "Namen der Bereiche, mehrere durch Komma getrennt. Sie müssen schon angelegt sein (Struktur oder "
              "Einrichtungsdatei).",
    },
    "import_help_groups": {
        "en": "Names of the training groups, several separated by commas; the member joins as participant.",
        "de": "Namen der Trainingsgruppen, mehrere durch Komma getrennt; das Mitglied kommt als Teilnehmer hinein.",
    },
    "import_help_family": {
        "en": "Same text in several rows = one family; make it unique, e.g. “Mustermann, Musterweg 1”. The first of "
              "them with an IBAN pays.",
        "de": "Gleicher Text in mehreren Zeilen = eine Familie; eindeutig wählen, z. B. „Mustermann, Musterweg 1“. Wer "
              "zuerst eine IBAN hat, zahlt.",
    },
    "import_help_account_holder": {
        "en": "Name on the bank account (for children usually a parent). Empty: the member's name.",
        "de": "Name auf dem Konto (bei Kindern meist ein Elternteil). Leer: der Name des Mitglieds.",
    },
    "import_help_iban": {
        "en": "For the SEPA direct debit; checked on import. Spaces do not matter.",
        "de": "Für die SEPA-Lastschrift; wird beim Import geprüft. Leerzeichen sind egal.",
    },
    "import_help_bic": {"en": "Only needed outside the EEA.", "de": "Nur außerhalb des EWR nötig."},
    "import_help_mandate_ref": {
        "en": "Mandate reference of the existing mandate; empty: M-<member number>.",
        "de": "Mandatsreferenz des bestehenden Mandats; leer: M-<Mitgliedsnummer>.",
    },
    "import_help_mandate_signed_on": {
        "en": "Day the mandate was signed.", "de": "Tag, an dem das Mandat unterschrieben wurde."},
    "import_help_notes": {"en": "Anything else.", "de": "Alles Weitere."},
    "name_taken": {"en": "The name “{0}” is taken.", "de": "Der Name „{0}“ ist schon vergeben."},
    "department_has_admissions": {
        "en": "Fee runs have charged {0} admission fees for this department; it stays for the record. Rename it "
              "instead.",
        "de": "Beitragsläufe haben für diesen Bereich {0} Aufnahmegebühren abgerechnet; er bleibt deshalb erhalten. "
              "Stattdessen umbenennen.",
    },
    "collection_date_missing": {
        "en": "Please give the collection date (at the earliest {0}).",
        "de": "Bitte das Einzugsdatum angeben (frühestens {0}).",
    },
    "earlier_unknown": {
        "en": "Earlier membership {0} is not one of this member.",
        "de": "Die frühere Mitgliedschaft {0} gehört nicht zu diesem Mitglied.",
    },
    "earlier_overlap": {
        "en": "Memberships overlap or are in the wrong order; each must end before the next one starts.",
        "de": "Mitgliedschaften überschneiden sich oder stehen in falscher Reihenfolge; jede muss enden, bevor die "
              "nächste beginnt.",
    },
    "department_in_use": {
        "en": "The department still has {0} memberships (also former) and {1} groups. Rename it, or move the groups "
              "and end the memberships first.",
        "de": "Der Bereich hat noch {0} Mitgliedschaften (auch frühere) und {1} Gruppen. Umbenennen, oder erst die "
              "Gruppen verschieben und die Mitgliedschaften beenden.",
    },
    "unknown_department": {"en": "There is no department {0}.", "de": "Es gibt keinen Bereich {0}."},
    "unknown_group": {"en": "There is no group {0}.", "de": "Es gibt keine Gruppe {0}."},
    "unknown_family": {"en": "There is no family {0}.", "de": "Es gibt keine Familie {0}."},
    "unknown_member": {"en": "There is no member {0}.", "de": "Es gibt kein Mitglied {0}."},
    "member_no_taken": {
        "en": "The member number {0} is taken.", "de": "Die Mitgliedsnummer {0} ist schon vergeben."},
    "mandate_ref_taken": {
        "en": "The mandate reference {0} is taken.", "de": "Die Mandatsreferenz {0} ist schon vergeben."},
    "bad_bic": {"en": "“{0}” is not a BIC.", "de": "„{0}“ ist keine BIC."},
    "bad_iban_format": {"en": "“{0}” is not an IBAN.", "de": "„{0}“ ist keine IBAN."},
    "bad_iban_country": {
        "en": "{0}: SEPA direct debit does not reach this country.",
        "de": "{0}: In dieses Land reicht die SEPA-Lastschrift nicht.",
    },
    "bad_iban_length": {
        "en": "{0}: wrong length for this country.", "de": "{0}: falsche Länge für dieses Land."},
    "bad_iban_checksum": {
        "en": "{0}: the check digits do not fit, probably a typo.",
        "de": "{0}: Die Prüfziffern passen nicht, wahrscheinlich ein Tippfehler.",
    },
    "left_before_joined": {
        "en": "The leaving date is before the joining date.", "de": "Das Austrittsdatum liegt vor dem Eintritt."},
    "notice_before_joined": {
        "en": "The notice date is before the joining date.", "de": "Die Kündigung liegt vor dem Eintritt."},
    "born_after_joined": {
        "en": "The birth date is after the joining date.", "de": "Das Geburtsdatum liegt nach dem Eintritt."},
    "account_holder_missing": {
        "en": "With an IBAN the account holder is needed.", "de": "Zur IBAN gehört der Kontoinhaber."},
    "payer_not_in_family": {
        "en": "Who pays must be a member of the family.", "de": "Wer zahlt, muss zur Familie gehören."},
    "data_key_wrong": {
        "en": "The bank data cannot be read: VH_DATA_KEY is not the key it was saved with.",
        "de": "Die Bankdaten sind nicht lesbar: VH_DATA_KEY ist nicht der Schlüssel, mit dem sie gespeichert wurden.",
    },
    "required": {"en": "“{0}” needs a value.", "de": "„{0}“ braucht einen Wert."},
    "department_before_member": {
        "en": "A department membership cannot start before the member joined the club.",
        "de": "Eine Bereichsmitgliedschaft kann nicht vor dem Vereinseintritt beginnen.",
    },
    "department_after_member": {
        "en": "A department membership cannot start after the member left the club.",
        "de": "Eine Bereichsmitgliedschaft kann nicht nach dem Vereinsaustritt beginnen.",
    },
    "department_overlap": {
        "en": "Two memberships in the same department overlap; end the first before the second starts.",
        "de": "Zwei Mitgliedschaften im selben Bereich überschneiden sich; die erste vor Beginn der zweiten beenden.",
    },
    "deputy_is_contact": {
        "en": "Contact person and deputy must be two different people.",
        "de": "Ansprechpartner und Vertretung müssen zwei verschiedene Personen sein.",
    },
    "bad_creditor_id": {
        "en": "“{0}” is not a creditor identifier (e.g. DE98ZZZ09999999999).",
        "de": "„{0}“ ist keine Gläubiger-Identifikationsnummer (z. B. DE98ZZZ09999999999).",
    },
    "bad_remittance": {
        "en": "The purpose may only use {club}, {period}, {names} and {member_no} as placeholders.",
        "de": "Der Verwendungszweck darf nur {club}, {period}, {names} und {member_no} als Platzhalter nutzen.",
    },
    "family_rate_category": {
        "en": "A family rate has no category.", "de": "Ein Familienbeitrag hat keine Kategorie."},
    "unknown_category": {"en": "There is no fee category {0}.", "de": "Es gibt keine Beitragskategorie {0}."},
    "period_has_run": {
        "en": "There is already fee run {0} for this period. Open it; a draft can be deleted, a final run cancelled.",
        "de": "Für diesen Zeitraum gibt es schon den Beitragslauf {0}. Ihn öffnen; ein Entwurf lässt sich löschen, "
              "ein abgeschlossener Lauf stornieren.",
    },
    "period_not_ended": {
        "en": "This period runs until {0}. Who joins later is not in the run; make a supplementary run for them then.",
        "de": "Dieser Zeitraum läuft bis {0}. Wer später eintritt, ist nicht im Lauf; für sie dann einen Nachlauf "
              "machen.",
    },
    "supplement_needs_main": {
        "en": "A supplementary run needs a final fee run of the same period.",
        "de": "Ein Nachlauf braucht einen abgeschlossenen Beitragslauf desselben Zeitraums.",
    },
    "run_not_draft": {
        "en": "Only a draft can be changed or deleted; a final run can be cancelled.",
        "de": "Nur ein Entwurf lässt sich ändern oder löschen; ein abgeschlossener Lauf lässt sich stornieren.",
    },
    "run_not_final": {
        "en": "Only a final fee run can be cancelled.",
        "de": "Nur ein abgeschlossener Beitragslauf lässt sich stornieren.",
    },
    "run_changed": {
        "en": "Members, rates or bank data changed since this draft was computed. Compute it again and check it.",
        "de": "Mitglieder, Beiträge oder Bankdaten haben sich seit dem Berechnen geändert. Neu berechnen und prüfen.",
    },
    "collection_date_too_early": {
        "en": "The bank needs the file in time: the collection date can be {0} at the earliest.",
        "de": "Die Bank braucht die Datei rechtzeitig: Einzug frühestens am {0}.",
    },
    "collection_date_not_business_day": {
        "en": "Banks do not collect on that day (weekend or TARGET holiday); the next possible day is {0}.",
        "de": "An diesem Tag ziehen Banken nicht ein (Wochenende oder TARGET-Feiertag); nächster möglicher Tag: {0}.",
    },
    "rate_exists": {
        "en": "There is already such a rate from {0}; change that one.",
        "de": "Es gibt schon einen solchen Beitrag ab {0}; diesen ändern.",
    },
    "mandate_date_future": {
        "en": "The mandate cannot be signed in the future.",
        "de": "Das Mandat kann nicht in der Zukunft unterschrieben sein.",
    },
    "file_missing": {
        "en": "The file “{0}” is missing from the file store (check the backup).",
        "de": "Die Datei „{0}“ fehlt in der Ablage (Sicherung prüfen).",
    },
    "creditor_missing": {
        "en": "Enter the club's creditor data first (Fees › Settings: name, IBAN, creditor identifier).",
        "de": "Erst die Gläubigerdaten des Vereins eintragen (Beiträge › Einstellungen: Name, IBAN, Gläubiger-ID).",
    },
    "nothing_to_collect": {
        "en": "No payer in this run has a complete SEPA mandate (IBAN, reference, date) or pays in cash.",
        "de": "Kein Zahler in diesem Lauf hat ein vollständiges SEPA-Mandat (IBAN, Referenz, Datum) oder zahlt bar.",
    },
    "link_invalid": {
        "en": "This link is not valid (any more). Please ask the club for a new one.",
        "de": "Dieser Link ist nicht (mehr) gültig. Bitte beim Verein einen neuen erfragen.",
    },
    "unknown_language": {"en": "Unknown language: {0}.", "de": "Unbekannte Sprache: {0}."},
    "topic_answered": {
        "en": "{0} answers exist for this text; retire it instead of deleting it (its answers stay for the record).",
        "de": "Zu diesem Text gibt es {0} Antworten; statt zu löschen den Text zurückziehen (die Antworten bleiben "
              "als Nachweis).",
    },
    "consent_outdated": {
        "en": "A text has changed meanwhile. The new texts are shown now; please answer them again.",
        "de": "Ein Text hat sich inzwischen geändert. Die neuen Texte stehen jetzt da; bitte noch einmal antworten.",
    },
    "consent_required": {
        "en": "Please agree to “{0}”; without it the club cannot take you in.",
        "de": "Bitte „{0}“ zustimmen; ohne diese Zustimmung kann der Verein dich nicht aufnehmen.",
    },
    "consent_required_member": {
        "en": "Please agree to “{0}”; the club needs this agreement from every member.",
        "de": "Bitte „{0}“ zustimmen; diese Zustimmung braucht der Verein von jedem Mitglied.",
    },
    "nothing_answered": {
        "en": "Please answer at least one text.", "de": "Bitte mindestens einen Text beantworten."},
    "guardian_required": {
        "en": "For a child, please name a parent or guardian.",
        "de": "Bei einem Kind bitte einen Elternteil oder Erziehungsberechtigten angeben.",
    },
    "member_not_current": {
        "en": "Member {0} is not a member today; confirmation links are for today's members.",
        "de": "Mitglied {0} ist heute kein Mitglied; Bestätigungslinks gibt es nur für heutige Mitglieder.",
    },
    "editorial_needs_text": {
        "en": "An editorial correction needs an earlier version of the text.",
        "de": "Eine redaktionelle Korrektur braucht eine frühere Fassung des Textes.",
    },
    "mandate_required": {
        "en": "With an IBAN, please agree to the SEPA direct debit mandate.",
        "de": "Mit IBAN bitte dem SEPA-Lastschriftmandat zustimmen.",
    },
    "application_done": {
        "en": "This sign-up was accepted already.", "de": "Diese Anmeldung wurde schon angenommen."},
    "not_left": {
        "en": "This member has not left yet; only a former member (after the leaving day) can join again.",
        "de": "Dieses Mitglied ist noch nicht ausgetreten; erst nach dem Austrittstag kann es wieder eintreten.",
    },
    "joined_before_left": {
        "en": "The new membership must start after the last leaving day ({0}).",
        "de": "Die neue Mitgliedschaft muss nach dem letzten Austrittstag ({0}) beginnen.",
    },
    "admission_charged": {
        "en": "This admission fee was charged by fee run {0}; it can no longer be waived there.",
        "de": "Diese Aufnahmegebühr wurde mit dem Beitragslauf {0} berechnet; erlassen geht dort nicht mehr.",
    },
    "waiver_too_high": {
        "en": "The amount waived is higher than the admission fee.",
        "de": "Der erlassene Betrag ist höher als die Aufnahmegebühr.",
    },
    "rejoin_charged": {
        "en": "Fee run {0} has charged fees of this membership; cancel that run first.",
        "de": "Der Beitragslauf {0} hat schon Beiträge dieser Mitgliedschaft abgerechnet; erst den Lauf stornieren.",
    },
    "not_rejoined": {
        "en": "This member has no earlier membership to go back to.",
        "de": "Dieses Mitglied hat keine frühere Mitgliedschaft, zu der es zurückgehen könnte.",
    },
    "email_not_set_up": {
        "en": "E-mail is not set up yet (Messages › Settings: server and sender address).",
        "de": "E-Mail ist noch nicht eingerichtet (Nachrichten › Einstellungen: Server und Absenderadresse).",
    },
    "whatsapp_not_set_up": {
        "en": "The club's WhatsApp number is not set up (Messages › Settings: phone number ID and access token).",
        "de": "Die WhatsApp-Vereinsnummer ist nicht eingerichtet (Nachrichten › Einstellungen: Telefonnummer-ID und "
              "Zugriffstoken).",
    },
    "whatsapp_by_hand": {
        "en": "Without a club number, WhatsApp messages are sent by hand from your own phone.",
        "de": "Ohne Vereinsnummer werden WhatsApp-Nachrichten von Hand vom eigenen Handy gesendet.",
    },
    "subject_required": {
        "en": "An e-mail needs a subject.", "de": "Eine E-Mail braucht einen Betreff."},
    "no_recipients": {
        "en": "Nobody can be reached by the chosen channels.",
        "de": "Über die gewählten Wege ist niemand erreichbar.",
    },
    "message_sending": {
        "en": "The message is being sent right now; cancel it first.",
        "de": "Die Nachricht wird gerade gesendet; erst abbrechen.",
    },
    "nothing_to_send": {
        "en": "Every recipient has been sent to already.", "de": "An alle Empfänger wurde schon gesendet."},
    "message_text_gone": {
        "en": "The text of this message was deleted after the retention time; it cannot be sent again.",
        "de": "Der Text dieser Nachricht wurde nach der Aufbewahrungszeit gelöscht; er kann nicht erneut gesendet "
              "werden.",
    },
    "send_failed": {"en": "Sending failed: {0}", "de": "Senden fehlgeschlagen: {0}"},
    "not_by_hand": {
        "en": "Only WhatsApp messages sent by hand can be ticked off.",
        "de": "Abhaken lassen sich nur WhatsApp-Nachrichten, die von Hand gesendet werden.",
    },
    "bad_phone": {
        "en": "“{0}” cannot be read as a phone number with country code.",
        "de": "„{0}“ lässt sich nicht als Telefonnummer mit Ländervorwahl lesen.",
    },
    "mail_footer_member": {
        "en": "You receive this message as a member of {0}.",
        "de": "Du erhältst diese Nachricht als Mitglied von {0}.",
    },
    "mail_footer_contact": {
        "en": "You receive this message as a contact of {0} at {1}.",
        "de": "Du erhältst diese Nachricht als Kontakt von {0} bei {1}.",
    },
    "mail_footer_also": {"en": "Also for: {0}", "de": "Auch für: {0}"},
    "mail_unsubscribe": {
        "en": "No more information from the club (obligatory messages still come): {0}",
        "de": "Keine Informationen des Vereins mehr (Pflichtmitteilungen kommen weiter): {0}",
    },
    "mail_unsubscribe_reply": {
        "en": "To get no more information from the club (obligatory messages still come), reply to this e-mail.",
        "de": "Wer keine Informationen des Vereins mehr möchte (Pflichtmitteilungen kommen weiter), antwortet auf "
              "diese E-Mail.",
    },
    "smtp_cleartext_login": {
        "en": "A login without encryption would send the password in clear; choose STARTTLS or TLS (without "
              "encryption only to a mail server on this machine).",
        "de": "Eine Anmeldung ohne Verschlüsselung schickt das Passwort im Klartext; STARTTLS oder TLS wählen (ohne "
              "Verschlüsselung nur zu einem Mailserver auf diesem Rechner).",
    },
    "template_language_required": {
        "en": "With a template, set its language as approved by Meta (for example de or en_US).",
        "de": "Mit einer Vorlage auch ihre Sprache angeben, wie bei Meta freigegeben (zum Beispiel de oder en_US).",
    },
    "template_text_long": {
        "en": "The text is too long for the WhatsApp template (at most {0} characters with the subject).",
        "de": "Der Text ist zu lang für die WhatsApp-Vorlage (höchstens {0} Zeichen mit Betreff).",
    },
    "message_unsure": {
        "en": "{0} recipients were being sent to when the server stopped and may have got it. Choose whether to send "
              "to them again.",
        "de": "An {0} Empfänger wurde gerade gesendet, als der Server anhielt; sie haben die Nachricht vielleicht "
              "schon. Bitte wählen, ob sie sie noch einmal bekommen.",
    },
    "recipient_gone": {
        "en": "This recipient can no longer be sent to (consent, number or opt-out changed).",
        "de": "An diesen Empfänger kann nicht mehr gesendet werden (Einwilligung, Nummer oder Abmeldung geändert).",
    },
    "connection_failed": {
        "en": "no connection to the server", "de": "keine Verbindung zum Server"},
    "tls_failed": {
        "en": "the encrypted connection failed", "de": "die verschlüsselte Verbindung kam nicht zustande"},
    "smtputf8_unsupported": {
        "en": "the mail server does not take addresses with special characters before the @",
        "de": "der Mailserver nimmt keine Adressen mit Sonderzeichen vor dem @ an",
    },
    "bad_address": {"en": "the address cannot be used", "de": "die Adresse ist nicht verwendbar"},
    "mail_test_subject": {"en": "Test message from {0}", "de": "Testnachricht von {0}"},
    "mail_test_body": {
        "en": "This is a test message from Vereinsheim. If you can read it, sending works.",
        "de": "Dies ist eine Testnachricht von Vereinsheim. Wenn du sie lesen kannst, funktioniert der Versand.",
    },
    "already_leaving": {
        "en": "This member is already leaving on {0}.",
        "de": "Dieses Mitglied tritt schon zum {0} aus.",
    },
    "signature_required": {"en": "Please sign in the field.", "de": "Bitte im Feld unterschreiben."},
    "doc_footer": {"en": "{0} · made with Vereinsheim on {1}", "de": "{0} · erstellt mit Vereinsheim am {1}"},
    "doc_application_title": {"en": "Membership application", "de": "Aufnahmeantrag"},
    "doc_cancellation_title": {"en": "Cancellation of membership", "de": "Kündigung der Mitgliedschaft"},
    "doc_person": {"en": "Member", "de": "Mitglied"},
    "doc_name": {"en": "Name", "de": "Name"},
    "doc_member_no": {"en": "Member number", "de": "Mitgliedsnummer"},
    "doc_birth_date": {"en": "Date of birth", "de": "Geburtsdatum"},
    "doc_address": {"en": "Address", "de": "Adresse"},
    "doc_contact": {"en": "Phone, e-mail", "de": "Telefon, E-Mail"},
    "doc_joined_on": {"en": "Member from", "de": "Mitglied ab"},
    "doc_contact_guardian": {"en": "Parent or guardian", "de": "Erziehungsberechtigte/r"},
    "doc_contact_emergency": {"en": "Emergency contact", "de": "Notfallkontakt"},
    "doc_whatsapp": {"en": "WhatsApp", "de": "WhatsApp"},
    "doc_whatsapp_yes": {
        "en": "agrees to club messages by WhatsApp",
        "de": "stimmt Nachrichten des Vereins per WhatsApp zu",
    },
    "doc_mandate": {"en": "SEPA direct debit mandate", "de": "SEPA-Lastschriftmandat"},
    "doc_account_holder": {"en": "Account holder", "de": "Kontoinhaber/in"},
    "doc_iban": {"en": "IBAN", "de": "IBAN"},
    "doc_mandate_ref": {"en": "Mandate reference", "de": "Mandatsreferenz"},
    "doc_signed_on": {"en": "Date and place of signing", "de": "Datum und Ort der Unterschrift"},
    "doc_consents": {"en": "Consents", "de": "Zustimmungen"},
    "doc_version": {"en": "version {0}", "de": "Fassung {0}"},
    "doc_agreed": {"en": "agreed", "de": "zugestimmt"},
    "doc_declined": {"en": "declined", "de": "abgelehnt"},
    "doc_signature": {"en": "Signature", "de": "Unterschrift"},
    "doc_no_signature": {"en": "Not signed on screen.", "de": "Nicht auf dem Bildschirm unterschrieben."},
    "doc_cancellation": {"en": "Cancellation", "de": "Kündigung"},
    "doc_notice_on": {"en": "Received on", "de": "Eingegangen am"},
    "doc_left_on": {"en": "Member until", "de": "Mitglied bis"},
    "doc_received": {"en": "Received", "de": "Eingang"},
    "doc_via_link": {
        "en": "signed on screen through a personal link",
        "de": "auf dem Bildschirm über einen persönlichen Link unterschrieben",
    },
    "doc_via_letter": {"en": "by letter", "de": "per Brief"},
    "doc_via_email": {"en": "by e-mail", "de": "per E-Mail"},
    "doc_via_oral": {"en": "orally", "de": "mündlich"},
    "doc_recorded_by": {"en": "Entered by", "de": "Eingetragen von"},
    "doc_reason": {"en": "Reason given", "de": "Angegebener Grund"},
    "signer_required": {
        "en": "Please enter the name of the person signing.",
        "de": "Bitte den Namen der unterschreibenden Person eintragen.",
    },
    "account_holder_not_signer": {
        "en": "The account holder is not the person signing. Untick “I am the account holder” and let the account "
              "holder sign as well.",
        "de": "Kontoinhaber/in ist nicht die unterschreibende Person. „Ich bin Kontoinhaber/in“ abwählen und "
              "die Kontoinhaberin bzw. den Kontoinhaber mit unterschreiben lassen.",
    },
    "holder_signature_required": {
        "en": "The account holder must sign the mandate as well.",
        "de": "Kontoinhaberin bzw. Kontoinhaber müssen das Mandat ebenfalls unterschreiben.",
    },
    "whatsapp_no_phone": {
        "en": "For messages by WhatsApp, the person signing needs a phone number in the form.",
        "de": "Für Nachrichten per WhatsApp braucht die unterschreibende Person eine Telefonnummer im Formular.",
    },
    "whatsapp_consent_adult": {
        "en": "I agree that {0} sends me club messages by WhatsApp to the phone number given above. I can withdraw "
              "this at any time.",
        "de": "Ich bin einverstanden, dass {0} mir Vereinsnachrichten per WhatsApp an die oben angegebene "
              "Telefonnummer schickt. Ich kann das jederzeit widerrufen.",
    },
    "whatsapp_consent_guardian": {
        "en": "I agree that {0} sends me club messages about my child by WhatsApp to my phone number given above. I "
              "can withdraw this at any time.",
        "de": "Ich bin einverstanden, dass {0} mir Vereinsnachrichten zu meinem Kind per WhatsApp an meine oben "
              "angegebene Telefonnummer schickt. Ich kann das jederzeit widerrufen.",
    },
    "notice_future": {
        "en": "The cancellation cannot have been received in the future.",
        "de": "Die Kündigung kann nicht in der Zukunft eingegangen sein.",
    },
    "cancel_early": {
        "en": "The last day {0} is earlier than the notice rules allow (earliest: {1}). Confirm to enter it anyway.",
        "de": "Der letzte Tag {0} liegt vor dem, was die Kündigungsfrist erlaubt (frühestens {1}). Zum Eintragen "
              "bitte bestätigen.",
    },
    "withdrawal_no_last_day": {
        "en": "The membership has not begun yet: the cancellation withdraws it, there is no last day.",
        "de": "Die Mitgliedschaft hat noch nicht begonnen: Die Kündigung ist ein Rücktritt, es gibt keinen letzten "
              "Tag.",
    },
    "already_withdrawn": {
        "en": "This membership was withdrawn before it began (on {0}).",
        "de": "Von dieser Mitgliedschaft wurde vor Beginn zurückgetreten (am {0}).",
    },
    "cancellation_on_file": {
        "en": "Notice day and last day come from a signed cancellation. Take the cancellation back first.",
        "de": "Kündigungseingang und letzter Tag stammen aus einer unterschriebenen Kündigung. Erst die Kündigung "
              "zurücknehmen.",
    },
    "no_cancellation": {
        "en": "There is no cancellation to take back.",
        "de": "Es gibt keine Kündigung zum Zurücknehmen.",
    },
    "already_left": {
        "en": "The member left on {0}; take them in again with “Join again”.",
        "de": "Das Mitglied ist am {0} ausgetreten; mit „Wieder eintreten“ neu aufnehmen.",
    },
    "doc_withdrawal_title": {
        "en": "Withdrawal before the membership began", "de": "Rücktritt vor Beginn der Mitgliedschaft"},
    "doc_withdrawal": {"en": "Withdrawal", "de": "Rücktritt"},
    "doc_withdrawal_effect": {
        "en": "The membership was to begin on {0}. It was cancelled before it began and does not take effect: no "
              "fees and no admission fee are charged for it.",
        "de": "Die Mitgliedschaft sollte am {0} beginnen. Sie wurde vor Beginn gekündigt und wird nicht wirksam: "
              "Dafür werden weder Beiträge noch Aufnahmegebühr berechnet.",
    },
    "doc_addressee": {"en": "Addressed to", "de": "Empfänger"},
    "doc_to": {"en": "To", "de": "An"},
    "doc_message": {"en": "Message to the club", "de": "Nachricht an den Verein"},
    "doc_creditor": {"en": "Creditor", "de": "Zahlungsempfänger"},
    "doc_creditor_address": {"en": "Creditor’s address", "de": "Anschrift des Zahlungsempfängers"},
    "doc_creditor_id": {"en": "Creditor identifier", "de": "Gläubiger-Identifikationsnummer"},
    "doc_payment_type": {"en": "Type of payment", "de": "Zahlungsart"},
    "doc_recurring": {"en": "Recurring payment", "de": "Wiederkehrende Zahlung"},
    "doc_holder_signature": {"en": "Signature of the account holder", "de": "Unterschrift der Kontoinhaberin / des "
                                                                            "Kontoinhabers"},
    "doc_whatsapp_phone": {"en": "Phone number", "de": "Telefonnummer"},
    "doc_declaration": {"en": "Declaration and signature", "de": "Erklärung und Unterschrift"},
    "doc_declare_application": {
        "en": "I apply for membership in {0}. The information above is correct.",
        "de": "Ich beantrage die Mitgliedschaft in {0}. Die Angaben oben sind richtig.",
    },
    "doc_declare_application_minor": {
        "en": "As parent or guardian I apply for membership of {1} in {0}. The information above is correct.",
        "de": "Als Erziehungsberechtigte/r beantrage ich die Mitgliedschaft von {1} in {0}. Die Angaben oben sind "
              "richtig.",
    },
    "doc_declare_covers": {
        "en": "My signature below covers this application and the answers to the texts listed above, and the "
              "WhatsApp consent where given.",
        "de": "Meine Unterschrift unten gilt für diesen Antrag, die Antworten zu den oben aufgeführten Texten und, "
              "falls gegeben, die Zustimmung zu WhatsApp.",
    },
    "doc_declare_covers_mandate": {
        "en": "My signature below covers this application, the answers to the texts listed above, the WhatsApp "
              "consent where given, and, as account holder, the SEPA direct debit mandate above.",
        "de": "Meine Unterschrift unten gilt für diesen Antrag, die Antworten zu den oben aufgeführten Texten, "
              "falls gegeben die Zustimmung zu WhatsApp und, als Kontoinhaber/in, das SEPA-Lastschriftmandat oben.",
    },
    "doc_declare_covers_holder": {
        "en": "My signature below covers this application, the answers to the texts listed above and the WhatsApp "
              "consent where given. The account holder signed the SEPA direct debit mandate above.",
        "de": "Meine Unterschrift unten gilt für diesen Antrag, die Antworten zu den oben aufgeführten Texten und, "
              "falls gegeben, die Zustimmung zu WhatsApp. Das SEPA-Lastschriftmandat oben hat die Kontoinhaberin bzw. "
              "der Kontoinhaber unterschrieben.",
    },
    "doc_declare_cancellation": {
        "en": "I cancel my membership in {0} with effect from the earliest possible date.",
        "de": "Hiermit kündige ich meine Mitgliedschaft in {0} zum nächstmöglichen Zeitpunkt.",
    },
    "doc_declare_cancellation_minor": {
        "en": "As parent or guardian I cancel the membership of {1} in {0} with effect from the earliest possible "
              "date.",
        "de": "Als Erziehungsberechtigte/r kündige ich die Mitgliedschaft von {1} in {0} zum nächstmöglichen "
              "Zeitpunkt.",
    },
    "doc_declare_withdrawal": {
        "en": "I cancel my membership in {0}, which was to begin on {2}, before it begins.",
        "de": "Ich kündige meine Mitgliedschaft in {0}, die am {2} beginnen sollte, vor ihrem Beginn.",
    },
    "doc_declare_withdrawal_minor": {
        "en": "As parent or guardian I cancel the membership of {1} in {0}, which was to begin on {2}, before it "
              "begins.",
        "de": "Als Erziehungsberechtigte/r kündige ich die Mitgliedschaft von {1} in {0}, die am {2} beginnen "
              "sollte, vor ihrem Beginn.",
    },
    "doc_for": {"en": "for {0}", "de": "für {0}"},
    "doc_signed_at": {"en": "Signed", "de": "Unterschrieben"},
    "doc_way": {"en": "How", "de": "Wie"},
    "doc_link": {"en": "Personal link", "de": "Persönlicher Link"},
    "doc_typed_note": {
        "en": "Name typed instead of a drawn signature; the person confirmed that it stands for their signature.",
        "de": "Name getippt statt gezeichnet; die Person hat bestätigt, dass er für ihre Unterschrift steht.",
    },
    "doc_transliterated": {
        "en": "Text in [brackets] is a Latin transliteration of characters this PDF cannot show; the original is "
              "stored in Vereinsheim.",
        "de": "Text in [eckigen Klammern] ist eine Umschrift in lateinischen Buchstaben für Zeichen, die dieses PDF "
              "nicht darstellen kann; das Original ist in Vereinsheim gespeichert.",
    },
    "val_signature_empty": {"en": "please sign in the field", "de": "bitte im Feld unterschreiben"},
    "val_signature_small": {
        "en": "the signature is too small, please sign across the field",
        "de": "die Unterschrift ist zu klein, bitte über das Feld unterschreiben"},
    "val_signature_long": {
        "en": "the signature has too many points, please clear and sign again",
        "de": "die Unterschrift hat zu viele Punkte, bitte löschen und neu unterschreiben"},
    "val_signature_both": {
        "en": "either draw or type the name, not both", "de": "entweder zeichnen oder den Namen tippen, nicht beides"},
    "val_signature_unconfirmed": {
        "en": "please confirm that the typed name stands for your signature",
        "de": "bitte bestätigen, dass der getippte Name für die Unterschrift steht"},
    "internal": {"en": "Something went wrong on the server.", "de": "Auf dem Server ist etwas schiefgegangen."},
    # --- what is wrong with one value (validation_text) ---
    "val_missing": {"en": "missing", "de": "fehlt"},
    "val_extra": {"en": "unknown field", "de": "unbekanntes Feld"},
    "val_too_long": {"en": "at most {0} characters", "de": "höchstens {0} Zeichen"},
    "val_empty": {"en": "must not be empty", "de": "darf nicht leer sein"},
    "val_too_short": {"en": "at least {0} characters", "de": "mindestens {0} Zeichen"},
    "val_list_too_long": {"en": "at most {0} entries", "de": "höchstens {0} Einträge"},
    "val_list_too_short": {"en": "at least {0} entries", "de": "mindestens {0} Einträge"},
    "val_pattern": {"en": "wrong form", "de": "falsche Form"},
    "val_choice": {"en": "allowed: {0}", "de": "erlaubt: {0}"},
    "val_int": {"en": "not a whole number", "de": "keine ganze Zahl"},
    "val_bool": {"en": "not true or false", "de": "nicht true oder false"},
    "val_min": {"en": "at least {0}", "de": "mindestens {0}"},
    "val_max": {"en": "at most {0}", "de": "höchstens {0}"},
    "val_more": {"en": "more than {0}", "de": "mehr als {0}"},
    "val_less": {"en": "less than {0}", "de": "weniger als {0}"},
    "val_date": {"en": "not a date (yyyy-mm-dd)", "de": "kein Datum (JJJJ-MM-TT)"},
    "val_amount": {"en": "not an amount", "de": "kein Betrag"},
    "val_places": {"en": "at most {0} decimal places", "de": "höchstens {0} Nachkommastellen"},
    "val_text": {"en": "not a text", "de": "kein Text"},
    "val_object": {"en": "not an object ({…})", "de": "kein Objekt ({…})"},
    "val_list": {"en": "not a list ([…])", "de": "keine Liste ([…])"},
    "val_colour": {"en": "not a colour (#rrggbb)", "de": "keine Farbe (#rrggbb)"},
    "val_email": {"en": "not an e-mail address", "de": "keine E-Mail-Adresse"},
    "val_web_address": {
        "en": "not a web address (https://…)", "de": "keine Webadresse (https://…)"},
    "val_year": {"en": "the year must be between 1900 and 2100", "de": "das Jahr muss zwischen 1900 und 2100 liegen"},
    "val_per_once": {
        "en": "“once” only for admission fees (kind “admission”)",
        "de": "„once“ nur für Aufnahmegebühren (kind „admission“)"},
    "val_per_admission": {
        "en": "an admission fee is paid once (per “once”)",
        "de": "eine Aufnahmegebühr wird einmal gezahlt (per „once“)"},
    "val_invalid": {"en": "invalid value", "de": "ungültiger Wert"},
}

# pydantic's error types -> (text, the context value it shows)
_VALIDATION: dict[str, tuple[str, str | None]] = {
    "missing": ("val_missing", None), "extra_forbidden": ("val_extra", None),
    "string_too_long": ("val_too_long", "max_length"), "string_too_short": ("val_too_short", "min_length"),
    "too_long": ("val_list_too_long", "max_length"), "too_short": ("val_list_too_short", "min_length"),
    "string_pattern_mismatch": ("val_pattern", None), "literal_error": ("val_choice", "expected"),
    "enum": ("val_choice", "expected"), "int_type": ("val_int", None), "int_parsing": ("val_int", None),
    "int_from_float": ("val_int", None), "bool_type": ("val_bool", None), "bool_parsing": ("val_bool", None),
    "greater_than_equal": ("val_min", "ge"), "less_than_equal": ("val_max", "le"),
    "greater_than": ("val_more", "gt"), "less_than": ("val_less", "lt"),
    "date_type": ("val_date", None), "date_parsing": ("val_date", None),
    "date_from_datetime_parsing": ("val_date", None),
    "date_from_datetime_inexact": ("val_date", None), "decimal_parsing": ("val_amount", None),
    "decimal_type": ("val_amount", None), "decimal_max_places": ("val_places", "decimal_places"),
    "decimal_max_digits": ("val_amount", None), "string_type": ("val_text", None), "dict_type": ("val_object", None),
    "model_type": ("val_object", None), "model_attributes_type": ("val_object", None), "list_type": ("val_list", None),
}
MESSAGES.update(MAIL_MESSAGES)  # the texts of the module "mail"


def lang_of(accept_language: str | None) -> str:
    """The first supported language of an Accept-Language header, by q value; English if none fits."""
    best, best_q = DEFAULT, 0.0
    for i, part in enumerate((accept_language or "").split(",")):
        bits = part.strip().split(";")
        tag = bits[0].strip().lower().split("-")[0]
        q = 1.0
        for b in bits[1:]:
            b = b.strip()
            if b.startswith("q="):
                try:
                    q = float(b[2:])
                except ValueError:
                    q = 0.0
        q -= i * 1e-6  # the earlier entry wins on equal q
        if tag in LANGUAGES and q > best_q:
            best, best_q = tag, q
    return best


_DAY = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")


def _shown(arg: Any, lang: str) -> Any:
    """A day (yyyy-mm-dd) as the app shows it in that language; anything else as it is. The `args` of an error keep
    the ISO form, so the app can use them as values."""
    if not (isinstance(arg, str) and _DAY.match(arg)):
        return arg
    return shown(arg, lang)


def validation_text(error: Any, lang: str) -> str:
    """What is wrong with one value, from a pydantic error (an item of `ValidationError.errors()`), in the
    language: pydantic's own messages are English only. Our own checks raise `PydanticCustomError` with the type
    "vh_<code>" of a text here."""
    kind = str(error.get("type", ""))
    if kind.startswith("vh_") and f"val_{kind[3:]}" in MESSAGES:
        return message(f"val_{kind[3:]}", lang)
    if kind == "value_error" and "colour" in str(error.get("msg", "")):
        return message("val_colour", lang)
    if kind == "value_error" and "email" in str(error.get("msg", "")).lower():
        return message("val_email", lang)
    code, key = _VALIDATION.get(kind, ("val_invalid", None))
    if code == "val_too_short" and (error.get("ctx") or {}).get("min_length") == 1:
        code, key = "val_empty", None
    if key is None:
        return message(code, lang)
    value = str((error.get("ctx") or {}).get(key, ""))
    if code == "val_choice":  # pydantic writes "'a', 'b' or 'c'"
        value = value.replace(" or ", ", ")
    return message(code, lang, value)


def message(code: str, lang: str, *args: Any) -> str:
    texts = MESSAGES.get(code)
    if texts is None:
        return code
    template = texts.get(lang) or texts[DEFAULT]
    return template.format(*(_shown(a, lang) for a in args)) if args else template
