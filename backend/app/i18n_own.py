"""Server texts of the club's own touch (decisions 2026-12-21, "Individueller Touch"): the texts a club may replace with
its own (owntexts.py), the letterhead and receipts (letterhead.py), the terms (terms.py), and the informal variants
("de@du") of German texts that address members. Merged into `i18n.MESSAGES`; English base, German complete.

German texts that speak to members are formal ("de", Sie, the default); "de@du" is the same text for clubs that
address their members informally. A text without "de@du" reads the same in both forms (tests/test_owntexts.py).
"""

OWN_MESSAGES: dict[str, dict[str, str]] = {
    # --- texts a club can replace (owntexts.CATALOG); placeholders as numbers, named in the catalog ---
    "own_join_intro": {
        "en": "Please fill in the form. {0} checks it and then confirms your membership. What you enter here cannot "
              "be seen by anyone opening this page again.",
        "de": "Bitte füllen Sie das Formular aus. {0} prüft es und bestätigt dann die Mitgliedschaft. Was Sie hier "
              "eingeben, kann niemand sehen, der diese Seite noch einmal öffnet.",
        "de@du": "Bitte füll das Formular aus. {0} prüft es und bestätigt dann die Mitgliedschaft. Was du hier "
                 "eingibst, kann niemand sehen, der diese Seite noch einmal öffnet.",
    },
    "own_join_done": {
        "en": "Your sign-up has reached {0}. You will hear from the club soon. You can close this page.",
        "de": "Ihre Anmeldung ist bei {0} angekommen. Sie hören bald vom Verein. Sie können diese Seite schließen.",
        "de@du": "Deine Anmeldung ist bei {0} angekommen. Du hörst bald vom Verein. Du kannst diese Seite schließen.",
    },
    "own_consent_intro": {
        "en": "{0} asks you to confirm the following texts. You can change your answers later by asking the club.",
        "de": "{0} bittet Sie, die folgenden Texte zu bestätigen. Ihre Antworten können Sie später über den Verein "
              "ändern.",
        "de@du": "{0} bittet dich, die folgenden Texte zu bestätigen. Deine Antworten kannst du später über den "
                 "Verein ändern.",
    },
    "own_consent_done": {
        "en": "Your answers are saved. You can close this page.",
        "de": "Ihre Antworten sind gespeichert. Sie können diese Seite schließen.",
        "de@du": "Deine Antworten sind gespeichert. Du kannst diese Seite schließen.",
    },
    "own_invite_join": {
        "en": "Hello,\n\nwith this personal link you sign up as a member of {0}:\n{1}\n\nThe link works once, until "
              "{2}.",
        "de": "Guten Tag,\n\nmit diesem persönlichen Link melden Sie sich als Mitglied bei {0} an:\n{1}\n\nDer Link "
              "gilt einmal, bis zum {2}.",
        "de@du": "Hallo,\n\nmit diesem persönlichen Link meldest du dich als Mitglied bei {0} an:\n{1}\n\nDer Link "
                 "gilt einmal, bis zum {2}.",
    },
    "own_invite_consent": {
        "en": "Hello {0},\n\n{1} asks you to confirm its texts (privacy, photos and others). Your personal link:\n{2}"
              "\n\nThe link works until {3}.",
        "de": "Guten Tag {0},\n\n{1} bittet Sie, seine Texte zu bestätigen (Datenschutz, Fotos und andere). Ihr "
              "persönlicher Link:\n{2}\n\nDer Link gilt bis zum {3}.",
        "de@du": "Hallo {0},\n\n{1} bittet dich, seine Texte zu bestätigen (Datenschutz, Fotos und andere). Dein "
                 "persönlicher Link:\n{2}\n\nDer Link gilt bis zum {3}.",
    },
    "own_invite_cancel": {
        "en": "Hello {0},\n\nwith this personal link you cancel your membership of {1} and sign on screen:\n{2}\n\n"
              "The link works once, until {3}.",
        "de": "Guten Tag {0},\n\nmit diesem persönlichen Link kündigen Sie Ihre Mitgliedschaft bei {1} und "
              "unterschreiben auf dem Bildschirm:\n{2}\n\nDer Link gilt einmal, bis zum {3}.",
        "de@du": "Hallo {0},\n\nmit diesem persönlichen Link kündigst du deine Mitgliedschaft bei {1} und "
                 "unterschreibst auf dem Bildschirm:\n{2}\n\nDer Link gilt einmal, bis zum {3}.",
    },
    "own_invite_password": {
        "en": "Hello {0},\n\nchoose the password of your club mailbox {1} with this personal link:\n{2}\n\nThe link "
              "works once, until {3}. Nobody else learns the password.",
        "de": "Guten Tag {0},\n\nwählen Sie mit diesem persönlichen Link das Passwort Ihres Vereinspostfachs {1}:\n"
              "{2}\n\nDer Link gilt einmal, bis zum {3}. Niemand sonst erfährt das Passwort.",
        "de@du": "Hallo {0},\n\nwähle mit diesem persönlichen Link das Passwort deines Vereinspostfachs {1}:\n{2}\n\n"
                 "Der Link gilt einmal, bis zum {3}. Niemand sonst erfährt das Passwort.",
    },
    "own_invite_coach": {
        "en": "Hello {0},\n\nyour personal link for the coaches' page of {1} (attendance, groups, messages):\n{2}\n\n"
              "Open it on your phone and add the page to the home screen. Please do not pass the link on.",
        "de": "Guten Tag {0},\n\nIhr persönlicher Link zur Übungsleiter-Seite von {1} (Anwesenheit, Gruppen, "
              "Nachrichten):\n{2}\n\nÖffnen Sie ihn auf dem Handy und legen Sie die Seite auf den Startbildschirm. "
              "Bitte geben Sie den Link nicht weiter.",
        "de@du": "Hallo {0},\n\ndein persönlicher Link zur Übungsleiter-Seite von {1} (Anwesenheit, Gruppen, "
                 "Nachrichten):\n{2}\n\nÖffne ihn auf dem Handy und leg die Seite auf den Startbildschirm. Bitte gib "
                 "den Link nicht weiter.",
    },
    # sample values of the preview
    "own_sample_name": {"en": "Erika Mustermann", "de": "Erika Mustermann"},
    "own_sample_first_name": {"en": "Erika", "de": "Erika"},
    "own_sample_names": {"en": "Erika Mustermann, Max Mustermann", "de": "Erika Mustermann, Max Mustermann"},
    "own_sample_address": {"en": "erika@club.example", "de": "erika@verein.example"},
    "own_sample_mandate": {"en": "M-2027-0042", "de": "M-2027-0042"},
    "own_sample_account": {"en": "DE…3000", "de": "DE…3000"},
    "own_sample_about": {"en": "Mia Mustermann", "de": "Mia Mustermann"},
    # errors
    "own_text_unknown": {"en": "There is no own text “{0}”.", "de": "Einen eigenen Text „{0}“ gibt es nicht."},
    "own_text_placeholder_unknown": {
        "en": "Unknown placeholder {0}; this text knows {1}.",
        "de": "Unbekannter Platzhalter {0}; dieser Text kennt {1}.",
    },
    "own_text_placeholder_missing": {
        "en": "The text needs the placeholder {0}.", "de": "Der Text braucht den Platzhalter {0}.",
    },
    "own_text_braces": {
        "en": "Curly braces only around the name of a placeholder of this text.",
        "de": "Geschweifte Klammern nur um den Namen eines Platzhalters dieses Textes.",
    },
    "own_text_too_long": {
        "en": "The text may have at most {0} characters.", "de": "Der Text darf höchstens {0} Zeichen haben.",
    },
    "own_text_one_line": {
        "en": "This text is one line (a subject or a footer line).",
        "de": "Dieser Text ist eine Zeile (ein Betreff oder eine Fußzeile).",
    },
    "own_text_control": {
        "en": "The text may hold line breaks, but no tabs or other control characters.",
        "de": "Der Text darf Zeilenumbrüche enthalten, aber keine Tabulatoren oder anderen Steuerzeichen.",
    },
    # --- the letterhead (letterhead.py) ---
    "lh_page_of": {"en": "Page {0} of", "de": "Seite {0} von"},
    "lh_preview_title": {"en": "Letterhead preview", "de": "Vorschau des Briefkopfs"},
    "lh_preview_section": {"en": "Sample", "de": "Beispiel"},
    "lh_preview_text": {
        "en": "This page shows the club's letterhead as every PDF of Vereinsheim uses it: payment requests, "
              "reminders, receipts, statements, the cash book and the signed documents.",
        "de": "Diese Seite zeigt den Briefkopf des Vereins, wie ihn jedes PDF von Vereinsheim nutzt: "
              "Zahlungsaufforderungen, Erinnerungen, Quittungen, Abrechnungen, das Kassenbuch und die "
              "unterschriebenen Dokumente.",
    },
    "lh_preview_amount": {"en": "Amount", "de": "Betrag"},
    "lh_sample_recipient": {
        "en": "Erika Mustermann\nSample Street 1\n12345 Sampletown",
        "de": "Erika Mustermann\nMusterstraße 1\n12345 Musterstadt",
    },
    "lh_too_many_lines": {
        "en": "At most {0} lines of {1} characters each.", "de": "Höchstens {0} Zeilen mit je {1} Zeichen.",
    },
    # --- receipt numbers ---
    "receipt_format_bad": {
        "en": "The number format needs {0} and may hold {1}; other curly braces are not allowed.",
        "de": "Das Nummernformat braucht {0} und darf {1} enthalten; andere geschweifte Klammern gehen nicht.",
    },
    # --- petty cash vouchers (pettycash_entry_voucher) ---
    "voucher_title_in": {"en": "Cash receipt {0}", "de": "Kassenbeleg {0}"},
    "voucher_title_out": {"en": "Cash payment voucher {0}", "de": "Auszahlungsbeleg {0}"},
    "voucher_reversed": {"en": "reversed", "de": "storniert"},
    "voucher_entry": {"en": "Entry", "de": "Buchung"},
    "voucher_box": {"en": "Cash box", "de": "Kasse"},
    "voucher_day": {"en": "Day", "de": "Tag"},
    "voucher_kind_in": {"en": "Income", "de": "Einnahme"},
    "voucher_kind_out": {"en": "Expense", "de": "Ausgabe"},
    "voucher_kind": {"en": "Type", "de": "Art"},
    "voucher_amount": {"en": "Amount", "de": "Betrag"},
    "voucher_text": {"en": "Text", "de": "Text"},
    "voucher_category": {"en": "Category", "de": "Kategorie"},
    "voucher_booked_by": {"en": "Booked by", "de": "Gebucht von"},
    "voucher_receipt": {"en": "Receipt", "de": "Beleg"},
    "voucher_receipt_yes": {"en": "attached in the cash book", "de": "im Kassenbuch hinterlegt"},
    "voucher_receipt_no": {"en": "none (this voucher stands in for it)", "de": "keiner (dieser Beleg ersetzt ihn)"},
    "voucher_signatures": {"en": "Signatures", "de": "Unterschriften"},
    "voucher_sign_in": {"en": "Paid in by", "de": "Eingezahlt von"},
    "voucher_sign_out": {"en": "Received by", "de": "Erhalten von"},
    "voucher_sign_keeper": {"en": "For the club", "de": "Für den Verein"},
    "voucher_file": {"en": "voucher", "de": "kassenbeleg"},
    # --- the terms (terms.py) ---
    "terms_title_terms": {"en": "Terms of use", "de": "Nutzungsbedingungen"},
    "terms_title_privacy": {"en": "Privacy notice", "de": "Datenschutzerklärung"},
    "terms_title_imprint": {"en": "Imprint", "de": "Impressum"},
    "terms_version": {"en": "Version {0} of {1}", "de": "Fassung {0} vom {1}"},
    "terms_reserved": {
        "en": "The terms of use are published under Settings › Terms (topic “terms”).",
        "de": "Die Nutzungsbedingungen werden unter Einstellungen › Bedingungen veröffentlicht (Thema „terms“).",
    },
    "terms_bad_link": {
        "en": "A link starts with https:// (another site) or / (a page of this site).",
        "de": "Ein Link beginnt mit https:// (andere Seite) oder / (eine Seite dieser Website).",
    },
    "terms_empty": {
        "en": "Please write the text in at least one language, or give a link.",
        "de": "Bitte den Text in mindestens einer Sprache schreiben oder einen Link angeben.",
    },
    "terms_nothing": {
        "en": "Nothing is published here; there is nothing to remove.",
        "de": "Hier ist nichts veröffentlicht; es gibt nichts zu entfernen.",
    },
    "terms_link_text": {
        "en": "The text is published at {0}.", "de": "Der Text ist unter {0} veröffentlicht.",
    },
}

