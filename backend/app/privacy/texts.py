"""The privacy notice as Markdown, in German and English (GDPR Art. 13 and 14). A generated document, kept here as a
whole (like setup_prompt.py) rather than in sentences in i18n.py: each paragraph must read as one piece.

`MODULE_TEXTS` holds the paragraph of each optional module; it is used only when the module is on. Every module of
`modules.MODULES` needs one (tests/test_privacy.py fails otherwise): a new module that processes personal data writes
its paragraph here; one that does not returns "".

German texts address the reader in the club's form: neutral where that reads well, else `_l(lang, de, en, du)` with the
informal variant (`lang` is then "de@du", as in i18n.py; a test checks that no text mixes the forms).

The paragraphs state what the code does (retention, deletion, encryption, who receives data): when that code changes,
the sentence here changes with it.

What the board answered is put in as text, never as Markdown (`esc`): an address cannot add a link or a heading. Only
the field `extra` is the board's own Markdown; the renderer of the website shows it safely either way.
"""

import re
from collections.abc import Callable
from datetime import date

from ..attendance.member import KEEP_DAYS as ABSENCE_DAYS
from ..backup import MANUAL_DAYS
from ..dates import shown
from ..memberarea.access import IDLE_DAYS, SESSION_DAYS
from ..shared.folder import KEEP_DAYS
from .answers import Answers
from .authorities import AUTHORITIES
from .facts import Facts

LANGS = ("de", "en")
INFORMAL = "de@du"  # German for clubs that address their members informally (only inside this module)
_SPECIAL = re.compile(r"([\\`*_\[\]#!|<>~&])")
_LINE_START = re.compile(r"^(\d+)([.)])|^([-+=])")
# What the text leaves for the board to fill in (German, English). Only these exact words count as open: the board's
# own notes may hold brackets ("[1]", "- [ ] …"), and an AI is told to keep them (prompt.py).
TRANSFER_BASIS = ("[Angemessenheitsbeschluss oder Standardvertragsklauseln ergänzen]",
                  "[add: adequacy decision or standard contractual clauses]")
AUTHORITY = ("[Aufsichtsbehörde des Bundeslandes ergänzen, in dem der Verein seinen Sitz hat]",
             "[add the supervisory authority of the federal state where the club has its seat]")
PLACEHOLDERS = (*TRANSFER_BASIS, *AUTHORITY)
_QUOTE = re.compile(r"^>[^\n]*(?:\n>[^\n]*)*\n*", re.MULTILINE)


def esc(text: str, inline: bool = False) -> str:
    """Plain text for Markdown: every character with a meaning escaped, lines kept as hard breaks. `inline`: the text
    follows other words on its line, so its first line needs no care for what means something at a line's start."""
    lines = [_SPECIAL.sub(r"\\\1", x.strip()) for x in text.replace("\r\n", "\n").split("\n") if x.strip()]
    return "  \n".join(line if inline and i == 0 else _LINE_START.sub(
        lambda m: f"{m.group(1)}\\{m.group(2)}" if m.group(1) else f"\\{m.group(3)}", line)
        for i, line in enumerate(lines))


def placeholders(markdown: str) -> list[str]:
    """What is still to be filled in, as the generated text leaves it (in the text's order)."""
    return sorted((x for x in PLACEHOLDERS if x in markdown), key=markdown.index)


def without_note(markdown: str) -> str:
    """The text without the note that it is a template and no legal advice (the quote at the top)."""
    for m in _QUOTE.finditer(markdown):
        if "Rechtsberatung" in m.group() or "legal advice" in m.group():
            return markdown[:m.start()] + markdown[m.end():]
    return markdown


def whatsapp(f: Facts, a: Answers) -> str:
    """"api", "links" or "off": without the Cloud API the app cannot know whether the club uses WhatsApp (answer)."""
    return f.whatsapp if f.whatsapp == "api" or a.whatsapp else "off"


def _l(lang: str, de: str, en: str, du: str = "") -> str:
    """The text in `lang`: "de" (formal or neutral), "de@du" (`du`, the informal variant, if the text has one), "en"."""
    if lang == INFORMAL:
        return du or de
    return de if lang == "de" else en


def _enum(lang: str, items: list[str]) -> str:
    """"a, b and c"."""
    return _l(lang, " und ", " and ").join(x for x in (", ".join(items[:-1]), items[-1]) if x)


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
    if f.local:
        return _l(lang,
                  "**Anwesenheitslisten.** Wir halten fest, wer an welchem Training teilgenommen hat. Zweck sind die "
                  "Aufsicht im Training, Nachweise gegenüber Versicherung und Zuschussgebern und gegebenenfalls die "
                  "Abrechnung der Übungsleiter (Art. 6 Abs. 1 lit. b und f DSGVO; unser berechtigtes Interesse ist ein "
                  "geordneter und sicherer Trainingsbetrieb).",
                  "**Attendance lists.** We record who took part in which training. The purposes are supervision in "
                  "training, evidence for insurance and funding bodies and, where applicable, paying the coaches "
                  "(Art. 6(1)(b) and (f) GDPR; our legitimate interest is safe and orderly training).")
    told = (" Im Mitgliederbereich lässt sich ein Training vorab absagen. Gespeichert wird nur, wer an welchem Tag "
            f"nicht kommt, kein Grund; nach {ABSENCE_DAYS} Tagen wird die Absage gelöscht.",
            " In the members' area somebody can say ahead that they will miss a training. Stored is only who will not "
            f"come on which day, no reason; it is deleted after {ABSENCE_DAYS} days.") \
        if f.absences else ("", "")
    asked = (" Übungsleiter sehen außerdem, wer zu einem Text (z. B. Fotos) noch nicht geantwortet hat, und tragen "
             "mündliche Antworten ein, mit ihrem Namen, dem Zeitpunkt und, wenn jemand anderes antwortet (etwa ein "
             "Elternteil), dessen Namen (Art. 7 Abs. 1 DSGVO).",
             " Coaches also see who has not answered a text yet (e.g. photos) and record answers given in person, "
             "with their name, the time and, if somebody else answers (such as a parent), that person's name "
             "(Art. 7(1) GDPR).") if f.coach_consents else ("", "")
    return _l(lang,
              "**Anwesenheitslisten.** Übungsleiter führen über einen persönlichen Link (mit PIN, auch als App auf dem "
              "Telefon) die Anwesenheit ihrer Gruppen; sie sehen dabei die Namen der Teilnehmer, ob deren "
              "Mitgliedschaft gerade ruht (ohne Grund), und, soweit diese eingewilligt haben, deren Kontaktdaten. "
              "Zweck sind die Aufsicht im Training, Nachweise gegenüber "
              "Versicherung und Zuschussgebern und gegebenenfalls die Abrechnung der Übungsleiter (Art. 6 Abs. 1 "
              "lit. b und f DSGVO; unser berechtigtes Interesse ist ein geordneter und sicherer Trainingsbetrieb)."
              + asked[0] + told[0],
              "**Attendance lists.** Coaches keep the attendance of their groups through a personal link (with a PIN, "
              "also as an app on their phone); they see the participants' names, whether their "
              "membership rests at the time (without a reason) and, where these agreed, their "
              "contact details. The purposes are supervision in training, evidence for insurance and funding bodies "
              "and, where applicable, paying the coaches (Art. 6(1)(b) and (f) GDPR; our legitimate interest is "
              "safe and orderly training)." + asked[1] + told[1])


