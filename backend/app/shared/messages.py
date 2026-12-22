"""Server texts of the shared folder (merged into `app.i18n.MESSAGES`; English base, German complete)."""

MESSAGES: dict[str, dict[str, str]] = {
    "shared_busy_elsewhere": {
        "en": "Only reading here: {0} is working. Nothing was saved.",
        "de": "Hier nur lesen: Gerade arbeitet {0}. Es wurde nichts gespeichert."},
    "shared_reading": {
        "en": "This computer only reads at the moment. Nothing was saved. The note at the top says why.",
        "de": "Dieser Rechner liest im Moment nur. Es wurde nichts gespeichert. Den Grund nennt der Hinweis oben."},
    "shared_no_folder": {
        "en": "No shared folder is chosen. Choose one in the window's menu: Vereinsheim › Shared folder.",
        "de": "Es ist kein gemeinsamer Ordner gewählt. Er wird im Menü des Fensters gewählt: Vereinsheim › "
              "Gemeinsamer Ordner."},
    "shared_offline": {
        "en": "The folder {0} cannot be reached.",
        "de": "Der Ordner {0} ist nicht erreichbar."},
    "shared_own_folder": {
        "en": "This folder belongs to the program itself. Choose another one, for example in OneDrive or Nextcloud.",
        "de": "Dieser Ordner gehört dem Programm selbst. Bitte einen anderen wählen, zum Beispiel in OneDrive oder "
              "Nextcloud."},
    "shared_not_empty": {
        "en": "A club's data lies in this folder already. Take part in it instead.",
        "de": "In diesem Ordner liegen schon Daten eines Vereins. Stattdessen daran teilnehmen."},
    "shared_not_arrived": {
        "en": "The newest data has not arrived in the folder completely. Try again once OneDrive, Nextcloud or the "
              "like has finished.",
        "de": "Die neuesten Daten sind noch nicht vollständig im Ordner angekommen. Bitte erneut versuchen, sobald "
              "OneDrive, Nextcloud oder Ähnliches fertig ist."},
    "shared_wrong_key": {
        "en": "This key does not open the club's data in the folder. You need the backup key of the computer that "
              "wrote it.",
        "de": "Dieser Schlüssel öffnet die Daten im Ordner nicht. Nötig ist der Sicherungsschlüssel des Rechners, der "
              "sie geschrieben hat."},
    "shared_damaged": {
        "en": "The newest data in the folder is damaged and cannot be read.",
        "de": "Die neuesten Daten im Ordner sind beschädigt und lassen sich nicht lesen."},
    "shared_replacing": {
        "en": "Data from another computer is being taken over right now. Nothing was saved. Try again in a moment.",
        "de": "Gerade werden Daten von einem anderen Rechner übernommen. Es wurde nichts gespeichert. Bitte gleich "
              "noch einmal versuchen."},
    "shared_not_left": {
        "en": "The last changes could not be written into the folder. The others will not get them, and they go on "
              "seeing this computer at work.",
        "de": "Die letzten Änderungen konnten nicht in den Ordner geschrieben werden. Die anderen bekommen sie dann "
              "nicht und sehen weiter, dass dieser Rechner arbeitet."},
    "shared_too_new": {
        "en": "{0} has a newer version of Vereinsheim. Install it on this computer too.",
        "de": "{0} hat eine neuere Version von Vereinsheim. Bitte auch auf diesem Rechner installieren."},
    "shared_choose_first": {
        "en": "There are two versions of the data. Choose first which one counts.",
        "de": "Es gibt zwei Stände der Daten. Zuerst ist zu wählen, welcher gilt."},
    "shared_changed": {
        "en": "Something new has arrived in the folder meanwhile. Please look again.",
        "de": "Inzwischen ist im Ordner etwas Neues angekommen. Bitte noch einmal ansehen."},
    "shared_task_running": {
        "en": "This is still running. Please wait a moment.",
        "de": "Das läuft noch. Bitte einen Moment warten."},
    "shared_not_released": {
        "en": "The last changes could not be written into the folder and are only on this computer. It "
              "keeps working.",
        "de": "Die letzten Änderungen konnten nicht in den Ordner geschrieben werden und sind nur auf diesem Rechner. "
              "Er arbeitet weiter."},
    "shared_folder_failed": {
        "en": "That did not work with the folder ({0}). Details are in the file server.log in the folder with the "
              "program's data.",
        "de": "Das hat mit dem Ordner nicht geklappt ({0}). Einzelheiten stehen in der Datei server.log im Ordner mit "
              "den Daten des Programms."},
}
