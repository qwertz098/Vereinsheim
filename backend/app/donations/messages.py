"""Server texts of the donations module (merged into `app.i18n.MESSAGES`; English base, German complete), and the
wording of the official German receipts (`FORM`, German only: they are German tax forms, not texts of the app)."""

MESSAGES: dict[str, dict[str, str]] = {
    # errors
    "don_settings_incomplete": {
        "en": "Receipts need the club's tax data first (Donations › Settings): {0}.",
        "de": "Für Zuwendungsbestätigungen fehlen noch Angaben des Vereins (Spenden › Einstellungen): {0}.",
    },
    "don_field_issuer_name": {"en": "name of the club", "de": "Name des Vereins"},
    "don_field_issuer_address": {"en": "address of the club", "de": "Anschrift des Vereins"},
    "don_field_tax_office": {"en": "tax office", "de": "Finanzamt"},
    "don_field_tax_number": {"en": "tax number", "de": "Steuernummer"},
    "don_field_notice_date": {"en": "date of the notice", "de": "Datum des Bescheids"},
    "don_field_notice_period": {"en": "assessment period of the exemption notice",
                                "de": "Veranlagungszeitraum des Freistellungsbescheids"},
    "don_field_purposes": {"en": "purposes promoted", "de": "geförderte Zwecke"},
    "don_field_purposes_60a": {"en": "purposes promoted, for the sentence on the § 60a AO notice",
                               "de": "geförderte Zwecke für den Satz zum Bescheid nach § 60a AO"},
    "don_notice_expired": {
        "en": "The notice of {0} allows receipts only until {1} (§ 63 Abs. 5 AO). Enter the newer notice of the tax "
              "office in the settings, or ask the tax office for one.",
        "de": "Mit dem Bescheid vom {0} dürfen Zuwendungsbestätigungen nur bis zum {1} ausgestellt werden "
              "(§ 63 Abs. 5 AO). Den neueren Bescheid des Finanzamts in den Einstellungen eintragen oder beim "
              "Finanzamt beantragen.",
    },
    "don_notice_future": {"en": "The notice cannot be dated in the future.",
                          "de": "Der Bescheid kann nicht in der Zukunft datiert sein."},
    "don_notified_future": {"en": "The day the tax office was told cannot lie in the future.",
                            "de": "Der Tag der Anzeige beim Finanzamt kann nicht in der Zukunft liegen."},
    "don_currency": {
        "en": "German donation receipts are made out in euros; the club's currency is {0}. Donations can still be "
              "recorded.",
        "de": "Deutsche Zuwendungsbestätigungen lauten auf Euro; die Währung des Vereins ist {0}. Spenden lassen sich "
              "trotzdem erfassen.",
    },
    "don_currency_locked": {
        "en": "Donations are recorded in {0}; the currency is not changed any more.",
        "de": "Es sind Spenden in {0} erfasst; die Währung wird nicht mehr geändert.",
    },
    "don_certified": {
        "en": "Receipt {0} certifies this donation; cancel the receipt first.",
        "de": "Die Bestätigung {0} bescheinigt diese Spende; erst die Bestätigung stornieren.",
    },
    "don_nothing_open": {
        "en": "There is no donation of money without a receipt for this donor in {0}.",
        "de": "Für diesen Spender gibt es {0} keine Geldzuwendung ohne Bestätigung.",
    },
    "don_issue_future": {"en": "A receipt cannot be dated in the future.",
                         "de": "Eine Bestätigung kann nicht in der Zukunft datiert sein."},
    "don_issue_before_notice": {
        "en": "A receipt cannot be dated before the notice it cites ({0}).",
        "de": "Eine Bestätigung kann nicht vor dem Bescheid ({0}) datiert sein, auf den sie sich beruft.",
    },
    "don_issue_before_donation": {
        "en": "A receipt cannot be dated before the donation ({0}).",
        "de": "Eine Bestätigung kann nicht vor der Zuwendung ({0}) datiert sein.",
    },
    "don_future": {"en": "The day of the donation lies in the future.",
                   "de": "Der Tag der Zuwendung liegt in der Zukunft."},
    "don_in_kind_fields": {
        "en": "A donation in kind needs an exact description (age, condition, purchase price) and its origin.",
        "de": "Eine Sachzuwendung braucht eine genaue Bezeichnung (Alter, Zustand, Kaufpreis) und ihre Herkunft.",
    },
    "don_expense_fields": {
        "en": "An expense waiver needs the basis of the claim (statute or contract), when it was granted and when "
              "it fell due.",
        "de": "Ein Aufwandsverzicht braucht die Grundlage des Anspruchs (Satzung oder Vertrag), wann er eingeräumt "
              "wurde und wann er fällig war.",
    },
    "don_claim_after_due": {
        "en": "The claim must have been granted before the expense arose (granted {0}, due {1}).",
        "de": "Der Anspruch muss eingeräumt sein, bevor die Aufwendungen entstanden (eingeräumt {0}, fällig {1}).",
    },
    "don_claim_conditional": {
        "en": "Confirm that the claim was granted in earnest and not on condition of the waiver (§ 10b Abs. 3 "
              "EStG).",
        "de": "Bestätigen, dass der Anspruch ernsthaft und nicht unter der Bedingung des Verzichts eingeräumt wurde "
              "(§ 10b Abs. 3 EStG).",
    },
    "don_claim_unable": {
        "en": "Confirm that the club could have paid the claim when it was granted and when it was waived.",
        "de": "Bestätigen, dass der Verein den Anspruch bei der Einräumung und beim Verzicht hätte zahlen können.",
    },
    "don_waiver_late": {
        "en": "The waiver must follow soon after the claim fell due: by {0} (three months; one year for a regular "
              "activity).",
        "de": "Der Verzicht muss zeitnah nach der Fälligkeit erklärt werden: bis zum {0} (drei Monate; bei "
              "regelmäßiger Tätigkeit ein Jahr).",
    },
    "don_waiver_before_due": {
        "en": "A claim can only be waived once it has arisen (due {0}).",
        "de": "Auf einen Anspruch lässt sich erst verzichten, wenn er entstanden ist (fällig {0}).",
    },
    "don_fee_payment": {
        "en": "This booking belongs to a membership fee (matched by its reference). Membership fees of a sports club "
              "are no donations (§ 10b Abs. 1 Satz 8 EStG); book it as a fee payment.",
        "de": "Diese Buchung gehört zu einem Mitgliedsbeitrag (über die Referenz zugeordnet). Mitgliedsbeiträge eines "
              "Sportvereins sind keine Spenden (§ 10b Abs. 1 Satz 8 EStG); als Beitragszahlung buchen.",
    },
    "don_maybe_fee": {
        "en": "This booking may be a membership fee (amount and name or text fit a fee). Membership fees of a sports "
              "club are no donations; confirm that it is a voluntary donation.",
        "de": "Diese Buchung könnte ein Mitgliedsbeitrag sein (Betrag und Name oder Text passen). Mitgliedsbeiträge "
              "eines Sportvereins sind keine Spenden; bestätigen, dass es eine freiwillige Spende ist.",
    },
    "don_row_not_bookable": {
        "en": "Only incoming transfers in the club's currency that are not booked yet can become a donation.",
        "de": "Nur eingegangene Überweisungen in der Vereinswährung, die noch nicht gebucht sind, lassen sich als "
              "Spende buchen.",
    },
    "don_booked_before": {"en": "This bank booking is already booked as a donation.",
                          "de": "Diese Bankbuchung ist schon als Spende gebucht."},
    "don_donor_needed": {"en": "Choose a donor: a member or an external donor.",
                         "de": "Einen Spender wählen: ein Mitglied oder einen externen Spender."},
    "don_donor_has_donations": {
        "en": "The donor has donations or receipts; they are kept as records.",
        "de": "Der Spender hat Spenden oder Bestätigungen; sie werden als Unterlagen aufbewahrt.",
    },
    "don_donor_is_member": {
        "en": "Name and address of a member are changed in the member list.",
        "de": "Name und Anschrift eines Mitglieds werden in der Mitgliederliste geändert.",
    },
    "don_donor_address": {
        "en": "A receipt needs the donor's name and address; complete them first.",
        "de": "Eine Bestätigung braucht Name und Anschrift des Spenders; erst ergänzen.",
    },
    "don_receipt_cancelled": {"en": "The receipt was cancelled.", "de": "Die Bestätigung wurde storniert."},
    "don_receipt_gone": {
        "en": "The receipt's file was removed after its retention period.",
        "de": "Die Datei der Bestätigung wurde nach Ablauf der Aufbewahrung entfernt.",
    },
    "don_machine_needs_signature": {
        "en": "Receipts made by machine need the date the tax office was told and the signature drawn once "
              "(R 10b.1 Abs. 4 EStR).",
        "de": "Maschinell erstellte Bestätigungen brauchen das Datum der Anzeige beim Finanzamt und die einmal "
              "gezeichnete Unterschrift (R 10b.1 Abs. 4 EStR).",
    },
    "don_page_full": {
        "en": "The receipt does not fit on one A4 page, the most an official receipt may take. Shorten the purposes "
              "in the settings, the description of the donation in kind or the address.",
        "de": "Die Bestätigung passt nicht auf eine DIN-A4-Seite, mehr darf eine amtliche Bestätigung nicht haben. Die "
              "Zwecke in den Einstellungen, die Bezeichnung der Sachzuwendung oder die Anschrift kürzen.",
    },
    # file names and other texts of the server
    "don_file_receipt": {"en": "donation-receipt", "de": "Zuwendungsbestaetigung"},
    "don_file_duplicate": {"en": "donation-receipt-duplicate", "de": "Zuwendungsbestaetigung-Duplikat"},
    "don_anonymised": {"en": "(anonymised)", "de": "(anonymisiert)"},
}