# Informal variants of texts kept elsewhere (their "de" is the formal one).
INFORMAL: dict[str, str] = {
    "consent_required": "Bitte „{0}“ zustimmen; ohne diese Zustimmung kann der Verein dich nicht aufnehmen.",
    "mail_footer_member": "Du erhältst diese Nachricht als Mitglied von {0}.",
    "mail_footer_contact": "Du erhältst diese Nachricht als Kontakt von {0} bei {1}.",
    "pr_transfer_intro": "Bitte überweise {0} bis zum {1} mit der Referenz auf das unten genannte Konto des Vereins.",
    "pr_cash_intro": "Bitte zahle {0} bis zum {1} bar beim Verein und nenne dabei die Referenz.",
    "pr_qr_epc": "Scanne den Code mit deiner Banking-App, dann füllt sie die Überweisung aus (EPC-QR-Code, "
                 "„GiroCode“).",
    "pr_qr_swiss": "Bezahle mit der QR-Rechnung unten (QR-Code mit der Banking-App scannen).",
    "pr_mail_qr": "Der QR-Code für deine Banking-App hängt als Bild an.",
    "pr_mail_hello": "Hallo {0},",
    "pr_reminder_text1": "Wir haben die Zahlung des unten genannten Betrags noch nicht vollständig erhalten. "
                         "Vielleicht ist es untergegangen; bitte zahle den offenen Betrag. Hast du in den letzten "
                         "Tagen gezahlt, danke, dann ist dieses Schreiben erledigt.",
    "pr_reminder_text2": "Trotz unserer Erinnerung ist der unten genannte Betrag noch offen. Bitte zahle ihn bis zum "
                         "genannten Tag. Wenn das nicht auf einmal geht, sprich bitte mit dem Vorstand.",
    "cp_mail_subject": "{0}: deine Übungsleiter-Abrechnung {1}",
    "cp_mail_hello": "Hallo {0},",
    "cp_mail_body": "hier ist deine Übungsleiter-Abrechnung für {0}; der Verein überweist den Betrag am {1}.",
    "cp_mail_attached": "Deine Abrechnung mit jeder Einheit hängt an.",
    "att_not_own_group": "Das ist keine deiner Gruppen.",
    "coach_pin_required": "Gib die PIN deines Links ein.",
    "comp_not_own_group": "Dieser Wettkampf gehört zu keiner deiner Gruppen.",
    "wh_not_family": "Nur für dich selbst oder deine Familie.",
}
