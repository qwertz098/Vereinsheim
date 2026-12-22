"""Server texts of the members' area (merged into `app.i18n.MESSAGES`; English base, German complete). Everything a
member or parent reads has both address forms."""

MESSAGES: dict[str, dict[str, str]] = {
    # the administration
    "ma_no_way_in": {"en": "Keep at least one way in: the personal link or the password.",
                     "de": "Mindestens ein Zugang muss bleiben: persönlicher Link oder Passwort."},
    "ma_not_possible": {"en": "This person cannot have an access now (no member today, too young, or no child under "
                              "18 whose data they may see).",
                        "de": "Diese Person kann gerade keinen Zugang haben (heute kein Mitglied, zu jung oder kein "
                              "Kind unter 18, dessen Daten sie sehen darf)."},
    "ma_blocked": {"en": "This access is blocked. Unblock it first.",
                   "de": "Dieser Zugang ist gesperrt. Erst die Sperre aufheben."},
    "ma_mail_off": {"en": "No e-mails can be sent: this needs the module “Messages” with a mail server and the public "
                          "address of the site.",
                    "de": "Es kann keine E-Mail verschickt werden: Dafür braucht es das Modul „Nachrichten“ mit "
                          "Mailserver und die öffentliche Adresse der Seite."},
    "ma_nobody_to_invite": {"en": "None of these people can be invited by e-mail (no address, blocked, or invited "
                                  "already).",
                            "de": "Von diesen Personen lässt sich niemand per E-Mail einladen (keine Adresse, "
                                  "gesperrt oder schon eingeladen)."},
    "ma_log_invite": {"en": "Invitation to the members' area", "de": "Einladung in den Mitgliederbereich"},
    "ma_log_sign_in": {"en": "Sign-in link for the members' area", "de": "Anmelde-Link für den Mitgliederbereich"},
    "ma_log_body": {"en": "Each person gets their own link. It is made when the e-mail goes out and is not kept here.",
                    "de": "Jede Person bekommt ihren eigenen Link. Er entsteht beim Versand und steht nicht hier."},
    # what members and parents read
    "ma_sign_in": {"en": "Please sign in.", "de": "Bitte anmelden."},
    "ma_nothing_to_see": {"en": "This access shows nothing any more. Please ask the club.",
                          "de": "Dieser Zugang zeigt nichts mehr an. Bitte beim Verein nachfragen."},
    "ma_bad_login": {"en": "The sign-in name or the password is wrong.",
                     "de": "Anmeldename oder Passwort stimmt nicht."},
    "ma_link_off": {"en": "The club does not use personal links any more. Please sign in.",
                    "de": "Der Verein nutzt keine persönlichen Links mehr. Bitte anmelden."},
    "ma_login_off": {"en": "The club does not use passwords here.", "de": "Der Verein nutzt hier keine Passwörter."},
    "ma_old_password": {
        "en": "Please enter the current password too. Only in the first hour after a sign-in link it is not needed.",
        "de": "Bitte auch das aktuelle Passwort eingeben. Nur in der ersten Stunde nach einem Anmelde-Link ist es "
              "nicht nötig."},
    "ma_login_taken": {"en": "This sign-in name is taken. Please choose another one.",
                       "de": "Dieser Anmeldename ist vergeben. Bitte einen anderen wählen."},
    "ma_login_foreign": {"en": "Only your own e-mail address (the one the club has) can be the sign-in name, or a "
                               "name without @.",
                         "de": "Als Anmeldename geht nur die eigene E-Mail-Adresse (die der Verein kennt) oder ein "
                               "Name ohne @."},
    "ma_mail_subject_invite": {"en": "{0}: your members' area", "de": "{0}: Ihr Mitgliederbereich",
                               "de@du": "{0}: dein Mitgliederbereich"},
    "ma_mail_subject_sign_in": {"en": "{0}: your sign-in link", "de": "{0}: Ihr Anmelde-Link",
                                "de@du": "{0}: dein Anmelde-Link"},
    "ma_mail_hello": {"en": "Hello {0},", "de": "Guten Tag {0},", "de@du": "Hallo {0},"},
    "ma_mail_invite": {
        "en": "{0} has a members' area on the internet. There you see what the club keeps about you.",
        "de": "{0} hat einen Mitgliederbereich im Internet. Dort sehen Sie, was der Verein über Sie gespeichert hat.",
        "de@du": "{0} hat einen Mitgliederbereich im Internet. Dort siehst du, was der Verein über dich gespeichert "
                 "hat."},
    "ma_mail_invite_children": {
        "en": "{0} has a members' area on the internet. There you see what the club keeps about {1}.",
        "de": "{0} hat einen Mitgliederbereich im Internet. Dort sehen Sie, was der Verein über {1} gespeichert hat.",
        "de@du": "{0} hat einen Mitgliederbereich im Internet. Dort siehst du, was der Verein über {1} gespeichert "
                 "hat."},
    "ma_mail_invite_both": {
        "en": "{0} has a members' area on the internet. There you see what the club keeps about you and about {1}.",
        "de": "{0} hat einen Mitgliederbereich im Internet. Dort sehen Sie, was der Verein über Sie und über {1} "
              "gespeichert hat.",
        "de@du": "{0} hat einen Mitgliederbereich im Internet. Dort siehst du, was der Verein über dich und über {1} "
                 "gespeichert hat."},
    "ma_mail_link": {
        "en": "Your personal link:\n{0}\n\nIt works until {1}, on every device. Please do not pass it on: whoever "
              "has it sees what you see.",
        "de": "Ihr persönlicher Link:\n{0}\n\nEr gilt bis zum {1}, auf jedem Gerät. Bitte geben Sie ihn nicht "
              "weiter: Wer ihn hat, sieht, was Sie sehen.",
        "de@du": "Dein persönlicher Link:\n{0}\n\nEr gilt bis zum {1}, auf jedem Gerät. Bitte gib ihn nicht weiter: "
                 "Wer ihn hat, sieht, was du siehst."},
    "ma_mail_once": {
        "en": "Open the area with this link and choose a password there:\n{0}\n\nThe link works once, until {1}.",
        "de": "Öffnen Sie den Bereich mit diesem Link und wählen Sie dort ein Passwort:\n{0}\n\nDer Link gilt "
              "einmal, bis zum {1}.",
        "de@du": "Öffne den Bereich mit diesem Link und wähle dort ein Passwort:\n{0}\n\nDer Link gilt einmal, bis "
                 "zum {1}."},
    "ma_mail_sign_in": {
        "en": "With this link you sign in to the members' area:\n{0}\n\nThe link works once, for {1} minutes.",
        "de": "Mit diesem Link melden Sie sich im Mitgliederbereich an:\n{0}\n\nDer Link gilt einmal, {1} Minuten "
              "lang.",
        "de@du": "Mit diesem Link meldest du dich im Mitgliederbereich an:\n{0}\n\nDer Link gilt einmal, {1} Minuten "
                 "lang."},
    "ma_mail_footer_invite": {
        "en": "You receive this e-mail because {0} gives you access to its members' area.",
        "de": "Sie erhalten diese E-Mail, weil {0} Ihnen Zugang zum Mitgliederbereich gibt.",
        "de@du": "Du erhältst diese E-Mail, weil {0} dir Zugang zum Mitgliederbereich gibt."},
    "ma_mail_footer_sign_in": {
        "en": "Somebody asked for this link on the page of {0} with this e-mail address. If it was not you, you need "
              "not do anything.",
        "de": "Diesen Link hat jemand mit dieser E-Mail-Adresse auf der Seite von {0} angefordert. Wenn Sie das "
              "nicht waren, brauchen Sie nichts zu tun.",
        "de@du": "Diesen Link hat jemand mit dieser E-Mail-Adresse auf der Seite von {0} angefordert. Wenn du das "
                 "nicht warst, brauchst du nichts zu tun."},
}
