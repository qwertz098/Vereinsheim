"""Server texts of the payment status (errors, receipts, reminders, the open items export), merged into
`i18n.MESSAGES`; the same rules apply (English base, German complete)."""

MESSAGES: dict[str, dict[str, str]] = {
    # --- errors ---
    "run_has_payments": {
        "en": "Payments have been booked on this run's claims (or they were carried into a later run). Undo those "
              "first; a run whose money came in cannot be cancelled.",
        "de": "Auf die Forderungen dieses Laufs sind Zahlungen gebucht (oder sie wurden in einen späteren Lauf "
              "übernommen). Bitte erst diese rückgängig machen; ein Lauf, dessen Geld eingegangen ist, lässt sich "
              "nicht stornieren.",
    },
    "claims_not_pending": {
        "en": "A run has already charged this claim.", "de": "Diese Forderung hat schon ein Lauf abgerechnet.",
    },
    "claim_without_payer": {
        "en": "This claim has no payer (any more).", "de": "Diese Forderung hat (keinen) Zahler (mehr).",
    },
    "payment_booked_before": {
        "en": "This bank booking has been booked already.", "de": "Diese Buchung der Bank ist schon gebucht.",
    },
    "payment_date_future": {
        "en": "The day of a payment cannot lie in the future.", "de": "Der Tag einer Zahlung kann nicht in der "
                                                                     "Zukunft liegen.",
    },
    "payment_negative_way": {
        "en": "Only a correction can lower what was received; to pay money back, record a refund.",
        "de": "Nur eine Korrektur kann den Eingang mindern; für zurückgezahltes Geld bitte eine Erstattung "
              "erfassen.",
    },
    "payment_not_debit": {
        "en": "This claim was not collected by SEPA direct debit.",
        "de": "Diese Forderung wurde nicht per SEPA-Lastschrift eingezogen.",
    },
    "payment_nothing_open": {
        "en": "Nothing is owed on this claim.", "de": "Auf diese Forderung ist nichts offen.",
    },
    "payment_already_returned": {
        "en": "This debit has been returned already.", "de": "Diese Lastschrift ist schon zurückgegangen.",
    },
    "payment_entry_carry": {
        "en": "A carry-over goes away only when the later run is cancelled.",
        "de": "Eine Übernahme verschwindet nur, wenn der spätere Lauf storniert wird.",
    },
    "payment_entry_assumed": {
        "en": "This debit was taken as collected after its collection date. If it did not reach the club, record a "
              "return instead.",
        "de": "Diese Lastschrift gilt nach ihrem Einzugsdatum als eingezogen. Ist das Geld nicht angekommen, bitte "
              "eine Rücklastschrift erfassen.",
    },
    "payment_fee_charged": {
        "en": "The return fee of this return has been charged by fee run {0}; the return stays.",
        "de": "Die Gebühr dieser Rücklastschrift hat Beitragslauf {0} schon abgerechnet; die Rücklastschrift bleibt.",
    },
    "payment_no_credit": {
        "en": "This claim has no credit.", "de": "Diese Forderung hat kein Guthaben.",
    },
    "payment_other_payer": {
        "en": "A credit can only go to a claim of the same payer.",
        "de": "Ein Guthaben kann nur auf eine Forderung desselben Zahlers gehen.",
    },
    "payment_file_empty": {
        "en": "There was nothing to print: the claims have been paid meanwhile.",
        "de": "Es gab nichts zu drucken: Die Forderungen sind inzwischen bezahlt.",
    },
    "delete_open_items": {
        "en": "This person still has {0} unsettled claims or further claims (owed, a debit not yet confirmed, or a "
              "credit). Settle them first (record, write off or pay back).",
        "de": "Für diese Person sind noch {0} Forderungen oder weitere Forderungen nicht erledigt (offen, eine "
              "Lastschrift noch nicht bestätigt oder ein Guthaben). Bitte erst erledigen (erfassen, ausbuchen oder "
              "erstatten).",
    },
    "statement_dtd": {
        "en": "The file holds a document type declaration (DTD); bank statements have none, so it is not read.",
        "de": "Die Datei enthält eine Dokumenttyp-Deklaration (DTD); Kontoauszüge haben keine, darum wird sie "
              "nicht gelesen.",
    },
    "statement_bad_xml": {"en": "The file is no valid XML: {0}", "de": "Die Datei ist kein gültiges XML: {0}"},
    "statement_unknown": {
        "en": "This is no bank statement Vereinsheim reads (CAMT.052/053/054 or MT940).",
        "de": "Das ist kein Kontoauszug, den Vereinsheim liest (CAMT.052/053/054 oder MT940).",
    },
    "statement_version": {
        "en": "The version {0} is not supported (001.02 to 001.13).",
        "de": "Die Version {0} wird nicht unterstützt (001.02 bis 001.13).",
    },
    "statement_too_many": {
        "en": "The statement holds more than {0} bookings; please export a shorter period.",
        "de": "Der Auszug enthält mehr als {0} Buchungen; bitte einen kürzeren Zeitraum exportieren.",
    },
    "statement_bad_mt940": {
        "en": "An MT940 booking line cannot be read: {0}", "de": "Eine MT940-Buchungszeile ist nicht lesbar: {0}",
    },
    "statement_bad_file": {
        "en": "The file did not arrive complete. Please choose it again.",
        "de": "Die Datei kam nicht vollständig an. Bitte noch einmal wählen.",
    },
    "statement_too_large": {"en": "The file may be at most {0}.", "de": "Die Datei darf höchstens {0} groß sein."},
    "statement_not_ready": {
        "en": "The statement is still being read (or could not be read).",
        "de": "Der Auszug wird noch gelesen (oder ließ sich nicht lesen).",
    },
    "statement_reading": {
        "en": "The statement is being read; remove it afterwards.",
        "de": "Der Auszug wird gerade gelesen; bitte danach entfernen.",
    },
    "statement_no_claim": {
        "en": "Please choose the claim this booking belongs to.",
        "de": "Bitte die Forderung wählen, zu der diese Buchung gehört.",
    },
    "statement_not_ours": {
        "en": "Money the club paid out is not booked to claims.",
        "de": "Geld, das der Verein ausgezahlt hat, wird nicht auf Forderungen gebucht.",
    },
    "statement_not_booked": {
        "en": "The bank has not booked this yet (pending); it comes again with a later statement.",
        "de": "Die Bank hat das noch nicht gebucht (vorgemerkt); es kommt mit einem späteren Auszug wieder.",
    },
    "statement_currency": {
        "en": "The amount is in another currency than the club's.",
        "de": "Der Betrag ist in einer anderen Währung als der des Vereins.",
    },
    "statement_twice": {
        "en": "The same booking is twice in the file.", "de": "Dieselbe Buchung steht zweimal in der Datei.",
    },
    "statement_collected_before": {
        "en": "This collection is booked already (the debits were taken as collected).",
        "de": "Dieser Einzug ist schon gebucht (die Lastschriften gelten als eingezogen).",
    },
    "paid_meanwhile": {
        "en": "not sent: the claim was paid meanwhile", "de": "nicht gesendet: die Forderung wurde inzwischen bezahlt",
    },
    "claim_problem_return_stop": {
        "en": "last debit came back (new mandate needed)",
        "de": "letzte Lastschrift zurückgegangen (neues Mandat nötig)",
    },
    "payment_more_than_received": {
        "en": "More than was received on this claim cannot be paid back or corrected away.",
        "de": "Mehr als auf diese Forderung eingegangen ist, lässt sich nicht erstatten oder wegkorrigieren.",
    },
    "payment_is_reversal": {
        "en": "A reversal is not reversed; book the entry again instead.",
        "de": "Ein Storno wird nicht storniert; den Eintrag stattdessen neu buchen.",
    },
    "payment_reversed_already": {
        "en": "This entry has been reversed already.", "de": "Dieser Eintrag ist schon storniert.",
    },
    "run_cancel_collected": {
        "en": "{0} direct debits of this run count as collected. Cancel anyway (their collection is reversed)?",
        "de": "{0} Lastschriften dieses Laufs gelten als eingezogen. Trotzdem stornieren (ihr Einzug wird storniert)?",
    },
    "delete_debit_unconfirmed": {
        "en": "A direct debit of this person is not confirmed yet; it counts as collected from {0}. Delete afterwards.",
        "de": "Eine Lastschrift dieser Person ist noch nicht bestätigt; sie gilt ab dem {0} als eingezogen. Danach "
              "löschen.",
    },
    "reminder_needs_first": {
        "en": "{0} has had no first reminder yet; send level 1 first.",
        "de": "{0} hat noch keine erste Erinnerung bekommen; bitte zuerst Stufe 1.",
    },
    "reminder_periods": {"en": "{0} periods", "de": "{0} Zeiträume"},
    "statement_too_big": {
        "en": "The file holds too many or too deeply nested elements for a bank statement.",
        "de": "Die Datei enthält zu viele oder zu tief verschachtelte Elemente für einen Kontoauszug.",
    },
    "statement_bad_amount": {
        "en": "An amount cannot be read: {0}", "de": "Ein Betrag ist nicht lesbar: {0}",
    },
    "statement_bad_zip": {"en": "The ZIP file cannot be read.", "de": "Die ZIP-Datei ist nicht lesbar."},
    "statement_zip_members": {
        "en": "A ZIP may hold 1 to {0} statements.", "de": "Eine ZIP-Datei darf 1 bis {0} Auszüge enthalten.",
    },
    "statement_zip_contents": {
        "en": "A ZIP may hold only CAMT files (.xml), no folders of archives.",
        "de": "Eine ZIP-Datei darf nur CAMT-Dateien (.xml) enthalten, keine weiteren Archive.",
    },
    "statement_zip_too_big": {
        "en": "Unpacked, the ZIP is larger than {0}.", "de": "Entpackt ist die ZIP-Datei größer als {0}.",
    },
    "statement_run_differs": {
        "en": "The amount differs from the run's debits still expected by {0} (minor units); book the debits "
              "one by one.",
        "de": "Der Betrag weicht um {0} (kleinste Einheit) von den noch erwarteten Lastschriften des Laufs ab; "
              "bitte einzeln buchen.",
    },
    "statement_parts_sum": {
        "en": "The parts must add up to the booking's amount.",
        "de": "Die Teile müssen zusammen den Betrag der Buchung ergeben.",
    },
    "pr_credit": {"en": "credit from the fees {0}", "de": "Guthaben aus den Beiträgen {0}"},
    "receipt_cancelled": {"en": "cancelled", "de": "storniert"},
    "receipt_cancelled_text": {
        "en": "This payment was reversed; the receipt is void. Its number is not used again.",
        "de": "Diese Zahlung wurde storniert; die Quittung ist ungültig. Die Nummer wird nicht wieder vergeben.",
    },
    "prenotice_subject": {
        "en": "Direct debit on {1}: {0}", "de": "Lastschrift am {1}: {0}",
    },
    "prenotice_head": {"en": "Notice of the direct debit", "de": "Ankündigung der Lastschrift"},
    "prenotice_text": {
        "en": "On {0} we collect {1} by SEPA direct debit (mandate {2}, account {3}). Creditor: {4}. The amount "
              "differs from the fees alone; it holds:",
        "de": "Am {0} ziehen wir {1} per SEPA-Lastschrift ein (Mandat {2}, Konto {3}). Gläubiger: {4}. Der Betrag "
              "weicht von den Beiträgen allein ab; er enthält:",
    },
    "prenotice_body": {
        "en": "Pre-notification of {0} direct debits whose amount differs from the fees alone.",
        "de": "Vorabankündigung von {0} Lastschriften, deren Betrag von den Beiträgen allein abweicht.",
    },
    "prenotice_file": {"en": "pre-notification", "de": "vorabankuendigung"},
    # --- payment requests and reminders ---
    "pr_carry": {"en": "open amount of the fees {0}", "de": "offener Betrag der Beiträge {0}"},
    "pr_return_fee": {"en": "return debit fee", "de": "Gebühr für Rücklastschrift"},
    "pr_charge": {"en": "further claim", "de": "weitere Forderung"},
    "pr_further": {"en": "Claims of {0}", "de": "Forderungen vom {0}"},
    "pr_title_reminder1": {"en": "Payment reminder", "de": "Zahlungserinnerung"},
    "pr_title_reminder2": {"en": "Second payment reminder", "de": "Zweite Zahlungserinnerung"},
    "pr_paid_already": {"en": "Paid so far", "de": "Bisher bezahlt"},
    "pr_still_open": {"en": "Still open", "de": "Noch offen"},
    "pr_reminder_head": {"en": "Reminder", "de": "Erinnerung"},
    "pr_reminder_text1": {
        "en": "We have not yet received the full payment of the amount below. Perhaps it slipped your mind; please "
              "pay what is still open. If you have paid in the last few days, thank you; then this letter is "
              "settled.",
        "de": "Wir haben die Zahlung des unten genannten Betrags noch nicht vollständig erhalten. Vielleicht ist es "
              "untergegangen; bitte zahlen Sie den offenen Betrag. Haben Sie in den letzten Tagen gezahlt, danke, "
              "dann ist dieses Schreiben erledigt.",
    },
    "pr_reminder_text2": {
        "en": "Despite our reminder the amount below is still open. Please pay it by the date given. If you cannot "
              "pay it at once, please talk to the board.",
        "de": "Trotz unserer Erinnerung ist der unten genannte Betrag noch offen. Bitte zahlen Sie ihn bis zum "
              "genannten Tag. Wenn das nicht auf einmal geht, sprechen Sie bitte mit dem Vorstand.",
    },
    "pr_mail_reminder1": {
        "en": "for the fees of {0} for {1}, {2} are still open. Perhaps it slipped your mind.",
        "de": "von den Beiträgen für {0} für {1} sind noch {2} offen. Vielleicht ist es untergegangen.",
    },
    "pr_mail_reminder2": {
        "en": "despite our reminder, {2} of the fees of {0} for {1} are still open.",
        "de": "trotz unserer Erinnerung sind von den Beiträgen für {0} für {1} noch {2} offen.",
    },
    "pr_mail_subject_reminder1": {
        "en": "Payment reminder: {0}, fees {1}", "de": "Zahlungserinnerung: {0}, Beiträge {1}",
    },
    "pr_mail_subject_reminder2": {
        "en": "Second payment reminder: {0}, fees {1}", "de": "Zweite Zahlungserinnerung: {0}, Beiträge {1}",
    },
    "reminder_mail_body": {
        "en": "Payment reminders (level {0}) to {1} payers; each gets their own amount, reference and PDF.",
        "de": "Zahlungserinnerungen (Stufe {0}) an {1} Zahler; jeder bekommt seinen Betrag, seine Referenz und sein "
              "PDF.",
    },
    "reminder_waiting": {
        "en": "A reminder of this level is already waiting to go out, or listed under Messages to be sent by hand. "
              "Send it there, or delete that message first.",
        "de": "Eine Erinnerung dieser Stufe wartet schon auf den Versand oder steht unter Nachrichten zum Senden von "
              "Hand. Dort senden oder jene Nachricht zuerst löschen.",
    },
    "tick_stays": {
        "en": "This tick stays: the claim is settled, or a further reminder followed.",
        "de": "Dieser Haken bleibt: Die Forderung ist erledigt, oder es folgte eine weitere Erinnerung.",
    },
    "request_run_cancelled": {
        "en": "The fee run was cancelled; this message is not to be sent any more.",
        "de": "Der Beitragslauf wurde storniert; diese Nachricht wird nicht mehr gesendet.",
    },
    "request_settled": {
        "en": "The claim has been paid or settled meanwhile; this message is not to be sent any more.",
        "de": "Die Forderung ist inzwischen bezahlt oder erledigt; diese Nachricht wird nicht mehr gesendet.",
    },
    "reminder_whatsapp_body": {
        "en": "Payment reminders (level {0}, claims: {1}); everyone gets their own amount and reference.",
        "de": "Zahlungserinnerungen (Stufe {0}, Forderungen: {1}); jede Person bekommt ihren eigenen Betrag "
              "und ihre eigene Referenz.",
    },
    "reminder_file": {"en": "reminder", "de": "zahlungserinnerung"},
    # --- the cash receipt ---
    "receipt_title": {"en": "Receipt no. {0}", "de": "Quittung Nr. {0}"},
    "receipt_from": {"en": "Received from", "de": "Erhalten von"},
    "receipt_for": {"en": "For", "de": "Für"},
    "receipt_received": {"en": "Payment", "de": "Zahlung"},
    "receipt_amount": {"en": "Amount", "de": "Betrag"},
    "receipt_way": {"en": "Paid", "de": "Gezahlt"},
    "receipt_date": {"en": "Date", "de": "Datum"},
    "receipt_note": {"en": "Note", "de": "Vermerk"},
    "receipt_text": {
        "en": "The club confirms it received {0} in cash on {1}.",
        "de": "Der Verein bestätigt, {0} am {1} in bar erhalten zu haben.",
    },
    "receipt_by": {"en": "Received by", "de": "Erhalten durch"},
    "receipt_file": {"en": "receipt", "de": "quittung"},
    # --- the open items export ---
    "open_sheet": {"en": "Open items", "de": "Offene Posten"},
    "open_total": {"en": "Total", "de": "Summe"},
    "open_col_run": {"en": "Run", "de": "Lauf"},
    "open_col_period": {"en": "Period", "de": "Zeitraum"},
    "open_col_member_no": {"en": "Member no.", "de": "Mitgliedsnr."},
    "open_col_payer": {"en": "Payer", "de": "Zahler"},
    "open_col_for": {"en": "For", "de": "Für"},
    "open_col_amount": {"en": "Amount", "de": "Betrag"},
    "open_col_paid": {"en": "Paid", "de": "Bezahlt"},
    "open_col_open": {"en": "Open", "de": "Offen"},
    "open_col_currency": {"en": "Currency", "de": "Währung"},
    "open_col_method": {"en": "Payment method", "de": "Zahlungsweise"},
    "open_col_state": {"en": "State", "de": "Stand"},
    "open_col_due_on": {"en": "Due on", "de": "Fällig am"},
    "open_col_overdue": {"en": "Overdue", "de": "Überfällig"},
    "open_col_reminder": {"en": "Reminders", "de": "Mahnstufe"},
    "open_col_reference": {"en": "Reference", "de": "Referenz"},
    "pay_yes": {"en": "yes", "de": "ja"},
    "pay_state_expected": {"en": "expected", "de": "erwartet"},
    "pay_state_open": {"en": "open", "de": "offen"},
    "pay_state_part": {"en": "part paid", "de": "teilweise bezahlt"},
    "pay_state_paid": {"en": "paid", "de": "bezahlt"},
    "pay_state_credit": {"en": "credit", "de": "Guthaben"},
    "pay_state_returned": {"en": "returned", "de": "zurückgegangen"},
    "pay_state_written_off": {"en": "written off", "de": "ausgebucht"},
    "pay_state_carried": {"en": "carried over", "de": "übernommen"},
}
