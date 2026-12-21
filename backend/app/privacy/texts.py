"""The privacy notice as Markdown, in German and English (GDPR Art. 13 and 14). A generated document, kept here as a
whole (like setup_prompt.py) rather than in sentences in i18n.py: each paragraph must read as one piece.

`MODULE_TEXTS` holds the paragraph of each optional module; it is used only when the module is on. Every module of
`modules.MODULES` needs one (tests/test_privacy.py fails otherwise): a new module that processes personal data writes
its paragraph here; one that does not returns "".

German texts address the reader in the club's form: neutral where that reads well, else `_l(lang, de, en, du)` with the
informal variant (`lang` is then "de@du", as in i18n.py; a test checks that no text mixes the forms).

What the board answered is put in as text, never as Markdown (`esc`): an address cannot add a link or a heading. Only
the field `extra` is the board's own Markdown; the renderer of the website shows it safely either way.
"""

import re
from collections.abc import Callable
from datetime import date

from ..dates import shown
from .answers import Answers
from .authorities import AUTHORITIES
from .facts import Facts

LANGS = ("de", "en")
INFORMAL = "de@du"  # German for clubs that address their members informally (only inside this module)
_SPECIAL = re.compile(r"([\\`*_\[\]#!|<>~&])")
_LINE_START = re.compile(r"^(\d+)([.)])|^([-+=])")


def esc(text: str) -> str:
    """Plain text for Markdown: every character with a meaning escaped, lines kept as hard breaks."""
    lines = [_LINE_START.sub(lambda m: f"{m.group(1)}\\{m.group(2)}" if m.group(1) else f"\\{m.group(3)}",
                             _SPECIAL.sub(r"\\\1", line.strip()))
             for line in text.replace("\r\n", "\n").split("\n")]
    return "  \n".join(line for line in lines if line)


def _l(lang: str, de: str, en: str, du: str = "") -> str:
    """The text in `lang`: "de" (formal or neutral), "de@du" (`du`, the informal variant, if the text has one), "en"."""
    if lang == INFORMAL:
        return du or de
    return de if lang == "de" else en


def _day(d: date, lang: str) -> str:
    return shown(d.isoformat(), "en" if lang == "en" else "de")


# --- module paragraphs ------------------------------------------------------------------------------------------------

def _fees(f: Facts, a: Answers, lang: str) -> str:
    sepa = _l(lang,
              " Für die SEPA-Lastschrift geben wir Name, IBAN, Mandatsreferenz, Betrag und Verwendungszweck an unsere "
              "Bank weiter, die sie an die Bank des Zahlungspflichtigen übermittelt. Einen geänderten "
              "Einzugsbetrag kündigen wir vorher an.",
              " For SEPA direct debits we pass name, IBAN, mandate reference, amount and remittance information to "
              "our bank, which sends them to the payer's bank. You receive a pre-notification when an amount "
              "changes.") if f.sepa else ""
    return _l(lang,
              "**Beiträge und Zahlungen.** Wir verarbeiten Beitragsart und -höhe, Bankverbindung (Kontoinhaber, IBAN, "
              "BIC), SEPA-Lastschriftmandate, Zahlungseingänge aus Kontoauszügen, offene Beträge, Quittungen, "
              "Zahlungsaufforderungen und Mahnungen. Zweck ist der Einzug der Beiträge und die Buchführung des "
              "Vereins; Rechtsgrundlage ist Art. 6 Abs. 1 lit. b DSGVO, für die Aufbewahrung der Buchungsbelege "
              "Art. 6 Abs. 1 lit. c DSGVO in Verbindung mit § 147 AO. IBANs speichern wir verschlüsselt." + sepa,
              "**Fees and payments.** We process the kind and amount of fees, bank details (account holder, IBAN, "
              "BIC), SEPA direct debit mandates, payments from bank statements, open amounts, receipts, payment "
              "requests and reminders. The purpose is collecting fees and keeping the club's books; the legal basis "
              "is Art. 6(1)(b) GDPR, for keeping the records Art. 6(1)(c) GDPR with § 147 of the German Fiscal Code "
              "(AO). IBANs are stored encrypted." + sepa)


