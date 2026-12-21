"""Server texts of honours (merged into `app.i18n.MESSAGES`; English base, German complete). The certificate speaks
about the member, not to them, so it reads the same in both German forms."""

MESSAGES: dict[str, dict[str, str]] = {
    # errors
    "ho_unknown_placeholder": {"en": "“{{{0}}}” is no placeholder: use {{name}}, {{honour}}, {{years}}, {{date}}, "
                                     "{{club}} or {{reason}}.",
                               "de": "„{{{0}}}“ ist kein Platzhalter: {{name}}, {{honour}}, {{years}}, {{date}}, "
                                     "{{club}} oder {{reason}} verwenden."},
    "ho_unknown_topic": {"en": "This consent topic is not asked (any more).",
                         "de": "Dieses Zustimmungsthema wird nicht (mehr) abgefragt."},
    "ho_type_exists": {"en": "There is a kind of honour “{0}” already.", "de": "Es gibt schon eine Ehrung „{0}“."},
    "ho_type_used": {"en": "Members received this honour: switch it off instead.",
                     "de": "Mitglieder haben diese Ehrung erhalten: stattdessen abschalten."},
    "ho_unknown_type": {"en": "This kind of honour does not exist.", "de": "Diese Ehrung gibt es nicht."},
    "ho_years_needed": {"en": "An anniversary or a birthday needs its years.",
                        "de": "Ein Jubiläum oder ein Geburtstag braucht die Zahl der Jahre."},
    "ho_honoured_already": {"en": "The member was honoured for {0} years already.",
                            "de": "Das Mitglied wurde für {0} Jahre schon geehrt."},
    "ho_fees_off": {"en": "Fee exemptions belong to the module “Fees”, which is off.",
                    "de": "Beitragsfreiheit gehört zum Modul „Beiträge“, das ausgeschaltet ist."},
    "ho_no_exempt": {"en": "This kind of honour does not exempt from fees.",
                     "de": "Diese Ehrung stellt nicht beitragsfrei."},
    # certificate
    "ho_certificate": {"en": "Certificate", "de": "Urkunde"},
    "ho_certificate_text": {
        "en": "{club} awards\n\n{name}\n\nthe {honour} for {years} years of loyal membership.\n\nWith thanks and "
              "recognition.",
        "de": "{club} verleiht\n\n{name}\n\ndie {honour} für {years} Jahre treue Mitgliedschaft.\n\nMit Dank und "
              "Anerkennung."},
    "ho_file_certificate": {"en": "certificate", "de": "urkunde"},
    # the list for the general assembly
    "ho_col_name": {"en": "Name", "de": "Name"},
    "ho_col_honour": {"en": "Honour", "de": "Ehrung"},
    "ho_col_occasion": {"en": "Occasion", "de": "Anlass"},
    "ho_col_day": {"en": "Day", "de": "Tag"},
    "ho_col_reason": {"en": "Reason", "de": "Begründung"},
    "ho_occasion_anniversary": {"en": "{0} years of membership", "de": "{0} Jahre Mitgliedschaft"},
    "ho_occasion_birthday": {"en": "Birthday ({0})", "de": "{0}. Geburtstag"},
    "ho_occasion_other": {"en": "Other occasion", "de": "Sonstiger Anlass"},
    "ho_not_yet": {"en": "(to be honoured)", "de": "(noch zu ehren)"},
    "ho_file_assembly": {"en": "honours", "de": "ehrungen"},
    "ho_sheet_honours": {"en": "Honours", "de": "Ehrungen"},
    "ho_pdf_assembly": {"en": "Honours {0}", "de": "Ehrungen {0}"},
    "ho_pdf_given": {"en": "Honoured", "de": "Geehrt"},
    "ho_pdf_open": {"en": "Anniversaries not honoured yet", "de": "Noch nicht geehrte Jubiläen"},
    "ho_pdf_footer": {"en": "{0} · honours · made on {1}", "de": "{0} · Ehrungen · erstellt am {1}"},
}