def _messages(f: Facts, a: Answers, lang: str) -> str:
    way = whatsapp(f, a)
    wa = ""
    fees = f.modules.get("fees")
    pay_de = " (auch von Zahlungsaufforderungen mit Namen, Zeitraum, Betrag und Referenz)" if fees else ""
    pay_en = " (also of payment requests with names, period, amount and reference)" if fees else ""
    if way == "api":
        wa = _l(lang,
                " WhatsApp-Nachrichten senden wir nur an Personen, die eingewilligt haben (Art. 6 Abs. 1 lit. a "
                "DSGVO), über die WhatsApp Business Cloud API der Meta Platforms Ireland Ltd., Merrion Road, Dublin 4, "
                f"Irland, als Auftragsverarbeiter. Meta erhält dabei Telefonnummer und Inhalt der Nachricht{pay_de} "
                "(Drittland: siehe unten).",
                " WhatsApp messages go only to people who agreed (Art. 6(1)(a) GDPR), through the WhatsApp Business "
                "Cloud API of Meta Platforms Ireland Ltd., Merrion Road, Dublin 4, Ireland, as our processor. Meta "
                f"receives the phone number and the content of the message{pay_en} (third countries: see below).")
    elif way == "links":
        wa = _l(lang,
                " WhatsApp-Nachrichten senden wir nur an Personen, die eingewilligt haben (Art. 6 Abs. 1 lit. a "
                "DSGVO); sie gehen vom Telefon der sendenden Person im Verein aus, wobei WhatsApp (Meta) Telefonnummer "
                f"und Inhalt der Nachricht{pay_de} nach eigenen Bedingungen verarbeitet.",
                " WhatsApp messages go only to people who agreed (Art. 6(1)(a) GDPR); they are sent from the phone of "
                f"the sending person in the club, and WhatsApp (Meta) processes the phone number and content{pay_en} "
                "under its own terms.")
    channels = [x for x, on in ((_l(lang, "E-Mail", "e-mail"), f.email != "none"), ("WhatsApp", way != "off")) if on]
    by = _l(lang, " per ", " by ") + _enum(lang, channels) if channels else ""
    stop = _l(lang, " (Abmeldehinweis in jeder Informations-E-Mail)", " (each news e-mail says how to unsubscribe)") \
        if f.email != "none" else ""
    kinds = {"join": _l(lang, "Eingang und Annahme einer Anmeldung", "that a sign-up arrived and was accepted"),
             "cancellation": _l(lang, "den Eingang einer Kündigung", "that a cancellation arrived")}
    told = [text for kind, text in kinds.items() if kind in f.auto_mails]
    auto = _l(lang, f" Per E-Mail bestätigen wir {_enum(lang, told)}.",
              f" By e-mail we confirm {_enum(lang, told)}.") if told else ""
    if "consents" in f.auto_mails:
        auto += _l(lang, " Zu neuen Texten, denen Mitglieder zustimmen können, fragen wir per E-Mail mit einem "
                         "persönlichen Link.",
                   " About new texts members can agree to, we ask by e-mail with a personal link.")
    if auto:
        auto += _l(lang, " Bei Minderjährigen gehen diese E-Mails an eine erziehungsberechtigte Person.",
                   " For minors these e-mails go to a guardian.")
    signed_de = signed_en = ""
    if f.email != "none":
        signed_de = (" Unterschreibt jemand im Verein eine Mitgliedschaftsbestätigung am Bildschirm, steht die "
                     "Unterschrift mit Name und Datum darin; für eine E-Mail bewahren wir sie verschlüsselt auf, bis "
                     "diese verschickt ist, höchstens etwa einen Tag.")
        signed_en = (" When somebody in the club signs a confirmation of membership on screen, it carries the "
                     "signature with name and date; for an e-mail we keep it encrypted until that is sent, for about "
                     "a day at most.")
    return _l(lang,
              f"**Nachrichten.** Wir informieren Mitglieder und ihre Kontaktpersonen (z. B. Eltern){by}. "
              "Pflichtmitteilungen (Beiträge, Einladungen zur Mitgliederversammlung) beruhen auf Art. 6 "
              "Abs. 1 lit. b DSGVO, allgemeine Vereinsinformationen auf unserem berechtigten Interesse (lit. f); "
              f"ein Widerspruch dagegen ist jederzeit möglich{stop}.{auto} Im Versandprotokoll "
              f"löschen wir Inhalte, mitgeschickte Dateien und Adressen nach {f.message_keep_days} "
              f"Tagen.{signed_de}" + wa,
              f"**Messages.** We inform members and their contacts (e.g. parents){by}. Obligatory "
              "messages (fees, invitations to the general meeting) rest on Art. 6(1)(b) GDPR, general club news on "
              f"our legitimate interest (point (f)); you can object to these at any time{stop}.{auto} "
              f"In the log of sent messages, contents, files sent along and addresses are deleted after "
              f"{f.message_keep_days} days.{signed_en}" + wa)


def _exports(f: Facts, a: Answers, lang: str) -> str:
    fed = ""
    if a.federations:
        fed = _l(lang, f" Personenbezogene Meldungen gehen an: {esc(a.federations, True)} (Art. 6 Abs. 1 lit. b "
                       "DSGVO, soweit Satzung oder Mitgliedschaft im Verband es vorsehen).",
                 f" Personal data is reported to: {esc(a.federations, True)} (Art. 6(1)(b) GDPR, as far as the "
                 "statutes or the membership in the federation require).")
    return _l(lang,
              "**Listen, Statistiken und Verbandsmeldungen.** Der Vorstand erstellt Mitgliederlisten und Statistiken "
              "für die Vereinsarbeit; Bankdaten erscheinen darin nur für Vorstand und Kasse. Die jährliche "
              "Bestandsmeldung an den Sportbund enthält nur Zahlen nach Alter und Geschlecht, keine Namen." + fed,
              "**Lists, statistics and reports to federations.** The board makes member lists and statistics for the "
              "club's work; bank details appear only for the board and the treasurer. The yearly membership report "
              "to the sports federation holds only numbers by age and gender, no names." + fed)


def _mail(f: Facts, a: Answers, lang: str) -> str:
    locked = _l(lang, " Postfächer von Personen, die den Verein verlassen, werden gesperrt.",
                " Mailboxes of people who leave the club are locked.") if f.mail_lock_when_left else ""
    return _l(lang,
              "**E-Mail-Postfächer des Vereins.** Für Ämter und auf Wunsch für Mitglieder betreiben wir eigene "
              "Postfächer und Verteiler auf unserem Server. Wir verarbeiten Name, Adresse, Zugangsdaten und die "
              "gespeicherten E-Mails (Art. 6 Abs. 1 lit. b DSGVO)." + locked,
              "**Club mailboxes.** For offices and, on request, for members we run our own mailboxes and lists on our "
              "server. We process name, address, sign-in data and the stored e-mails (Art. 6(1)(b) GDPR)."
              + locked)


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
              "**Website.** Auf unserer Website stellen wir den Verein vor. Ansprechpartner nennen wir dort nur mit "
              "Einwilligung mit Namen." + photos,
              "**Website.** Our website presents the club. Contact persons are named there only with their consent."
              + photos)


def _pettycash(f: Facts, a: Answers, lang: str) -> str:
    return _l(lang,
              "**Handkasse.** In den Kassenbüchern des Vereins stehen bei Ein- und Auszahlungen gegebenenfalls Namen "
              "von Zahlenden oder Empfängern sowie Belege. Zweck ist die ordnungsgemäße Buchführung (Art. 6 Abs. 1 "
              "lit. c DSGVO in Verbindung mit § 147 AO).",
              "**Petty cash.** The club's cash books may hold names of payers or payees and receipts. The purpose is "
              "proper bookkeeping (Art. 6(1)(c) GDPR with § 147 AO).")


def _coachpay(f: Facts, a: Answers, lang: str) -> str:
    link = "" if f.local else _l(lang, " Übungsleiter sehen ihre Abrechnungen über ihren persönlichen Link.",
                                 " Coaches see their statements through their personal link.")
    return _l(lang,
              "**Übungsleiter-Abrechnung.** Für die Vergütung von Übungsleitern verarbeiten wir geleitete "
              "Trainingseinheiten aus den Anwesenheitslisten, Stundensätze, Auszahlungen, Bankverbindung und die "
              "Erklärung zur Übungsleiter- bzw. Ehrenamtspauschale (§ 3 Nr. 26 und 26a EStG). Rechtsgrundlagen sind "
              f"Art. 6 Abs. 1 lit. b DSGVO und für steuerliche Nachweise lit. c.{link}",
              "**Coach payments.** To pay coaches we process the sessions they led from the attendance lists, rates, "
              "payments, bank details and their declaration on the tax-free allowances (§ 3 Nos. 26 and 26a of the "
              f"German Income Tax Act). The legal bases are Art. 6(1)(b) GDPR and, for tax records, point (c).{link}")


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