def _portal(f: Facts, a: Answers, lang: str) -> str:
    return _l(lang,
              "**Aufnahmeantrag online.** Wer über unser Aufnahmeportal Mitglied werden möchte, gibt dort die Daten "
              "der Mitgliederverwaltung, auf Wunsch die Bankverbindung mit dem Lastschriftmandat, und seine "
              "Antworten zu Einwilligungen an. Wir nutzen sie zur Entscheidung über die Aufnahme (Art. 6 Abs. 1 "
              "lit. b DSGVO). "
              f"Anträge, die wir nicht annehmen, löschen wir nach {f.signup_keep_days} Tagen.",
              "**Online membership application.** Whoever applies through our sign-up portal enters the data of the "
              "member list, if they wish their bank details with the direct debit mandate, and their answers to "
              "consents. We use them to decide on the application (Art. 6(1)(b) GDPR). Applications we do not "
              f"accept are deleted after {f.signup_keep_days} days.")


def _attendance(f: Facts, a: Answers, lang: str) -> str:
    return _l(lang,
              "**Anwesenheitslisten.** Übungsleiter führen über einen persönlichen Link (mit PIN, auch als App auf dem "
              "Telefon) die Anwesenheit ihrer Gruppen; sie sehen dabei die Namen der Teilnehmer und, soweit diese "
              "eingewilligt haben, deren Kontaktdaten. Zweck sind die Aufsicht im Training, Nachweise gegenüber "
              "Versicherung und Zuschussgebern und gegebenenfalls die Abrechnung der Übungsleiter (Art. 6 Abs. 1 "
              "lit. b und f DSGVO; unser berechtigtes Interesse ist ein geordneter und sicherer Trainingsbetrieb).",
              "**Attendance lists.** Coaches keep the attendance of their groups through a personal link (with a PIN, "
              "also as an app on their phone); they see the participants' names and, where these agreed, their "
              "contact details. The purposes are supervision in training, evidence for insurance and funding bodies "
              "and, where applicable, paying the coaches (Art. 6(1)(b) and (f) GDPR; our legitimate interest is "
              "safe and orderly training).")


def _messages(f: Facts, a: Answers, lang: str) -> str:
    if f.whatsapp == "api":
        wa = _l(lang,
                " WhatsApp-Nachrichten senden wir nur an Personen, die eingewilligt haben (Art. 6 Abs. 1 lit. a "
                "DSGVO), über die WhatsApp Business Cloud API der Meta Platforms Ireland Ltd., Merrion Road, Dublin 4, "
                "Irland, als Auftragsverarbeiter. Meta erhält dabei Telefonnummer und Inhalt der Nachricht "
                "(Drittland: siehe unten).",
                " WhatsApp messages go only to people who agreed (Art. 6(1)(a) GDPR), through the WhatsApp Business "
                "Cloud API of Meta Platforms Ireland Ltd., Merrion Road, Dublin 4, Ireland, as our processor. Meta "
                "receives the phone number and the content of the message (third countries: see below).")
    else:
        wa = _l(lang,
                " WhatsApp-Nachrichten senden wir nur an Personen, die eingewilligt haben (Art. 6 Abs. 1 lit. a "
                "DSGVO); sie gehen vom Telefon der sendenden Person im Verein aus, wobei WhatsApp (Meta) Telefonnummer "
                "und Inhalt nach eigenen Bedingungen verarbeitet.",
                " WhatsApp messages go only to people who agreed (Art. 6(1)(a) GDPR); they are sent from the phone of "
                "the sending person in the club, and WhatsApp (Meta) processes the phone number and content under its "
                "own terms.")
    return _l(lang,
              "**Nachrichten.** Wir informieren Mitglieder und ihre Kontaktpersonen (z. B. Eltern) per E-Mail und "
              "WhatsApp. Pflichtmitteilungen (Beiträge, Einladungen zur Mitgliederversammlung) beruhen auf Art. 6 "
              "Abs. 1 lit. b DSGVO, allgemeine Vereinsinformationen auf unserem berechtigten Interesse (lit. f); "
              "ein Widerspruch dagegen ist jederzeit möglich (Abmeldelink in jeder E-Mail). Im Versandprotokoll "
              f"löschen wir Inhalte und Adressen nach {f.message_keep_days} Tagen." + wa,
              "**Messages.** We inform members and their contacts (e.g. parents) by e-mail and WhatsApp. Obligatory "
              "messages (fees, invitations to the general meeting) rest on Art. 6(1)(b) GDPR, general club news on "
              "our legitimate interest (point (f)); you can object to these at any time (unsubscribe link in every "
              f"e-mail). In the log of sent messages, contents and addresses are deleted after {f.message_keep_days} "
              "days." + wa)


