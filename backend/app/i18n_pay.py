"""Server texts of currencies, payment methods and payment requests (feeruns.py, payrequests.py, the portal), merged
into `i18n.MESSAGES`; the same rules apply (English base, German complete)."""

PAY_MESSAGES: dict[str, dict[str, str]] = {
    # errors
    "unknown_currency": {
        "en": "“{0}” is no currency code (ISO 4217, e.g. EUR, CHF, GBP, USD).",
        "de": "„{0}“ ist kein Währungscode (ISO 4217, z. B. EUR, CHF, GBP, USD).",
    },
    "currency_locked": {
        "en": "The currency stays {0}: a fee run has already been made final in it. Its amounts would otherwise "
              "change their meaning.",
        "de": "Die Währung bleibt {0}: Ein Beitragslauf in dieser Währung ist schon abgeschlossen. Seine Beträge "
              "bekämen sonst eine andere Bedeutung.",
    },
    "sepa_needs_euro": {
        "en": "SEPA direct debit exists only in euros; the club's currency is {0}.",
        "de": "SEPA-Lastschrift gibt es nur in Euro; die Währung des Vereins ist {0}.",
    },
    "sepa_off": {
        "en": "The club does not collect by SEPA direct debit (fee settings): no mandate and no direct debit.",
        "de": "Der Verein zieht nicht per SEPA-Lastschrift ein (Beitragseinstellungen): kein Mandat und keine "
              "Lastschrift.",
    },
    "account_both": {
        "en": "Please give either an IBAN or other account details, not both.",
        "de": "Bitte entweder eine IBAN oder andere Kontoangaben eintragen, nicht beides.",
    },
    "demo_account": {
        "en": "The demo takes no account details of real accounts.",
        "de": "Die Demo nimmt keine Angaben zu echten Konten an.",
    },
    "due_date_past": {
        "en": "The payment date lies in the past; the earliest is {0}.",
        "de": "Das Zahlungsziel liegt in der Vergangenheit; frühestens {0}.",
    },
    "requests_need_final": {
        "en": "Payment requests are made for a final fee run.",
        "de": "Zahlungsaufforderungen gibt es für einen abgeschlossenen Beitragslauf.",
    },
    "requests_all_sent": {
        "en": "Everyone who can be reached this way has been sent the payment request already. Send again to all, "
              "if you mean to.",
        "de": "Alle, die so erreichbar sind, haben die Zahlungsaufforderung schon bekommen. Bei Bedarf erneut an "
              "alle senden.",
    },
    "run_cancelled": {
        "en": "not sent: the fee run was cancelled", "de": "nicht gesendet: der Beitragslauf wurde storniert",
    },
    "requests_file_gone": {
        "en": "The file was deleted (fetched already, or older than an hour). Make it again.",
        "de": "Die Datei wurde gelöscht (schon abgeholt oder älter als eine Stunde). Bitte neu erstellen.",
    },
    "requests_file_not_ready": {
        "en": "The payment requests are still being made.", "de": "Die Zahlungsaufforderungen werden noch erstellt.",
    },
    "deleted_person": {"en": "(deleted person)", "de": "(gelöschte Person)"},
    "iban_country_differs": {
        "en": "The country of the club's address ({0}) is not the country of its IBAN ({1}): check it (the Swiss "
              "QR-bill prints the address).",
        "de": "Das Land der Vereinsanschrift ({0}) ist nicht das Land der IBAN ({1}): bitte prüfen (die Schweizer "
              "QR-Rechnung druckt die Anschrift).",
    },
    "bad_qr_prefix": {
        "en": "The customer id for QR references is digits only, at most {0}.",
        "de": "Die Kunden-ID für QR-Referenzen besteht nur aus Ziffern, höchstens {0}.",
    },
    "claim_problem_iban_not_sepa": {"en": "IBAN outside SEPA", "de": "IBAN außerhalb von SEPA"},
    "no_requests": {
        "en": "Nobody in this run gets a payment request: everyone pays by direct debit.",
        "de": "In diesem Lauf bekommt niemand eine Zahlungsaufforderung: alle zahlen per Lastschrift.",
    },
    "requests_need_messages": {
        "en": "Payment requests by e-mail need the module “Messages” and a mail server (Messages › Settings).",
        "de": "Zahlungsaufforderungen per E-Mail brauchen das Modul „Nachrichten“ und einen Mailserver "
              "(Nachrichten › Einstellungen).",
    },
    "payment_consent_required": {
        "en": "Please agree to how the fees are paid.", "de": "Bitte der Zahlungsweise der Beiträge zustimmen.",
    },
    "setup_bad_amount": {
        "en": "“{0}” is no amount in {1} (at most {2} decimals; “1.200” means 1200): left out.",
        "de": "„{0}“ ist kein Betrag in {1} (höchstens {2} Nachkommastellen; „1.200“ heißt 1200): ausgelassen.",
    },
    # member import
    "import_col_account_details": {"en": "Account details (no IBAN)", "de": "Kontoangaben (keine IBAN)"},
    "import_help_account_details": {
        "en": "Only for accounts without IBAN (e.g. a US account with routing number), for clubs outside the euro.",
        "de": "Nur für Konten ohne IBAN (z. B. ein US-Konto mit Routing-Nummer), für Vereine außerhalb des Euro.",
    },
    "import_iban_as_account": {
        "en": "No IBAN: taken as account details.", "de": "Keine IBAN: als Kontoangaben übernommen.",
    },
    "import_account_long": {
        "en": "Account details longer than {0} characters.", "de": "Kontoangaben länger als {0} Zeichen.",
    },
    "import_mandate_ignored": {
        "en": "Mandate data left out: the club does not collect by direct debit.",
        "de": "Mandatsangaben ausgelassen: Der Verein zieht nicht per Lastschrift ein.",
    },
    # the sign-up portal
    "join_payment_transfer": {
        "en": "I will pay the membership fees and any admission fee to {0} by bank transfer within the time "
              "given in the club's payment request.",
        "de": "Ich zahle die Mitgliedsbeiträge und eine etwaige Aufnahmegebühr an {0} per Überweisung innerhalb "
              "der Frist der Zahlungsaufforderung des Vereins.",
    },
    "doc_payment": {"en": "Payment of the fees", "de": "Zahlung der Beiträge"},
    "doc_payment_method": {"en": "Payment method", "de": "Zahlungsweise"},
    "doc_method_transfer": {
        "en": "Bank transfer after a payment request", "de": "Überweisung nach Zahlungsaufforderung"},
    "doc_account_details": {"en": "Account details", "de": "Kontoangaben"},
    # payment methods and states (claims file)
    "method_sepa": {"en": "Direct debit", "de": "Lastschrift"},
    "method_transfer": {"en": "Transfer", "de": "Überweisung"},
    "method_cash": {"en": "Cash", "de": "Bar"},
    "claim_debited": {"en": "in the SEPA file", "de": "in der SEPA-Datei"},
    "claim_problem_no_payer": {"en": "family without payer", "de": "Familie ohne Zahler"},
    "claim_problem_no_mandate": {"en": "no mandate", "de": "kein Mandat"},
    "claim_problem_mandate_future": {"en": "mandate not yet valid", "de": "Mandat noch nicht gültig"},
    "claim_problem_mandate_expired": {"en": "mandate lapsed", "de": "Mandat verfallen"},
    "claim_problem_needs_address": {"en": "address needed", "de": "Anschrift fehlt"},
    "claim_problem_bad_name": {"en": "account holder unusable", "de": "Kontoinhaber unbrauchbar"},
    "claim_draft": {"en": "draft", "de": "Entwurf"},
    "claims_sheet": {"en": "Claims", "de": "Forderungen"},
    "claims_col_run": {"en": "Run", "de": "Lauf"},
    "claims_col_period": {"en": "Period", "de": "Zeitraum"},
    "claims_col_member_no": {"en": "Member no.", "de": "Mitgliedsnr."},
    "claims_col_payer": {"en": "Payer", "de": "Zahler"},
    "claims_col_email": {"en": "E-mail", "de": "E-Mail"},
    "claims_col_for": {"en": "For", "de": "Für"},
    "claims_col_amount": {"en": "Amount", "de": "Betrag"},
    "claims_col_currency": {"en": "Currency", "de": "Währung"},
    "claims_col_method": {"en": "Payment method", "de": "Zahlungsweise"},
    "claims_col_state": {"en": "Note", "de": "Hinweis"},
    "claims_col_reference": {"en": "Reference", "de": "Referenz"},
    "claims_col_due_on": {"en": "Due on", "de": "Fällig am"},
    # the payment request
    "pr_title": {"en": "Payment request", "de": "Zahlungsaufforderung"},
    "pr_to": {"en": "To", "de": "An"},
    "pr_fees": {"en": "Fees {0}", "de": "Beiträge {0}"},
    "pr_admission": {"en": "admission fee", "de": "Aufnahmegebühr"},
    "pr_months": {"en": "{0} months", "de": "{0} Monate"},
    "pr_one_month": {"en": "1 month", "de": "1 Monat"},
    "pr_resting": {"en": "{0} of them resting at the lower rate", "de": "davon {0} ruhend zum ermäßigten Satz"},
    "pr_rest_free": {"en": "{0} more resting, free of charge", "de": "weitere {0} ruhend, beitragsfrei"},
    "pr_base": {"en": "membership fee", "de": "Mitgliedsbeitrag"},
    "pr_family": {"en": "family fee", "de": "Familienbeitrag"},
    "pr_capped": {"en": "capped at the members' individual fees", "de": "gedeckelt auf die Summe der Einzelbeiträge"},
    "pr_total": {"en": "Total", "de": "Summe"},
    "pr_how": {"en": "Payment", "de": "Zahlung"},
    "pr_transfer_intro": {
        "en": "Please transfer {0} by {1} to the club's account below, with the reference.",
        "de": "Bitte überweisen Sie {0} bis zum {1} mit der Referenz auf das unten genannte Konto des Vereins.",
    },
    "pr_cash_intro": {
        "en": "Please pay {0} in cash to the club by {1}; quote the reference.",
        "de": "Bitte zahlen Sie {0} bis zum {1} bar beim Verein und nennen Sie dabei die Referenz.",
    },
    "pr_amount": {"en": "Amount", "de": "Betrag"},
    "pr_recipient": {"en": "Recipient", "de": "Empfänger"},
    "pr_iban": {"en": "IBAN", "de": "IBAN"},
    "pr_bic": {"en": "BIC", "de": "BIC"},
    "pr_account": {"en": "Account", "de": "Konto"},
    "pr_reference": {"en": "Reference", "de": "Referenz"},
    "pr_due_on": {"en": "Pay by", "de": "Zahlbar bis"},
    "pr_qr_epc": {
        "en": "Scan the code with your banking app: it fills in the transfer (EPC QR code, “GiroCode”).",
        "de": "Scannen Sie den Code mit Ihrer Banking-App: Sie füllt die Überweisung aus (EPC-QR-Code, „GiroCode“).",
    },
    "pr_qr_swiss": {
        "en": "Pay with the QR-bill below (scan the QR code with your banking app).",
        "de": "Bezahlen Sie mit der QR-Rechnung unten (QR-Code mit der Banking-App scannen).",
    },
    "pr_qr_none": {
        "en": "There is no common QR code for payments in {0}; please enter the details by hand.",
        "de": "Für Zahlungen in {0} gibt es keinen gängigen QR-Code; bitte die Angaben von Hand eintragen.",
    },
    "pr_no_account": {
        "en": "The club has not entered its account yet; please ask the club.",
        "de": "Der Verein hat sein Konto noch nicht eingetragen; bitte beim Verein nachfragen.",
    },
    "pr_note": {"en": "Fees {0} {1}", "de": "Beiträge {0} {1}"},
    "pr_mail_subject": {"en": "Payment request: {0}, fees {1}", "de": "Zahlungsaufforderung: {0}, Beiträge {1}"},
    "pr_mail_hello": {"en": "Hello {0},", "de": "Guten Tag {0},"},
    "pr_mail_fees": {
        "en": "the fees of {0} for {1} come to {2}.", "de": "die Beiträge für {0} für {1} betragen {2}.",
    },
    "pr_mail_attached": {
        "en": "The payment request is attached as a PDF.", "de": "Die Zahlungsaufforderung hängt als PDF an.",
    },
    "pr_mail_qr": {
        "en": "The QR code for your banking app is attached as a picture.",
        "de": "Der QR-Code für Ihre Banking-App hängt als Bild an.",
    },
    "pr_mail_body": {
        "en": "Payment requests of the fee run {0} ({1}); each recipient gets their own amount and reference.",
        "de": "Zahlungsaufforderungen des Beitragslaufs {0} ({1}); jede Person bekommt ihren eigenen Betrag und ihre "
              "eigene Referenz.",
    },
    "pr_file": {"en": "payment-request", "de": "zahlungsaufforderung"},
    # Swiss QR-bill (labels as the Swiss Payment Standards give them)
    "qrb_receipt": {"en": "Receipt", "de": "Empfangsschein"},
    "qrb_payment_part": {"en": "Payment part", "de": "Zahlteil"},
    "qrb_account": {"en": "Account / Payable to", "de": "Konto / Zahlbar an"},
    "qrb_reference": {"en": "Reference", "de": "Referenz"},
    "qrb_additional": {"en": "Additional information", "de": "Zusätzliche Informationen"},
    "qrb_payable_by": {"en": "Payable by", "de": "Zahlbar durch"},
    "qrb_payable_by_blank": {"en": "Payable by (name/address)", "de": "Zahlbar durch (Name/Adresse)"},
    "qrb_currency": {"en": "Currency", "de": "Währung"},
    "qrb_amount": {"en": "Amount", "de": "Betrag"},
    "qrb_acceptance": {"en": "Acceptance point", "de": "Annahmestelle"},
    "qrb_separate": {"en": "Separate before paying in", "de": "Vor der Einzahlung abzutrennen"},
}