def _training(f: Facts, a: Answers, lang: str) -> str:
    feedback = _l(lang,
                  " Teilnehmende oder ihre Eltern können über einen Link je Einheit freiwillig Rückmeldung geben, "
                  "anonym: Gespeichert werden Bewertung, Kommentar, Tag und ein zufälliger Gerätekennwert, der nur für "
                  "diese Einheit gilt und doppelte Antworten verhindert, aber weder Name noch IP-Adresse.",
                  " Participants or their parents can give voluntary feedback through a link per session. It is "
                  "anonymous: stored are the rating, the comment, the day and a random device value, which applies to "
                  "this session only and prevents double answers, but neither a name nor the IP address.") \
        if f.training_feedback else ""
    return _l(lang,
              "**Trainingsplan.** Zu den Trainingseinheiten speichern wir Pläne mit Übungen und Notizen, die leitende "
              "Person und ihre Rückmeldung (Bewertung, Text, Minuten). Daraus entstehen Statistiken über Inhalte und "
              "Bewertungen, auch je Übungsleiter. Zweck ist es, das Training zu planen und zu verbessern (Art. 6 "
              "Abs. 1 lit. f DSGVO; das ist auch unser berechtigtes Interesse)." + feedback,
              "**Training plan.** For the training sessions we store plans with exercises and notes, who leads them "
              "and that person's feedback (rating, text, minutes). Statistics on contents and ratings are made from "
              "them, also per coach. The purpose is planning and improving the training (Art. 6(1)(f) GDPR; this is "
              "also our legitimate interest)." + feedback)


def _badges(f: Facts, a: Answers, lang: str) -> str:
    link = _l(lang, " Übungsleiter tragen sie über ihren persönlichen Link für ihre Gruppen ein und sehen dort den "
              "Stand und das Alter der Personen in ihren Gruppen, weil sich die Anforderungen danach richten.",
              " Coaches enter them for their groups through their personal link and see there the "
              "progress and the age of the people in their groups, since the requirements depend on it."
              ) if f.badge_coaches else ""
    return _l(lang,
              "**Sportabzeichen.** Von Mitgliedern, die am Deutschen Sportabzeichen teilnehmen, speichern wir "
              "Leistungen mit Tag und Punkten, den Nachweis der Schwimmfertigkeit und die erreichten Abzeichen." + link
              + " Das Alter im Kalenderjahr ergibt sich aus dem Geburtsdatum. Zweck ist, die Teilnahme zu begleiten "
              "und die Prüfung vorzubereiten (Art. 6 Abs. 1 lit. b DSGVO). Veröffentlicht wird davon nichts.",
              "**Sports Badge.** Of members who take part in the German Sports Badge (Deutsches Sportabzeichen) we "
              "store results with day and points, the proof of swimming and the badges gained." + link + " The age in "
              "the calendar year follows from the date of birth. The purpose is accompanying them and preparing the "
              "examination (Art. 6(1)(b) GDPR). None of it is published.")


def _donations(f: Facts, a: Answers, lang: str) -> str:
    # with a shared folder the copies may lie there readable (_club_wide)
    sealed_de, sealed_en = ("", "") if f.shared == "readable" or not f.files_encrypted else (
        "; die Doppel speichern wir verschlüsselt", "; the copies are stored encrypted")
    return _l(lang,
              "**Spenden.** Von Spendern, auch wenn sie nicht Mitglied sind, verarbeiten wir Name, Anschrift, Tag, "
              "Betrag und Art der Spende, bei Sachspenden Bezeichnung, Wert und Herkunft, bei Aufwandsspenden den "
              "Anspruch, auf den verzichtet wurde, sowie Notizen. Überweisungen übernehmen wir aus unseren "
              "Kontoauszügen. Zweck sind die Verwaltung der Spenden (Art. 6 Abs. 1 lit. b DSGVO) und die "
              "Zuwendungsbestätigungen für das Finanzamt, von denen wir ein Doppel aufbewahren müssen (Art. 6 Abs. 1 "
              f"lit. c DSGVO in Verbindung mit § 50 EStDV){sealed_de}. Dem Finanzamt "
              "legen wir sie auf Verlangen vor.",
              "**Donations.** Of donors, also those who are no members, we process name, address, day, amount and kind "
              "of the donation, for donations in kind their description, value and origin, for waived expenses the "
              "claim given up, and notes. Transfers are taken from our bank statements. The purposes are managing the "
              "donations (Art. 6(1)(b) GDPR) and the donation receipts for the tax office, of which we must keep a "
              "copy (Art. 6(1)(c) GDPR with § 50 of the German Income Tax Implementing Regulation, EStDV)"
              f"{sealed_en}. We show them to the tax office when it asks.")


def _workhours(f: Facts, a: Answers, lang: str) -> str:
    link = "" if f.local else _l(
        lang,
        " Über einen persönlichen Helfer-Link trägt sich ein Mitglied für sich und seine Familie in Schichten ein und "
        "sieht deren Stunden; wer eine Schicht leitet, sieht die Namen der Helfer und bestätigt ihre Stunden.",
        " Through a personal helper link a member signs up for shifts for themselves and their family and sees their "
        "hours; whoever leads a shift sees the helpers' names and confirms their hours.")
    return _l(lang,
              "**Arbeitsstunden.** Wir verarbeiten Eintragungen zu Schichten und Aufgaben, geleistete oder gemeldete "
              "Stunden mit Tag und Tätigkeit, die nach Alter, Beitragsart und Dauer der Mitgliedschaft geschuldeten "
              "Stunden, Befreiungen mit Grund und den Ersatzbeitrag für fehlende Stunden. Familien können ihre Stunden "
              f"gemeinsam leisten.{link}"
              " Zweck ist es, die Mitarbeit nach unserer Satzung zu planen und abzurechnen "
              "(Art. 6 Abs. 1 lit. b DSGVO).",
              "**Work hours.** We process sign-ups for shifts and tasks, hours done or reported with the day and the "
              "work, the hours owed by age, fee category and length of the membership, exemptions with their reason, "
              f"and the substitute fee for missing hours. Families may do their hours together.{link}"
              " The purpose is planning and settling "
              "the work members do under our statutes (Art. 6(1)(b) GDPR).")


def _honours(f: Facts, a: Answers, lang: str) -> str:
    return _l(lang,
              "**Jubiläen und Ehrungen.** Aus Eintritts- und Geburtsdaten ermitteln wir Vereinsjubiläen und runde "
              "Geburtstage (diese sieht nur der Vorstand) und speichern Ehrungen mit Art, Anlass, Tag und Begründung. "
              "Daraus entstehen Urkunden und die Liste der Ehrungen für die Mitgliederversammlung. Zweck ist es, "
              "Mitglieder zu würdigen (Art. 6 Abs. 1 lit. f DSGVO; das ist auch unser berechtigtes Interesse). "
              "Öffentlich, etwa im Aushang oder auf der Website, gratulieren wir nur mit Einwilligung (Art. 6 Abs. 1 "
              "lit. a DSGVO).",
              "**Anniversaries and honours.** From the dates of joining and birth we work out anniversaries of "
              "membership and round birthdays (seen by the board only), and we store honours with their kind, "
              "occasion, day and reason. Certificates and the list of honours for the general assembly are made from "
              "them. The purpose is honouring members (Art. 6(1)(f) GDPR; this is also our legitimate interest). We "
              "congratulate in public, such as on the notice board or the website, only with consent (Art. 6(1)(a) "
              "GDPR).")


def _assembly(f: Facts, a: Answers, lang: str) -> str:
    website = _l(lang,
                 " Auf unserer Website kann eine Zusammenfassung erscheinen, die auch die Gewählten nennt (Art. 6 Abs. "
                 "1 lit. f DSGVO; unser berechtigtes Interesse ist es, zu zeigen, wer den Verein vertritt).",
                 " A summary, which may name those elected, can appear on our website (Art. 6(1)(f) GDPR; our "
                 "legitimate interest is showing who represents the club).") if f.modules.get("homepage") else ""
    return _l(lang,
              "**Versammlungen und Gremien.** Für Versammlungen und Sitzungen verarbeiten wir, wer stimmberechtigt ist "
              "(auch nach Alter und Dauer der Mitgliedschaft), wer wie eingeladen wurde, wer wann anwesend, durch "
              "Vollmacht vertreten oder zu Gast war, Anträge, Kandidaturen, Wahlergebnisse und die Unterschriften "
              "unter dem Protokoll; für Minderjährige auch die Namen von Erziehungsberechtigten, die an ihrer Stelle "
              "eingeladen werden oder abstimmen. Bei Abstimmungen halten wir nur Zahlen fest, nie, wer wie gestimmt "
              "hat. Dazu führen wir, wer welches Amt von wann bis wann innehatte. Zweck ist es, Versammlungen nach "
              "unserer Satzung durchzuführen (Art. 6 Abs. 1 lit. b DSGVO) und Beschlüsse und Ämter nachweisen zu "
              "können (lit. f; das ist auch unser berechtigtes Interesse). Das Protokoll mit der Anwesenheitsliste "
              "erhalten Teilnehmende und Stimmberechtigte." + website,
              "**Assemblies and bodies.** For assemblies and meetings we process who may vote (also by age and length "
              "of the membership), who was invited how, who was present when, represented by a proxy or a guest, "
              "motions, candidacies, results of elections and the signatures under the minutes; for minors also the "
              "names of guardians who are invited or vote in their place. Of votes we record only the counts, never "
              "who voted how. We also keep who held which office from when to when. The purpose is holding assemblies "
              "under our statutes (Art. 6(1)(b) GDPR) and being able to prove decisions and offices (point (f); this "
              "is also our legitimate interest). Participants and those entitled to vote receive the minutes with the "
              "attendance list." + website)


