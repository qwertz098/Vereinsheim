"""Server texts of the VPN (merged into `app.i18n.MESSAGES`; English base, German complete)."""

MESSAGES: dict[str, dict[str, str]] = {
    "vpn_not_set_up": {
        "en": "The VPN is not set up on this server (compose.vpn.yaml, see Operations › VPN in the help).",
        "de": "Das VPN ist auf diesem Server nicht eingerichtet (compose.vpn.yaml, siehe Betrieb › VPN in der Hilfe).",
    },
    "vpn_full": {
        "en": "All 253 accesses are in use. Delete one that is no longer needed.",
        "de": "Alle 253 Zugänge sind vergeben. Bitte einen löschen, der nicht mehr gebraucht wird.",
    },
    "vpn_has_account": {
        "en": "This access has an account already. Invite the other person with a code of their own.",
        "de": "Dieser Zugang hat schon ein Konto. Die andere Person bitte mit einem eigenen Code einladen.",
    },
    "vpn_key_unreadable": {
        "en": "The VPN's own key cannot be read: VH_DATA_KEY does not fit the data.",
        "de": "Der Schlüssel des VPN lässt sich nicht lesen: VH_DATA_KEY passt nicht zu den Daten.",
    },
}
