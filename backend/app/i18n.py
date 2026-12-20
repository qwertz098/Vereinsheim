"""Texts the server makes itself: error messages and, later, e-mails and generated documents (conventions, section 1).

English is the base, German the first translation and always complete (`tests/test_basics.py`). The web app shows
these texts as they come (the request's Accept-Language picks the language), so they exist only here. A missing
language falls back to English. Another language is one more key per entry, nothing else.
"""

import re
from typing import Any

LANGUAGES = ("en", "de")
DEFAULT = "en"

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
    "csrf": {
        "en": "Request refused. Reload the page and try again.",
        "de": "Anfrage abgelehnt. Seite neu laden und erneut versuchen.",
    },
    "weak_password": {
        "en": "The password needs at least {0} characters.",
        "de": "Das Passwort braucht mindestens {0} Zeichen.",
    },
    "login_taken": {"en": "The username “{0}” is taken.", "de": "Der Benutzername „{0}“ ist schon vergeben."},
    "last_admin": {
        "en": "The last active administrator cannot be removed or disabled.",
        "de": "Der letzte aktive Verwaltungsnutzer kann nicht entfernt oder gesperrt werden.",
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
        "de": "Bitte „{0}“ zustimmen; ohne diese Zustimmung kann der Verein dich nicht aufnehmen.",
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
    "internal": {"en": "Something went wrong on the server.", "de": "Auf dem Server ist etwas schiefgegangen."},
}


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
    m = _DAY.match(arg) if isinstance(arg, str) else None
    if m is None:
        return arg
    y, mo, d = m.groups()
    return f"{d}.{mo}.{y}" if lang == "de" else f"{mo}/{d}/{y}"


def message(code: str, lang: str, *args: Any) -> str:
    texts = MESSAGES.get(code)
    if texts is None:
        return code
    template = texts.get(lang) or texts[DEFAULT]
    return template.format(*(_shown(a, lang) for a in args)) if args else template
