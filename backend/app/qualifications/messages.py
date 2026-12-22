"""Server texts of qualifications (merged into `app.i18n.MESSAGES`; English base, German complete). Texts that
address a person come in both German forms: "de" formal (Sie), "de@du" informal (du)."""

MESSAGES: dict[str, dict[str, str]] = {
    # errors
    "qual_lead_blocked": {
        "en": "Without a valid extended police certificate (or the self-declaration the settings accept) nobody "
              "becomes coach or helper of a group with minors: {0}. Note it under Qualifications first.",
        "de": "Ohne gültiges erweitertes Führungszeugnis (oder die Selbstverpflichtung, die die Einstellungen "
              "zulassen) wird niemand Übungsleiter oder Helfer einer Gruppe mit Minderjährigen: {0}. Zuerst unter "
              "Qualifikationen vermerken."},
    "qual_type_exists": {"en": "There is a kind “{0}” already.", "de": "Es gibt schon eine Art „{0}“."},
    "qual_type_used": {"en": "Somebody holds this kind of qualification: switch it off instead of deleting it.",
                       "de": "Jemand hat diese Qualifikation: abschalten statt löschen."},
    "qual_unknown_type": {"en": "This kind of qualification does not exist or is switched off.",
                          "de": "Diese Art Qualifikation gibt es nicht oder sie ist abgeschaltet."},
    "qual_obtained_future": {"en": "The day it was obtained lies in the future.",
                             "de": "Der Tag des Erwerbs liegt in der Zukunft."},
    "qual_until_before": {"en": "“Valid until” lies before the day it was obtained.",
                          "de": "„Gültig bis“ liegt vor dem Tag des Erwerbs."},
    "qual_already_renewed": {"en": "This qualification was renewed already; renew the newest one.",
                             "de": "Diese Qualifikation wurde schon verlängert; die neueste verlängern."},
    "qual_renewal_before": {"en": "A renewal cannot lie before the day the qualification was obtained.",
                            "de": "Eine Verlängerung kann nicht vor dem Erwerb liegen."},
    "qual_obtained_after_renewal": {"en": "This qualification was renewed on {0}; it cannot be obtained after that.",
                                    "de": "Diese Qualifikation wurde am {0} verlängert; der Erwerb kann nicht danach "
                                          "liegen."},
    "qual_renewed_kind": {"en": "The kind stays while the qualification is part of a history of renewals; delete the "
                                "wrong entry and add a new one.",
                          "de": "Die Art bleibt, solange die Qualifikation zu einem Verlauf von Verlängerungen gehört; "
                                "den falschen Eintrag löschen und neu anlegen."},
    "qual_seen_future": {"en": "The day it was seen lies in the future.",
                         "de": "Der Tag der Einsichtnahme liegt in der Zukunft."},
    "qual_issued_missing": {"en": "A police certificate needs its date of issue.",
                            "de": "Ein Führungszeugnis braucht sein Ausstellungsdatum."},
    "qual_issued_after_seen": {"en": "The certificate cannot be issued after it was seen.",
                               "de": "Das Führungszeugnis kann nicht nach der Einsichtnahme ausgestellt sein."},
    "qual_certificate_too_old": {
        "en": "The certificate was more than {0} months old when it was seen; ask for a new one.",
        "de": "Das Führungszeugnis war bei der Einsichtnahme älter als {0} Monate; ein neues anfordern."},
    # shipped kinds (named in the caller's language when added)
    "qual_type_c": {"en": "Coach C licence (DOSB)", "de": "Trainer-C-Lizenz (DOSB)"},
    "qual_type_b": {"en": "Coach B licence (DOSB)", "de": "Trainer-B-Lizenz (DOSB)"},
    "qual_type_a": {"en": "Coach A licence (DOSB)", "de": "Trainer-A-Lizenz (DOSB)"},
    "qual_type_juleica": {"en": "Youth leader card (Juleica)", "de": "Jugendleiter-Card (Juleica)"},
    "qual_type_first_aid": {"en": "First aid course", "de": "Erste-Hilfe-Kurs"},
    "qual_type_lifeguard": {"en": "Lifeguard (DLRG silver)", "de": "Rettungsschwimmer (DLRG Silber)"},
    "qual_type_referee": {"en": "Referee licence", "de": "Schiedsrichter-Lizenz"},
    "qual_role_coach": {"en": "Coach", "de": "Übungsleitung"},
    "qual_role_helper": {"en": "Helper", "de": "Helfer/in"},
    "qual_deleted_person": {"en": "(deleted person)", "de": "(gelöschte Person)"},
    # reminders (to the person: both German forms)
    "qual_mail_log_subject": {"en": "{0}: reminders of qualifications", "de": "{0}: Erinnerungen an Qualifikationen"},
    "qual_mail_log_body": {"en": "Reminders of qualifications and police certificates of {0} (each person their own).",
                           "de": "Erinnerungen an Qualifikationen und Führungszeugnisse vom {0} (jede Person ihre "
                                 "eigene)."},
    "qual_mail_certificate": {"en": "extended police certificate", "de": "erweitertes Führungszeugnis"},
    "qual_mail_declaration": {"en": "self-declaration (child protection)", "de": "Selbstverpflichtung (Kinderschutz)"},
    "qual_mail_gone": {"en": "Reminder withdrawn", "de": "Erinnerung zurückgezogen"},
    "qual_mail_subject": {"en": "{0}: your {1}", "de": "{0}: Ihr Nachweis „{1}“",
                          "de@du": "{0}: dein Nachweis „{1}“"},
    "qual_mail_hello": {"en": "Hello {0},", "de": "Guten Tag {0},", "de@du": "Hallo {0},"},
    "qual_mail_body_due": {
        "en": "your {0} is valid until {1}. Please think of renewing it in time.",
        "de": "Ihr Nachweis „{0}“ ist gültig bis {1}. Bitte denken Sie rechtzeitig an die Verlängerung.",
        "de@du": "dein Nachweis „{0}“ ist gültig bis {1}. Bitte denk rechtzeitig an die Verlängerung."},
    "qual_mail_body_expired": {
        "en": "your {0} was valid until {1} and has expired.",
        "de": "Ihr Nachweis „{0}“ war gültig bis {1} und ist abgelaufen.",
        "de@du": "dein Nachweis „{0}“ war gültig bis {1} und ist abgelaufen."},
    "qual_mail_record_how": {
        "en": "Once renewed, show the new card or certificate to the board so it can note it.",
        "de": "Nach der Verlängerung zeigen Sie die neue Karte oder Urkunde bitte dem Vorstand, damit er sie "
              "einträgt.",
        "de@du": "Nach der Verlängerung zeig die neue Karte oder Urkunde bitte dem Vorstand, damit er sie einträgt."},
    "qual_mail_certificate_how": {
        "en": "The board or the child protection officer gives you a letter for the free application at the "
              "registration office; please show the new certificate within {0} months of its issue.",
        "de": "Der Vorstand oder die Ansprechperson für Kinderschutz gibt Ihnen ein Schreiben für den kostenfreien "
              "Antrag beim Bürgeramt; bitte zeigen Sie das neue Führungszeugnis innerhalb von {0} Monaten nach "
              "der Ausstellung vor.",
        "de@du": "Der Vorstand oder die Ansprechperson für Kinderschutz gibt dir ein Schreiben für den kostenfreien "
                 "Antrag beim Bürgeramt; bitte zeig das neue Führungszeugnis innerhalb von {0} Monaten nach der "
                 "Ausstellung vor."},
    "qual_mail_declaration_how": {
        "en": "Please sign a new self-declaration with the board or the child protection officer.",
        "de": "Bitte unterschreiben Sie beim Vorstand oder der Ansprechperson für Kinderschutz eine neue "
              "Selbstverpflichtung.",
        "de@du": "Bitte unterschreib beim Vorstand oder der Ansprechperson für Kinderschutz eine neue "
                 "Selbstverpflichtung."},
    # the board's digest
    "qual_digest_subject": {"en": "{0}: qualifications due", "de": "{0}: fällige Qualifikationen"},
    "qual_digest_intro": {"en": "New on {0} in Vereinsheim's qualifications:",
                          "de": "Neu am {0} bei den Qualifikationen in Vereinsheim:"},
    "qual_digest_expired": {"en": "Expired:", "de": "Abgelaufen:"},
    "qual_digest_due": {"en": "Due soon:", "de": "Bald fällig:"},
    "qual_digest_missing": {"en": "Proof missing (coach or helper of a group with minors):",
                            "de": "Nachweis fehlt (Übungsleitung oder Helfer einer Gruppe mit "
                                  "Minderjährigen):"},
    "qual_digest_outro": {"en": "Details under Qualifications in the administration.",
                          "de": "Einzelheiten unter Qualifikationen in der Verwaltung."},
    "qual_digest_footer": {"en": "This message goes to the administrators of {0} who look after qualifications.",
                           "de": "Diese Nachricht geht an die Verwaltungsnutzer von {0}, die Qualifikationen "
                                 "betreuen."},
    # the invitation letter (§ 30a (2) BZRG), always made in German for the registration office; to the person: both
    # German forms where it addresses them
    "qual_letter_title": {"en": "Request for an extended police certificate (§ 30a (2) BZRG)",
                          "de": "Aufforderung zur Vorlage eines erweiterten Führungszeugnisses (§ 30a Abs. 2 BZRG)"},
    "qual_letter_file": {"en": "police-certificate-request", "de": "Aufforderung-Fuehrungszeugnis"},
    "qual_letter_person": {"en": "Person", "de": "Person"},
    "qual_letter_name": {"en": "Name", "de": "Name"},
    "qual_letter_born": {"en": "Born", "de": "Geboren am"},
    "qual_letter_address": {"en": "Address", "de": "Anschrift"},
    "qual_letter_activity": {"en": "Activity", "de": "Tätigkeit"},
    "qual_letter_activity_general": {"en": "work with children and young people in the club",
                                     "de": "Kinder- und Jugendarbeit im Verein"},
    "qual_letter_confirmation": {"en": "Confirmation", "de": "Bestätigung"},
    "qual_letter_confirm": {
        "en": "{0} confirms that the person named above supervises, looks after, educates or trains minors for the "
              "club, or is to do so, or has comparable contact with them (§ 72a SGB VIII). For this the club needs "
              "an extended police certificate under § 30a (1) no. 2 BZRG; the requirements of § 30a (1) BZRG are "
              "met.",
        "de": "{0} bestätigt, dass die oben genannte Person für den Verein Minderjährige beaufsichtigt, betreut, "
              "erzieht oder ausbildet oder dies tun soll oder einen vergleichbaren Kontakt zu ihnen hat (§ 72a SGB "
              "VIII). Dafür benötigt der Verein ein erweitertes Führungszeugnis nach § 30a Abs. 1 Nr. 2 BZRG; die "
              "Voraussetzungen des § 30a Abs. 1 BZRG liegen vor."},
    "qual_letter_volunteer": {
        "en": "The activity is voluntary (honorary) for a non-profit club. We ask for the certificate to be issued "
              "free of charge.",
        "de": "Die Tätigkeit wird ehrenamtlich für einen gemeinnützigen Verein ausgeübt. Wir bitten um "
              "Gebührenbefreiung."},
    "qual_letter_paid": {"en": "The activity is paid; the usual fee applies.",
                         "de": "Die Tätigkeit wird vergütet; die übliche Gebühr fällt an."},
    "qual_letter_how": {
        "en": "Please apply for the certificate with this letter at your registration office or online at the "
              "Federal Office of Justice, and show it to the club within {0} months after it is issued.",
        "de": "Bitte beantragen Sie das Führungszeugnis mit diesem Schreiben beim Bürgeramt oder online beim "
              "Bundesamt für Justiz und zeigen Sie es dem Verein innerhalb von {0} Monaten nach der Ausstellung "
              "vor.",
        "de@du": "Bitte beantrage das Führungszeugnis mit diesem Schreiben beim Bürgeramt oder online beim "
                 "Bundesamt für Justiz und zeig es dem Verein innerhalb von {0} Monaten nach der Ausstellung vor."},
    "qual_letter_privacy": {
        "en": "The club only notes that it has seen the certificate, its date of issue and whether it contains "
              "relevant entries (§ 72a (5) SGB VIII); it keeps no copy. These notes are deleted {0} months after "
              "the activity ends at the latest.",
        "de": "Der Verein vermerkt nur, dass er das Führungszeugnis eingesehen hat, das Ausstellungsdatum und ob "
              "es einschlägige Eintragungen enthält (§ 72a Abs. 5 SGB VIII); eine Kopie behält er nicht. Diese "
              "Vermerke werden spätestens {0} Monate nach dem Ende der Tätigkeit gelöscht."},
    "qual_letter_privacy_at_once": {
        "en": "The club only notes that it has seen the certificate, its date of issue and whether it contains "
              "relevant entries (§ 72a (5) SGB VIII); it keeps no copy. These notes are deleted as soon as the "
              "activity ends.",
        "de": "Der Verein vermerkt nur, dass er das Führungszeugnis eingesehen hat, das Ausstellungsdatum und ob "
              "es einschlägige Eintragungen enthält (§ 72a Abs. 5 SGB VIII); eine Kopie behält er nicht. Diese "
              "Vermerke werden gelöscht, sobald die Tätigkeit endet."},
    "qual_letter_for_club": {"en": "For the club", "de": "Für den Verein"},
    "qual_letter_place_date": {"en": "Place, date", "de": "Ort, Datum"},
    "qual_letter_signature": {"en": "Signature for {0}", "de": "Unterschrift für {0}"},
}
