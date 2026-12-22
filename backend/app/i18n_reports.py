"""Server texts of the module "exports" (exports.py, statistics.py), merged into `i18n.MESSAGES`: errors, column
headers and the titles in files. Same rules as there (English base, German complete)."""


def _t(en: str, de: str) -> dict[str, str]:
    return {"en": en, "de": de}


REPORT_MESSAGES: dict[str, dict[str, str]] = {
    # errors
    "export_iban_forbidden": _t(
        "Only the board and the treasurer may export full IBANs.",
        "Vollständige IBANs dürfen nur Vorstand und Kasse exportieren.",
    ),
    "export_not_ready": _t("The export is still being prepared.", "Der Export wird noch vorbereitet."),
    "export_gone": _t(
        "The export was not fetched within an hour and has been deleted. Please export again.",
        "Der Export wurde nicht innerhalb einer Stunde abgeholt und ist gelöscht. Bitte neu exportieren.",
    ),
    "export_preset_name": _t("A preset needs a name.", "Eine Vorlage braucht einen Namen."),
    "export_preset_duplicate": _t(
        "There is already a preset with this name; please choose another one.",
        "Es gibt schon eine Vorlage mit diesem Namen; bitte einen anderen wählen.",
    ),
    # files
    "export_file": _t("members", "mitglieder"),
    "export_sheet": _t("Members", "Mitglieder"),
    "export_preset_federation": _t(
        "Report to the sports federation (birth year, gender, department)",
        "Meldung Landessportbund (Jahrgang, Geschlecht, Abteilung)",
    ),
    "export_preset_contacts": _t("Contact list", "Kontaktliste"),
    "export_col_member_no": _t("Member no.", "Mitgliedsnr."),
    "export_col_last_name": _t("Last name", "Nachname"),
    "export_col_first_name": _t("First name", "Vorname"),
    "export_col_birth_date": _t("Birth date", "Geburtsdatum"),
    "export_col_birth_year": _t("Birth year", "Jahrgang"),
    "export_col_age": _t("Age", "Alter"),
    "export_col_gender": _t("Gender", "Geschlecht"),
    "export_col_street": _t("Street", "Straße"),
    "export_col_postcode": _t("Postcode", "PLZ"),
    "export_col_city": _t("City", "Ort"),
    "export_col_country": _t("Country", "Land"),
    "export_col_phone": _t("Phone", "Telefon"),
    "export_col_email": _t("E-mail", "E-Mail"),
    "export_col_language": _t("Language", "Sprache"),
    "export_col_joined_on": _t("Joined", "Eintritt"),
    "export_col_notice_on": _t("Notice received", "Kündigung eingegangen"),
    "export_col_left_on": _t("Left", "Austritt"),
    "export_col_paused_from": _t("Resting from", "Ruht ab"),
    "export_col_paused_until": _t("Resting until", "Ruht bis"),
    "export_col_status": _t("Status", "Status"),
    "export_col_family": _t("Family", "Familie"),
    "export_col_departments": _t("Departments", "Abteilungen"),
    "export_col_groups": _t("Groups", "Gruppen"),
    "export_col_category": _t("Fee category", "Beitragskategorie"),
    "export_col_account_holder": _t("Account holder", "Kontoinhaber"),
    "export_col_iban": _t("IBAN", "IBAN"),
    "export_col_bic": _t("BIC", "BIC"),
    "export_col_mandate_ref": _t("Mandate reference", "Mandatsreferenz"),
    "export_col_mandate_signed_on": _t("Mandate signed", "Mandat unterschrieben"),
    "member_status_upcoming": _t("joins later", "tritt später ein"),
    "member_status_active": _t("active", "aktiv"),
    "member_status_leaving": _t("leaving", "gekündigt"),
    "member_status_left": _t("left", "ausgetreten"),
    "member_status_withdrawn": _t("withdrawn", "zurückgetreten"),
    "gender_f": _t("female", "weiblich"),
    "gender_m": _t("male", "männlich"),
    "gender_d": _t("diverse", "divers"),
    "gender_unknown": _t("not given", "ohne Angabe"),
    # statistics
    "stats_title": _t("Statistics of the membership", "Mitgliederstatistik"),
    "stats_file": _t("statistics", "statistik"),
    "stats_overview": _t("Overview", "Überblick"),
    "stats_as_of": _t("As of", "Stichtag"),
    "stats_paused": _t("of them resting", "davon ruhend"),
    "stats_total": _t("Total", "Gesamt"),
    "stats_count": _t("Members", "Mitglieder"),
    "stats_average_age": _t("Average age", "Durchschnittsalter"),
    "stats_average_years": _t(
        "Average years of membership (all periods)", "Durchschnittliche Mitgliedsjahre (alle Zeiten)"
    ),
    "stats_by_department": _t("Departments", "Abteilungen"),
    "stats_by_group": _t("Groups", "Gruppen"),
    "stats_by_category": _t("Fee categories", "Beitragskategorien"),
    "stats_by_gender": _t("Gender", "Geschlecht"),
    "stats_by_age_band": _t("Age bands", "Altersgruppen"),
    "stats_age_distribution": _t("Age distribution", "Altersverteilung"),
    "stats_by_duration": _t("Years of membership (all periods)", "Mitgliedsjahre (alle Zeiten)"),
    "stats_by_duration_current": _t("Years of the current membership", "Jahre der laufenden Mitgliedschaft"),
    "stats_average_years_current": _t(
        "Average years of the current membership", "Durchschnittliche Jahre der laufenden Mitgliedschaft"
    ),
    "stats_years": _t("Joins and leaves", "Ein- und Austritte"),
    "stats_year": _t("Year", "Jahr"),
    "stats_joined": _t("Joined", "Eintritte"),
    "stats_left": _t("Left", "Austritte"),
    "stats_on_january_1": _t("Members on 1 January", "Mitglieder am 1. Januar"),
    "stats_age_band": _t("Age", "Alter"),
    "stats_no_department": _t("without department", "ohne Abteilung"),
    "stats_standard_rate": _t("standard rate", "Normalbeitrag"),
    "stats_no_birthday": _t("without birthday", "ohne Geburtstag"),
    "stats_under_one_year": _t("under 1", "unter 1"),
    "stats_whole_club": _t("Whole club", "Gesamtverein"),
    "report_title": _t(
        "Federation report (members by age and gender)", "Bestandserhebung (Mitglieder nach Alter und Geschlecht)"
    ),
    "report_file": _t("federation-report", "bestandserhebung"),
}
