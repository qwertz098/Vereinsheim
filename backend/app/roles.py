"""Roles and rights of administrators (Kristian, 2026-12-20: "Rollen mit Rechten").

Fixed roles; an account holds one or more. Each administration command needs one right, and a role grants a set of
rights. The right of a command comes from its tag through `TAG_RIGHTS` (one right for reading, one for changing), so
a command added later needs no edit of its own; `@command(right=…)` overrides it where the tag does not fit.

Rights checked in `commands.run` for signed-in administrators and API tokens (a token carries roles of its own, never
more than its owner's). Public and link commands are not affected; the command line and the system act with every
right.

Backups are deliberately not part of the board role: a backup holds every member's data and can replace the whole
database, so only accounts that were given the backup role on purpose may make, download or restore one.
"""

from collections.abc import Collection, Iterable
from typing import Literal, get_args

# The roles, in the order the web app lists them (frontend/src/session.ts has the same list).
Role = Literal["board", "treasurer", "members", "messages", "homepage", "pettycash", "secretary", "facilities",
               "childprotection", "backup"]
ROLES: tuple[str, ...] = get_args(Role)

DOCUMENT_SEARCH = "documents.search"  # only in /me, for the menu: docslink/search.py, which checks each document
RECEIPT_READ = "receipts.read"  # only in /me: whether Docs reads a receipt while it is booked (docslink/reading.py)
ANY = "any"  # every signed-in administrator (their own account, version facts)

# right -> roles that grant it
RIGHTS: dict[str, frozenset[str]] = {
    ANY: frozenset(ROLES),
    "club": frozenset({"board"}),  # look, modules, administrator accounts, setup and whatever has no other right
    "members.read": frozenset({"board", "treasurer", "members", "messages"}),  # lists of members, families, groups
    "members": frozenset({"board", "members"}),  # change members, families, structure; portal, consents, documents
    # delete a member for good (with the typed name; archiving is "members"; Kristian 2026-12-21)
    "members.delete": frozenset({"board"}),
    "bank": frozenset({"board", "treasurer", "members"}),  # read bank data (IBAN)
    # change a member: everything with "members", only the bank data (IBAN, holder, mandate) with "bank.write"
    "bank.write": frozenset({"board", "treasurer", "members"}),
    "fees": frozenset({"board", "treasurer"}),  # fees, admission fees, fee runs, SEPA files, later payments, cash
    "messages": frozenset({"board", "messages"}),  # e-mails and WhatsApp
    # the club's website: pages, calendar, blog, photos with their tags, coaches' links (Kristian: Rolle "Homepage")
    "homepage": frozenset({"board", "homepage"}),
    "backup": frozenset({"backup"}),  # backups, restore, backup key and targets
    # member list exports, presets, statistics settings (Kristian: membership role too, "Ja, ohne Bankdaten")
    "exports": frozenset({"board", "treasurer", "members"}),
    "exports.bank": frozenset({"board", "treasurer"}),  # bank columns in an export (IBAN masked unless the next)
    "exports.iban": frozenset({"board", "treasurer"}),  # full IBANs in an export (explicitly ticked)
    "statistics": frozenset({"board", "treasurer", "members"}),  # read statistics and the federation report
    # attendance lists: training plans, sessions and corrections, monthly tables and exports, coach links while the
    # module is on (a link opens names and contact details of whole groups); board and membership role
    "attendance": frozenset({"board", "members"}),
    # the list of coach links (also for the website's editors); making, renewing, locking and PINs need "attendance"
    # whether that module is on or not (coachlinks.py)
    "coaches": frozenset({"board", "members", "homepage"}),
    # petty cash (decisions 2026-12-21): keepers (role "pettycash") book in the boxes they keep; board and treasurer
    # see and book in every box and manage boxes, categories, reports and exports ("pettycash.all")
    "pettycash": frozenset({"board", "treasurer", "pettycash"}),
    "pettycash.all": frozenset({"board", "treasurer"}),
    # coach payments (decisions 2026-12-21): rates, settlement runs, confirming sessions coaches added, allowances,
    # declarations, transfer files and statements; they read who led which session and the payees' bank data
    "coachpay": frozenset({"board", "treasurer"}),
    # confirming sessions coaches added on their phone is the board's, apart from paying them (four eyes: review of
    # the coach payments, to be confirmed by Kristian)
    "coachpay.confirm": frozenset({"board"}),
    # competitions: events, entries, results, evaluations, records, settings (decisions 2026-12-21); coaches enter
    # their groups' results through their link
    "competitions": frozenset({"board", "members"}),
    # training plan: exercise library, templates, session plans, feedback, season, statistics, settings (decisions
    # 2026-12-21); coaches plan and report their groups' sessions through their link
    "training": frozenset({"board", "members"}),
    # donations and receipts (decisions 2026-12-21): donors, donations, receipts, the club's tax data
    "donations": frozenset({"board", "treasurer"}),
    # work hours (decisions 2026-12-21): rules, tasks and shift lists, booked hours, exemptions, helper links; closing
    # a year makes further claims for missing hours, the board's alone
    "workhours": frozenset({"board", "members"}),
    "workhours.charge": frozenset({"board"}),
    # honours (decisions 2026-12-21): anniversaries, honour types and records, certificates, the list for the general
    # assembly; birthdays (birth dates of everybody of an age) only the board
    "honours": frozenset({"board", "members"}),
    "honours.birthdays": frozenset({"board"}),
    # assemblies and bodies (decisions 2026-12-21): bodies, offices, meetings, invitations, applying elections; the
    # board only
    "assembly": frozenset({"board"}),
    # conducting a meeting and its minutes (check-in, votes, elections counted, minutes, signatures) and reading
    # assemblies: the board and the optional role "secretary" (Schriftführung)
    "assembly.minutes": frozenset({"board", "secretary"}),
    # halls and inventory (decisions 2026-12-21): facilities, occupancy, bookings and coaches' requests, inventory with
    # lending, keys with their holders; the board and the role "facilities" (hall and equipment manager)
    "facilities": frozenset({"board", "facilities"}),
    # qualifications (decisions 2026-12-21): licences, first aid and the like with their reminders, the dashboard; the
    # board, the membership role and the child protection officer (role "childprotection", Jugendschutz)
    "qualifications": frozenset({"board", "members", "childprotection"}),
    # the extended police certificates (§ 72a SGB VIII) and self-declarations, what each person needs, the invitation
    # letters and the module's settings: only the board and the child protection officer (a small, fixed circle)
    "qualifications.certificates": frozenset({"board", "childprotection"}),
    # the members' area (decisions 2026-12-22): who has an access, invitations, links, blocking, settings
    "memberarea": frozenset({"board", "members"}),
    # the Sports Badge (decisions 2026-12-22): results, swimming, badges given, settings; coaches enter their groups'
    # results through their link
    "badges": frozenset({"board", "members"}),
}

