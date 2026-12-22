"""Server texts of the module "mail" (mailserver.py, stalwart.py), merged into `i18n.MESSAGES`. Kept apart so the
module's texts stay together; the same rules apply (English base, German complete)."""

# as an error, as a warning of the sync and as the state of the server
MAIL_RIGHTS_OLD = {
    "en": "Vereinsheim's account on the mail server lacks rights this version needs. Set VH_MAIL_ADMIN_PASSWORD in "
          ".env again (at least 24 characters), run “docker compose up -d”, then Mail › Settings › Access › Make "
          "own account; remove the password from .env afterwards. Until then mailboxes cannot be made, changed or "
          "locked, and outgoing mail stays as it was set up.",
    "de": "Dem Konto von Vereinsheim auf dem Mailserver fehlen Rechte, die diese Version braucht. "
          "VH_MAIL_ADMIN_PASSWORD wieder in .env eintragen (mindestens 24 Zeichen), „docker compose up -d“, dann "
          "Mail › Einstellungen › Zugang › Eigenes Konto anlegen; das Passwort danach wieder aus .env entfernen. "
          "Bis dahin lassen sich Postfächer nicht anlegen, ändern oder sperren, und der Versand bleibt, wie er "
          "eingerichtet war.",
}

MAIL_MESSAGES: dict[str, dict[str, str]] = {
    "mail_unreachable": {
        "en": "The mail server does not answer ({0}). Is the mail container running (compose.mail.yaml)?",
        "de": "Der Mailserver antwortet nicht ({0}). Läuft der Mail-Container (compose.mail.yaml)?",
    },
    "mail_unauthorized": {
        "en": "The mail server refused the access data of Vereinsheim.",
        "de": "Der Mailserver hat die Zugangsdaten von Vereinsheim abgelehnt.",
    },
    "mail_refused": {
        "en": "The mail server refused the change: {0}",
        "de": "Der Mailserver hat die Änderung abgelehnt: {0}",
    },
    "mail_step_skipped": {
        "en": "left as it is, because a step before it failed",
        "de": "unverändert, weil ein Schritt davor fehlgeschlagen ist",
    },
    "mail_rights_old": MAIL_RIGHTS_OLD,
    "mail_recovery_refused": {
        "en": "This needs the mail server's recovery administrator, and the server does not accept it. Set "
              "VH_MAIL_ADMIN_PASSWORD in .env (at least 24 characters), run “docker compose up -d”, then try again.",
        "de": "Dafür ist der Notfall-Administrator des Mailservers nötig, und der Server nimmt ihn nicht an. "
              "VH_MAIL_ADMIN_PASSWORD in .env eintragen (mindestens 24 Zeichen), „docker compose up -d“, dann noch "
              "einmal versuchen.",
    },
    "mail_password_weak": {
        "en": "This password is too easy to guess. Better: several unusual words, no name, no row of numbers or keys.",
        "de": "Dieses Passwort ist zu leicht zu erraten. Besser: mehrere ungewöhnliche Wörter, ohne Namen und ohne "
              "Zahlen- oder Tastenfolgen.",
    },
    "mail_no_credentials": {
        "en": "No access data for the mail server yet (VH_MAIL_ADMIN_PASSWORD in .env).",
        "de": "Noch keine Zugangsdaten für den Mailserver (VH_MAIL_ADMIN_PASSWORD in .env).",
    },
    "mail_not_configured": {
        "en": "Enter the mail domain and the server name first (Mail › Settings or .env).",
        "de": "Zuerst Maildomain und Servernamen eintragen (Mail › Einstellungen oder .env).",
    },
    "mail_address_taken": {
        "en": "The address “{0}” is already in use.",
        "de": "Die Adresse „{0}“ ist schon vergeben.",
    },
    "mail_unknown_ref": {
        "en": "Please choose an existing department or group.",
        "de": "Bitte einen vorhandenen Bereich oder eine vorhandene Gruppe wählen.",
    },
    "mail_has_mailbox": {
        "en": "This member already has a mailbox.",
        "de": "Dieses Mitglied hat schon ein Postfach.",
    },
    "mail_sync_first": {
        "en": "The mail server does not know this yet. Run a sync first (Mail › Sync).",
        "de": "Der Mailserver kennt das noch nicht. Bitte zuerst abgleichen (Mail › Abgleich).",
    },
    "mail_confirm_delete": {
        "en": "To delete the mailbox with all its mail, type its address: {0}",
        "de": "Zum Löschen des Postfachs mit allen Mails bitte seine Adresse eintippen: {0}",
    },
    "mail_not_ours": {
        "en": "The account {0} on the mail server was not made by Vereinsheim; it stays.",
        "de": "Das Konto {0} auf dem Mailserver stammt nicht von Vereinsheim; es bleibt.",
    },
    "mail_warn_taken": {
        "en": "{0} exists on the mail server but was not made by Vereinsheim; it is left alone.",
        "de": "{0} gibt es auf dem Mailserver schon, aber nicht von Vereinsheim; es bleibt unverändert.",
    },
    "mail_warn_orphan_account": {
        "en": "{0} is a mailbox on the server that Vereinsheim no longer lists. Delete it there or add it again.",
        "de": "{0} ist ein Postfach auf dem Server, das Vereinsheim nicht mehr führt. Dort löschen oder wieder "
              "anlegen.",
    },
    "mail_warn_route_custom": {
        "en": "Outgoing mail routing was changed on the mail server by hand; Vereinsheim leaves it.",
        "de": "Der Weg ausgehender Mails wurde auf dem Mailserver von Hand geändert; Vereinsheim lässt ihn so.",
    },
    "mail_warn_tls_custom": {
        "en": "The encryption of outgoing mail was changed on the mail server by hand; Vereinsheim leaves it.",
        "de": "Die Verschlüsselung ausgehender Mails wurde auf dem Mailserver von Hand geändert; Vereinsheim lässt "
              "sie so.",
    },
    "mail_warn_tls_no_relay": {
        "en": "The encryption of outgoing mail was changed on the mail server by hand. Vereinsheim leaves it, and mail "
              "does not go through the provider (relay): its password would not be protected. Set the encryption back "
              "to the server's default, then sync.",
        "de": "Die Verschlüsselung ausgehender Mails wurde auf dem Mailserver von Hand geändert. Vereinsheim lässt sie "
              "so, und Mails gehen nicht über den Anbieter (Relay): Sein Passwort wäre nicht geschützt. Die "
              "Verschlüsselung dort auf die Vorgabe zurückstellen, dann abgleichen.",
    },
    "mail_warn_tls_relay_open": {
        "en": "The encryption of outgoing mail was changed on the mail server by hand, while mail goes through the "
              "provider (relay): the provider's password may be sent to a server with a wrong certificate. "
              "Set the encryption back to the server's default, then sync.",
        "de": "Die Verschlüsselung ausgehender Mails wurde auf dem Mailserver von Hand geändert, während Mails über "
              "den Anbieter (Relay) gehen: Sein Passwort kann an einen Server mit falschem Zertifikat gehen. Die "
              "Verschlüsselung dort auf die Vorgabe zurückstellen, dann abgleichen.",
    },
    "mail_warn_script_custom": {
        "en": "The mail server runs another script at RCPT; the allowed senders of lists are not checked.",
        "de": "Der Mailserver nutzt bei RCPT ein anderes Skript; erlaubte Absender der Listen werden nicht geprüft.",
    },
    "mail_warn_no_relay": {
        "en": "Outgoing mail is set to go through the provider, but no relay server is entered: mail is delivered "
              "directly.",
        "de": "Ausgehende Mails sollen über den Anbieter gehen, aber es ist kein Relay-Server eingetragen: Mails "
              "werden direkt zugestellt.",
    },
    "mail_warn_no_address": {
        "en": "{0}: {1} has no e-mail address and gets nothing.",
        "de": "{0}: {1} hat keine E-Mail-Adresse und bekommt nichts.",
    },
    "mail_warn_nobody": {
        "en": "{0} reaches nobody at the moment and is not set up (mail to it bounces).",
        "de": "{0} erreicht gerade niemanden und wird nicht eingerichtet (Mails daran kommen zurück).",
    },
    "mail_warn_left_locked": {
        "en": "{0} is locked because the member has left the club.",
        "de": "{0} wird gesperrt, weil das Mitglied ausgetreten ist.",
    },
    "mail_warn_not_current": {
        "en": "{0}: {1} is not a member today and gets nothing.",
        "de": "{0}: {1} ist heute kein Mitglied und bekommt nichts.",
    },
    "mail_warn_bad_address": {
        "en": "{0}: the e-mail address of {1} is not valid ({2}) and is left out.",
        "de": "{0}: Die E-Mail-Adresse von {1} ist ungültig ({2}) und bleibt außen vor.",
    },
    "mail_warn_list_unchecked": {
        "en": "The list {0} is not set up: the mail server cannot check its allowed senders yet.",
        "de": "Der Verteiler {0} wird nicht eingerichtet: Der Mailserver kann seine erlaubten Absender noch nicht "
              "prüfen.",
    },
    "mail_warn_external": {
        "en": "Forwards to addresses of other providers ({0}). Some providers refuse forwarded mail (SPF, DMARC); a "
              "mailbox of the club is safer.",
        "de": "Leitet an Adressen anderer Anbieter weiter ({0}). Manche Anbieter lehnen weitergeleitete Mails ab "
              "(SPF, DMARC); ein Vereinspostfach ist sicherer.",
    },
    "mail_weak_secret": {
        "en": "VH_MAIL_ADMIN_PASSWORD needs at least {0} characters (or give Vereinsheim its own account first).",
        "de": "VH_MAIL_ADMIN_PASSWORD braucht mindestens {0} Zeichen (oder zuerst ein eigenes Konto für "
              "Vereinsheim anlegen).",
    },
    "mail_domain_from_env": {
        "en": "Domain and server name are set in .env (VH_MAIL_DOMAIN, VH_MAIL_HOST); change them there.",
        "de": "Domain und Servername stehen in .env (VH_MAIL_DOMAIN, VH_MAIL_HOST); bitte dort ändern.",
    },
    "mail_host_is_site": {
        "en": "The mail server needs a name of its own ({0} is the club's website), e.g. mail.<domain>.",
        "de": "Der Mailserver braucht einen eigenen Namen ({0} ist die Vereinsseite), z. B. mail.<domain>.",
    },
    "mail_reserved": {
        "en": "{0}@ belongs to the club's contact person (function address); it cannot be a mailbox or a list.",
        "de": "{0}@ gehört dem Ansprechpartner des Vereins (Funktionsadresse); es kann kein Postfach und kein "
              "Verteiler sein.",
    },
    "mail_not_orphan": {
        "en": "{0} is still listed in Vereinsheim; delete it there.",
        "de": "{0} wird in Vereinsheim noch geführt; bitte dort löschen.",
    },
    "mail_sync_busy": {
        "en": "A sync is running already.",
        "de": "Ein Abgleich läuft schon.",
    },
    "mail_version_other": {
        "en": "The mail server names version {0}; Vereinsheim was built for Stalwart {1}. Check the guide before "
              "using it.",
        "de": "Der Mailserver meldet Version {0}; Vereinsheim ist für Stalwart {1} gebaut. Vor der Nutzung das "
              "Handbuch lesen.",
    },
    "mail_backup_note": {
        "en": "The club's mail is not in this backup; back up the Docker volumes {0} separately.",
        "de": "Die Mails des Vereins sind nicht in dieser Sicherung; die Docker-Volumes {0} getrennt sichern.",
    },
    "mail_state_ready": {
        "en": "The mail server answers and is set up.",
        "de": "Der Mailserver antwortet und ist eingerichtet.",
    },
    "mail_state_rights_old": MAIL_RIGHTS_OLD,
    "mail_state_setup": {
        "en": "The mail server is new and waits for its first set-up.",
        "de": "Der Mailserver ist neu und wartet auf seine erste Einrichtung.",
    },
    "mail_state_restart": {
        "en": "The set-up has been handed over. Now restart the mail container once: docker compose restart mail",
        "de": "Die Einrichtung ist übergeben. Jetzt den Mail-Container einmal neu starten: docker compose restart mail",
    },
    "mail_state_unreachable": {
        "en": "The mail server does not answer. Is the mail container running (compose.mail.yaml)?",
        "de": "Der Mailserver antwortet nicht. Läuft der Mail-Container (compose.mail.yaml)?",
    },
    "mail_state_unauthorized": {
        "en": "The mail server refuses Vereinsheim's access data.",
        "de": "Der Mailserver lehnt die Zugangsdaten von Vereinsheim ab.",
    },
    "mail_state_no_credentials": {
        "en": "No access to the mail server yet: set VH_MAIL_ADMIN_PASSWORD in .env.",
        "de": "Noch kein Zugang zum Mailserver: VH_MAIL_ADMIN_PASSWORD in .env setzen.",
    },
    "mail_state_weak_secret": {
        "en": "VH_MAIL_ADMIN_PASSWORD is too short: at least {0} characters.",
        "de": "VH_MAIL_ADMIN_PASSWORD ist zu kurz: mindestens {0} Zeichen.",
    },
    "mail_state_not_configured": {
        "en": "Enter the mail domain and the server name first (Settings or .env).",
        "de": "Zuerst Maildomain und Servernamen eintragen (Einstellungen oder .env).",
    },
}