def _exports(f: Facts, a: Answers, lang: str) -> str:
    fed = ""
    if a.federations:
        fed = _l(lang, f" Personenbezogene Meldungen gehen an: {esc(a.federations)} (Art. 6 Abs. 1 lit. b DSGVO, "
                       "soweit Satzung oder Mitgliedschaft im Verband es vorsehen).",
                 f" Personal data is reported to: {esc(a.federations)} (Art. 6(1)(b) GDPR, as far as the statutes "
                 "or the membership in the federation require).")
    return _l(lang,
              "**Listen, Statistiken und Verbandsmeldungen.** Der Vorstand erstellt Mitgliederlisten und Statistiken "
              "für die Vereinsarbeit; Bankdaten erscheinen darin nur für Vorstand und Kasse. Die jährliche "
              "Bestandsmeldung an den Sportbund enthält nur Zahlen nach Alter und Geschlecht, keine Namen." + fed,
              "**Lists, statistics and reports to federations.** The board makes member lists and statistics for the "
              "club's work; bank details appear only for the board and the treasurer. The yearly membership report "
              "to the sports federation holds only numbers by age and gender, no names." + fed)


def _mail(f: Facts, a: Answers, lang: str) -> str:
    return _l(lang,
              "**E-Mail-Postfächer des Vereins.** Für Ämter und auf Wunsch für Mitglieder betreiben wir eigene "
              "Postfächer und Verteiler auf unserem Server. Wir verarbeiten Name, Adresse, Zugangsdaten und die "
              "gespeicherten E-Mails (Art. 6 Abs. 1 lit. b DSGVO). Postfächer von Personen, die den Verein verlassen, "
              "werden gesperrt.",
              "**Club mailboxes.** For offices and, on request, for members we run our own mailboxes and lists on our "
              "server. We process name, address, sign-in data and the stored e-mails (Art. 6(1)(b) GDPR). Mailboxes "
              "of people who leave the club are locked.")


def _homepage(f: Facts, a: Answers, lang: str) -> str:
    photos = _l(lang,
                " Fotos, auf denen Personen markiert sind, erscheinen nur, wenn alle markierten Personen eingewilligt "
                "haben (Art. 6 Abs. 1 lit. a DSGVO); ohne Einwilligung bleiben sie unveröffentlicht.",
                " Photos with people tagged appear only when everybody tagged agreed (Art. 6(1)(a) GDPR); otherwise "
                "they stay unpublished.") if f.photos_consent else _l(
        lang, " Fotos mit erkennbaren Personen veröffentlichen wir nur mit deren Einwilligung (Art. 6 Abs. 1 lit. a "
              "DSGVO).",
        " We publish photos showing people only with their consent (Art. 6(1)(a) GDPR).")
    return _l(lang,
              "**Website.** Unsere Website setzt keine Cookies, nutzt kein Tracking und keine Analysedienste und lädt "
              "keine Inhalte, Schriften oder Karten von fremden Servern. Der Server speichert keine "
              "Zugriffsprotokolle. Beim Aufruf verarbeitet er die IP-Adresse kurzzeitig, um die Seite "
              "auszuliefern (Art. 6 Abs. 1 lit. f DSGVO). Die gewählte Sprache und, bei Übungsleitern, ihr "
              "persönlicher Link werden nur im eigenen Browser gespeichert (§ 25 Abs. 2 TDDDG). Ansprechpartner "
              "nennen wir mit Namen nur mit Einwilligung." + photos,
              "**Website.** Our website sets no cookies, uses no tracking or analytics and loads no content, fonts or "
              "maps from other servers. The server keeps no access logs. When you visit, it processes your IP "
              "address briefly to deliver the page (Art. 6(1)(f) GDPR). The language you choose and, for coaches, "
              "their personal link are stored only in your browser (§ 25(2) TDDDG). Contact persons are named only "
              "with their consent." + photos)


