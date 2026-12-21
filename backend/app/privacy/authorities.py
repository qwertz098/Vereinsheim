"""German data protection supervisory authorities for clubs (the non-public sector), per federal state: the club
complains to the authority of the state where it has its seat. Names and websites as listed by the
Datenschutzkonferenz (https://www.datenschutzkonferenz-online.de/datenschutzaufsichtsbehoerden.html, read
2026-12-21; decisions 2026-12-21). Postal addresses change more often than names and are not required by Art. 13
GDPR (only the right to complain is), so they are left to the club (answer `authority_extra`). Bavaria has two
authorities; clubs belong to the Landesamt für Datenschutzaufsicht (private sector).
"""

from typing import NamedTuple


class Authority(NamedTuple):
    name: str
    url: str


AUTHORITIES: dict[str, Authority] = {
    "BW": Authority("Der Landesbeauftragte für den Datenschutz und die Informationsfreiheit Baden-Württemberg",
                    "https://www.baden-wuerttemberg.datenschutz.de"),
    "BY": Authority("Bayerisches Landesamt für Datenschutzaufsicht", "https://www.lda.bayern.de"),
    "BE": Authority("Berliner Beauftragte für Datenschutz und Informationsfreiheit", "https://www.datenschutz-berlin.de"),
    "BB": Authority("Die Landesbeauftragte für den Datenschutz und für das Recht auf Akteneinsicht Brandenburg",
                    "https://www.lda.brandenburg.de"),
    "HB": Authority("Die Landesbeauftragte für Datenschutz und Informationsfreiheit der Freien Hansestadt Bremen",
                    "https://www.datenschutz.bremen.de"),
    "HH": Authority("Der Hamburgische Beauftragte für Datenschutz und Informationsfreiheit",
                    "https://www.datenschutz-hamburg.de"),
    "HE": Authority("Der Hessische Datenschutzbeauftragte", "https://www.datenschutz.hessen.de"),
    "MV": Authority("Der Landesbeauftragte für Datenschutz und Informationsfreiheit Mecklenburg-Vorpommern",
                    "https://www.datenschutz-mv.de"),
    "NI": Authority("Der Landesbeauftragte für den Datenschutz Niedersachsen", "https://www.lfd.niedersachsen.de"),
    "NW": Authority("Landesbeauftragte für Datenschutz und Informationsfreiheit Nordrhein-Westfalen",
                    "https://www.ldi.nrw.de"),
    "RP": Authority("Der Landesbeauftragte für den Datenschutz und die Informationsfreiheit Rheinland-Pfalz",
                    "https://www.datenschutz.rlp.de"),
    "SL": Authority("Unabhängiges Datenschutzzentrum Saarland", "https://datenschutz.saarland.de"),
    "SN": Authority("Sächsische Datenschutz- und Transparenzbeauftragte", "https://www.datenschutz.sachsen.de"),
    "ST": Authority("Landesbeauftragte für den Datenschutz Sachsen-Anhalt", "https://datenschutz.sachsen-anhalt.de"),
    "SH": Authority("Unabhängiges Landeszentrum für Datenschutz Schleswig-Holstein", "https://www.datenschutzzentrum.de"),
    "TH": Authority("Thüringer Landesbeauftragter für den Datenschutz und die Informationsfreiheit",
                    "https://www.tlfdi.de"),
}
