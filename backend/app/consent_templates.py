"""Ready-made consent texts (Kristian, 2026-12-20: photo consents, publication per place, "Mitgelieferte Vorlagen").

They are suggestions for the board, not legal advice: the board adapts them to the club and publishes them as its own
texts (consent_text_publish). Each text is written so that it fits an adult and a parent signing for a child.
"""

from . import richtext
from .commands import Context, command
from .consents import TextList, TextOut, Wording
from .schemas import Empty

_REVOKE_DE = ("Die Einwilligung ist freiwillig. Ich kann sie jederzeit ohne Angabe von Gründen für die Zukunft "
              "widerrufen, zum Beispiel per E-Mail an den Vorstand; bis dahin Veröffentlichtes bleibt davon unberührt, "
              "soweit es der Verein nicht mehr entfernen kann.")
_REVOKE_EN = ("This consent is voluntary. I can withdraw it at any time for the future without giving reasons, for "
              "example by e-mail to the board; what was published until then is not affected where the club can no "
              "longer remove it.")

TEMPLATES: list[tuple[str, dict[str, tuple[str, str]]]] = [
    ("photos", {
        "de": ("Fotos und Videos im Verein",
               "Ich bin einverstanden, dass bei Training, Wettkämpfen und Veranstaltungen des Vereins Fotos und Videos "
               "von mir bzw. von meinem Kind gemacht und vereinsintern verwendet werden (zum Beispiel für "
               "Trainingsauswertung und das Vereinsarchiv).\n\nOb und wo Bilder veröffentlicht werden, regeln die "
               "folgenden Zustimmungen einzeln.\n\n" + _REVOKE_DE),
        "en": ("Photos and videos in the club",
               "I agree that photos and videos of me or of my child are taken at training sessions, competitions and "
               "events of the club and used within the club (for example to review training and for the club "
               "archive).\n\nWhether and where pictures are published is covered by the following consents one by "
               "one.\n\n" + _REVOKE_EN),
    }),
    ("photos_website", {
        "de": ("Fotos auf der Vereinswebsite",
               "Ich bin einverstanden, dass Fotos und Videos von mir bzw. von meinem Kind auf der Website des Vereins "
               "veröffentlicht werden, mit Vornamen nur, wenn es zum Bild gehört (zum Beispiel bei Siegerehrungen). "
               "Im Internet veröffentlichte Bilder können weltweit abgerufen und von Dritten kopiert werden.\n\n"
               + _REVOKE_DE),
        "en": ("Photos on the club website",
               "I agree that photos and videos of me or of my child are published on the club's website, with the "
               "first name only where it belongs to the picture (for example at award ceremonies). Pictures on the "
               "internet can be seen worldwide and copied by others.\n\n" + _REVOKE_EN),
    }),
    ("photos_social", {
        "de": ("Fotos in sozialen Medien",
               "Ich bin einverstanden, dass Fotos und Videos von mir bzw. von meinem Kind auf den Seiten des Vereins "
               "in sozialen Medien (zum Beispiel Instagram, Facebook) veröffentlicht werden. Die Anbieter dieser "
               "Dienste können die Bilder nach ihren eigenen Regeln verarbeiten, auch außerhalb der EU.\n\n"
               + _REVOKE_DE),
        "en": ("Photos on social media",
               "I agree that photos and videos of me or of my child are published on the club's social media pages "
               "(for example Instagram, Facebook). The providers of these services may process the pictures under "
               "their own rules, also outside the EU.\n\n" + _REVOKE_EN),
    }),
    ("photos_press", {
        "de": ("Fotos für die Presse",
               "Ich bin einverstanden, dass der Verein Fotos von mir bzw. von meinem Kind an die örtliche Presse gibt, "
               "zum Beispiel für Berichte über Wettkämpfe. Was die Zeitung veröffentlicht, entscheidet sie selbst.\n\n"
               + _REVOKE_DE),
        "en": ("Photos for the press",
               "I agree that the club passes photos of me or of my child on to the local press, for example for "
               "reports on competitions. What the newspaper publishes is its own decision.\n\n" + _REVOKE_EN),
    }),
    ("contact_public", {
        "de": ("Als Ansprechpartner auf der Website",
               "Ich bin einverstanden, dass der Verein mich auf seiner Website als Ansprechpartner nennt, zum "
               "Beispiel bei einem Termin, mit Namen, E-Mail-Adresse und Telefonnummer. Im Internet veröffentlichte "
               "Angaben können weltweit abgerufen und von Dritten kopiert werden.\n\n" + _REVOKE_DE),
        "en": ("Named as contact on the website",
               "I agree that the club names me as contact person on its website, for example for a date, with name, "
               "e-mail address and phone number. Details published on the internet can be seen worldwide and copied "
               "by others.\n\n" + _REVOKE_EN),
    }),
    ("photos_print", {
        "de": ("Fotos in Vereinszeitung und Aushang",
               "Ich bin einverstanden, dass Fotos von mir bzw. von meinem Kind in der Vereinszeitung, in Flyern und "
               "im Aushang des Vereins (zum Beispiel im Vereinsheim) verwendet werden.\n\n" + _REVOKE_DE),
        "en": ("Photos in the club magazine and on notice boards",
               "I agree that photos of me or of my child are used in the club magazine, in flyers and on the club's "
               "notice boards (for example in the clubhouse).\n\n" + _REVOKE_EN),
    }),
    ("coach_contact", {
        "de": ("Kontaktdaten für Übungsleiter",
               "Ich bin einverstanden, dass die Übungsleiter und Helfer meiner Gruppen bzw. der Gruppen meines Kindes "
               "meine Telefonnummer und E-Mail-Adresse sehen und in ihr Telefon übernehmen dürfen, ebenso die der "
               "angegebenen Erziehungsberechtigten und Notfallkontakte, um zum Beispiel bei Trainingsausfall oder "
               "einem Unfall Bescheid zu geben. Ohne diese Einwilligung sehen sie nur den Namen.\n\n" + _REVOKE_DE),
        "en": ("Contact details for coaches",
               "I agree that the coaches and helpers of my groups, or of my child's groups, see my phone number and "
               "e-mail address and may keep them on their phone, and those of the guardians and emergency contacts "
               "given, for example to let us know when training is cancelled or after an accident. Without this "
               "consent they see the name only.\n\n" + _REVOKE_EN),
    }),
    ("results_public", {
        "de": ("Wettkampfergebnisse auf der Website",
               "Ich bin einverstanden, dass der Verein Ergebnisse von Wettkämpfen, an denen ich bzw. mein Kind "
               "teilnehme, auf seiner Website mit Vor- und Nachnamen veröffentlicht (Platz, Zeit, Punkte, "
               "Altersklasse, Mannschaft). Ohne diese Einwilligung erscheint das Ergebnis dort nur als "
               "„Teilnehmer“. Im Internet veröffentlichte Angaben können weltweit abgerufen und von Dritten "
               "kopiert werden.\n\n" + _REVOKE_DE),
        "en": ("Competition results on the website",
               "I agree that the club publishes results of competitions in which I or my child take part on its "
               "website with first and last name (place, time, points, age class, team). Without this consent the "
               "result appears there only as \"participant\". Details published on the internet can be seen worldwide "
               "and copied by others.\n\n" + _REVOKE_EN),
    }),
    ("congratulations_public", {
        "de": ("Glückwünsche zu Geburtstagen und Jubiläen",
               "Ich bin einverstanden, dass der Verein mir zu runden Geburtstagen und Vereinsjubiläen öffentlich "
               "gratuliert und dabei meinen Vor- und Nachnamen, das Alter bzw. die Jahre der Mitgliedschaft und "
               "Ehrungen nennt: im Aushang im Vereinsheim, in der Vereinszeitung und auf der Website. Ohne diese "
               "Einwilligung gratuliert der Verein nur persönlich. Im Internet veröffentlichte Angaben können "
               "weltweit abgerufen und von Dritten kopiert werden.\n\n" + _REVOKE_DE),
        "en": ("Congratulations on birthdays and anniversaries",
               "I agree that the club congratulates me in public on round birthdays and anniversaries of membership, "
               "naming my first and last name, my age or my years of membership and honours: on the notice board in "
               "the clubhouse, in the club magazine and on the website. Without this consent the club congratulates "
               "me in person only. Details published on the internet can be seen worldwide and copied by "
               "others.\n\n" + _REVOKE_EN),
    }),
]


@command("consent_templates", "Ready-made consent texts the board can adapt and publish: photos and videos in the "
         "club, and their publication one place at a time (website, social media, press, print); contact details for "
         "coaches; competition results on the website; congratulations on birthdays and anniversaries. Suggestions, "
         "not legal advice.", input=Empty,
         output=TextList, method="GET", path="/consents/templates", tag="consents")
def consent_templates(ctx: Context, _: Empty) -> TextList:
    return TextList(items=[
        TextOut(id=0, topic=topic, version=0, required=False, editorial=False, ask_members=True, retired=False,
                content={lang: Wording(title=title, body=body) for lang, (title, body) in texts.items()},
                html={lang: richtext.html(body) for lang, (_, body) in texts.items()}, created_at="")
        for topic, texts in TEMPLATES])