def _facilities(f: Facts, a: Answers, lang: str) -> str:
    website = _l(lang,
                 " Auf unserer Website steht höchstens, wann eine Halle belegt ist, ohne Namen.",
                 " Our website shows at most when a hall is occupied, without names.") \
        if f.modules.get("homepage") else ""
    return _l(lang,
              "**Hallen und Inventar.** Für die Belegung der Hallen und Plätze verarbeiten wir Buchungen, bei externen "
              "Mietern Name, Kontaktdaten und Notizen, und Anfragen der Übungsleiter (Art. 6 Abs. 1 lit. b DSGVO). Bei "
              "Leihgaben und Schlüsseln speichern wir, wer was von wann bis wann hat, Schäden und Verlust, das Pfand "
              "und die Unterschriften bei Ausgabe und Rückgabe eines Schlüssels; an die Rückgabe erinnern wir, soweit "
              "eingerichtet, per E-Mail. Zweck ist es, unser Eigentum und fremde Hallen ordentlich zu verwalten "
              "(Art. 6 Abs. 1 lit. b und f DSGVO; das ist auch unser berechtigtes Interesse)." + website,
              "**Halls and inventory.** For the occupancy of halls and pitches we process bookings, for external "
              "renters name, contact details and notes, and requests of the coaches (Art. 6(1)(b) GDPR). Of items lent "
              "and keys we store who has what from when to when, damage and loss, the deposit and the signatures when "
              "a key is handed out and returned; where set up, we send reminders by e-mail to return them. The purpose "
              "is taking proper care of our property and of halls that belong to others (Art. 6(1)(b) and (f) GDPR; "
              "this is also our legitimate interest)." + website)


def _qualifications(f: Facts, a: Answers, lang: str) -> str:
    link = "" if f.local else _l(
        lang, " Übungsleiter sehen über ihren persönlichen Link nur ihre eigenen Nachweise und bis wann sie gelten.",
        " Through their personal link coaches see only their own qualifications and until when they count.")
    who_de, who_en = ("die Person selbst", "the person") if f.local else (
        "die Person selbst und die Zuständigen", "the person and those responsible")
    mail = _l(lang,
              f" Läuft ein Nachweis ab, erinnern wir, soweit eingerichtet, per E-Mail {who_de}.",
              f" When something runs out, where set up, we remind {who_en} by e-mail.") \
        if f.modules.get("messages") else ""
    scan_de, scan_en = ("", "") if f.shared == "readable" or not f.files_encrypted else (
        "verschlüsselt abgelegten ", " stored encrypted")
    pay = _l(lang,
             " Gültige Trainerlizenzen erscheinen auch bei der Übungsleiter-Abrechnung.",
             " Valid coaching licences also appear with the coach payments.") if f.modules.get("coachpay") else ""
    return _l(lang,
              "**Qualifikationen und Führungszeugnisse.** Von Übungsleitern und Helfern speichern wir Lizenzen, "
              "Ausweise und Kurse (etwa Trainerlizenz, Juleica, Erste Hilfe) mit Erwerb, Gültigkeit, Nummer, "
              f"Aussteller, Fortbildungsstunden, Notizen und gegebenenfalls einem {scan_de}Scan. Zweck "
              "ist ein fachlich geeigneter und sicherer Trainingsbetrieb (Art. 6 Abs. 1 lit. b und f DSGVO; das ist "
              "auch unser berechtigtes Interesse)." + pay + link + mail + "\n\nWer Gruppen mit Minderjährigen leitet "
              "oder dort hilft, legt je nach Aufgabe ein erweitertes Führungszeugnis vor (§ 72a SGB VIII, § 30a BZRG) "
              "oder unterschreibt eine Selbstverpflichtung. Diese Angaben sind besonders schutzbedürftig: Wir "
              "vermerken nur, dass das Führungszeugnis eingesehen wurde, sein Ausstellungsdatum, wann und von wem es "
              "eingesehen wurde und ob es einschlägige Eintragungen enthielt. Das Führungszeugnis selbst, eine Kopie "
              "oder seinen Inhalt speichern wir nicht. Außerdem speichern wir, welcher Nachweis nötig ist und wann wir "
              "zuletzt dazu aufgefordert haben. Die Vermerke sehen nur der Vorstand und die zuständige Person für den "
              "Kinderschutz; wer Gruppen einteilt, erfährt höchstens, dass ein Nachweis fehlt. Zweck ist der Schutz "
              "von Kindern und Jugendlichen (Art. 6 Abs. 1 lit. c und f, Art. 10 DSGVO in Verbindung mit § 72a Abs. 5 "
              "SGB VIII; das ist auch unser berechtigtes Interesse).",
              "**Qualifications and police certificates.** Of coaches and helpers we store licences, cards and courses "
              "(such as a coaching licence, youth leader card, first aid) with the day obtained, validity, number, "
              f"issuer, hours of further training, notes and, where given, a scan{scan_en}. The purpose is "
              "qualified and safe training (Art. 6(1)(b) and (f) GDPR; this is also our legitimate interest)." + pay
              + link + mail + "\n\nWhoever leads groups with minors or helps there shows, depending on the task, an "
              "extended police certificate (§ 72a SGB VIII, § 30a BZRG, German law) or signs a self-declaration. This "
              "information needs special protection: we note only that the certificate was seen, its date of issue, "
              "when and by whom it was seen, and whether it had relevant entries. We never store the certificate, a "
              "copy or its content. We also store which proof is needed and when we last asked for it. Only the board "
              "and the person responsible for child protection see these notes; whoever assigns groups learns at most "
              "that a proof is missing. The purpose is protecting children and young people (Art. 6(1)(c) and (f), "
              "Art. 10 GDPR with § 72a (5) SGB VIII; this is also our legitimate interest).")


def _memberarea(f: Facts, a: Answers, lang: str) -> str:
    more = "".join(", " + _l(lang, de, en) for key, de, en in (
        ("attendance", "Trainingstermine und eigene Anwesenheit", "trainings and own attendance"),
        ("competitions", "eigene Wettkampfergebnisse", "own competition results"),
        ("badges", "eigener Stand beim Sportabzeichen", "own Sports Badge progress")) if f.modules.get(key))
    mail = _l(lang,
              " E-Mails mit Links stehen ohne den Link im Verzeichnis der gesendeten Nachrichten.",
              " E-mails with links stand in the log of sent messages without the link.") \
        if f.modules.get("messages") else ""
    return _l(lang,
              "**Mitgliederbereich.** Mitglieder ab einem festgelegten Alter und Eltern von Mitgliedern unter 18 "
              "können sich im Internet anmelden (persönlicher Link, Anmelde-Link per E-Mail oder Passwort). Eltern "
              "sind die eingetragenen Erziehungsberechtigten und wer für die Familie zahlt. Zu sehen sind die eigenen "
              "Daten und die der Kinder, bis sie 18 werden: Name, Anschrift, Geburtstag, Kontakt, Mitgliedschaft, "
              f"Abteilungen, Gruppen, Kontaktpersonen{more}, keine Bankdaten; von anderen Kontaktpersonen des "
              "Kindes sehen Eltern nur Name und Beziehung. Dafür speichern wir Name, E-Mail-Adresse, zugehörige "
              "Kinder, eine Sperre, Anmeldename, das Passwort nur als "
              "Prüfwert, angemeldete Geräte mit Art, Beginn und Ende, die letzte Nutzung und im Änderungsprotokoll "
              "die Anmeldungen und wer eine Mitgliedschaftsbestätigung abgerufen hat." + mail +
              " Versuche zählt der Server 15 Minuten im Arbeitsspeicher, "
              "je Anschluss (IP-Adresse) und eingegebenem Anmeldenamen oder "
              "E-Mail-Adresse. Zweck ist die Information der Mitglieder (Art. 6 Abs. 1 lit. b DSGVO).",
              "**Members' area.** Members from a set age and parents of members under 18 can sign in on the internet "
              "(personal link, sign-in link by e-mail or password). Parents are the guardians entered and whoever "
              "pays for the family. They see their own data and that of their children until these turn 18: name, "
              f"address, birth date, contact, membership, departments, groups, contact persons{more}, no bank data; "
              "of the child's other "
              "contact persons parents see only name and relation. For this we store name, e-mail address, the "
              "children concerned, a block, sign-in name, the password only as a check value, signed-in "
              "devices with kind, start and end, the last use and "
              "in the log of changes the sign-ins and who fetched a confirmation of membership." + mail +
              " Attempts are counted for 15 minutes in working "
              "memory, per connection (IP address) and sign-in name or e-mail address typed. "
              "The purpose is informing the members (Art. 6(1)(b) GDPR).")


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
    "training": _training,
    "donations": _donations,
    "workhours": _workhours,
    "honours": _honours,
    "assembly": _assembly,
    "facilities": _facilities,
    "qualifications": _qualifications,
    "memberarea": _memberarea,
    "badges": _badges,
}


