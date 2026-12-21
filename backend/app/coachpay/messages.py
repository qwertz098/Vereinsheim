"""Server texts of the coach payments (merged into `app.i18n.MESSAGES`; English base, German complete)."""


def _t(en: str, de: str) -> dict[str, str]:
    return {"en": en, "de": de}


MESSAGES: dict[str, dict[str, str]] = {
    # errors
    "cp_currency_locked": _t("Coach payments were made final in {0}: the currency can no longer change.",
                             "Übungsleiter-Abrechnungen wurden in {0} abgeschlossen: die Währung lässt sich nicht "
                             "mehr ändern."),
    "cp_delete_in_draft": _t("The person is in the draft of coach payment run {0}: delete or finalize that draft "
                             "first.",
                             "Die Person steht im Entwurf der Übungsleiter-Abrechnung {0}: den Entwurf erst löschen "
                             "oder abschließen."),
    "cp_run_not_draft": _t("The run is no longer a draft.", "Die Abrechnung ist kein Entwurf mehr."),
    "cp_run_not_final": _t("Only a final run can be cancelled or sent.",
                           "Nur eine abgeschlossene Abrechnung lässt sich stornieren oder versenden."),
    "cp_bad_iban": _t("The IBAN is not valid.", "Die IBAN ist ungültig."),
    "cp_bad_bic": _t("The BIC is not valid.", "Die BIC ist ungültig."),
    "cp_bad_placeholder": _t("Unknown placeholder in the purpose; possible are {0}.",
                             "Unbekannter Platzhalter im Verwendungszweck; möglich sind {0}."),
    "cp_bad_scope": _t("Unknown department, group or person for the rate.",
                       "Unbekannter Bereich, unbekannte Gruppe oder Person für den Satz."),
    "cp_rate_used": _t("A final run paid with this rate: it stays as it is. Add a new rate from a later day.",
                       "Eine abgeschlossene Abrechnung hat mit diesem Satz gezahlt: er bleibt, wie er ist. Einen "
                       "neuen Satz ab einem späteren Tag anlegen."),
    "cp_rate_exists": _t("There is a rate for this scope and role from {0} already.",
                         "Für diesen Geltungsbereich und diese Rolle gibt es schon einen Satz ab {0}."),
    "cp_future": _t("The day lies in the future.", "Der Tag liegt in der Zukunft."),
    "cp_bad_file": _t("The file could not be read: a photo (JPEG, PNG, WebP) or a complete PDF file, at most 10 MB.",
                      "Die Datei ließ sich nicht lesen: ein Foto (JPEG, PNG, WebP) oder eine vollständige PDF-Datei, "
                      "höchstens 10 MB."),
    "cp_period_future": _t("The period has not begun yet.", "Der Zeitraum hat noch nicht begonnen."),
    "cp_period_taken": _t("There is a run for {0} to {1} already (cancel it first to settle the period again).",
                          "Es gibt schon eine Abrechnung vom {0} bis {1} (erst stornieren, um den Zeitraum neu "
                          "abzurechnen)."),
    "cp_correction_zero": _t("A correction needs an amount other than zero.",
                             "Eine Korrektur braucht einen Betrag ungleich null."),
    "cp_unknown_member": _t("Unknown member {0}.", "Unbekanntes Mitglied {0}."),
    "cp_changed": _t("The draft changed since it was shown (now {0}): look at it again before finalizing.",
                     "Der Entwurf hat sich geändert, seit er angezeigt wurde (jetzt {0}): vor dem Abschließen noch "
                     "einmal ansehen."),
    "cp_pay_day_past": _t("The pay day cannot lie in the past.", "Der Zahltag darf nicht in der Vergangenheit liegen."),
    "cp_negative_item": _t("Less than nothing for: {0}. Correct it first.",
                           "Weniger als nichts für: {0}. Erst korrigieren."),
    "cp_no_account": _t("No bank account for: {0}. Enter it at the member (or correct the amount to zero).",
                        "Kein Bankkonto für: {0}. Am Mitglied eintragen (oder den Betrag auf null korrigieren)."),
    "cp_iban_not_sepa": _t("The IBAN cannot be reached by a SEPA transfer: {0}.",
                           "Die IBAN ist per SEPA-Überweisung nicht erreichbar: {0}."),
    "cp_over_allowance": _t("The yearly allowance would be exceeded for: {0}. Confirm to pay anyway (taxable beyond "
                            "the allowance; check with the tax adviser).",
                            "Die Jahrespauschale würde überschritten für: {0}. Bestätigen, um trotzdem zu zahlen "
                            "(über der Pauschale steuerpflichtig; mit der Steuerberatung klären)."),
    "cp_no_payer": _t("The club's account to pay from is missing: Coach payments › Settings, or the club's account "
                      "under Fees › Settings.",
                      "Das Vereinskonto für die Zahlung fehlt: Übungsleiter › Einstellungen oder das Vereinskonto "
                      "unter Beiträge › Einstellungen."),
    "cp_session_paid": _t("A final run paid this session: its confirmation stays.",
                          "Eine abgeschlossene Abrechnung hat diese Einheit bezahlt: ihre Bestätigung bleibt."),
    "cp_run_empty": _t("The run pays nobody.", "Die Abrechnung zahlt niemandem etwas."),
    "cp_need_messages": _t("Sending needs the module \"Messages\" with a mail server.",
                           "Versenden braucht das Modul „Nachrichten“ mit einem Mailserver."),
    "cp_all_sent": _t("Everyone has been sent their statement already.",
                      "Alle haben ihre Abrechnung schon bekommen."),
    "cp_run_cancelled": _t("not sent: the coach payment run was cancelled",
                           "nicht gesendet: die Übungsleiter-Abrechnung wurde storniert"),
    "cp_period_open": _t("The period runs until {0}: make it final once it has ended (attendance may still come).",
                         "Der Zeitraum läuft bis zum {0}: erst nach seinem Ende abschließen (Anwesenheit kann noch "
                         "kommen)."),
    "cp_unpaid_sessions": _t("{0} sessions wait for confirmation and {1} have no rate: they are not paid now. "
                             "Confirm to finalize anyway (they come with a later run once settled).",
                             "{0} Einheiten warten auf Bestätigung und {1} haben keinen Satz: sie werden jetzt nicht "
                             "bezahlt. Bestätigen, um trotzdem abzuschließen (sie kommen mit einer späteren "
                             "Abrechnung, sobald geklärt)."),
    "cp_pay_day_far": _t("The pay day may lie at most {0} days ahead.",
                         "Der Zahltag darf höchstens {0} Tage in der Zukunft liegen."),
    "cp_pay_day_not_target": _t("Banks do not execute transfers on {0} (weekend or TARGET holiday): choose another "
                                "day.",
                                "Am {0} führen Banken keine Überweisungen aus (Wochenende oder TARGET-Feiertag): "
                                "einen anderen Tag wählen."),
    "cp_bad_allowance_year": _t("The payments can count for {0} only.",
                                "Die Zahlungen können nur für {0} zählen."),
    "cp_address_missing": _t("An account outside the EEA needs the person's town and country: {0}.",
                             "Ein Konto außerhalb des EWR braucht Ort und Land der Person: {0}."),
    "cp_bic_missing": _t("An account outside the EEA needs the BIC: {0}.",
                         "Ein Konto außerhalb des EWR braucht die BIC: {0}."),
    "cp_payer_address_missing": _t("Transfers outside the EEA need the club's address (town and country) under "
                                   "Fees › Settings.",
                                   "Überweisungen außerhalb des EWR brauchen die Anschrift des Vereins (Ort und Land) "
                                   "unter Beiträge › Einstellungen."),
    "cp_declaration_used": _t("A final run paid under this declaration: it is kept as its voucher.",
                              "Eine abgeschlossene Abrechnung hat mit dieser Erklärung gezahlt: sie bleibt als "
                              "Beleg."),
    "cp_file_cancelled": _t("The run was cancelled: its transfer file must not go to the bank. Ask for it on "
                            "purpose to keep it.",
                            "Die Abrechnung wurde storniert: ihre Überweisungsdatei darf nicht zur Bank. Zum "
                            "Aufbewahren ausdrücklich anfordern."),
    "cp_pdf_late": _t("from an earlier period, settled now", "aus einem früheren Zeitraum, jetzt abgerechnet"),
    # files and words
    "cp_state_draft": _t("draft", "Entwurf"),
    "cp_state_final": _t("final", "abgeschlossen"),
    "cp_state_cancelled": _t("cancelled", "storniert"),
    "cp_role_coach": _t("Coach", "Übungsleitung"),
    "cp_role_helper": _t("Helper", "Helfer"),
    "cp_allowance_uel": _t("Übungsleiterpauschale (§ 3 No. 26 EStG)", "Übungsleiterpauschale (§ 3 Nr. 26 EStG)"),
    "cp_allowance_ehrenamt": _t("Ehrenamtspauschale (§ 3 No. 26a EStG)", "Ehrenamtspauschale (§ 3 Nr. 26a EStG)"),
    "cp_deleted": _t("(deleted person)", "(gelöschte Person)"),
    "cp_file_list": _t("coach-payments", "uebungsleiter-abrechnung"),
    "cp_file_statement": _t("statement", "abrechnung"),
    "cp_col_name": _t("Name", "Name"),
    "cp_col_member_no": _t("Member no.", "Mitgliedsnr."),
    "cp_col_payee": _t("Account holder", "Kontoinhaber"),
    "cp_col_account": _t("IBAN / account", "IBAN / Konto"),
    "cp_col_bic": _t("BIC", "BIC"),
    "cp_col_amount": _t("Amount", "Betrag"),
    "cp_col_currency": _t("Currency", "Währung"),
    "cp_col_purpose": _t("Purpose", "Verwendungszweck"),
    "cp_col_pay_on": _t("Pay day", "Zahltag"),
    "cp_col_sessions": _t("Sessions", "Einheiten"),
    "cp_col_hours": _t("Hours", "Stunden"),
    "cp_col_state": _t("State", "Stand"),
    "cp_pdf_title": _t("Coach payment {0}", "Übungsleiter-Abrechnung {0}"),
    "cp_pdf_head": _t("Statement", "Abrechnung"),
    "cp_pdf_name": _t("For", "Für"),
    "cp_pdf_period": _t("Period", "Zeitraum"),
    "cp_pdf_state": _t("State", "Stand"),
    "cp_pdf_pay_on": _t("Paid on", "Zahltag"),
    "cp_pdf_account": _t("To the account", "Auf das Konto"),
    "cp_pdf_sessions": _t("Sessions", "Einheiten"),
    "cp_pdf_col_day": _t("Date", "Datum"),
    "cp_pdf_col_group": _t("Group", "Gruppe"),
    "cp_pdf_col_role": _t("Role", "Rolle"),
    "cp_pdf_col_length": _t("Length", "Dauer"),
    "cp_pdf_col_rate": _t("Rate", "Satz"),
    "cp_pdf_col_amount": _t("Amount", "Betrag"),
    "cp_pdf_per_hour": _t("{0} per hour", "{0} je Stunde"),
    "cp_pdf_per_session": _t("{0} per session", "{0} je Einheit"),
    "cp_pdf_no_rate": _t("no rate", "kein Satz"),
    "cp_pdf_added": _t("added by the coach, confirmed", "vom Übungsleiter angelegt, bestätigt"),
    "cp_pdf_earned": _t("Sessions", "Einheiten"),
    "cp_pdf_correction": _t("Correction: {0}", "Korrektur: {0}"),
    "cp_pdf_total": _t("Total", "Summe"),
    "cp_pdf_allowance_head": _t("Yearly allowance", "Jahrespauschale"),
    "cp_pdf_allowance": _t("Allowance", "Pauschale"),
    "cp_pdf_year": _t("Year", "Jahr"),
    "cp_pdf_limit": _t("Tax-free per year", "Steuerfrei im Jahr"),
    "cp_pdf_before": _t("Paid before by the club", "Vorher vom Verein gezahlt"),
    "cp_pdf_after": _t("With this payment", "Mit dieser Zahlung"),
    "cp_pdf_remaining": _t("Left", "Noch frei"),
    "cp_pdf_over": _t("Beyond the allowance by {0}: taxable.", "Über der Pauschale um {0}: steuerpflichtig."),
    "cp_pdf_allowance_note": _t("The allowance holds once a year for all such activities together; payments of "
                                "others count too. No tax advice.",
                                "Die Pauschale gilt einmal im Jahr für alle solchen Tätigkeiten zusammen; Zahlungen "
                                "anderer zählen mit. Keine Steuerberatung."),
    "cp_pdf_footer": _t("{0} · coach payment statement · made on {1}",
                        "{0} · Übungsleiter-Abrechnung · erstellt am {1}"),
    "cp_mail_subject": _t("{0}: your coach payment {1}", "{0}: deine Übungsleiter-Abrechnung {1}"),
    "cp_mail_hello": _t("Hello {0},", "Hallo {0},"),
    "cp_mail_body": _t("here is your coach payment statement for {0}; the club transfers the amount on {1}.",
                       "hier ist deine Übungsleiter-Abrechnung für {0}; der Verein überweist den Betrag am {1}."),
    "cp_mail_attached": _t("Your statement with every session is attached.",
                           "Deine Abrechnung mit jeder Einheit hängt an."),
    "cp_mail_log": _t("Statements of coach payment run {0} ({1}), each person their own.",
                      "Abrechnungen der Übungsleiter-Abrechnung {0} ({1}), jede Person ihre eigene."),
}