def _pettycash(f: Facts, a: Answers, lang: str) -> str:
    return _l(lang,
              "**Handkasse.** In den Kassenbüchern des Vereins stehen bei Ein- und Auszahlungen gegebenenfalls Namen "
              "von Zahlenden oder Empfängern sowie Belege. Zweck ist die ordnungsgemäße Buchführung (Art. 6 Abs. 1 "
              "lit. c DSGVO in Verbindung mit § 147 AO).",
              "**Petty cash.** The club's cash books may hold names of payers or payees and receipts. The purpose is "
              "proper bookkeeping (Art. 6(1)(c) GDPR with § 147 AO).")


def _coachpay(f: Facts, a: Answers, lang: str) -> str:
    return _l(lang,
              "**Übungsleiter-Abrechnung.** Für die Vergütung von Übungsleitern verarbeiten wir geleitete "
              "Trainingseinheiten aus den Anwesenheitslisten, Stundensätze, Auszahlungen, Bankverbindung und die "
              "Erklärung zur Übungsleiter- bzw. Ehrenamtspauschale (§ 3 Nr. 26 und 26a EStG). Rechtsgrundlagen sind "
              "Art. 6 Abs. 1 lit. b DSGVO und für steuerliche Nachweise lit. c. Übungsleiter sehen ihre Abrechnungen "
              "über ihren persönlichen Link.",
              "**Coach payments.** To pay coaches we process the sessions they led from the attendance lists, rates, "
              "payments, bank details and their declaration on the tax-free allowances (§ 3 Nos. 26 and 26a of the "
              "German Income Tax Act). The legal bases are Art. 6(1)(b) GDPR and, for tax records, point (c). Coaches "
              "see their statements through their personal link.")


def _competitions(f: Facts, a: Answers, lang: str) -> str:
    public = _l(lang,
                " Auf unserer Website erscheinen Ergebnisse mit Vor- und Nachnamen nur mit Einwilligung (Art. 6 "
                "Abs. 1 lit. a DSGVO), sonst als „Teilnehmer“.",
                " On our website results show first and last name only with consent (Art. 6(1)(a) GDPR), otherwise "
                "as “participant”.") if f.results_consent else _l(
        lang, " Ergebnisse veröffentlichen wir nicht mit Namen.", " We do not publish results with names.")
    return _l(lang,
              "**Wettkämpfe.** Wir verarbeiten Meldungen, Starts, Ergebnisse, Platzierungen und die aus dem "
              "Geburtsdatum berechnete Altersklasse und melden Teilnehmer an Veranstalter (Art. 6 Abs. 1 lit. b "
              "DSGVO). Nach dem Löschen eines Mitglieds bleiben seine Ergebnisse ohne Namen in Ergebnislisten und "
              "Vereinsrekorden (berechtigtes Interesse an der Vereinsgeschichte, lit. f)." + public,
              "**Competitions.** We process entries, starts, results, places and the age class computed from the "
              "date of birth, and enter participants with the organisers (Art. 6(1)(b) GDPR). After a member is "
              "deleted, their results stay without the name in result lists and club records (legitimate interest "
              "in the club's history, point (f))." + public)


ModuleText = Callable[[Facts, Answers, str], str]
MODULE_TEXTS: dict[str, ModuleText] = {
    "fees": _fees,
    "portal": _portal,
    "attendance": _attendance,
    "messages": _messages,
    "exports": _exports,
    "mail": _mail,
    "homepage": _homepage,
    "pettycash": _pettycash,
    "coachpay": _coachpay,
    "competitions": _competitions,
}


# --- the whole notice -------------------------------------------------------------------------------------------------

def _controller(f: Facts, a: Answers, lang: str) -> str:
    lines = [esc(a.controller_name or f.club_name)]
    if a.controller_address:
        lines.append(esc(a.controller_address))
    if a.controller_email:
        lines.append(_l(lang, "E-Mail: ", "E-mail: ") + esc(a.controller_email))
    if a.controller_phone:
        lines.append(_l(lang, "Telefon: ", "Phone: ") + esc(a.controller_phone))
    if a.representatives:
        lines.append(_l(lang, "Vertreten durch: ", "Represented by: ") + esc(a.representatives))
    return "  \n".join(lines)