# --- the whole notice -------------------------------------------------------------------------------------------------

def _controller(f: Facts, a: Answers, lang: str) -> str:
    lines = [esc(a.controller_name or f.club_name)]
    if a.controller_address:
        lines.append(esc(a.controller_address))
    if a.controller_email:
        lines.append(_l(lang, "E-Mail: ", "E-mail: ") + esc(a.controller_email, True))
    if a.controller_phone:
        lines.append(_l(lang, "Telefon: ", "Phone: ") + esc(a.controller_phone, True))
    if a.representatives:
        lines.append(_l(lang, "Vertreten durch: ", "Represented by: ") + esc(a.representatives, True))
    return "  \n".join(lines)


def _core(f: Facts, a: Answers, lang: str) -> list[str]:
    members = _l(lang,
                 "**Mitgliederverwaltung.** Wir verarbeiten Name, Anschrift, Geburtsdatum, Geschlecht, E-Mail-Adresse, "
                 "Telefonnummer, Mitgliedsnummer, Ein- und Austritt, Zeiten einer ruhenden Mitgliedschaft (ohne "
                 "Grund), Familienzugehörigkeit, Abteilungen und Gruppen, "
                 "Funktionen im Verein (z. B. Übungsleiter) sowie Dokumente zur Mitgliedschaft. Zweck ist die "
                 "Durchführung der Mitgliedschaft nach unserer Satzung (Art. 6 Abs. 1 lit. b DSGVO). Kontaktdaten von "
                 "Erziehungsberechtigten und Notfallkontakten erhalten wir meist vom Mitglied (Art. 14 DSGVO); wir "
                 "nutzen sie, um Eltern minderjähriger Mitglieder und im Notfall jemanden zu erreichen (Art. 6 Abs. 1 "
                 "lit. b und f DSGVO).",
                 "**Member records.** We process name, address, date of birth, gender, e-mail address, phone number, "
                 "member number, joining and leaving, times in which the membership rests (without a reason), family, "
                 "departments and groups, functions in the club (e.g. "
                 "coach) and documents of the membership. The purpose is the membership under our statutes "
                 "(Art. 6(1)(b) GDPR). Contact details of guardians and emergency contacts usually come from the "
                 "member (Art. 14 GDPR); we use them to reach the parents of minors and someone in an emergency "
                 "(Art. 6(1)(b) and (f) GDPR).")
    wa = "" if whatsapp(f, a) == "off" else "WhatsApp, "
    consent = _l(lang,
                 f"**Einwilligungen.** Erteilte Einwilligungen (z. B. Fotos, {wa}Veröffentlichungen) "
                 "speichern wir mit der Version des Textes, dem Zeitpunkt und dem Weg (Art. 6 Abs. 1 lit. a und Art. 7 "
                 "Abs. 1 DSGVO). Jede Einwilligung lässt sich jederzeit mit Wirkung für die Zukunft widerrufen.",
                 f"**Consents.** What you agreed to (e.g. photos, {wa}publications) is stored with the version of "
                 "the text, the time and the way (Art. 6(1)(a) and Art. 7(1) GDPR). You can withdraw a consent at any "
                 "time with effect for the future.")
    if a.hosting == "own":
        where = _l(lang, "Die Software läuft auf einem eigenen Server des Vereins.",
                   "The software runs on a server of the club's own.")
    else:
        host = esc(a.hosting_provider, True) or "…"
        loc = f" ({esc(a.hosting_location, True)})" if a.hosting_location else ""
        where = _l(lang,
                   f"Der Server steht bei {host}{loc}, der als Auftragsverarbeiter nach "
                   "Art. 28 DSGVO für uns tätig ist.",
                   f"The server is hosted by {host}{loc}, acting as our processor under "
                   "Art. 28 GDPR.")
    pushed = ""
    if f.backup_host:
        keeper = esc(a.backup_provider or f.backup_host, True)
        pushed = _l(lang,
                    f" Eine Kopie der verschlüsselten Sicherung liegt bei {keeper}; "
                    "dort ist sie ohne unseren Schlüssel nicht lesbar.",
                    f" A copy of the encrypted backup is kept by {keeper}; it "
                    "cannot be read there without our key.")
    if f.backups_nightly:
        backups = _l(lang, " Wir sichern die Daten jede Nacht verschlüsselt.",
                     " We back up the data encrypted every night.")
    elif f.backups:
        backups = _l(lang, " Wir sichern die Daten verschlüsselt.", " We back up the data encrypted.")
    else:
        backups = ""
    if f.local:
        folder = _shared_folder(f, a, lang)
        if f.backups_nightly:
            backups = _l(lang, " Wir sichern die Daten verschlüsselt an den Tagen, an denen wir damit arbeiten.",
                         " We back up the data encrypted on the days we work with it.")
        if folder:
            where = _l(lang, "auf mehreren Rechnern des Vereins. Aus dem Internet ist sie nicht erreichbar; Zugriff "
                             "hat, wer an einem dieser Rechner arbeitet.",
                       "on several computers of the club. It cannot be reached from the internet; those who work at "
                       "one of these computers have access.") + folder
        else:
            where = _l(lang, "auf einem Rechner des Vereins. Aus dem Internet und von anderen Rechnern ist sie "
                             "nicht erreichbar; Zugriff hat nur, wer an diesem Rechner arbeitet.",
                       "on a computer of the club. It cannot be reached from the internet or from other computers; "
                       "only those who work at this computer have access.")
        hosting = _l(lang,
                     f"**Betrieb und Datensicherung.** Wir nutzen die Vereinssoftware Vereinsheim {where} Änderungen "
                     "werden ohne Inhalte protokolliert, IBANs und Kontonummern verschlüsselt gespeichert (Art. 32 "
                     f"DSGVO).{backups}{pushed}",
                     f"**Operation and backups.** We use the club software Vereinsheim {where} Changes are logged "
                     "without their contents, IBANs and account numbers are stored encrypted (Art. 32 GDPR)."
                     f"{backups}{pushed}")
        return [members, consent, hosting]  # no pages on the internet
    sealed_de, sealed_en = "IBANs und Kontonummern", "IBANs and account numbers"
    if f.files_encrypted:
        sealed_de = "IBANs, Kontonummern und abgelegte Dateien (z. B. Anträge, Belege, Bilder)"
        sealed_en = "IBANs, account numbers and stored files (e.g. applications, receipts, pictures)"
    hosting = _l(lang,
                 f"**Betrieb und Datensicherung.** Wir nutzen die Vereinssoftware Vereinsheim. {where} Die Verwaltung "
                 "ist nur aus dem Vereinsnetz bzw. über ein VPN erreichbar; jeder Zugriff erfolgt mit eigenem Konto "
                 f"und Rolle, Änderungen werden ohne Inhalte protokolliert, {sealed_de} "
                 f"verschlüsselt gespeichert (Art. 32 DSGVO).{backups}{pushed}",
                 f"**Operation and backups.** We use the club software Vereinsheim. {where} The administration can "
                 "be reached only from the club's network or through a VPN; everyone works with their own account and "
                 f"role, changes are logged without their contents, {sealed_en} are stored encrypted "
                 f"(Art. 32 GDPR).{backups}{pushed}")
    if f.vpn:
        hosting += _l(lang,
                      " Für das VPN speichern wir je Zugang die Person, den Namen des Geräts, seinen öffentlichen "
                      "Schlüssel und den Zeitpunkt der letzten Verbindung, bis der Zugang gelöscht wird.",
                      " For the VPN we store per access the person, the device's name, its public key and the time of "
                      "the last connection, until the access is deleted.")
    archive = [_docs(f, lang)] if f.docs_kinds else []
    return [members, consent, hosting, *archive, _online(f, lang)]


