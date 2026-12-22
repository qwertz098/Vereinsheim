"""Server texts of the privacy notice generator (merged into `app.i18n.MESSAGES`; English base, German complete)."""

MESSAGES: dict[str, dict[str, str]] = {
    "privacy_incomplete": {"en": "The privacy notice still needs answers in its questionnaire.",
                           "de": "Für die Datenschutzerklärung fehlen noch Angaben im Fragebogen."},
    "privacy_too_long": {"en": "The privacy notice ({0}) is longer than {1} characters, the most the page takes.",
                         "de": "Die Datenschutzerklärung ({0}) ist länger als {1} Zeichen, mehr nimmt die Seite "
                               "nicht."},
    "privacy_already_published": {"en": "This version has been published before; its day stays on record. Open it with "
                                        "Edit and save it as a new version to publish it again.",
                                  "de": "Diese Fassung war schon veröffentlicht; ihr Tag bleibt als Nachweis. Zum "
                                        "erneuten Veröffentlichen mit „Bearbeiten“ öffnen und als neue Fassung "
                                        "speichern."},
    "privacy_already_published_local": {
        "en": "This version has been in force before; its day stays on record. Open it with Edit and save it as a new "
              "version to put it in force again.",
        "de": "Diese Fassung war schon gültig; ihr Tag bleibt als Nachweis. Um sie erneut festzulegen, mit "
              "„Bearbeiten“ öffnen und als neue Fassung speichern."},
    "privacy_placeholders": {"en": "The version still has parts to fill in: {0}. Complete them in the questionnaire or "
                                   "the text and save a new version.",
                             "de": "In der Fassung ist noch etwas auszufüllen: {0}. Im Fragebogen oder im Text "
                                   "ergänzen und eine neue Fassung speichern."},
    "privacy_published_stays": {"en": "A published version stays as the record of what members were told.",
                                "de": "Eine veröffentlichte Fassung bleibt als Nachweis, worüber die Mitglieder "
                                      "informiert wurden."},
    "privacy_published_stays_local": {
        "en": "A version that was in force stays as the record of what members were told.",
        "de": "Eine Fassung, die gültig war, bleibt als Nachweis, worüber die Mitglieder informiert wurden."},
}