def _core(f: Facts, a: Answers, lang: str) -> list[str]:
    members = _l(lang,
                 "**Mitgliederverwaltung.** Wir verarbeiten Name, Anschrift, Geburtsdatum, Geschlecht, E-Mail-Adresse, "
                 "Telefonnummer, Mitgliedsnummer, Ein- und Austritt, Familienzugehörigkeit, Abteilungen und Gruppen, "
                 "Funktionen im Verein (z. B. Übungsleiter) sowie Dokumente zur Mitgliedschaft. Zweck ist die "
                 "Durchführung der Mitgliedschaft nach unserer Satzung (Art. 6 Abs. 1 lit. b DSGVO). Kontaktdaten von "
                 "Erziehungsberechtigten und Notfallkontakten erhalten wir meist vom Mitglied (Art. 14 DSGVO); wir "
                 "nutzen sie, um Eltern minderjähriger Mitglieder und im Notfall jemanden zu erreichen (Art. 6 Abs. 1 "
                 "lit. b und f DSGVO).",
                 "**Member records.** We process name, address, date of birth, gender, e-mail address, phone number, "
                 "member number, joining and leaving, family, departments and groups, functions in the club (e.g. "
                 "coach) and documents of the membership. The purpose is the membership under our statutes "
                 "(Art. 6(1)(b) GDPR). Contact details of guardians and emergency contacts usually come from the "
                 "member (Art. 14 GDPR); we use them to reach the parents of minors and someone in an emergency "
                 "(Art. 6(1)(b) and (f) GDPR).")
    consent = _l(lang,
                 "**Einwilligungen.** Erteilte Einwilligungen (z. B. Fotos, WhatsApp, Veröffentlichungen) "
                 "speichern wir mit der Version des Textes, dem Zeitpunkt und dem Weg (Art. 6 Abs. 1 lit. a und Art. 7 "
                 "Abs. 1 DSGVO). Jede Einwilligung lässt sich jederzeit mit Wirkung für die Zukunft widerrufen.",
                 "**Consents.** What you agreed to (e.g. photos, WhatsApp, publications) is stored with the version of "
                 "the text, the time and the way (Art. 6(1)(a) and Art. 7(1) GDPR). You can withdraw a consent at any "
                 "time with effect for the future.")
    if a.hosting == "own":
        where = _l(lang, "Die Software läuft auf einem eigenen Server des Vereins.",
                   "The software runs on a server of the club's own.")
    else:
        loc = f" ({esc(a.hosting_location)})" if a.hosting_location else ""
        where = _l(lang,
                   f"Der Server steht bei {esc(a.hosting_provider) or '…'}{loc}, der als Auftragsverarbeiter nach "
                   "Art. 28 DSGVO für uns tätig ist.",
                   f"The server is hosted by {esc(a.hosting_provider) or '…'}{loc}, acting as our processor under "
                   "Art. 28 GDPR.")
    pushed = ""
    if f.backup_host:
        keeper = esc(a.backup_provider) or esc(f.backup_host)
        pushed = _l(lang,
                    f" Eine Kopie der verschlüsselten Sicherung liegt bei {keeper}; "
                    "dort ist sie ohne unseren Schlüssel nicht lesbar.",
                    f" A copy of the encrypted backup is kept by {keeper}; it "
                    "cannot be read there without our key.")
    nightly = _l(lang, "Wir sichern die Daten jede Nacht verschlüsselt", "We back up the data encrypted every night") \
        if f.backups_nightly else _l(lang, "Wir sichern die Daten verschlüsselt", "We back up the data encrypted")
    hosting = _l(lang,
                 f"**Betrieb und Datensicherung.** Wir nutzen die Vereinssoftware Vereinsheim. {where} Die Verwaltung "
                 "ist nur aus dem Vereinsnetz bzw. über ein VPN erreichbar; jeder Zugriff erfolgt mit eigenem Konto "
                 "und Rolle, Änderungen werden ohne Inhalte protokolliert, Bankdaten verschlüsselt gespeichert "
                 f"(Art. 32 DSGVO). {nightly}.{pushed}",
                 f"**Operation and backups.** We use the club software Vereinsheim. {where} The administration can "
                 "be reached only from the club's network or through a VPN; everyone works with their own account and "
                 "role, changes are logged without their contents, bank details are stored encrypted (Art. 32 GDPR). "
                 f"{nightly}.{pushed}")
    return [members, consent, hosting]


