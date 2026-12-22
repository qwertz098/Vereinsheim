"""Server texts of the link to Docs (merged into `app.i18n.MESSAGES`; English base, German complete)."""

MESSAGES: dict[str, dict[str, str]] = {
    # titles of the copies in Docs
    "docs_title_receipt": {"en": "Receipt {0} {1}", "de": "Beleg {0} {1}"},
    "docs_title_minutes": {"en": "Minutes · {0} · {1}", "de": "Protokoll · {0} · {1}"},
    "docs_title_attachment": {"en": "{0} · {1} · {2}", "de": "{0} · {1} · {2}"},
    "docs_title_donation": {"en": "Donation receipt {0} · {1}", "de": "Zuwendungsbestätigung {0} · {1}"},
    "docs_title_donation_cancelled": {"en": "Donation receipt {0} (cancelled) · {1}",
                                      "de": "Zuwendungsbestätigung {0} (storniert) · {1}"},
    "docs_title_declaration": {"en": "Coach's declaration {0} · {1}", "de": "Übungsleiter-Erklärung {0} · {1}"},
    # errors
    "docs_bad_url": {
        "en": "“{0}” is not an address (http:// or https:// with a host, without a user or question mark).",
        "de": "„{0}“ ist keine Adresse (http:// oder https:// mit einem Rechnernamen, ohne Benutzer und Fragezeichen).",
    },
    "docs_plain_http": {
        "en": "“{0}” leaves your own network without encryption. Use https://.",
        "de": "„{0}“ verlässt das eigene Netz unverschlüsselt. Bitte https:// verwenden.",
    },
    "docs_unreachable": {"en": "Docs does not answer ({0}).", "de": "Docs antwortet nicht ({0})."},
    "docs_not_docs": {
        "en": "Something answers at this address, but it is not Docs.",
        "de": "Unter dieser Adresse antwortet etwas, aber nicht Docs.",
    },
    "docs_unauthorized": {
        "en": "Docs does not accept the service token. Create a new one in Docs under Administration › Apps.",
        "de": "Docs nimmt das Dienst-Token nicht an. In Docs unter Administration › Apps ein neues erstellen.",
    },
    "docs_wrong_app": {
        "en": "This token is not a service token for the app “vereinsheim”. Create one in Docs under Administration › "
              "Apps with exactly this app name.",
        "de": "Das ist kein Dienst-Token für die App „vereinsheim“. In Docs unter Administration › Apps eines mit "
              "genau diesem App-Namen erstellen.",
    },
    "docs_env_link": {
        "en": "Docs' server sets this link in its environment. Enter the value of DOCS_APP_VEREINSHEIM_CAN_READ_TOKEN "
              "from there as the read token.",
        "de": "Der Server von Docs legt diese Anbindung in seinen Einstellungen fest. Den Wert von "
              "DOCS_APP_VEREINSHEIM_CAN_READ_TOKEN von dort als Lese-Token eintragen.",
    },
    "docs_too_old": {
        "en": "This Docs is too old: it cannot ask Vereinsheim yet who may read a document. Update Docs.",
        "de": "Dieses Docs ist zu alt: Es kann Vereinsheim noch nicht fragen, wer etwas lesen darf. Bitte Docs "
              "aktualisieren.",
    },
    "docs_internal": {
        "en": "The run stopped at an unexpected error ({0}); the server's log says more.",
        "de": "Der Durchlauf brach mit einem unerwarteten Fehler ab ({0}); mehr steht im Protokoll des Servers.",
    },
    "docs_unreadable": {
        "en": "The file could not be read on the server.",
        "de": "Die Datei ließ sich auf dem Server nicht lesen.",
    },
    "docs_paused": {
        "en": "The link is paused after a restore. Continue it first, or forget it here.",
        "de": "Die Verbindung ist nach dem Einspielen einer Sicherung angehalten. Erst fortsetzen oder hier vergessen.",
    },
    "docs_read_token_short": {
        "en": "The read token is too short (at least 20 characters).",
        "de": "Das Lese-Token ist zu kurz (mindestens 20 Zeichen).",
    },
    "docs_refused": {"en": "Docs refused: {0}", "de": "Docs hat abgelehnt: {0}"},
    "docs_token_missing": {"en": "The service token from Docs is missing.", "de": "Das Dienst-Token aus Docs fehlt."},
    "docs_not_connected": {"en": "The club is not connected to Docs.",
                           "de": "Der Verein ist nicht mit Docs verbunden."},
    "docs_leaving": {
        "en": "The link is being ended: the copies in Docs are still being removed.",
        "de": "Die Verbindung wird gerade getrennt: Die Kopien in Docs werden noch entfernt.",
    },
    "docs_other_address": {
        "en": "There are copies in the Docs connected so far. Disconnect from it first, so they are removed there.",
        "de": "In dem bisher verbundenen Docs liegen noch Kopien. Erst dort trennen, damit sie entfernt werden.",
    },
    "docs_unknown_documents": {
        "en": "Docs already holds {0} documents of Vereinsheim that are not known here.",
        "de": "In Docs liegen schon {0} Unterlagen von Vereinsheim, die hier nicht bekannt sind.",
    },
    "docs_unknown_kind": {"en": "Unknown kind of document: {0}.", "de": "Unbekannte Art von Unterlagen: {0}."},
}
