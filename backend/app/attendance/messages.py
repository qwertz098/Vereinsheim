"""Server texts of the attendance lists and the coach's link (merged into `app.i18n.MESSAGES`; English base, German
complete)."""

MESSAGES: dict[str, dict[str, str]] = {
    "coach_pin_required": {"en": "Enter the PIN of your link.", "de": "Gib die PIN deines Links ein."},
    "coach_pin_wrong": {"en": "The PIN is wrong.", "de": "Die PIN stimmt nicht."},
    "coach_not_candidate": {
        "en": "This member leads no group today and does not write for the website.",
        "de": "Dieses Mitglied leitet heute keine Gruppe und schreibt nicht für die Website.",
    },
    "coach_no_website": {
        "en": "This link does not open the website part.",
        "de": "Dieser Link öffnet den Teil für die Website nicht.",
    },
    "att_unknown_topic": {"en": "Unknown consent topic.", "de": "Unbekanntes Zustimmungsthema."},
    "att_bad_dates": {"en": "The end lies before the start.", "de": "Das Ende liegt vor dem Beginn."},
    "att_bad_times": {"en": "Start and end are the same.", "de": "Beginn und Ende sind gleich."},
    "att_times_required": {
        "en": "A new session needs its start and end.",
        "de": "Eine neue Trainingseinheit braucht Beginn und Ende.",
    },
    "att_no_own_sessions": {
        "en": "Coaches may not add sessions in this club; ask the board.",
        "de": "Übungsleiter dürfen in diesem Verein keine Einheiten anlegen; frag den Vorstand.",
    },
    "att_key_reused": {
        "en": "This session was sent for another day.",
        "de": "Diese Einheit wurde für einen anderen Tag gesendet.",
    },
    "att_cancelled": {
        "en": "The session is cancelled; it takes no attendance.",
        "de": "Die Einheit fällt aus; dafür gibt es keine Anwesenheit.",
    },
    "att_not_in_group": {
        "en": "Member {0} was not in the group on that day.",
        "de": "Mitglied {0} war an dem Tag nicht in der Gruppe.",
    },
    "att_future": {
        "en": "Attendance can only be entered for today and earlier.",
        "de": "Anwesenheit lässt sich nur für heute und früher eintragen.",
    },
    "att_too_old": {
        "en": "Attendance can be entered for today and {0} days back; ask the board to correct older ones.",
        "de": "Anwesenheit lässt sich für heute und {0} Tage zurück eintragen; ältere korrigiert der Vorstand.",
    },
    "att_not_own_group": {"en": "This is not one of your groups.", "de": "Das ist keine deiner Gruppen."},
    "att_group_has_attendance": {
        "en": "The group has attendance entered; it stays for the records (coach payments). End its members' "
              "memberships instead.",
        "de": "Für die Gruppe ist Anwesenheit eingetragen; sie bleibt für die Nachweise (Übungsleiter-Abrechnung). "
              "Beende stattdessen die Gruppenzugehörigkeiten.",
    },
    "att_no_contacts": {
        "en": "Nobody here agreed to share phone or e-mail.",
        "de": "Hier hat niemand zugestimmt, Telefon oder E-Mail zu teilen.",
    },
    "att_message_limit": {
        "en": "At most {0} messages a day through this link.",
        "de": "Über diesen Link höchstens {0} Nachrichten am Tag.",
    },
    "att_message_blocked": {
        "en": "The message cannot be sent like this (see the notes in the preview).",
        "de": "So lässt sich die Nachricht nicht senden (siehe Hinweise in der Vorschau).",
    },
    "att_deleted_person": {"en": "(deleted person)", "de": "(gelöschte Person)"},
    "att_col_name": {"en": "Name", "de": "Name"},
    "att_col_role": {"en": "Role", "de": "Rolle"},
    "att_present": {"en": "Present", "de": "Anwesend"},
    "att_excused": {"en": "Excused", "de": "Entschuldigt"},
    "att_absent": {"en": "Absent", "de": "Gefehlt"},
    "att_role_participant": {"en": "Participant", "de": "Teilnehmer"},
    "att_role_coach": {"en": "Coach", "de": "Übungsleiter"},
    "att_role_helper": {"en": "Helper", "de": "Helfer"},
    "att_contact_guardian": {"en": "Guardian of {0}", "de": "Erziehungsberechtigt für {0}"},
    "att_contact_emergency": {"en": "Emergency contact of {0}", "de": "Notfallkontakt von {0}"},
    "att_contact_other": {"en": "Contact of {0}", "de": "Kontakt von {0}"},
}