def _recipients(f: Facts, a: Answers, lang: str) -> list[str]:
    out = [_l(lang, "Im Verein sehen nur die Personen Daten, die sie für ihre Aufgabe brauchen (Vorstand, Kasse, "
                    "Mitgliederverwaltung, Übungsleiter für ihre Gruppen).",
              "Within the club, only the people who need data for their task see it (board, treasurer, membership "
              "administration, coaches for their groups).")]
    if a.hosting == "provider" and a.hosting_provider:
        out.append(_l(lang, f"Hosting: {esc(a.hosting_provider)} (Auftragsverarbeiter)",
                      f"Hosting: {esc(a.hosting_provider)} (processor)"))
    if f.email == "smtp":
        out.append(_l(lang, f"E-Mail-Versand: {esc(a.email_provider) or '…'} (Auftragsverarbeiter)",
                      f"Sending e-mail: {esc(a.email_provider) or '…'} (processor)"))
    if f.whatsapp == "api":
        out.append(_l(lang, "WhatsApp: Meta Platforms Ireland Ltd. (Auftragsverarbeiter)",
                      "WhatsApp: Meta Platforms Ireland Ltd. (processor)"))
    if f.backup_host:
        out.append(_l(lang, f"Datensicherung: {esc(a.backup_provider) or esc(f.backup_host)} (nur verschlüsselt)",
                      f"Backups: {esc(a.backup_provider) or esc(f.backup_host)} (encrypted only)"))
    if f.sepa:
        out.append(_l(lang, "Banken (SEPA-Lastschrift)", "Banks (SEPA direct debit)"))
    if a.federations and f.modules.get("exports"):
        out.append(_l(lang, f"Verbände: {esc(a.federations)}", f"Federations: {esc(a.federations)}"))
    if a.insurance:
        out.append(_l(lang, f"Versicherung im Schadensfall: {esc(a.insurance)}",
                      f"Insurance in case of a claim: {esc(a.insurance)}"))
    if a.other_recipients:
        out.append(esc(a.other_recipients))
    return out


def _third_countries(f: Facts, a: Answers, lang: str) -> str:
    parts = []
    if f.whatsapp in ("api", "links"):
        parts.append(_l(lang,
                        "Meta kann Daten von WhatsApp-Nachrichten in die USA übermitteln. Meta Platforms, Inc. ist "
                        "nach dem EU-U.S. Data Privacy Framework zertifiziert, für das die EU-Kommission am "
                        "10.07.2023 einen Angemessenheitsbeschluss erlassen hat (Art. 45 DSGVO).",
                        "Meta may transfer data of WhatsApp messages to the USA. Meta Platforms, Inc. is certified "
                        "under the EU-U.S. Data Privacy Framework, for which the European Commission adopted an "
                        "adequacy decision on 10 July 2023 (Art. 45 GDPR)."))
    if a.hosting == "provider" and a.hosting_third_country:
        parts.append(_l(lang,
                        "Unser Server steht außerhalb der EU bzw. des EWR; die Übermittlung stützen wir auf "
                        "[Angemessenheitsbeschluss oder Standardvertragsklauseln ergänzen].",
                        "Our server is outside the EU/EEA; the transfer rests on [add: adequacy decision or standard "
                        "contractual clauses]."))
    if f.backup_host and a.backup_third_country:
        parts.append(_l(lang,
                        "Die verschlüsselte Sicherung liegt außerhalb der EU bzw. des EWR; ohne unseren Schlüssel "
                        "sind die Daten dort nicht lesbar.",
                        "The encrypted backup is kept outside the EU/EEA; without our key the data cannot be read "
                        "there."))
    if not parts:
        return _l(lang, "Wir übermitteln keine personenbezogenen Daten in Länder außerhalb der EU bzw. des EWR.",
                  "We transfer no personal data to countries outside the EU/EEA.")
    return " ".join(parts)


