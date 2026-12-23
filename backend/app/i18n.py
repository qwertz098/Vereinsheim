"""Texts the server makes itself: error messages and, later, e-mails and generated documents (conventions, section 1).

English is the base, German the first translation and always complete (`tests/test_basics.py`). The web app shows
these texts as they come (the request's Accept-Language picks the language), so they exist only here. A missing
language falls back to English. Another language is one more key per entry, nothing else.

Address form (Du/Sie, decisions 2026-12-21 "Individueller Touch"): German texts that speak to members, parents and
coaches (e-mails, PDFs, errors of their pages) are written formally ("de": Sie) and have an informal variant under
"de@du" where the wording differs. The club's setting (owntexts.py, setting "address") is put into `ADDRESS` for the
work of a command (commands.run) or a background job (worker.py); `message` then takes the variant. Texts for the
board stay as they are (informal, no variant). `MEMBER_FACING` names the texts members read; tests/test_owntexts.py
checks that each of them has both forms or is neutral.
"""

import re
from contextvars import ContextVar
from typing import Any

from .dates import shown
from .i18n_mail import MAIL_MESSAGES
from .i18n_own import INFORMAL, OWN_MESSAGES
from .i18n_pay import PAY_MESSAGES
from .i18n_reports import REPORT_MESSAGES