# The wording of the official samples (BMF-Schreiben vom 7. November 2013, IV C 4 - S 2223/07/0018 :005, BStBl I
# 2013 S. 1333; Anlage 3 Geldzuwendung, Anlage 4 Sachzuwendung, Anlage 14 Sammelbestätigung, each "an eine der in
# § 5 Abs. 1 Nr. 9 KStG bezeichneten Körperschaften"). Wording and order are binding ("Umformulierungen sind
# unzulässig"); only the passages that apply are printed (allowed by the letter), the hints in parentheses of the
# samples ("Angabe des begünstigten Zwecks") are replaced by the club's data. Kept apart from MESSAGES on purpose:
# German only, never translated.
FORM: dict[str, str] = {
    "title_money": "Bestätigung über Geldzuwendungen/Mitgliedsbeitrag",
    "title_in_kind": "Bestätigung über Sachzuwendungen",
    "title_collective": "Sammelbestätigung über Geldzuwendungen/Mitgliedsbeiträge",
    "subtitle": "im Sinne des § 10b des Einkommensteuergesetzes an eine der in § 5 Abs. 1 Nr. 9 des "
                "Körperschaftsteuergesetzes bezeichneten Körperschaften, Personenvereinigungen oder Vermögensmassen",
    "number": "Nr. {0}",
    "duplicate": "DUPLIKAT der Bestätigung Nr. {0} vom {1}, ausgestellt am {2}",
    "issuer": "Aussteller: {0}",
    "donor": "Name und Anschrift des Zuwendenden:",
    "amount": "Betrag der Zuwendung",
    "value": "Wert der Zuwendung",
    "total": "Gesamtbetrag der Zuwendung",
    "figures": "- in Ziffern -",
    "letters": "- in Buchstaben -",
    "day": "Tag der Zuwendung:",
    "period": "Zeitraum der Sammelbestätigung:",
    "waiver": "Es handelt sich um den Verzicht auf Erstattung von Aufwendungen",
    "yes_no": "Ja {0}   Nein {1}",
    "ticked": "[X]",
    "unticked": "[ ]",
    "in_kind_description": "Genaue Bezeichnung der Sachzuwendung mit Alter, Zustand, Kaufpreis usw.",
    "origin_business": "Die Sachzuwendung stammt nach den Angaben des Zuwendenden aus dem Betriebsvermögen. Die "
                       "Zuwendung wurde nach dem Wert der Entnahme (ggf. mit dem niedrigeren gemeinen Wert) und nach "
                       "der Umsatzsteuer, die auf die Entnahme entfällt, bewertet.",
    "origin_private": "Die Sachzuwendung stammt nach den Angaben des Zuwendenden aus dem Privatvermögen.",
    "origin_unknown": "Der Zuwendende hat trotz Aufforderung keine Angaben zur Herkunft der Sachzuwendung gemacht.",
    "valuation_documents": "Geeignete Unterlagen, die zur Wertermittlung gedient haben, z. B. Rechnung, Gutachten, "
                           "liegen vor.",
    "exemption": "Wir sind wegen Förderung {purposes} nach dem Freistellungsbescheid bzw. nach der Anlage zum "
                 "Körperschaftsteuerbescheid des Finanzamtes {office}, StNr. {number}, vom {date} für den letzten "
                 "Veranlagungszeitraum {period} nach § 5 Abs. 1 Nr. 9 des Körperschaftsteuergesetzes von der "
                 "Körperschaftsteuer und nach § 3 Nr. 6 des Gewerbesteuergesetzes von der Gewerbesteuer befreit.",
    "60a": "Die Einhaltung der satzungsmäßigen Voraussetzungen nach den §§ 51, 59, 60 und 61 AO wurde vom Finanzamt "
           "{office}, StNr. {number}, mit Bescheid vom {date} nach § 60a AO gesondert festgestellt. Wir fördern nach "
           "unserer Satzung {purposes_60a}.",
    "used_for": "Es wird bestätigt, dass die Zuwendung nur zur Förderung {purposes} verwendet wird.",
    "fees_head": "Nur für steuerbegünstigte Einrichtungen, bei denen die Mitgliedsbeiträge steuerlich nicht abziehbar "
                 "sind:",
    "fees": "Es wird bestätigt, dass es sich nicht um einen Mitgliedsbeitrag handelt, dessen Abzug nach "
                   "§ 10b Abs. 1 des Einkommensteuergesetzes ausgeschlossen ist.",
    "waiver_annex": "Ob es sich um den Verzicht auf Erstattung von Aufwendungen handelt, ist der Anlage zur "
                    "Sammelbestätigung zu entnehmen.",
    "no_other": "Es wird bestätigt, dass über die in der Gesamtsumme enthaltenen Zuwendungen keine weiteren "
                "Bestätigungen, weder formelle Zuwendungsbestätigungen noch Beitragsquittungen oder Ähnliches "
                "ausgestellt wurden und werden.",
    "signature": "(Ort, Datum und Unterschrift des Zuwendungsempfängers)",
    "machine": "Diese Zuwendungsbestätigung wurde maschinell erstellt; die Nutzung des Verfahrens wurde dem "
               "Finanzamt {office} am {date} angezeigt (R 10b.1 Abs. 4 EStR). Sie ist ohne eigenhändige Unterschrift "
               "gültig.",
    "hint": "Hinweis:",
    "hint_liability": "Wer vorsätzlich oder grob fahrlässig eine unrichtige Zuwendungsbestätigung erstellt oder "
                      "veranlasst, dass Zuwendungen nicht zu den in der Zuwendungsbestätigung angegebenen "
                      "steuerbegünstigten Zwecken verwendet werden, haftet für die entgangene Steuer (§ 10b Abs. 4 "
                      "EStG, § 9 Abs. 3 KStG, § 9 Nr. 5 GewStG).",
    "hint_age": "Diese Bestätigung wird nicht als Nachweis für die steuerliche Berücksichtigung der Zuwendung "
                "anerkannt, wenn das Datum des Freistellungsbescheides länger als 5 Jahre bzw. das Datum der "
                "Feststellung der Einhaltung der satzungsmäßigen Voraussetzungen nach § 60a Abs. 1 AO länger als "
                "3 Jahre seit Ausstellung des Bescheides zurückliegt (§ 63 Abs. 5 AO).",
    "annex_title": "Anlage zur Sammelbestätigung",
    "annex_head": "Sammelbestätigung Nr. {0} für {1}",
    "col_day": "Datum der Zuwendung",
    "col_kind": "Art der Zuwendung (Geldzuwendung/Mitgliedsbeitrag)",
    "col_waiver": "Verzicht auf die Erstattung von Aufwendungen (ja/nein)",
    "col_amount": "Betrag",
    "kind_money": "Geldzuwendung",
    "yes": "ja",
    "no": "nein",
    "sum": "Gesamtsumme",
    "footer": "{0} · Zuwendungsbestätigung Nr. {1}",
}