def _retention(f: Facts, a: Answers, lang: str) -> list[str]:
    out = [_l(lang,
              "Daten der Mitglieder speichern wir für die Dauer der Mitgliedschaft. Danach bewahren wir sie, soweit "
              "Buchführung und Steuerrecht es verlangen (§ 147 AO), bis zum Ende des Kalenderjahres des Austritts "
              f"bzw. des letzten Beitrags plus {f.retention_years} Jahre auf und löschen sie dann.",
              "We keep members' data for the duration of the membership. After that we keep it, as far as bookkeeping "
              "and tax law require (§ 147 AO), until the end of the calendar year of leaving or of the last fee plus "
              f"{f.retention_years} years, and then delete it."),
           _l(lang, "Nachweise über Einwilligungen bewahren wir auf, solange die Einwilligung gilt und wir sie "
                    "nachweisen müssen.",
              "Records of consents are kept as long as the consent applies and we must be able to prove it.")]
    if f.modules.get("portal"):
        out.append(_l(lang, f"Nicht angenommene Aufnahmeanträge: {f.signup_keep_days} Tage.",
                      f"Applications not accepted: {f.signup_keep_days} days."))
    if f.modules.get("messages"):
        out.append(_l(lang, f"Inhalte und Adressen im Versandprotokoll: {f.message_keep_days} Tage.",
                      f"Contents and addresses in the message log: {f.message_keep_days} days."))
    out.append(_l(lang, f"Sicherungen: tägliche {f.backup_keep_daily} Tage, monatliche {f.backup_keep_monthly} Monate.",
                  f"Backups: daily ones {f.backup_keep_daily} days, monthly ones {f.backup_keep_monthly} months."))
    return out


def _authority(a: Answers, lang: str) -> str:
    if a.state == "other":
        who = esc(a.authority_other) or "…"
    elif a.state in AUTHORITIES:
        auth = AUTHORITIES[a.state]
        who = f"{esc(auth.name)}, <{auth.url}>"
    else:
        who = _l(lang, "[Aufsichtsbehörde des Bundeslandes ergänzen, in dem der Verein seinen Sitz hat]",
                 "[add the supervisory authority of the federal state where the club has its seat]")
    extra = f"  \n{esc(a.authority_extra)}" if a.authority_extra else ""
    return _l(lang,
              "Sie können sich bei einer Datenschutz-Aufsichtsbehörde beschweren (Art. 77 DSGVO). Für uns zuständig "
              f"ist: {who}{extra}",
              "You can lodge a complaint with a data protection supervisory authority (Art. 77 GDPR). Responsible for "
              f"us is: {who}{extra}",
              "Du kannst dich bei einer Datenschutz-Aufsichtsbehörde beschweren (Art. 77 DSGVO). Für uns zuständig "
              f"ist: {who}{extra}")