DOCS_KINDS = {  # docslink/kinds.py
    "receipt": ("Kassenbelege", "petty cash receipts"),
    "minutes": ("Protokolle", "minutes"),
    "donation": ("Zuwendungsbestätigungen", "donation receipts"),
    "attachment": ("Anhänge von Sitzungen", "attachments of meetings"),
    "membership": ("Aufnahmeanträge und andere Unterlagen zur Mitgliedschaft",
                   "membership applications and other papers of the membership"),
    "declaration": ("Erklärungen der Übungsleiter", "coaches' declarations"),
    "qualification": ("Nachweise und Lizenzen", "certificates and licences"),
}


def _docs(f: Facts, lang: str) -> str:
    """The link to Docs (docslink): readable copies, who opens them, and how long a removed one stays."""
    kinds = ", ".join(_l(lang, *DOCS_KINDS[k]) for k in f.docs_kinds)
    bank = _l(lang, " Das gilt auch für Bankverbindungen auf Aufnahmeanträgen.",
              " That includes bank details on membership applications.") if "membership" in f.docs_kinds else ""
    reading = _l(lang, " Beim Buchen in der Handkasse liest die Ablage den neuen Beleg außerdem sofort, um Tag und "
                       "Betrag vorzuschlagen; dafür speichert sie ihn nicht.",
                 " While a petty cash entry is booked, the archive also reads the new receipt at once to suggest "
                 "the day and amount; it does not store it for that.") if f.docs_reads_receipts else ""
    return _l(lang,
              f"**Dokumentenablage.** Kopien dieser Unterlagen liegen durchsuchbar in unserer Dokumentenablage "
              f"(Software Docs): {kinds}. Zweck ist, sie wiederzufinden (Art. 6 Abs. 1 lit. f DSGVO). Die Kopien sind "
              f"dort nicht verschlüsselt gespeichert.{bank} Gesucht und geöffnet werden sie in der "
              "Vereinssoftware, nach den Aufgaben im Verein. In der Ablage selbst liest sie nur, wem dort "
              "ausdrücklich das Leserecht dafür gegeben wurde; technisch zugänglich sind sie außerdem denen, "
              "die die Ablage betreiben. "
              "Wird eine Unterlage in der Vereinssoftware gelöscht, kommt die Kopie in den Papierkorb der "
              "Ablage und wird nach dessen Frist (üblich sind 30 Tage) gelöscht; in Sicherungen der Ablage bleibt sie, "
              f"bis diese ablaufen.{reading}",
              f"**Document archive.** Copies of these documents are kept searchable in our document archive (software "
              f"Docs): {kinds}. The purpose is to find them again (Art. 6(1)(f) GDPR). The copies are not stored "
              f"encrypted there.{bank} They are searched and opened in the club software, according "
              "to each person's task in the club. In the archive itself only people who were expressly given "
              "read access there can read them; those who run the archive also have technical access. When "
              "a document is deleted in the "
              "club software, its copy goes to the archive's trash and is deleted after the trash's period (usually 30 "
              f"days); backups of the archive keep it until they expire.{reading}")


def _shared_folder(f: Facts, a: Answers, lang: str) -> str:
    """The folder through which several computers work with one club (app/shared)."""
    if f.shared == "none":
        return ""
    if a.shared_hosting == "own":
        where = _l(lang, "in einem Ordner im eigenen Netz des Vereins", "in a folder in the club's own network")
    else:
        host = esc(a.shared_provider, True) or "…"
        where = _l(lang, f"in einem Ordner bei {host}, der als Auftragsverarbeiter nach Art. 28 DSGVO für uns tätig "
                         "ist",
                   f"in a folder kept by {host}, acting as our processor under Art. 28 GDPR")
    readable = _l(lang,
                  " Belege der Barkasse, Protokolle, Spendenbestätigungen, Anträge, Kündigungen, Erklärungen und "
                  "Nachweise von Qualifikationen liegen dort als lesbare Dateien; öffnen kann sie, wer Zugang zu dem "
                  "Ordner hat. In Anträgen kann auch die Bankverbindung stehen. "
                  "Alle anderen Dokumente sind auch dort verschlüsselt.",
                  " Petty cash receipts, minutes, donation receipts, applications, cancellations, declarations and "
                  "proofs of qualifications lie there as readable files; whoever has access to the folder can open "
                  "them. Applications may hold bank details too. All other documents are encrypted there too.") \
        if f.shared == "readable" else ""
    return _l(lang, f" Die Rechner tauschen die Daten {where} aus; die Datenbank mit den Mitgliederdaten ist dort "
                    f"verschlüsselt.{readable}",
              f" The computers exchange the data {where}; the database with the members' data is encrypted there."
              f"{readable}")


def _online(f: Facts, lang: str) -> str:
    """The public pages, whatever module they belong to (this notice and the personal links are always there), and what
    they keep in the reader's browser (frontend: i18n.ts, publicLink.ts, coachLink.ts, coachQueue.ts, coach-sw.js,
    FeedbackView.vue)."""
    on = f.modules
    # what the coach's personal link opens (coachlinks.py)
    coach = any(on.get(m) for m in ("attendance", "homepage", "competitions", "training", "workhours", "facilities",
                                    "qualifications", "badges"))
    pages = [_l(lang, "diese Erklärung", "this notice"),
             _l(lang, "Seiten persönlicher Links", "pages of personal links")]
    if on.get("portal"):
        pages.append(_l(lang, "Aufnahmeportal", "sign-up portal"))
    if coach:
        pages.append(_l(lang, "Übungsleiter-Seite", "coach page"))
    if on.get("workhours"):
        pages.append(_l(lang, "Helfer-Seite", "helper page"))
    if on.get("memberarea"):
        pages.append(_l(lang, "Mitgliederbereich", "members' area"))
    # the only cookie of the public pages (memberarea/signin.py)
    cookies = _l(lang,
                 "setzen keine Cookies bis auf eines, das die Anmeldung im Mitgliederbereich hält (technisch nötig, § "
                 f"25 Abs. 2 TDDDG; höchstens {SESSION_DAYS} Tage)",
                 "set no cookies except one that keeps you signed in to the members' area (technically necessary, § "
                 f"25(2) TDDDG; at most {SESSION_DAYS} days)") if on.get("memberarea") else \
        _l(lang, "setzen keine Cookies", "set no cookies")
    if on.get("homepage"):
        pages.append("Website" if lang != "en" else "website")
    draft = _l(lang, " und der Entwurf des Aufnahmeantrags", " and the draft of the membership application") \
        if on.get("portal") else ""
    if not coach:
        coaches = ""
    elif on.get("attendance"):
        coaches = _l(lang,
                     " Auf dem Gerät von Übungsleitern bleiben außerdem ihr persönlicher Link, die Dateien der App "
                     "und noch nicht gesendete Anwesenheiten (ohne Namen).",
                     " On coaches' devices their personal link, the app's files and attendance not sent yet (without "
                     "names) are kept as well.")
    else:
        coaches = _l(lang,
                     " Auf dem Gerät von Übungsleitern bleiben außerdem ihr persönlicher Link und die Dateien der "
                     "App.",
                     " On coaches' devices their personal link and the app's files are kept as well.")
    feedback = _l(lang, "; auf der Rückmeldeseite des Trainings ein zufälliger Gerätekennwert",
                  "; on the training feedback page a random device value") if f.training_feedback else ""
    return _l(lang,
              f"**Unsere Seiten im Internet.** Unsere öffentlichen Seiten ({', '.join(pages)}) {cookies}, "
              "nutzen kein Tracking und keine Analysedienste und laden keine Inhalte, Schriften oder Karten von "
              "fremden Servern. Der Server speichert keine Zugriffsprotokolle. Beim Aufruf verarbeitet er die "
              "IP-Adresse kurzzeitig, um die Seite auszuliefern (Art. 6 Abs. 1 lit. f DSGVO). Nur im eigenen "
              "Browser und nur für die gewünschte Funktion wird gespeichert (§ 25 Abs. 2 TDDDG): die gewählte "
              f"Sprache; bis zum Schließen des Tabs die Kennung eines persönlichen Links{draft}{feedback}." + coaches,
              f"**Our pages on the internet.** Our public pages ({', '.join(pages)}) {cookies}, use no "
              "tracking or analytics and load no content, fonts or maps from other servers. The server keeps no access "
              "logs. "
              "When you visit, it processes your IP address briefly to deliver the page (Art. 6(1)(f) GDPR). Stored "
              "only in your browser and only for the function you asked for (§ 25(2) TDDDG): the language you choose; "
              f"until the tab is closed, the key of a personal link{draft}{feedback}." + coaches)


