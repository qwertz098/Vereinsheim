"""Texts the server makes itself: error messages and, later, e-mails and generated documents (conventions, section 1).

English is the base, German the first translation and always complete (`tests/test_i18n.py`). A missing language falls
back to English. Another language is one more key per entry, nothing else.
"""

from typing import Any

LANGUAGES = ("en", "de")
DEFAULT = "en"

MESSAGES: dict[str, dict[str, str]] = {
    "not_found": {"en": "Not found.", "de": "Nicht gefunden."},
    "invalid_input": {"en": "Invalid input: {0}", "de": "Ungültige Eingabe: {0}"},
    "unauthenticated": {"en": "Please sign in.", "de": "Bitte anmelden."},
    "bad_login": {"en": "Login or password is wrong.", "de": "Login oder Passwort falsch."},
    "too_many_attempts": {
        "en": "Too many failed sign-ins. Please wait a few minutes.",
        "de": "Zu viele fehlgeschlagene Anmeldungen. Bitte einige Minuten warten.",
    },
    "csrf": {
        "en": "Request refused: the header X-Vereinsheim is missing.",
        "de": "Anfrage abgelehnt: Der Header X-Vereinsheim fehlt.",
    },
    "weak_password": {
        "en": "The password needs at least {0} characters.",
        "de": "Das Passwort braucht mindestens {0} Zeichen.",
    },
    "login_taken": {"en": "The login “{0}” is taken.", "de": "Das Login „{0}“ ist schon vergeben."},
    "last_admin": {
        "en": "The last active administrator cannot be removed or disabled.",
        "de": "Die letzte aktive Verwaltungsperson kann nicht entfernt oder gesperrt werden.",
    },
    "bad_colour": {
        "en": "“{0}” is not a colour (#rrggbb).",
        "de": "„{0}“ ist keine Farbe (#rrggbb).",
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


def message(code: str, lang: str, *args: Any) -> str:
    texts = MESSAGES.get(code)
    if texts is None:
        return code
    template = texts.get(lang) or texts[DEFAULT]
    return template.format(*args) if args else template
