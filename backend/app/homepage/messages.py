"""Server texts of the website module (merged into `app.i18n.MESSAGES`; English base, German complete)."""

MESSAGES: dict[str, dict[str, str]] = {
    "hp_slug_taken": {"en": "The address “{0}” is taken.", "de": "Die Adresse „{0}“ ist schon vergeben."},
    "hp_home_exists": {"en": "There is a start page already.", "de": "Es gibt schon eine Startseite."},
    "hp_department_page_exists": {
        "en": "This department has a page already.",
        "de": "Dieser Bereich hat schon eine Seite.",
    },
    "hp_unknown_department": {"en": "Unknown department {0}.", "de": "Unbekannter Bereich {0}."},
    "hp_unknown_group": {"en": "Unknown group {0}.", "de": "Unbekannte Gruppe {0}."},
    "hp_unknown_photo": {"en": "Unknown photo {0}.", "de": "Unbekanntes Foto {0}."},
    "hp_unknown_event": {"en": "Unknown date {0}.", "de": "Unbekannter Termin {0}."},
    "hp_bad_dates": {
        "en": "The end lies before the start.",
        "de": "Das Ende liegt vor dem Beginn.",
    },
    "hp_bad_image": {
        "en": "The picture could not be read (JPEG, PNG or WebP).",
        "de": "Das Bild ließ sich nicht lesen (JPEG, PNG oder WebP).",
    },
    "hp_image_too_large": {
        "en": "The picture is too large (at most {0}).",
        "de": "Das Bild ist zu groß (höchstens {0}).",
    },
    "hp_not_department": {
        "en": "This link may only write about its own departments.",
        "de": "Über diesen Link geht es nur um die eigenen Bereiche.",
    },
    "hp_no_department_roles": {
        "en": "This member is neither contact person nor coach in the chosen departments.",
        "de": "Dieses Mitglied ist in den gewählten Bereichen weder Ansprechpartner noch Übungsleiter.",
    },
    "hp_locked": {
        "en": "Published contributions can only be changed by the editors.",
        "de": "Veröffentlichte Beiträge ändert nur noch die Redaktion.",
    },
    "hp_bad_css": {"en": "The CSS was not accepted: {0}", "de": "Das CSS wurde nicht angenommen: {0}"},
    "hp_photo_elsewhere": {
        "en": "The photo belongs to another post or date.",
        "de": "Das Foto gehört zu einem anderen Beitrag oder Termin.",
    },
    "hp_bad_attachment": {
        "en": "Attachments can be PDF files or pictures (JPEG, PNG, WebP).",
        "de": "Anhänge können PDF-Dateien oder Bilder (JPEG, PNG, WebP) sein.",
    },
    "hp_bad_parent": {
        "en": "Pages have two levels: a sub-page goes below a top-level page, and a page with sub-pages stays on top.",
        "de": "Seiten haben zwei Ebenen: Eine Unterseite steht unter einer Seite der obersten Ebene, eine Seite mit "
              "Unterseiten bleibt oben.",
    },
    "hp_page_has_children": {
        "en": "This page has sub-pages; move or delete them first.",
        "de": "Diese Seite hat Unterseiten; diese zuerst verschieben oder löschen.",
    },
    "hp_slug_reserved": {
        "en": "“{0}” is an address of the app itself; please choose another one.",
        "de": "„{0}“ ist eine Adresse der App selbst; bitte eine andere wählen.",
    },
    "hp_page_exists": {
        "en": "This kind of page exists once only, and it exists already.",
        "de": "Diese Art Seite gibt es nur einmal, und es gibt sie schon.",
    },
    "hp_changed": {
        "en": "Someone changed this in the meantime. Please reload and decide again.",
        "de": "Inzwischen hat jemand das geändert. Bitte neu laden und noch einmal entscheiden.",
    },
    "hp_locked_review": {
        "en": "This contribution waits for review. Take it back to change it.",
        "de": "Dieser Beitrag wartet auf Prüfung. Zum Ändern zurückholen.",
    },
    "hp_quota_photos": {
        "en": "A post can have at most {0} photos.",
        "de": "Ein Beitrag kann höchstens {0} Fotos haben.",
    },
    "hp_quota_event_photos": {
        "en": "A date can have at most {0} photos.",
        "de": "Ein Termin kann höchstens {0} Fotos haben.",
    },
    "hp_quota_attachments": {
        "en": "A date can have at most {0} attachments.",
        "de": "Ein Termin kann höchstens {0} Anhänge haben.",
    },
    "hp_quota_open": {
        "en": "At most {0} drafts or contributions waiting for review at a time; please send or delete some first.",
        "de": "Höchstens {0} Entwürfe oder wartende Beiträge gleichzeitig; bitte erst einige senden oder löschen.",
    },
    "hp_quota_bytes": {
        "en": "Enough photos for today ({0}); please continue tomorrow.",
        "de": "Genug Fotos für heute ({0}); bitte morgen weitermachen.",
    },
    "hp_heic": {
        "en": "HEIC pictures (iPhone) cannot be read here. Please choose the photo in the phone's photo app, or set "
              "the camera to “Most compatible” (JPEG).",
        "de": "HEIC-Bilder (iPhone) lassen sich hier nicht lesen. Bitte das Foto über die Fotos-App des Handys "
              "wählen oder die Kamera auf „Maximale Kompatibilität“ (JPEG) stellen.",
    },
    "hp_image_pixels": {
        "en": "The picture has too many pixels (at most {0} megapixels).",
        "de": "Das Bild hat zu viele Pixel (höchstens {0} Megapixel).",
    },
    "hp_attachment_too_large": {
        "en": "The attachment is too large (at most {0}).",
        "de": "Der Anhang ist zu groß (höchstens {0}).",
    },
    "hp_unknown_topic": {
        "en": "This consent text does not exist or is no longer asked.",
        "de": "Diesen Zustimmungstext gibt es nicht oder er wird nicht mehr abgefragt.",
    },
}