LANGUAGES = ("en", "de")
DEFAULT = "en"
FORMS = ("sie", "du")  # how German texts address members: formally (the default) or informally
ADDRESS: ContextVar[str] = ContextVar("vh_address", default="sie")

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
    "needs_server": {
        "en": "Not in the app on one computer: nobody could open this link from outside. It needs Vereinsheim on a "
              "server.",
        "de": "Nicht in der App auf einem einzelnen Rechner: Den Link könnte von außen niemand öffnen. Dafür braucht "
              "es Vereinsheim auf einem Server.",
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
    "last_board": {
        "en": "Somebody must keep the board role: the last enabled board member cannot lose it, be disabled or "
              "removed.",
        "de": "Jemand muss die Rolle Vorstand behalten: Das letzte aktive Vorstandsmitglied kann sie nicht verlieren, "
              "nicht gesperrt und nicht entfernt werden.",
    },
    "forbidden": {
        "en": "Your roles do not allow this. The board can give you the role it needs (Settings › Administrators).",
        "de": "Das erlauben deine Rollen nicht. Der Vorstand kann dir die nötige Rolle geben (Einstellungen › "
              "Verwaltungsnutzer).",
    },
    "roles_not_yours": {
        "en": "A token can only have roles you hold yourself.",
        "de": "Ein Token kann nur Rollen haben, die du selbst hast.",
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
    "setup_not_here": {
        "en": "Not in this app: it needs Vereinsheim on a server. Left out.",
        "de": "Nicht in dieser App: Das braucht Vereinsheim auf einem Server. Ausgelassen."},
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
        "en": "{0} per month × {1} months per period", "de": "{0} im Monat × {1} Monate je Zeitraum"},
    "setup_per_quarter": {
        "en": "{0} per quarter, for a period of {1} months",
        "de": "{0} im Vierteljahr, für einen Zeitraum von {1} Monaten"},
    "setup_per_half_year": {
        "en": "{0} per half year, for a period of {1} months",
        "de": "{0} im Halbjahr, für einen Zeitraum von {1} Monaten"},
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
        "en": "{0} per year, for a period of {1} months", "de": "{0} im Jahr, für einen Zeitraum von {1} Monaten"},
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
        "en": "Rows with an IBAN but no mandate date: {0}. No direct debit until the date is entered.",
        "de": "Zeilen mit IBAN, aber ohne Mandatsdatum: {0}. Eingezogen wird erst, wenn das Datum eingetragen "
              "ist.",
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
    "val_one_line": {
        "en": "one line, without tabs or other control characters",
        "de": "eine Zeile, ohne Tabulator oder andere Steuerzeichen",
    },
    "group_until_before_since": {
        "en": "A group membership cannot end before it begins.",
        "de": "Eine Gruppenzugehörigkeit kann nicht enden, bevor sie beginnt.",
    },
    "group_overlap": {
        "en": "The times in the same group overlap.",
        "de": "Die Zeiten in derselben Gruppe überschneiden sich.",
    },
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
    "pause_before_member": {
        "en": "The membership cannot rest before the member joined the club.",
        "de": "Die Mitgliedschaft kann nicht vor dem Vereinseintritt ruhen.",
    },
    "pause_outside_member": {
        "en": "The membership cannot rest at a time when the person is not a member.",
        "de": "Die Mitgliedschaft kann nicht in einer Zeit ruhen, in der die Person kein Mitglied ist.",
    },
    "pause_overlap": {
        "en": "Two times in which the membership rests overlap; end the first before the second starts.",
        "de": "Zwei Zeiten, in denen die Mitgliedschaft ruht, überschneiden sich; die erste vor Beginn der zweiten "
              "beenden.",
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
    "run_waiting": {
        "en": "This fee run waits before it goes out. Take it back first to change it.",
        "de": "Dieser Beitragslauf wartet, bevor er hinausgeht. Zum Ändern bitte zuerst zurückziehen.",
    },
    "run_creditor_changed": {
        "en": "The club's account or creditor data changed while the run waited. Check them and make the run final "
              "again.",
        "de": "Konto oder Gläubigerdaten des Vereins haben sich geändert, während der Lauf wartete. Bitte prüfen und "
              "den Lauf neu abschließen.",
    },
    "run_file_cancelled": {
        "en": "This run is cancelled. Its file must not go to the bank any more: the fees would be collected twice.",
        "de": "Dieser Lauf ist storniert. Seine Datei darf nicht mehr zur Bank: Die Beiträge würden doppelt "
              "eingezogen.",
    },
    "run_cancel_downloaded": {
        "en": "The SEPA file was downloaded on {0}. If the bank collects it, the next run collects a second time. "
              "Cancel only if the bank has not got the file, refused it or deleted the order.",
        "de": "Die SEPA-Datei wurde am {0} heruntergeladen. Zieht die Bank sie ein, zieht der nächste Lauf ein zweites "
              "Mal ein. Nur stornieren, wenn die Bank die Datei nicht hat, abgelehnt oder den Auftrag gelöscht hat.",
    },
    "release_not_waiting": {
        "en": "Nothing waits for a release here any more.",
        "de": "Hier wartet nichts mehr auf eine Freigabe.",
    },
    "release_changed": {
        "en": "This was changed since you opened it. Look at it again, then release it.",
        "de": "Das wurde geändert, seit die Seite geöffnet wurde. Bitte noch einmal ansehen und dann freigeben.",
    },
    "release_by_token": {
        "en": "A person has to release this in Vereinsheim, not a program with an API token.",
        "de": "Das muss ein Mensch in Vereinsheim freigeben, kein Programm mit einem API-Token.",
    },
    "release_other_person": {
        "en": "Somebody else has to release this.",
        "de": "Das muss jemand anderes freigeben.",
    },
    "release_over": {
        "en": "Too late to take it back: it is not waiting any more.",
        "de": "Zurückziehen geht nicht mehr: Es wartet nicht mehr.",
    },
    "release_one_account": {
        "en": "Only one account may release this. Add a second one with the right role first.",
        "de": "Nur ein Konto darf das freigeben. Bitte zuerst ein zweites mit der passenden Rolle anlegen.",
    },
    "release_late": {
        "en": "The grace period ended while Vereinsheim was not running. Please release it again if it should still go "
              "out.",
        "de": "Die Karenzzeit endete, während Vereinsheim nicht lief. Bitte neu freigeben, wenn es noch hinausgehen "
              "soll.",
    },
    "release_restored": {
        "en": "This comes from a restored backup and may have gone out already. Check before you release it.",
        "de": "Das stammt aus einer eingespielten Sicherung und ist vielleicht schon hinausgegangen. Vor der Freigabe "
              "prüfen.",
    },
    "message_waiting": {
        "en": "This message waits before it goes out. Release it or take it back first.",
        "de": "Diese Nachricht wartet, bevor sie hinausgeht. Bitte zuerst freigeben oder zurückziehen.",
    },
    "message_fixed": {
        "en": "The text of this message cannot be changed.",
        "de": "Der Text dieser Nachricht lässt sich nicht ändern.",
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
    "new_mandate_ref": {
        "en": "A new mandate needs a new mandate reference, one this member has never used.",
        "de": "Ein neues Mandat braucht eine neue Mandatsreferenz, die dieses Mitglied noch nie hatte.",
    },
    "mandate_ref_replaced": {
        "en": "The mandate reference {0} belongs to an earlier mandate of this member that a new one replaced; choose "
              "another reference.",
        "de": "Die Mandatsreferenz {0} gehört zu einem früheren Mandat dieses Mitglieds, das durch ein neues ersetzt "
              "wurde; eine andere Referenz wählen.",
    },
    "new_mandate_signed": {
        "en": "A new mandate needs the day it was signed, not before the old mandate.",
        "de": "Ein neues Mandat braucht den Tag der Unterschrift, nicht vor dem alten Mandat.",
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
        "de": "Bitte „{0}“ zustimmen; ohne diese Zustimmung kann der Verein Sie nicht aufnehmen.",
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
    "consent_mail_off": {
        "en": "No e-mails can be sent: this needs the module “Messages” with a mail server and the public address of "
              "the site. Make links instead.",
        "de": "Es kann keine E-Mail verschickt werden: Dafür braucht es das Modul „Nachrichten“ mit Mailserver und die "
              "öffentliche Adresse der Seite. Erstelle stattdessen Links.",
    },
    "consent_mail_nobody": {
        "en": "None of these members has an e-mail address. Make links instead.",
        "de": "Keines dieser Mitglieder hat eine E-Mail-Adresse. Erstelle stattdessen Links.",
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
    "member_archived": {
        "en": "This member was archived on {0} and can only be read. The board or the membership role can take them "
              "out of the archive (or let them join again).",
        "de": "Dieses Mitglied wurde am {0} archiviert und kann nur gelesen werden. Vorstand oder "
              "Mitgliederverwaltung können es aus dem Archiv holen (oder wieder eintreten lassen).",
    },
    "already_archived": {
        "en": "This member is in the archive already (since {0}). Deleting for good is done in the archive.",
        "de": "Dieses Mitglied ist schon im Archiv (seit {0}). Endgültig gelöscht wird im Archiv.",
    },
    "archive_current": {
        "en": "Only former members can be archived: after their leaving day, or withdrawn before the start. Enter "
              "the leaving day (or the withdrawal) first.",
        "de": "Archivieren geht nur mit früheren Mitgliedern: nach dem Austrittstag oder nach einem Rücktritt vor "
              "Beginn. Zuerst den Austritt (oder Rücktritt) eintragen.",
    },
    "not_archived": {"en": "This member is not in the archive.", "de": "Dieses Mitglied ist nicht im Archiv."},
    "delete_confirm": {
        "en": "To delete for good, type the member's first and last name exactly as shown.",
        "de": "Zum endgültigen Löschen Vor- und Nachnamen des Mitglieds genau wie angezeigt eintippen.",
    },
    "archive_family_payer": {
        "en": "This member pays for the family “{0}”. Choose another payer for the family first.",
        "de": "Dieses Mitglied zahlt für die Familie „{0}“. Zuerst einen anderen Zahler für die Familie wählen.",
    },
    "delete_family_payer": {
        "en": "This member pays for the family “{0}”. Choose another payer for the family first.",
        "de": "Dieses Mitglied zahlt für die Familie „{0}“. Zuerst einen anderen Zahler für die Familie wählen.",
    },
    "delete_in_draft": {
        "en": "The draft fee run {0} still holds this member. Make it final or delete it first.",
        "de": "Der Entwurf des Beitragslaufs {0} enthält dieses Mitglied noch. Erst abschließen oder löschen.",
    },
    "delete_fees_open": {
        "en": "The fees of the period {0} – {1} are not collected yet (no final fee run). Run it first, so they are "
              "not lost.",
        "de": "Die Beiträge des Zeitraums {0} – {1} sind noch nicht eingezogen (kein abgeschlossener Beitragslauf). "
              "Erst den Lauf machen, damit sie nicht verloren gehen.",
    },
    "payer_missing": {
        "en": "The payer “{0}” was deleted after this draft was made. Recalculate the run first.",
        "de": "Der Zahler „{0}“ wurde gelöscht, nachdem dieser Entwurf entstand. Erst den Lauf neu berechnen.",
    },
    "import_duplicate_archived": {
        "en": "The same person as the archived former member {0}. To bring them back, open them in the archive and "
              "let them join again rather than importing a second record.",
        "de": "Dieselbe Person wie das archivierte frühere Mitglied {0}. Um sie zurückzuholen, im Archiv öffnen und "
              "wieder eintreten lassen, statt einen zweiten Datensatz zu importieren.",
    },
    "person_deleted": {"en": "(deleted person)", "de": "(gelöschte Person)"},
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
    "demo_not_sent": {
        "en": "This is the demo: nothing is sent. Messages show as “would be sent”.",
        "de": "Das ist die Demo: Es wird nichts versendet. Nachrichten erscheinen als „würde gesendet“.",
    },
    "demo_blocked": {
        "en": "Not in the demo: it has no accounts, sign-in, new personal links or restores, keeps its name and "
              "logo, and nothing leaves the server (no mail server, no Git repository).",
        "de": "Nicht in der Demo: Sie hat keine Konten, keine Anmeldung, keine neuen persönlichen Links und keine "
              "Wiederherstellung, behält Namen und Logo, und nichts verlässt den Server (kein Mailserver, kein "
              "Git-Repository).",
    },
    "demo_iban": {
        "en": "The demo takes only its invented IBANs (such as {0}): please enter no real bank data here.",
        "de": "Die Demo nimmt nur ihre erfundenen IBANs (etwa {0}): Bitte hier keine echten Bankdaten eingeben.",
    },
    "demo_full": {
        "en": "The demo is full for today; it takes changes again after its next reset.",
        "de": "Die Demo ist für heute voll; Änderungen nimmt sie nach dem nächsten Zurücksetzen wieder an.",
    },
    "demo_slow_down": {
        "en": "Too many changes in a short time. Please wait a moment.",
        "de": "Zu viele Änderungen in kurzer Zeit. Bitte einen Moment warten.",
    },
    "demo_busy": {
        "en": "The demo is busy with a background job; it resets once that is done.",
        "de": "Die Demo arbeitet gerade im Hintergrund; sie wird zurückgesetzt, sobald das fertig ist.",
    },
    "demo_off": {
        "en": "Only the demo can be reset (VH_DEMO=1).",
        "de": "Nur die Demo lässt sich zurücksetzen (VH_DEMO=1).",
    },
    "demo_real_data": {
        "en": "The database holds data that is not the demo club; the demo does not reset it.",
        "de": "Die Datenbank enthält Daten, die nicht zum Demo-Verein gehören; die Demo setzt sie nicht zurück.",
    },
    "demo_reset_wait": {
        "en": "The demo was reset only a moment ago. Please try again in {0} minutes.",
        "de": "Die Demo wurde gerade erst zurückgesetzt. Bitte in {0} Minuten erneut versuchen.",
    },
    "demo_too_large": {
        "en": "The demo takes uploads of at most {0} MB.",
        "de": "Die Demo nimmt Uploads bis höchstens {0} MB an.",
    },
    "send_failed": {"en": "Sending failed: {0}", "de": "Senden fehlgeschlagen: {0}"},
    "not_by_hand": {
        "en": "Only WhatsApp messages sent by hand can be ticked off.",
        "de": "Abhaken lassen sich nur WhatsApp-Nachrichten, die von Hand gesendet werden.",
    },
    # files sent as a data URL (filecheck.py)
    "file_unreadable": {
        "en": "The file could not be read: a picture (JPEG, PNG, WebP) or a complete PDF file.",
        "de": "Die Datei ließ sich nicht lesen: ein Bild (JPEG, PNG, WebP) oder eine vollständige PDF-Datei."},
    "message_files_too_large": {"en": "The files are too large for an e-mail (together at most {0}).",
                                "de": "Die Dateien sind für eine E-Mail zu groß (zusammen höchstens {0})."},
    "message_files_need_email": {"en": "Files go with e-mails only, and this message reaches nobody by e-mail.",
                                 "de": "Dateien gehen nur mit E-Mails mit, und diese Nachricht erreicht niemanden per "
                                       "E-Mail."},
    "message_file_numbers": {"en": "Two files have the same number.", "de": "Zwei Dateien haben dieselbe Nummer."},
    "file_too_large": {"en": "The file is too large (at most {0}).", "de": "Die Datei ist zu groß (höchstens {0})."},
    "file_encrypted": {"en": "The PDF is protected by a password; upload it without one.",
                       "de": "Das PDF ist mit einem Passwort geschützt; bitte ohne Passwort hochladen."},
    "file_pages": {"en": "The PDF has more than {0} pages.", "de": "Das PDF hat mehr als {0} Seiten."},
    "file_active": {
        "en": "The PDF contains scripts, actions or attached files. Print it to a new PDF and upload that.",
        "de": "Das PDF enthält Skripte, Aktionen oder angehängte Dateien. Als neues PDF drucken und dieses "
              "hochladen."},
    "file_heic": {
        "en": "Photos in HEIC format cannot be read; choose JPEG in the camera settings or take a screenshot.",
        "de": "Fotos im HEIC-Format lassen sich nicht lesen; in den Kameraeinstellungen JPEG wählen oder ein "
              "Bildschirmfoto machen."},
    "file_pixels": {"en": "The picture has too many pixels; make it smaller first.",
                    "de": "Das Bild hat zu viele Bildpunkte; vorher verkleinern."},
    "bad_phone": {
        "en": "“{0}” cannot be read as a phone number with country code.",
        "de": "„{0}“ lässt sich nicht als Telefonnummer mit Ländervorwahl lesen.",
    },
    "mail_footer_member": {
        "en": "You receive this message as a member of {0}.",
        "de": "Sie erhalten diese Nachricht als Mitglied von {0}.",
    },
    "mail_footer_contact": {
        "en": "You receive this message as a contact of {0} at {1}.",
        "de": "Sie erhalten diese Nachricht als Kontakt von {0} bei {1}.",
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
        "de": "Die Mitgliedschaft sollte am {0} beginnen, wurde aber vor Beginn gekündigt und wird nicht wirksam: "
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
    # --- backups ---
    "backup_busy": {
        "en": "A backup job is running already. Please wait until it has finished.",
        "de": "Es läuft schon ein Sicherungsauftrag. Bitte warten, bis er fertig ist.",
    },
    "backup_no_key": {
        "en": "No backup key is set yet (Settings › Backup). Without it there are no encrypted backups.",
        "de": "Es ist noch kein Sicherungsschlüssel gesetzt (Einstellungen › Sicherung). Ohne ihn gibt es keine "
              "verschlüsselten Sicherungen.",
    },
    "backup_failed": {
        "en": "The backup failed ({0}). Details are in the server log.",
        "de": "Die Sicherung ist fehlgeschlagen ({0}). Einzelheiten stehen im Server-Protokoll.",
    },
    "backup_made": {
        "en": "Backup {0} made and tested.",
        "de": "Sicherung {0} erstellt und geprüft.",
    },
    "backup_test_ok": {
        "en": "Test restore passed: decrypted, database and {0} files checked, the database opens.",
        "de": "Probe-Wiederherstellung bestanden: entschlüsselt, Datenbank und {0} Dateien geprüft, die "
              "Datenbank lässt sich öffnen.",
    },
    "backup_test_bad_db": {
        "en": "The database in the backup is damaged: {0}",
        "de": "Die Datenbank in der Sicherung ist beschädigt: {0}",
    },
    "backup_test_key_mismatch": {
        "en": "The backup is readable, but the data key VH_DATA_KEY of this server does not fit it: IBANs and "
              "encrypted files of it could not be read here.",
        "de": "Die Sicherung ist lesbar, aber der Datenschlüssel VH_DATA_KEY dieses Servers passt nicht dazu: "
              "IBANs und verschlüsselte Dateien daraus wären hier nicht lesbar.",
    },
    "backup_test_missing_files": {
        "en": "The backup is readable, but {0} files the database names were missing on the server.",
        "de": "Die Sicherung ist lesbar, aber {0} Dateien, die die Datenbank nennt, fehlten auf dem Server.",
    },
    "backup_too_new": {
        "en": "The backup comes from a newer Vereinsheim. Update Vereinsheim first, then restore.",
        "de": "Die Sicherung stammt von einem neueren Vereinsheim. Erst Vereinsheim aktualisieren, dann "
              "zurückspielen.",
    },
    "backup_too_old": {
        "en": "The backup comes from an earlier development version of Vereinsheim (before 0.1.0) whose database this "
              "version cannot take over. Restore it with the version that made it and move the data by export and "
              "import (Updates and rollback in the operations guide).",
        "de": "Die Sicherung stammt von einem früheren Entwicklungsstand von Vereinsheim (vor 0.1.0), dessen "
              "Datenbank diese Version nicht übernehmen kann. Mit der Version zurückspielen, die sie erstellt hat, "
              "und die Daten über Export und Import übernehmen (Betriebsanleitung, Aktualisieren und zurückgehen).",
    },
    "backup_wrong_key": {
        "en": "The backup key does not fit this backup. It may have been made with an earlier key.",
        "de": "Der Sicherungsschlüssel passt nicht zu dieser Sicherung. Vielleicht wurde sie mit einem früheren "
              "Schlüssel erstellt.",
    },
    "backup_damaged": {
        "en": "The backup file is damaged or incomplete.",
        "de": "Die Sicherungsdatei ist beschädigt oder unvollständig.",
    },
    "backup_not_a_backup": {
        "en": "This file is no Vereinsheim backup.",
        "de": "Diese Datei ist keine Sicherung von Vereinsheim.",
    },
    "backup_not_encrypted": {
        "en": "This backup is not encrypted, so nothing shows where it comes from. Only the command line restores "
              "it (python -m app.cli restore).",
        "de": "Diese Sicherung ist nicht verschlüsselt, nichts zeigt also, woher sie stammt. Nur die Befehlszeile "
              "spielt sie zurück (python -m app.cli restore).",
    },
    "backup_key_missing": {
        "en": "This backup is encrypted: the backup key is needed.",
        "de": "Diese Sicherung ist verschlüsselt: Der Sicherungsschlüssel wird gebraucht.",
    },
    "backup_restored": {
        "en": "Backup {0} restored. The state before is kept as backup {1} (marked “keep”). The backup settings of "
              "this server (key, schedule, repository) stayed as they were.",
        "de": "Sicherung {0} zurückgespielt. Der Stand davor liegt als Sicherung {1} bereit (mit „behalten“). Die "
              "Sicherungseinstellungen dieses Servers (Schlüssel, Zeitplan, Repository) sind geblieben.",
    },
    "backup_restored_key_mismatch": {
        "en": "Backup {0} restored, but VH_DATA_KEY does not fit it: put the data key of the installation the "
              "backup comes from into .env and restart. The state before is backup {1}.",
        "de": "Sicherung {0} zurückgespielt, aber VH_DATA_KEY passt nicht dazu: den Datenschlüssel der "
              "Installation, von der die Sicherung stammt, in die .env eintragen und neu starten. Der Stand davor "
              "ist Sicherung {1}.",
    },
    "backup_restore_failed": {
        "en": "The restore failed half-way; the files were put back. If members or settings look wrong, restore "
              "the backup of the state before: {0}.",
        "de": "Das Zurückspielen ist mittendrin gescheitert; die Dateien sind wieder an ihrem Platz. Sehen "
              "Mitglieder oder Einstellungen falsch aus, die Sicherung des Stands davor zurückspielen: {0}.",
    },
    "backup_dir_missing": {
        "en": "The backup folder {0} (VH_BACKUP_DIR) does not exist. Is the NAS mounted? Nothing was written.",
        "de": "Der Sicherungsordner {0} (VH_BACKUP_DIR) existiert nicht. Ist das NAS eingebunden? Es wurde nichts "
              "geschrieben.",
    },
    "backup_no_room": {
        "en": "There is not enough free disk space to unpack this backup.",
        "de": "Es ist nicht genug Platz auf dem Datenträger frei, um diese Sicherung auszupacken.",
    },
    "backup_understood": {
        "en": "Unencrypted downloads need the confirmation that the file will be kept safe.",
        "de": "Unverschlüsselte Downloads brauchen die Bestätigung, dass die Datei sicher aufbewahrt wird.",
    },
    "backup_download_ready": {
        "en": "The download is ready.",
        "de": "Der Download ist bereit.",
    },
    "files_desktop": {
        "en": "The app on one computer has no such switch: there the files are always encrypted.",
        "de": "Die App auf einem Rechner hat diesen Schalter nicht: Dort sind die Dateien immer verschlüsselt.",
    },
    "docexport_ready": {
        "en": "The documents are ready ({0} files).",
        "de": "Die Unterlagen sind bereit ({0} Dateien).",
    },
    "docexport_unreadable": {
        "en": "{0} files are in the zip, but {1} could not be read (missing, damaged, or VH_DATA_KEY does not fit). "
              "README.txt in the zip names them.",
        "de": "{0} Dateien sind in der ZIP-Datei, aber {1} ließen sich nicht lesen (fehlen, sind beschädigt oder "
              "VH_DATA_KEY passt nicht). README.txt in der ZIP-Datei nennt sie.",
    },
    "docexport_no_room": {
        "en": "There is not enough free disk space for a zip with all documents.",
        "de": "Für eine ZIP-Datei mit allen Unterlagen ist nicht genug Platz auf dem Datenträger frei.",
    },
    "docexport_columns": {
        "en": "File|Stored on|Bytes|SHA-256",
        "de": "Datei|Gespeichert am|Bytes|SHA-256",
    },
    "docexport_readme": {
        "en": "All documents of the club from Vereinsheim, in a folder per year and kind. index.csv lists them.\r\n"
              "These files are NOT encrypted: they hold bank details, signatures and personal data. Keep them safe "
              "and delete them when they are no longer needed. What is deleted in Vereinsheim later stays in this "
              "copy.\r\n",
        "de": "Alle Unterlagen des Vereins aus Vereinsheim, in einem Ordner je Jahr und Art. index.csv listet sie "
              "auf.\r\nDiese Dateien sind NICHT verschlüsselt: Sie enthalten Bankdaten, Unterschriften und "
              "persönliche Daten. Sicher aufbewahren und löschen, wenn sie nicht mehr gebraucht werden. Was in "
              "Vereinsheim später gelöscht wird, bleibt in dieser Kopie.\r\n",
    },
    "docexport_readme_unreadable": {
        "en": "These files are missing here because they could not be read:",
        "de": "Diese Dateien fehlen hier, weil sie sich nicht lesen ließen:",
    },
    "repo_url_password": {
        "en": "Please no password in the address: enter the access token in its own field (stored encrypted).",
        "de": "Bitte kein Passwort in der Adresse: das Zugriffstoken in sein eigenes Feld eintragen (wird "
              "verschlüsselt gespeichert).",
    },
    "repo_foreign_head": {
        "en": "The branch in the repository holds a push not made from here (commit {0}). Pushing would replace it; "
              "check the repository, then push with “replace the branch”.",
        "de": "Der Zweig im Repository enthält eine Übertragung, die nicht von hier stammt (Commit {0}). Übertragen "
              "würde sie ersetzen; das Repository prüfen, dann mit „Zweig ersetzen“ übertragen.",
    },
    "repo_shrinks": {
        "en": "There are far fewer backups than at the last push ({0}); pushing would remove the others from the "
              "repository. Check the folder, then push with “replace the branch”.",
        "de": "Es gibt viel weniger Sicherungen als bei der letzten Übertragung ({0}); Übertragen würde die anderen "
              "aus dem Repository entfernen. Den Ordner prüfen, dann mit „Zweig ersetzen“ übertragen.",
    },
    "backup_confirm": {
        "en": "To restore, enter the day the backup was made.",
        "de": "Zum Zurückspielen den Tag eingeben, an dem die Sicherung erstellt wurde.",
    },
    "weak_backup_key": {
        "en": "The backup key needs at least {0} characters.",
        "de": "Der Sicherungsschlüssel braucht mindestens {0} Zeichen.",
    },
    "repo_not_set": {
        "en": "No Git repository is set for the backups.",
        "de": "Für die Sicherungen ist kein Git-Repository eingetragen.",
    },
    "repo_no_ssh_key": {
        "en": "Make a deploy key first and add it to the repository.",
        "de": "Erst einen Deploy-Schlüssel erstellen und im Repository eintragen.",
    },
    "repo_bad_url": {
        "en": "The repository address must start with https:// or ssh://, or look like git@host:club/backup.git.",
        "de": "Die Repository-Adresse muss mit https:// oder ssh:// beginnen oder so aussehen: "
              "git@host:verein/sicherung.git.",
    },
    "repo_failed": {
        "en": "The repository could not be reached or refused the push: {0}",
        "de": "Das Repository war nicht erreichbar oder hat die Übertragung abgelehnt: {0}",
    },
    "repo_pushed": {
        "en": "{0} backups are in the repository.",
        "de": "{0} Sicherungen liegen im Repository.",
    },
    "repo_nothing": {
        "en": "There is no backup in the folder to push yet.",
        "de": "Im Ordner liegt noch keine Sicherung zum Übertragen.",
    },
    "repo_reached": {
        "en": "Repository reached; the branch “{0}” exists.",
        "de": "Repository erreicht; der Zweig „{0}“ existiert.",
    },
    "repo_reached_new": {
        "en": "Repository reached; the branch “{0}” is created at the first push (that also shows whether the key may "
              "write).",
        "de": "Repository erreicht; der Zweig „{0}“ entsteht bei der ersten Übertragung (dabei zeigt sich auch, ob "
              "der Schlüssel schreiben darf).",
    },
    "backup_export_readme": {
        "en": "Data of Vereinsheim, one CSV file per table (UTF-8). Columns ending in _id refer to the column id of "
              "another table (member_id to member.csv, and so on). Money is in cents, dates are yyyy-mm-dd, times "
              "UTC. The files of the club (SEPA files, documents) are not in it; they have their own download. This "
              "file is not encrypted: it holds addresses and bank data. Keep it safe and delete it when it is no "
              "longer needed.\r\n",
        "de": "Daten aus Vereinsheim, eine CSV-Datei je Tabelle (UTF-8). Spalten auf _id verweisen auf die Spalte id "
              "einer anderen Tabelle (member_id auf member.csv usw.). Geldbeträge in Cent, Daten als jjjj-mm-tt, "
              "Zeiten in UTC. Die Dateien des Vereins (SEPA-Dateien, Unterlagen) sind nicht enthalten; für sie "
              "gibt es einen eigenen Download. Diese Datei ist nicht verschlüsselt: Sie enthält Anschriften und "
              "Bankdaten. Sicher aufbewahren und löschen, wenn sie nicht mehr gebraucht wird.\r\n",
    },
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
MESSAGES.update(REPORT_MESSAGES)  # the texts of the module "exports"
for _code in PAY_MESSAGES:
    if _code in MESSAGES:
        raise RuntimeError(f"duplicate message {_code}")
MESSAGES.update(PAY_MESSAGES)  # currencies, payment methods and payment requests


def _merge_module_texts() -> None:
    """Texts of modules kept beside their code (one place per module, fewer clashes between branches)."""
    from .assembly.messages import MESSAGES as assembly
    from .attendance.messages import MESSAGES as attendance
    from .badges.messages import MESSAGES as badges
    from .coachpay.messages import MESSAGES as coachpay
    from .competitions.messages import MESSAGES as competitions
    from .docslink.messages import MESSAGES as docslink
    from .donations.messages import MESSAGES as donations
    from .facilities.messages import MESSAGES as facilities
    from .guides.messages import MESSAGES as guides
    from .homepage.messages import MESSAGES as homepage
    from .honours.messages import MESSAGES as honours
    from .memberarea.messages import MESSAGES as memberarea
    from .payments.messages import MESSAGES as payments
    from .pettycash.messages import MESSAGES as pettycash
    from .privacy.messages import MESSAGES as privacy
    from .qualifications.messages import MESSAGES as qualifications
    from .shared.messages import MESSAGES as shared
    from .training.messages import MESSAGES as training
    from .vpn.messages import MESSAGES as vpn
    from .workhours.messages import MESSAGES as workhours

    for code, texts in [*homepage.items(), *attendance.items(), *pettycash.items(), *payments.items(),
                        *coachpay.items(), *competitions.items(), *training.items(), *privacy.items(),
                        *donations.items(), *workhours.items(), *honours.items(),
                        *assembly.items(), *facilities.items(), *qualifications.items(),
                        *guides.items(), *memberarea.items(), *badges.items(), *docslink.items(),
                        *shared.items(), *vpn.items()]:
        if code in MESSAGES:
            raise RuntimeError(f"duplicate message {code}")
        MESSAGES[code] = texts


_merge_module_texts()
for _code, _texts in OWN_MESSAGES.items():
    if _code in MESSAGES:
        raise RuntimeError(f"duplicate message {_code}")
    MESSAGES[_code] = _texts
for _code, _informal in INFORMAL.items():
    MESSAGES[_code] = {**MESSAGES[_code], "de@du": _informal}  # (a copy: the module's own table stays as it is)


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
    if kind == "value_error" and "control characters" in str(error.get("msg", "")):
        return message("val_one_line", lang)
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


def template(code: str, lang: str, form: str | None = None) -> str:
    """The text of `code` in `lang` before its arguments go in: the informal variant ("de@du") when the address form
    (`form`, else the one of the work in progress) is "du" and the text has one."""
    texts = MESSAGES.get(code)
    if texts is None:
        return code
    if (form or ADDRESS.get()) == "du" and (informal := texts.get(f"{lang}@du")):
        return informal
    return texts.get(lang) or texts[DEFAULT]


def message(code: str, lang: str, *args: Any, form: str | None = None) -> str:
    text = template(code, lang, form)
    if code not in MESSAGES:
        return code
    return text.format(*(_shown(a, lang) for a in args)) if args else text


# Texts members, parents and coaches read (e-mails, PDFs for them, their pages): codes and code prefixes. Each has both
# address forms or is neutral (tests/test_owntexts.py); texts for the board are not listed.
MEMBER_FACING_PREFIXES = ("doc_", "pr_", "prenotice", "receipt_", "qrb_", "cp_mail_", "cp_pdf_", "cp_coach_",
                          "mail_footer_", "mail_unsubscribe", "own_", "terms_", "voucher_", "lh_",
                          "comp_coach_", "tr_", "wh_pdf_", "wh_why_", "asm_mail_", "asm_pdf_", "asm_minutes_",
                          "asm_post_", "asm_when_", "asm_item_", "asm_kind_", "asm_count_", "asm_majority_",
                          "asm_outcome_", "fac_mail_", "fac_lending_mail_", "fac_key_mail_", "fac_pdf_key_",
                          "qual_mail_", "qual_letter_", "ma_mail_", "auto_", "proof_")
MEMBER_FACING_CODES = frozenset({
    "consent_required", "consent_required_member", "consent_outdated", "nothing_answered", "guardian_required",
    "link_invalid", "signature_required", "signer_required", "mandate_required", "payment_consent_required",
    "holder_signature_required", "account_holder_not_signer", "whatsapp_no_phone", "coach_pin_required",
    "coach_pin_wrong", "coach_pin_locked", "att_not_own_group", "att_helper_messages", "att_message_limit",
    "att_too_old", "att_no_duty", "att_board_cancelled", "deleted_person", "method_cash", "comp_not_own_group",
    "wh_signed_already", "wh_unknown_signup", "wh_not_family", "wh_shift_closed", "wh_shift_begun", "wh_cancel_late",
    "wh_report_off", "wh_report_day", "wh_not_lead", "wh_shift_ahead", "wh_year_closed_link", "wh_claim_note",
    "wh_report_many", "wh_not_member",
    # what the coach's part of the halls can answer (facilities/coach.py)
    "fac_not_own_group", "fac_request_window", "fac_too_many_requests", "fac_not_requested", "fac_no_days",
    "fac_bad_days", "fac_too_long", "fac_repeat_needs_end", "fac_bad_times",
    "mail_password_weak",
    # the members' area (memberarea/)
    "ma_sign_in", "ma_nothing_to_see", "ma_bad_login", "ma_link_off", "ma_login_off", "ma_login_taken",
    "ma_login_foreign", "att_absence_off", "att_absence_late", "att_absence_entered",
    # the coach's part of the Sports Badge (badges/coach.py)
    "bdg_not_own_group", "bdg_day_link", "bdg_day_future", "bdg_too_young",
})


def member_facing(code: str) -> bool:
    return code in MEMBER_FACING_CODES or code.startswith(MEMBER_FACING_PREFIXES)