# role -> rights it grants
RIGHTS_OF_ROLE: dict[str, frozenset[str]] = {
    role: frozenset(right for right, granted in RIGHTS.items() if role in granted) for role in ROLES}

# tag -> (right to read, right to change). Tags not listed need "club" (board only): safe for anything unforeseen.
TAG_RIGHTS: dict[str, tuple[str, str]] = {
    "members": ("members.read", "members"),
    "families": ("members.read", "members"),
    "structure": ("members.read", "members"),
    # guided procedures: coaches' ones for board and membership role; first set-up and change of the board need "club"
    # too (guides/admin.py)
    "guides": ("members", "members"),
    "portal": ("members", "members"),
    "consents": ("members", "members"),
    "shared": ("backup", "backup"),  # the desktop app's folder for several computers
    "documents": ("members", "members"),
    "fees": ("fees", "fees"),
    "payments": ("fees", "fees"),
    "cash": ("fees", "fees"),
    "messages": ("messages", "messages"),
    # what waits before it goes out (each sees their own areas) and its settings; releasing stands with the fee run
    # ("fees") and the message ("messages")
    "releases": (ANY, "club"),
    "homepage": ("homepage", "homepage"),
    "attendance": ("attendance", "attendance"),
    "coaches": ("coaches", "coaches"),
    "competitions": ("competitions", "competitions"),
    "training": ("training", "training"),
    "donations": ("donations", "donations"),
    "workhours": ("workhours", "workhours"),
    "honours": ("honours", "honours"),
    "pettycash": ("pettycash", "pettycash"),  # boxes the caller keeps; managing them needs "pettycash.all"
    "coachpay": ("coachpay", "coachpay"),
    "assembly": ("assembly.minutes", "assembly"),
    "facilities": ("facilities", "facilities"),
    "qualifications": ("qualifications", "qualifications"),  # certificates need "qualifications.certificates"
    "memberarea": ("memberarea", "memberarea"),
    "badges": ("badges", "badges"),
    "mail": ("club", "club"),  # the club's own mail server: addresses, mailboxes, DNS; board only
    "backup": ("backup", "backup"),
    "exports": ("exports", "exports"),
    "statistics": ("statistics", "exports"),
    "system": (ANY, "club"),
    "jobs": (ANY, "club"),  # progress of a background job (messages, fee runs): whoever started it reads it
    "settings": ("club", "club"),
    "setup": ("club", "club"),
    "docs": ("club", "club"),  # the link to Docs: which documents leave for another program; board only
    "vpn": ("club", "club"),  # who reaches the administration from outside; board only
    "privacy": ("club", "club"),  # the privacy notice generator: board only (what the club tells its members)
    "admins": ("club", "club"),
    "auth": ("club", "club"),
}


# command -> right, where neither the tag nor the command's own `right=` fits (kept here, so a module from another
# branch needs no edit): the sending settings hold the club's mail and WhatsApp access, so only the board changes them
COMMAND_RIGHTS: dict[str, str] = {
    "message_settings_update": "club",
    "message_settings_test": "club",
    "automail_settings_update": "club",
}


def right_for(tag: str, write: bool) -> str:
    read, change = TAG_RIGHTS.get(tag, ("club", "club"))
    return change if write else read


def clean(roles: Iterable[str]) -> list[str]:
    """Known roles in their fixed order, each once."""
    given = set(roles)
    return [r for r in ROLES if r in given]


def parse(stored: str) -> list[str]:
    return clean(r.strip() for r in stored.split(","))


def dump(roles: Iterable[str]) -> str:
    return ",".join(clean(roles))


def rights_of(roles: Collection[str]) -> list[str]:
    return sorted(right for right, granted in RIGHTS.items() if granted & set(roles))


def allows(rights: Collection[str], right: str) -> bool:
    return right == ANY or right in rights
