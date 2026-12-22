"""Server texts of the Sports Badge (merged into `app.i18n.MESSAGES`; English base, German complete)."""

from .rules import Area

MESSAGES: dict[str, dict[str, str]] = {
    "bdg_day_future": {"en": "This day lies in the future.", "de": "Dieser Tag liegt in der Zukunft."},
    "bdg_day_link": {"en": "Through the link only days of this and the last year can be entered.",
                     "de": "Über den Link lassen sich nur Tage aus diesem und dem letzten Jahr eintragen."},
    "bdg_year_future": {"en": "This year lies ahead.", "de": "Dieses Jahr liegt in der Zukunft."},
    "bdg_too_young": {
        "en": "The Sports Badge is possible from the calendar year in which somebody turns {0}.",
        "de": "Das Sportabzeichen ist ab dem Kalenderjahr möglich, in dem jemand {0} wird."},
    "bdg_not_own_group": {"en": "This person is in none of your groups today.",
                          "de": "Diese Person ist heute in keiner Ihrer Gruppen.",
                          "de@du": "Diese Person ist heute in keiner deiner Gruppen."},
    "bdg_not_member": {"en": "This person was no member of the club on that day.",
                       "de": "Diese Person war an diesem Tag kein Vereinsmitglied."},
}

# Suggestions for the discipline field: the official disciplines of the four areas (adults and children together),
# free text all the same.
DISCIPLINES: dict[Area, list[dict[str, str]]] = {
    "endurance": [
        {"de": "3.000 m Lauf", "en": "3,000 m run"}, {"de": "800 m Lauf", "en": "800 m run"},
        {"de": "10 km Lauf", "en": "10 km run"},
        {"de": "Dauer- oder Geländelauf", "en": "Endurance or cross-country run"},
        {"de": "7,5 km Walking oder Nordic Walking", "en": "7.5 km walking or Nordic walking"},
        {"de": "Schwimmen (Ausdauer)", "en": "Swimming (endurance)"},
        {"de": "Radfahren (Ausdauer)", "en": "Cycling (endurance)"}],
    "strength": [
        {"de": "Schlagball oder Wurfball", "en": "Ball throw"}, {"de": "Medizinball", "en": "Medicine ball"},
        {"de": "Kugelstoßen", "en": "Shot put"}, {"de": "Steinstoßen", "en": "Stone put"},
        {"de": "Standweitsprung", "en": "Standing long jump"},
        {"de": "Gerätturnen (Kraft)", "en": "Apparatus gymnastics (strength)"}],
    "speed": [
        {"de": "Laufen (Sprint)", "en": "Running (sprint)"}, {"de": "25 m Schwimmen", "en": "25 m swimming"},
        {"de": "200 m Radfahren", "en": "200 m cycling"},
        {"de": "Gerätturnen (Schnelligkeit)", "en": "Apparatus gymnastics (speed)"}],
    "coordination": [
        {"de": "Hochsprung", "en": "High jump"}, {"de": "Weitsprung", "en": "Long jump"},
        {"de": "Zonenweitsprung", "en": "Zone long jump"}, {"de": "Schleuderball", "en": "Sling ball"},
        {"de": "Drehwurf", "en": "Turning throw"}, {"de": "Seilspringen", "en": "Rope skipping"},
        {"de": "Gerätturnen (Koordination)", "en": "Apparatus gymnastics (coordination)"}],
}