def _recipients(f: Facts, a: Answers, lang: str) -> list[str]:
    if f.local:
        out = [_l(lang, "Im Verein sehen die Daten nur die Personen, die mit der Vereinssoftware arbeiten. Andere, "
                        "etwa Übungsleiter, bekommen nur, was sie für ihre Aufgabe brauchen.",
                  "Within the club, only the people who work with the club software see the data. Others, such as "
                  "coaches, get only what they need for their task.")]
    else:
        out = [_l(lang, "Im Verein sehen nur die Personen Daten, die sie für ihre Aufgabe brauchen (Vorstand, Kasse, "
                        "Mitgliederverwaltung, Übungsleiter für ihre Gruppen).",
                  "Within the club, only the people who need data for their task see it (board, treasurer, membership "
                  "administration, coaches for their groups).")]
    if not f.local and a.hosting == "provider" and a.hosting_provider:
        out.append(_l(lang, f"Hosting: {esc(a.hosting_provider, True)} (Auftragsverarbeiter)",
                      f"Hosting: {esc(a.hosting_provider, True)} (processor)"))
    if f.email == "smtp":
        out.append(_l(lang, f"E-Mail-Versand: {esc(a.email_provider, True) or '…'} (Auftragsverarbeiter)",
                      f"Sending e-mail: {esc(a.email_provider, True) or '…'} (processor)"))
    if f.mail_relay_host:
        relay = esc(a.mail_relay_provider or f.mail_relay_host, True)
        out.append(_l(lang, f"Zustellung der E-Mails unseres Mailservers: {relay} (Auftragsverarbeiter)",
                      f"Delivering the e-mail of our mail server: {relay} (processor)"))
    if f.whatsapp == "api":
        out.append(_l(lang, "WhatsApp: Meta Platforms Ireland Ltd. (Auftragsverarbeiter)",
                      "WhatsApp: Meta Platforms Ireland Ltd. (processor)"))
    if f.backup_host:
        keeper = esc(a.backup_provider or f.backup_host, True)
        out.append(_l(lang, f"Datensicherung: {keeper} (nur verschlüsselt)", f"Backups: {keeper} (encrypted only)"))
    if f.shared != "none" and a.shared_hosting == "provider":
        keeper = esc(a.shared_provider, True) or "…"
        out.append(_l(lang, f"Gemeinsamer Ordner unserer Rechner: {keeper} (Auftragsverarbeiter)",
                      f"Folder our computers share: {keeper} (processor)"))
    if f.sepa:
        out.append(_l(lang, "Banken (SEPA-Lastschrift)", "Banks (SEPA direct debit)"))
    if a.federations and f.modules.get("exports"):
        out.append(_l(lang, f"Verbände: {esc(a.federations, True)}", f"Federations: {esc(a.federations, True)}"))
    if a.insurance:
        out.append(_l(lang, f"Versicherung im Schadensfall: {esc(a.insurance, True)}",
                      f"Insurance in case of a claim: {esc(a.insurance, True)}"))
    if a.other_recipients:
        out.append(esc(a.other_recipients))
    return out