def generate(f: Facts, a: Answers, lang: str, day: date) -> str:
    """The privacy notice in `lang` ("de" or "en") as Markdown, German in the club's address form."""
    if lang == "de" and f.address_form == "du":
        lang = INFORMAL
    club = esc(a.controller_name or f.club_name)
    n = 0

    def h(title_de: str, title_en: str, title_du: str = "") -> str:
        nonlocal n
        n += 1
        return f"## {n}. {_l(lang, title_de, title_en, title_du)}"

    parts = [
        _l(lang, f"# Datenschutzerklärung – {club}", f"# Privacy notice – {club}"),
        _l(lang,
           f"> **Vorlage – keine Rechtsberatung.** Von Vereinsheim am {_day(day, lang)} aus den Einstellungen und "
           "Angaben des Vereins erzeugt. Bitte vor der Veröffentlichung von einer fachkundigen Person prüfen lassen "
           "und diesen Hinweis dann entfernen.",
           f"> **Template – not legal advice.** Generated by Vereinsheim on {_day(day, lang)} from the club's settings "
           "and answers. Have it checked by a professional before publishing, then remove this note."),
        _l(lang, "Hier informieren wir Sie, wie wir als Verein personenbezogene Daten verarbeiten (Art. 13 und 14 "
                 "DSGVO).",
           "This notice explains how we as a club process personal data (Art. 13 and 14 GDPR).",
           "Hier informieren wir dich, wie wir als Verein personenbezogene Daten verarbeiten (Art. 13 und 14 DSGVO)."),
        h("Verantwortlicher", "Controller"),
        _controller(f, a, lang),
    ]
    if a.dpo:
        parts += [h("Datenschutzbeauftragter", "Data protection officer"), esc(a.dpo_contact) or "…"]
    parts += [h("Welche Daten wir wofür verarbeiten", "What we process and why"), *_core(f, a, lang)]
    for key, on in f.modules.items():
        text = MODULE_TEXTS[key](f, a, lang) if on and key in MODULE_TEXTS else ""
        if text:
            parts.append(text)
    parts += [h("Empfänger", "Recipients"), "\n".join(f"- {r}" for r in _recipients(f, a, lang)),
              h("Übermittlung in Drittländer", "Transfers to third countries"), _third_countries(f, a, lang),
              h("Speicherdauer", "How long we keep data"), "\n".join(f"- {r}" for r in _retention(f, a, lang)),
              h("Ihre Rechte", "Your rights", "Deine Rechte"),
              _l(lang,
                 "Sie haben das Recht auf Auskunft (Art. 15 DSGVO), Berichtigung (Art. 16), Löschung (Art. 17), "
                 "Einschränkung der Verarbeitung (Art. 18) und Datenübertragbarkeit (Art. 20). Eine Einwilligung "
                 "können Sie jederzeit widerrufen (Art. 7 Abs. 3); die Verarbeitung bis zum Widerruf bleibt "
                 "rechtmäßig. Wenden Sie sich dazu an die oben genannte Adresse.",
                 "You have the right of access (Art. 15 GDPR), rectification (Art. 16), erasure (Art. 17), "
                 "restriction of processing (Art. 18) and data portability (Art. 20). You can withdraw a consent at "
                 "any time (Art. 7(3)); processing before the withdrawal stays lawful. Please write to the address "
                 "above.",
                 "Du hast das Recht auf Auskunft (Art. 15 DSGVO), Berichtigung (Art. 16), Löschung (Art. 17), "
                 "Einschränkung der Verarbeitung (Art. 18) und Datenübertragbarkeit (Art. 20). Eine Einwilligung "
                 "kannst du jederzeit widerrufen (Art. 7 Abs. 3); die Verarbeitung bis zum Widerruf bleibt "
                 "rechtmäßig. Wende dich dazu an die oben genannte Adresse."),
              _l(lang,
                 "**Widerspruchsrecht (Art. 21 DSGVO):** Verarbeiten wir Daten auf Grund unseres berechtigten "
                 "Interesses (Art. 6 Abs. 1 lit. f DSGVO), können Sie aus Gründen Ihrer besonderen Situation "
                 "jederzeit widersprechen. Allgemeinen Vereinsinformationen können Sie ohne Begründung widersprechen.",
                 "**Right to object (Art. 21 GDPR):** Where we process data on our legitimate interest (Art. 6(1)(f) "
                 "GDPR), you can object at any time on grounds relating to your particular situation. You can object "
                 "to general club news without giving reasons.",
                 "**Widerspruchsrecht (Art. 21 DSGVO):** Verarbeiten wir Daten auf Grund unseres berechtigten "
                 "Interesses (Art. 6 Abs. 1 lit. f DSGVO), kannst du aus Gründen deiner besonderen Situation "
                 "jederzeit widersprechen. Allgemeinen Vereinsinformationen kannst du ohne Begründung widersprechen."),
              h("Beschwerderecht", "Right to complain"), _authority(a, lang),
              h("Pflicht zur Angabe", "Whether you must provide data"),
              _l(lang,
                 "Name, Anschrift und Geburtsdatum (bei Lastschrift auch die Bankverbindung) brauchen wir für die "
                 "Mitgliedschaft; ohne sie ist eine Aufnahme nicht möglich. Einwilligungen sind freiwillig; wer sie "
                 "nicht gibt, hat dadurch keine Nachteile in der Mitgliedschaft.",
                 "We need name, address and date of birth (with direct debit also the bank details) for the "
                 "membership; without them we cannot admit you. Consents are voluntary; not giving them has no "
                 "disadvantage for the membership."),
              h("Automatisierte Entscheidungen", "Automated decisions"),
              _l(lang, "Wir treffen keine automatisierten Entscheidungen und erstellen keine Profile (Art. 22 DSGVO).",
                 "We make no automated decisions and do no profiling (Art. 22 GDPR).")]
    if a.extra.strip():
        parts += [h("Weitere Hinweise", "Further notes"), a.extra.strip()]
    parts.append(_l(lang, f"Stand: {_day(day, lang)}", f"As of: {_day(day, lang)}"))
    return "\n\n".join(parts) + "\n"
