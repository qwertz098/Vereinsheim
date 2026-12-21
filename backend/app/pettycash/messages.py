"""Server texts of the petty cash module (merged into `app.i18n.MESSAGES`; English base, German complete)."""

MESSAGES: dict[str, dict[str, str]] = {
    # errors
    "pc_box_closed": {"en": "The cash box “{0}” is closed.", "de": "Die Kasse „{0}“ ist geschlossen."},
    "pc_negative": {
        "en": "The balance of “{0}” would go below zero on {1}. Book the income first, or allow a negative balance "
              "for this box.",
        "de": "Der Bestand von „{0}“ würde am {1} unter null fallen. Erst die Einnahme buchen oder für diese Kasse "
              "einen negativen Bestand erlauben.",
    },
    "pc_future": {"en": "The day lies in the future.", "de": "Der Tag liegt in der Zukunft."},
    "pc_before_opening": {
        "en": "The box was opened on {0}; nothing can be booked before.",
        "de": "Die Kasse wurde am {0} eröffnet; davor lässt sich nichts buchen.",
    },
    "pc_before_count": {
        "en": "The cash was counted on {0}; nothing can be booked before that day.",
        "de": "Am {0} wurde die Kasse gezählt; vor diesem Tag lässt sich nichts mehr buchen.",
    },
    "pc_count_before_entry": {
        "en": "The box has entries up to {0}; count on that day or later.",
        "de": "Die Kasse hat Buchungen bis zum {0}; an diesem Tag oder später zählen.",
    },
    "pc_bad_receipt": {
        "en": "The receipt could not be read: a photo (JPEG, PNG, WebP) or a complete PDF file.",
        "de": "Der Beleg ließ sich nicht lesen: ein Foto (JPEG, PNG, WebP) oder eine vollständige PDF-Datei.",
    },
    "pc_receipt_too_large": {"en": "The receipt is too large (at most {0}).",
                             "de": "Der Beleg ist zu groß (höchstens {0})."},
    "pc_box_name_taken": {"en": "There is a cash box “{0}” already.", "de": "Es gibt schon eine Kasse „{0}“."},
    "pc_unknown_account": {"en": "Unknown account {0}.", "de": "Unbekanntes Konto {0}."},
    "pc_unknown_member": {"en": "Unknown member {0}.", "de": "Unbekanntes Mitglied {0}."},
    "pc_unknown_department": {"en": "Unknown department {0}.", "de": "Unbekannter Bereich {0}."},
    "pc_unknown_category": {"en": "Unknown category {0}.", "de": "Unbekannte Kategorie {0}."},
    "pc_opening_fixed": {
        "en": "The box has entries: its opening balance and day stay as they are.",
        "de": "Die Kasse hat Buchungen: Anfangsbestand und Eröffnungstag bleiben, wie sie sind.",
    },
    "pc_close_balance": {
        "en": "Only an empty box can be closed; {0} are left. Move the cash to another box or the bank first.",
        "de": "Nur eine leere Kasse lässt sich schließen; es sind noch {0} darin. Das Geld erst in eine andere Kasse "
              "oder zur Bank bringen.",
    },
    "pc_box_has_entries": {
        "en": "The box has entries or a cash count; close it instead of deleting it.",
        "de": "Die Kasse hat Buchungen oder eine Zählung; schließen statt löschen.",
    },
    "pc_category_name_taken": {"en": "There is a category “{0}” already.",
                               "de": "Es gibt schon eine Kategorie „{0}“."},
    "pc_category_used": {
        "en": "Entries have the category “{0}”; switch it off instead.",
        "de": "Buchungen haben die Kategorie „{0}“; stattdessen ausschalten.",
    },
    "pc_category_off": {"en": "The category “{0}” is switched off.", "de": "Die Kategorie „{0}“ ist ausgeschaltet."},
    "pc_category_kind": {
        "en": "The category “{0}” does not fit this entry (income or expense).",
        "de": "Die Kategorie „{0}“ passt nicht zu dieser Buchung (Einnahme oder Ausgabe).",
    },
    "pc_entry_fixed": {
        "en": "The entry is fixed ({0}). Book a reversal and the right entry instead.",
        "de": "Die Buchung ist festgeschrieben ({0}). Stattdessen stornieren und richtig neu buchen.",
    },
    "pc_fixed_closed": {"en": "the box is closed", "de": "die Kasse ist geschlossen"},
    "pc_fixed_counted": {"en": "the cash was counted after it", "de": "die Kasse wurde danach gezählt"},
    "pc_fixed_reversed": {"en": "it was reversed", "de": "sie wurde storniert"},
    "pc_fixed_locked": {"en": "its days for changes are over", "de": "die Tage für Änderungen sind vorbei"},
    "pc_reverse_reversal": {
        "en": "A reversal is not reversed; book the entry anew.",
        "de": "Ein Storno wird nicht storniert; die Buchung neu erfassen.",
    },
    "pc_already_reversed": {"en": "Entry {0} has been reversed already.", "de": "Buchung {0} ist schon storniert."},
    "pc_reverse_before": {
        "en": "A reversal cannot lie before the entry ({0}).",
        "de": "Ein Storno kann nicht vor der Buchung liegen ({0}).",
    },
    "pc_currency_locked": {
        "en": "The currency stays {0}: the petty cash has entries or cash counts in it. A cash book keeps its amounts.",
        "de": "Die Währung bleibt {0}: Die Handkasse hat Buchungen oder Zählungen in dieser Währung. Ein Kassenbuch "
              "behält seine Beträge.",
    },
    "pc_reverse_difference": {
        "en": "A cash count difference is not reversed: if the count was wrong, count the cash again; the new count "
              "books the difference to it.",
        "de": "Eine Kassendifferenz wird nicht storniert: War die Zählung falsch, die Kasse noch einmal zählen; die "
              "neue Zählung bucht die Differenz dazu.",
    },
    "pc_reverse_other_box": {
        "en": "This transfer was also booked in a box you do not keep; the board or the treasurer reverses it.",
        "de": "Dieser Übertrag ist auch in einer Kasse gebucht, die du nicht führst; Vorstand oder Kasse stornieren "
              "ihn.",
    },
    "pc_receipt_kept": {
        "en": "A receipt stays with its entry: it is replaced only on the day of booking and never removed. For a "
              "wrong entry, book a reversal.",
        "de": "Ein Beleg bleibt bei seiner Buchung: Ersetzen geht nur am Tag des Buchens, entfernen nie. Eine falsche "
              "Buchung stornieren.",
    },
    "pc_receipt_encrypted": {
        "en": "The PDF is protected by a password; upload it without one (or a photo of the receipt).",
        "de": "Das PDF ist mit einem Passwort geschützt; bitte ohne Passwort hochladen (oder ein Foto des Belegs).",
    },
    "pc_receipt_pages": {
        "en": "A receipt has at most {0} pages.",
        "de": "Ein Beleg hat höchstens {0} Seiten.",
    },
    "pc_receipt_active": {
        "en": "The PDF contains scripts, actions or attached files and is not taken as a receipt. Print it to a new "
              "PDF or take a photo.",
        "de": "Das PDF enthält Skripte, Aktionen oder angehängte Dateien und wird nicht als Beleg angenommen. Als "
              "neues PDF drucken oder ein Foto machen.",
    },
    "pc_receipt_heic": {
        "en": "Photos in HEIC format cannot be read; choose JPEG in the camera settings or take a screenshot.",
        "de": "Fotos im HEIC-Format lassen sich nicht lesen; in den Kameraeinstellungen JPEG wählen oder ein "
              "Bildschirmfoto machen.",
    },
    "pc_receipt_pixels": {
        "en": "The photo of the receipt has too many pixels; take it with a lower resolution.",
        "de": "Das Foto des Belegs hat zu viele Bildpunkte; mit geringerer Auflösung aufnehmen.",
    },
    "pc_keeper_cannot_book": {
        "en": "The account “{0}” cannot book: give it the role Petty cash (or treasurer) first, or name a member "
              "without an account.",
        "de": "Das Konto „{0}“ kann nicht buchen: Erst die Rolle Handkasse (oder Kasse) geben oder ein Mitglied ohne "
              "Konto nennen.",
    },
    "pc_file_gone": {
        "en": "The file is no longer there (it is kept one hour and fetched once). Make it again.",
        "de": "Die Datei gibt es nicht mehr (sie bleibt eine Stunde und wird einmal abgeholt). Bitte neu erstellen.",
    },
    "pc_file_not_ready": {"en": "The file is still being made.", "de": "Die Datei wird noch erstellt."},
    "pc_transfer_same": {"en": "Choose two different boxes.", "de": "Zwei verschiedene Kassen wählen."},
    # texts of entries the app books itself (stored in the language of who booked)
    "pc_text_reversal": {"en": "Reversal of no. {0}: {1}", "de": "Storno von Nr. {0}: {1}"},
    "pc_text_transfer_to": {"en": "Transfer to {0}", "de": "Übertrag an {0}"},
    "pc_text_transfer_from": {"en": "Transfer from {0}", "de": "Übertrag von {0}"},
    "pc_text_difference": {
        "en": "Cash count difference (counted {0}, book {1})",
        "de": "Kassendifferenz (gezählt {0}, laut Buch {1})",
    },
    # reports
    "pc_group_transfer": {"en": "Transfers between boxes", "de": "Überträge zwischen Kassen"},
    "pc_group_bank": {"en": "Bank account", "de": "Bankkonto"},
    "pc_group_difference": {"en": "Cash count differences", "de": "Kassendifferenzen"},
    "pc_group_none": {"en": "No category", "de": "Ohne Kategorie"},
    "pc_kind_booking": {"en": "Entry", "de": "Buchung"},
    "pc_kind_bank": {"en": "Bank", "de": "Bank"},
    "pc_kind_transfer": {"en": "Transfer", "de": "Übertrag"},
    "pc_kind_difference": {"en": "Cash count difference", "de": "Kassendifferenz"},
    "pc_kind_reversal": {"en": "Reversal", "de": "Storno"},
    "pc_col_box": {"en": "Cash box", "de": "Kasse"},
    "pc_col_number": {"en": "No.", "de": "Nr."},
    "pc_col_day": {"en": "Date", "de": "Datum"},
    "pc_col_kind": {"en": "Kind", "de": "Art"},
    "pc_col_text": {"en": "Text", "de": "Text"},
    "pc_col_category": {"en": "Category", "de": "Kategorie"},
    "pc_col_income": {"en": "Income", "de": "Einnahme"},
    "pc_col_expense": {"en": "Expense", "de": "Ausgabe"},
    "pc_col_balance": {"en": "Balance", "de": "Bestand"},
    "pc_col_receipt": {"en": "Receipt", "de": "Beleg"},
    "pc_col_reverses": {"en": "Reverses no.", "de": "Storno von Nr."},
    "pc_col_booked_by": {"en": "Booked by", "de": "Gebucht von"},
    "pc_col_booked_at": {"en": "Booked at", "de": "Gebucht am"},
    "pc_file_cashbook": {"en": "cash-book", "de": "kassenbuch"},
    "pc_file_receipts": {"en": "receipts", "de": "belege"},
    "pc_pdf_title": {"en": "Cash book {0}: {1}", "de": "Kassenbuch {0}: {1}"},
    "pc_pdf_footer": {"en": "{0} · Cash book {1} · printed on {2}", "de": "{0} · Kassenbuch {1} · gedruckt am {2}"},
    "pc_pdf_box": {"en": "Cash box", "de": "Kasse"},
    "pc_pdf_department": {"en": "Department", "de": "Bereich"},
    "pc_pdf_keepers": {"en": "Kept by", "de": "Geführt von"},
    "pc_pdf_period": {"en": "Period", "de": "Zeitraum"},
    "pc_pdf_currency": {"en": "Currency", "de": "Währung"},
    "pc_pdf_closed": {"en": "Closed on", "de": "Geschlossen am"},
    "pc_pdf_brought_forward": {"en": "Balance brought forward", "de": "Übertrag (Anfangsbestand)"},
    "pc_pdf_carried_forward": {"en": "Balance carried forward", "de": "Endbestand"},
    "pc_pdf_total": {"en": "Total", "de": "Summe"},
    "pc_pdf_reverses": {"en": "reverses no. {0}", "de": "Storno von Nr. {0}"},
    "pc_pdf_reversed_by": {"en": "reversed by no. {0}", "de": "storniert durch Nr. {0}"},
    "pc_pdf_receipt": {"en": "receipt: {0}", "de": "Beleg: {0}"},
    "pc_pdf_no_receipt": {"en": "no receipt", "de": "kein Beleg"},
    "pc_pdf_entries": {"en": "Entries", "de": "Buchungen"},
    "pc_pdf_changed": {"en": "changed {0}×", "de": "{0}× geändert"},
    "pc_pdf_counts": {"en": "Cash counts", "de": "Kassenzählungen"},
    "pc_pdf_count_line": {
        "en": "counted {0}, book {1}, difference {2} ({3})",
        "de": "gezählt {0}, laut Buch {1}, Differenz {2} ({3})",
    },
    "pc_pdf_retention_head": {"en": "Keeping", "de": "Aufbewahrung"},
    "pc_pdf_retention": {
        "en": "Cash books are kept 10 years, receipts 8 years from the end of the year (German law since 2025, § 147 "
              "AO). Check with your tax adviser; this is no legal advice.",
        "de": "Kassenbücher werden 10 Jahre, Belege 8 Jahre ab dem Ende des Jahres aufbewahrt (seit 2025, § 147 AO). "
              "Bitte mit der Steuerberatung klären; keine Rechtsberatung.",
    },
}