def _third_countries(f: Facts, a: Answers, lang: str) -> str:
    parts = []
    if whatsapp(f, a) != "off":
        parts.append(_l(lang,
                        "Meta kann Daten von WhatsApp-Nachrichten in die USA übermitteln. Meta Platforms, Inc. ist "
                        "nach dem EU-U.S. Data Privacy Framework zertifiziert, für das die EU-Kommission am "
                        "10.07.2023 einen Angemessenheitsbeschluss erlassen hat (Art. 45 DSGVO).",
                        "Meta may transfer data of WhatsApp messages to the USA. Meta Platforms, Inc. is certified "
                        "under the EU-U.S. Data Privacy Framework, for which the European Commission adopted an "
                        "adequacy decision on 10 July 2023 (Art. 45 GDPR)."))
    outside = [who for on, who in (
        (not f.local and a.hosting == "provider" and a.hosting_third_country, _l(lang, "Hosting", "hosting")),
        (f.email == "smtp" and a.email_third_country, _l(lang, "E-Mail-Versand", "sending e-mail")),
        (f.mail_relay_host and a.mail_relay_third_country,
         _l(lang, "Zustellung der E-Mails unseres Mailservers", "delivering the e-mail of our mail server")),
        (f.shared != "none" and a.shared_hosting == "provider" and a.shared_third_country,
         _l(lang, "gemeinsamer Ordner unserer Rechner", "the folder our computers share")),
        (a.other_third_country, _l(lang, "weitere oben genannte Empfänger", "other recipients named above"))) if on]
    if outside:
        basis = esc(a.third_country_basis, True) or _l(
            lang, *TRANSFER_BASIS)
        parts.append(_l(lang,
                        f"Außerhalb der EU bzw. des EWR werden Daten verarbeitet für: {', '.join(outside)}. Die "
                        f"Übermittlung stützen wir auf: {basis}.",
                        f"Data is processed outside the EU/EEA for: {', '.join(outside)}. The transfer rests on: "
                        f"{basis}."))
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
              f"bzw. des letzten Beitrags plus {f.retention_years} Jahre auf. Dann erinnert die Vereinssoftware den "
              "Vorstand an archivierte frühere Mitglieder; er prüft und löscht ihre Daten von Hand, automatisch "
              "werden sie nicht gelöscht.",
              "We keep members' data for the duration of the membership. After that we keep it, as far as bookkeeping "
              "and tax law require (§ 147 AO), until the end of the calendar year of leaving or of the last fee plus "
              f"{f.retention_years} years. Then the club software reminds the board of archived former members; the "
              "board checks and deletes their data by hand, it is not deleted automatically."),
           _l(lang, "Nachweise über Einwilligungen bewahren wir auf, solange die Einwilligung gilt und wir sie "
                    "nachweisen müssen.",
              "Records of consents are kept as long as the consent applies and we must be able to prove it."),
           _l(lang, "Wer Aufgaben als Übungsleitung oder im Vorstand übernimmt oder abgibt, steht in einer Liste der "
                    "Schritte dafür; sie wird ein Jahr nach dem Abschluss gelöscht, spätestens zwei Jahre nach der "
                    "letzten Änderung.",
              "Whoever takes on or hands over tasks as a coach or on the board is named in a list of the steps for it; "
              "it is deleted a year after it is finished, at the latest two years after its last change.")]
    on = f.modules
    books = [_l(lang, de, en) for key, de, en in (("fees", "Beitragsläufe und Zahlungen", "fee runs and payments"),
                                                  ("coachpay", "Übungsleiter-Abrechnungen", "coach payments"))
             if on.get(key)]
    if books:
        what = ", ".join(books)
        out.append(_l(lang,
                      f"Buchungsunterlagen ({what}): Nach dem Löschen einer Person bleiben ihr Name und ihre "
                      f"Zahlungsangaben darin, bis {f.retention_years} Jahre nach Ende des Kalenderjahres der Buchung "
                      "vergangen sind; dann werden sie automatisch anonymisiert.",
                      f"Bookkeeping records ({what}): after a person is deleted, their name and payment details stay "
                      f"in them until {f.retention_years} years after the end of the calendar year of the booking; "
                      "then they are anonymised automatically."))
    if on.get("pettycash"):
        out.append(_l(lang, "Buchungen der Handkasse: dauerhaft, sie lassen sich nicht löschen.",
                      "Petty cash entries: permanently, they cannot be deleted."))
    if on.get("donations"):
        out.append(_l(lang,
                      f"Spenden und Zuwendungsbestätigungen: bis {f.retention_years} Jahre nach Ende des "
                      "Kalenderjahres der Spende bzw. der Ausstellung vergangen sind, auch wenn die Person vorher "
                      "gelöscht wird. Dann werden das Doppel der Bestätigung und Name und Anschrift darauf "
                      "automatisch gelöscht, ebenso die Angaben von Spendern, die keine Mitglieder (mehr) sind; ihre "
                      "Beträge bleiben ohne Namen. Tag, Betrag und Art der Spenden von Mitgliedern bleiben ihnen "
                      "zugeordnet, bis das Mitglied gelöscht wird.",
                      f"Donations and donation receipts: until {f.retention_years} years after the end of the calendar "
                      "year of the donation or the issue, also when the person is deleted earlier. Then the receipt's "
                      "copy with the name and address on it is deleted automatically, and so are the details of "
                      "donors who are no (longer) members; their amounts stay without names. Day, amount and kind of "
                      "members' donations stay with the member until the member is deleted."))
    nameless = [_l(lang, de, en) for key, de, en in (("attendance", "Anwesenheitslisten", "attendance lists"),
                                                     ("competitions", "Wettkampfergebnisse", "competition results"),
                                                     ("training", "Trainingspläne", "training plans"))
                if on.get(key)]
    if nameless:
        what = _enum(lang, nameless)
        out.append(_l(lang, f"{what}: mit Namen, bis das Mitglied gelöscht wird; danach bleiben sie ohne Namen.",
                      f"{what[0].upper()}{what[1:]}: with names until the member is deleted; after that they stay "
                      "without names."))
    if on.get("workhours"):
        out.append(_l(lang,
                      "Arbeitsstunden, Eintragungen und Befreiungen: bis das Mitglied gelöscht wird. Abgeschlossene "
                      "Jahre behalten die Stunden und Beträge danach ohne Namen.",
                      "Work hours, sign-ups and exemptions: until the member is deleted. Closed years keep the hours "
                      "and amounts after that without the name."))
    if on.get("honours"):
        out.append(_l(lang, "Ehrungen: bis das Mitglied gelöscht wird; dann werden sie mitgelöscht.",
                      "Honours: until the member is deleted; they are deleted with them."))
    if on.get("badges"):
        out.append(_l(lang, "Angaben zum Sportabzeichen: bis das Mitglied gelöscht wird; dann werden sie mitgelöscht.",
                      "Sports Badge results and badges: until the member is deleted; they are deleted with them."))
    if on.get("assembly"):
        out.append(_l(lang,
                      "Protokolle, Anwesenheitslisten, Anträge, Wahlen und Amtszeiten: dauerhaft als Unterlagen des "
                      "Vereins, mit Namen auch dann, wenn die Person sonst gelöscht wird. Angaben zu Einladungen "
                      "werden mit dem Mitglied gelöscht.",
                      "Minutes, attendance lists, motions, elections and terms of office: permanently as records of "
                      "the association, with names also when the person is deleted otherwise. Records of invitations "
                      "are deleted with the member."))
    if on.get("facilities"):
        out.append(_l(lang,
                      "Leihgaben und Schlüssel: mit Namen, bis das Mitglied gelöscht wird; danach ohne Namen, "
                      "Unterschriften und Notizen. Name, Kontakt und Notizen externer Mieter: bis "
                      f"{f.retention_years} Jahre nach Ende des Kalenderjahres der Buchung vergangen sind; dann werden "
                      "sie automatisch gelöscht.",
                      "Items lent and keys: with names until the member is deleted; after that without names, "
                      "signatures and notes. Name, contact and notes of external renters: until "
                      f"{f.retention_years} years after the end of the calendar year of the booking; then they are "
                      "deleted automatically."))
    if on.get("memberarea"):
        out.append(_l(lang,
                      "Zugänge zum Mitgliederbereich: bis das Mitglied archiviert wird, sonst bis "
                      f"{IDLE_DAYS} Tage, nachdem es dort nichts mehr zu sehen gibt (etwa weil die Kinder 18 sind); "
                      f"Anmeldungen von Geräten enden nach spätestens {SESSION_DAYS} Tagen.",
                      "Accounts of the members' area: until the member is archived, else until "
                      f"{IDLE_DAYS} days after there is nothing to see any more (the children turned 18, say); "
                      f"sign-ins of devices end after {SESSION_DAYS} days at the latest."))
    if on.get("qualifications"):
        months = f.certificate_keep_months
        after_de = f"spätestens {months} Monate" if months > 1 else "spätestens einen Monat" if months else "sofort"
        after_en = f"at the latest {months} months" if months > 1 else (
            "at the latest one month" if months else "at once")
        out.append(_l(lang,
                      "Qualifikationen und ihre Scans: bis das Mitglied gelöscht wird; dann werden sie mitgelöscht. "
                      f"Vermerke zu Führungszeugnissen und Selbstverpflichtungen: {after_de} nach dem Ende der "
                      "Tätigkeit (oder nach der Einsichtnahme, wenn diese später war oder die Tätigkeit nicht "
                      "aufgenommen wurde); dann werden sie automatisch gelöscht.",
                      "Qualifications and their scans: until the member is deleted; they are deleted with them. Notes "
                      f"on police certificates and self-declarations: {after_en} after the activity ends (or after "
                      "they were seen, when that was later or the activity was never taken up); then they are deleted "
                      "automatically."))
    if f.modules.get("portal"):
        out.append(_l(lang, f"Nicht angenommene Aufnahmeanträge: {f.signup_keep_days} Tage.",
                      f"Applications not accepted: {f.signup_keep_days} days."))
    if f.modules.get("messages"):
        out.append(_l(lang, f"Inhalte und Adressen im Versandprotokoll: {f.message_keep_days} Tage.",
                      f"Contents and addresses in the message log: {f.message_keep_days} days."))
    accounts = "" if f.local else _l(lang, "Verwaltungskonten: bis der Vorstand sie löscht. ",
                                     "Administration accounts: until the board deletes them. ")
    out.append(accounts + _l(lang, "Protokoll der Änderungen (wer wann was, ohne "
                        "Inhalte): dauerhaft, damit Änderungen nachvollziehbar bleiben.",
                  "Log of changes (who, when, what, without contents): permanently, so changes can be traced."))
    if f.backups:
        monthly_de = f" und Monatssicherungen ({f.backup_keep_monthly})" if f.backup_keep_monthly else ""
        monthly_en = f" and monthly ones ({f.backup_keep_monthly})" if f.backup_keep_monthly else ""
        out.append(_l(lang, f"Sicherungen: die neuesten Tagessicherungen ({f.backup_keep_daily}){monthly_de}; von Hand "
                            f"erstellte mindestens {MANUAL_DAYS} Tage, zum Aufbewahren markierte länger.",
                      f"Backups: the newest daily ones ({f.backup_keep_daily}){monthly_en}; ones made by hand at least "
                      f"{MANUAL_DAYS} days, ones marked to keep longer."))
    if f.shared != "none":
        cloud_de, cloud_en = (" Der Anbieter bewahrt Gelöschtes je nach Einstellung noch eine Zeit lang im Papierkorb "
                              "und im Versionsverlauf auf.",
                              " Depending on its settings, the provider keeps what was deleted for some time in its "
                              "recycle bin and version history.") if a.shared_hosting == "provider" else ("", "")
        out.append(_l(lang, f"Frühere Stände im gemeinsamen Ordner: {KEEP_DAYS} Tage; gelöscht werden sie, sobald "
                            f"danach wieder mit der Vereinssoftware gearbeitet wird.{cloud_de}",
                      f"Earlier states in the shared folder: {KEEP_DAYS} days; they are deleted as soon as the club "
                      f"software is used again after that.{cloud_en}"))
    return out


def _authority(a: Answers, lang: str) -> str:
    if a.state == "other":
        who = esc(a.authority_other, True) or "…"
    elif a.state in AUTHORITIES:
        auth = AUTHORITIES[a.state]
        who = f"{esc(auth.name, True)}, <{auth.url}>"
    else:
        who = _l(lang, *AUTHORITY)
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
    club = esc(" ".join((a.controller_name or f.club_name).split()), True)  # a heading is one line
    n = 0

    def h(title_de: str, title_en: str, title_du: str = "") -> str:
        nonlocal n
        n += 1
        return f"## {n}. {_l(lang, title_de, title_en, title_du)}"

    before_de, before_en = ("vor der Weitergabe an Mitglieder", "before handing it out") if f.local else (
        "vor der Veröffentlichung", "before publishing")
    parts = [
        _l(lang, f"# Datenschutzerklärung – {club}", f"# Privacy notice – {club}"),
        _l(lang,
           f"> **Vorlage – keine Rechtsberatung.** Von Vereinsheim am {_day(day, lang)} aus den Einstellungen und "
           f"Angaben des Vereins erzeugt. Bitte {before_de} von einer fachkundigen Person prüfen lassen "
           "und diesen Hinweis dann weglassen.",
           f"> **Template – not legal advice.** Generated by Vereinsheim on {_day(day, lang)} from the club's settings "
           f"and answers. Have it checked by a professional {before_en}, then leave this note out."),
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
