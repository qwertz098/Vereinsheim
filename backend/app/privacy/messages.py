"""Server texts of the privacy notice generator (merged into `app.i18n.MESSAGES`; English base, German complete)."""

MESSAGES: dict[str, dict[str, str]] = {
    "privacy_incomplete": {"en": "The privacy notice still needs these answers: {0}.",
                           "de": "Für die Datenschutzerklärung fehlen noch diese Angaben: {0}."},
    "privacy_too_long": {"en": "The privacy notice ({0}) is longer than {1} characters, the most the terms page takes.",
                         "de": "Die Datenschutzerklärung ({0}) ist länger als {1} Zeichen, mehr nimmt die Seite der "
                               "Vereinsdokumente nicht."},
    "privacy_published_stays": {"en": "A published version stays as the record of what members were told.",
                                "de": "Eine veröffentlichte Fassung bleibt als Nachweis, worüber die Mitglieder "
                                      "informiert wurden."},
}
