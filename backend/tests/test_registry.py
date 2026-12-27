"""Properties of the whole command registry, checked for every command, so a command added later is covered without
a test of its own: rights, the public/admin split, CSRF, audit without values, error texts, modules, no 500s.

The expected answers are generated from `app/roles.py` and `app/modules.py`; the only hand-written lists here are the
classifications a new command or tag must be put into on purpose (an unknown one fails the test)."""

import inspect
import re
from pathlib import Path

import pytest

from app import coachlinks, db, i18n, modules, roles
from app.commands import REGISTRY, CommandError, Context
from app.main import load_commands

from .conftest import make_client

load_commands()
ADMIN_COMMANDS = sorted((c for c in REGISTRY.values() if c.access == "admin"), key=lambda c: c.name)
PUBLIC_COMMANDS = sorted((c for c in REGISTRY.values() if c.access != "admin"), key=lambda c: c.name)
PW = "long enough pass"

# A value for each path parameter that names nothing (so allowed calls end in 404/409/422, not in a change).
PATH_VALUES = {"id": "999999", "member_id": "999999", "document_id": "999999", "recipient_id": "999999",
               "name": "nothing.vhbak", "topic": "nothing", "item_id": "999999", "plan_id": "999999",
               "exercise_id": "999999", "attachment_id": "999999", "photo_id": "999999", "file_id": "999999",
               "token": "x" * 43, "step": "nothing"}


def url(cmd, **values: str) -> str:
    path = cmd.path
    for name in re.findall(r"{(\w+)}", path):
        path = path.replace("{" + name + "}", values.get(name, PATH_VALUES[name]))
    return "/api/v1" + path


def call(client, cmd, *, bogus: bool = True, **kw):
    """The command over HTTP with an input field that does not exist: refused before it runs (422) unless the
    caller lacks the right (403, checked first) or the site/session (404/401)."""
    if cmd.method == "GET":
        return client.request(cmd.method, url(cmd), params={"no_such_field": "1"} if bogus else None, **kw)
    return client.request(cmd.method, url(cmd), json={"no_such_field": 1} if bogus else {}, **kw)


def account(admin, login: str, role_list: list[str]):
    r = admin.post("/api/v1/admin-users", json={"login": login, "password": PW, "roles": role_list})
    assert r.status_code == 200, r.text
    c = make_client()
    assert c.post("/api/v1/auth/login", json={"login": login, "password": PW}).status_code == 200
    c.headers["X-Vereinsheim"] = "1"
    return c


# --- declarations -----------------------------------------------------------------------------------------------------

def test_every_command_is_declared_consistently():
    for cmd in REGISTRY.values():
        assert cmd.right in roles.RIGHTS, cmd.name
        assert cmd.path.startswith("/public/") == (cmd.access != "admin"), cmd.name
        assert cmd.access in ("public", "admin", "link", "member"), cmd.name
        assert cmd.method in ("GET", "POST", "PATCH", "PUT", "DELETE"), cmd.name
        assert set(re.findall(r"{(\w+)}", cmd.path)) <= set(cmd.input.model_fields), cmd.name
        assert set(re.findall(r"{(\w+)}", cmd.path)) <= set(PATH_VALUES), f"{cmd.name}: add a value to PATH_VALUES"
        assert cmd.input.model_config.get("extra") == "forbid", f"{cmd.name}: input must refuse unknown fields"
        for tag in cmd.tags:
            assert tag in roles.TAG_RIGHTS, f"{cmd.name}: tag {tag} has no rights in roles.TAG_RIGHTS"


def test_decisions_about_roles_hold():
    """The rights Kristian chose (decisions 2026-12-20, "Rollen mit Rechten"), as a table of what each role may."""
    may = {role: roles.RIGHTS_OF_ROLE[role] for role in roles.ROLES}
    assert "backup" not in may["board"]  # "Vorstand umfasst Sicherungen nicht"
    assert may["backup"] == {roles.ANY, "backup"}
    assert {"fees", "bank", "bank.write", "members.read"} <= may["treasurer"] and "members" not in may["treasurer"]
    assert "bank" not in may["messages"] and "members.read" in may["messages"]
    assert "fees" not in may["members"] and "messages" not in may["members"]
    # the website (decisions 2026-12-21, Rolle „Homepage“): board and the homepage role; that role sees member names
    # only through the module's own search, no other member data, no fees, messages, exports or backups
    assert {role for role in roles.ROLES if "homepage" in may[role]} == {"board", "homepage"}
    # the list of coach links too, but making, renewing, locking and PINs need "attendance" whether the module is on
    # or not (attendance review, finding 3); the editors keep choosing departments (homepage_coach_set/remove)
    assert may["homepage"] == {roles.ANY, "homepage", "coaches"}
    # attendance lists (decisions 2026-12-21): board and membership role, no new role
    assert {role for role in roles.ROLES if "attendance" in may[role]} == {"board", "members"}
    for name in ("coach_link_create", "coach_link_pin", "coach_link_block"):
        assert REGISTRY[name].right == "attendance", name
    assert REGISTRY["coach_links"].right == "coaches"
    for name in ("homepage_coach_set", "homepage_coach_remove"):
        assert REGISTRY[name].right == "homepage", name
    for cmd in REGISTRY.values():  # every attendance command is the board's and the membership role's
        if cmd.tags[0] == "attendance" and cmd.access == "admin":
            assert cmd.right in ("attendance", "members"), cmd.name
        if cmd.tags[0] in ("attendance", "coaches") and cmd.access == "link":
            assert cmd.path.startswith("/public/coach/"), cmd.name
    # exports (decisions 2026-12-21): lists for board, treasurer and membership; bank columns and full IBANs only for
    # board and treasurer ("Ja, ohne Bankdaten"); statistics read by the same three
    assert {role for role in roles.ROLES if "exports" in may[role]} == {"board", "treasurer", "members"}
    for right in ("exports.bank", "exports.iban"):
        assert {role for role in roles.ROLES if right in may[role]} == {"board", "treasurer"}
    assert {role for role in roles.ROLES if "statistics" in may[role]} == {"board", "treasurer", "members"}
    # the archive (decisions 2026-12-21): board and membership archive and see the archive; deleting for good, the
    # archive's settings and the retention years only the board
    assert {role for role in roles.ROLES if "members.delete" in may[role]} == {"board"}
    for name in ("member_archive", "member_unarchive", "member_archive_list", "member_archive_due", "member_delete"):
        assert REGISTRY[name].right == "members", name
    assert REGISTRY["member_purge"].right == "members.delete"
    assert REGISTRY["archive_settings_update"].right == "club"
    assert REGISTRY["archive_settings"].right == "members.read"
    # the petty cash (decisions 2026-12-21): keepers (role "pettycash") book in their own boxes, board and treasurer
    # in all and manage boxes, categories, settings, reports and exports; nobody else sees it
    assert {role for role in roles.ROLES if "pettycash" in may[role]} == {"board", "treasurer", "pettycash"}
    assert {role for role in roles.ROLES if "pettycash.all" in may[role]} == {"board", "treasurer"}
    assert may["pettycash"] == {roles.ANY, "pettycash"}
    # by name, so a new command of the module is classified here on purpose (Fable's review, finding 17)
    manages = {"pettycash_box_create", "pettycash_box_update", "pettycash_box_delete", "pettycash_keeper_options",
               "pettycash_category_create", "pettycash_category_update", "pettycash_category_delete",
               "pettycash_settings_update", "pettycash_report", "pettycash_receipts_zip"}
    keepers = {"pettycash_boxes", "pettycash_box", "pettycash_entries", "pettycash_entry_create",
               "pettycash_entry_update", "pettycash_entry_reverse", "pettycash_transfer", "pettycash_count",
               "pettycash_receipt", "pettycash_categories", "pettycash_settings",
               # keepers get the cash book of their own boxes as a file (decisions 2026-12-21)
               "pettycash_export", "pettycash_book_pdf", "pettycash_download",
               # a voucher of an entry of their own boxes (decisions 2026-12-21, "Individueller Touch")
               "pettycash_entry_voucher",
               # what Docs reads on a receipt before it is booked, own boxes only (decisions 2026-12-22)
               "pettycash_receipt_read"}
    assert {c.name for c in REGISTRY.values() if c.tags[0] == "pettycash"} == manages | keepers
    for name in manages:
        assert REGISTRY[name].right == "pettycash.all", name
    for name in keepers:
        assert REGISTRY[name].right == "pettycash", name
    # the payment status (step 3b): board and treasurer, reading and changing alike; e-mail reminders also check
    # the right "messages" inside (payments/papers.py)
    for cmd in REGISTRY.values():
        if cmd.tags[0] == "payments":
            assert cmd.right == "fees", cmd.name
    assert {role for role in roles.ROLES if "fees" in may[role]} == {"board", "treasurer"}
    # coach payments (decisions 2026-12-21): board and treasurer only, every command by name; the coach reads their
    # own payments on the link; sending statements needs "messages" too (checked inside the command)
    assert {role for role in roles.ROLES if "coachpay" in may[role]} == {"board", "treasurer"}
    coachpay = {"coachpay_settings", "coachpay_settings_update", "coachpay_rates", "coachpay_rate_save",
                "coachpay_rate_delete", "coachpay_allowances", "coachpay_allowance_set", "coachpay_people",
                "coachpay_person_update", "coachpay_declaration_save", "coachpay_declaration_delete",
                "coachpay_declaration_file", "coachpay_runs", "coachpay_run_create", "coachpay_run",
                "coachpay_run_recompute", "coachpay_run_delete", "coachpay_correction_add",
                "coachpay_correction_delete", "coachpay_run_finalize", "coachpay_run_cancel",
                "coachpay_confirmations", "coachpay_confirm", "coachpay_transfer_file", "coachpay_list",
                "coachpay_statement", "coachpay_statements", "coachpay_send"}
    assert {c.name for c in REGISTRY.values() if c.tags[0] == "coachpay" and c.access == "admin"} == coachpay
    # confirming sessions coaches added is the board's alone, apart from paying them (review of the coach payments)
    assert {role for role in roles.ROLES if "coachpay.confirm" in may[role]} == {"board"}
    assert REGISTRY["coachpay_confirm"].right == "coachpay.confirm"
    for name in coachpay - {"coachpay_confirm"}:
        assert REGISTRY[name].right == "coachpay", name
    assert {c.name for c in REGISTRY.values() if c.tags[0] == "coachpay" and c.access == "link"} == {"coach_payments"}
    assert REGISTRY["coach_payments"].path.startswith("/public/coach/") and not REGISTRY["coach_payments"].write
    # competitions (decisions 2026-12-21): board and membership role, no new role; choosing the consent topic for
    # results on the website needs the right to manage consents; coaches only through their link, under /public/coach/
    assert {role for role in roles.ROLES if "competitions" in may[role]} == {"board", "members"}
    for cmd in REGISTRY.values():
        if cmd.tags[0] != "competitions":
            continue
        if cmd.access == "admin":
            topic = cmd.name in ("competition_topic_update", "competition_topic_from_template")
            assert cmd.right == ("members" if topic else "competitions"), cmd.name
        elif cmd.access == "link":
            assert cmd.path.startswith("/public/coach/"), cmd.name
        else:
            assert cmd.name in ("competition_public_results", "my_results"), cmd.name
    # donations (decisions 2026-12-21): right "donations" for board and treasurer, no new role; administration only
    # (no public or link command: donors' names and amounts never leave the admin site)
    assert {role for role in roles.ROLES if "donations" in may[role]} == {"board", "treasurer"}
    donations = [c for c in REGISTRY.values() if c.tags[0] == "donations"]
    assert donations and all(c.access == "admin" and c.right == "donations" for c in donations)
    # training plan (decisions 2026-12-21): board and membership role, no new role; coaches only through their link
    # (under /public/coach/), participants only through the feedback page (two commands, by name)
    assert {role for role in roles.ROLES if "training" in may[role]} == {"board", "members"}
    # assemblies (decisions 2026-12-21): the board prepares (bodies, offices, meetings, agenda, invitations) and applies
    # elections to the offices; the board and the optional role "secretary" conduct the meeting and write and sign
    # the minutes, and read everything of the module; the secretary sees nothing else (no member list); every command
    # by name, so a new one is classified here on purpose
    assert {role for role in roles.ROLES if "assembly" in may[role]} == {"board"}
    assert {role for role in roles.ROLES if "assembly.minutes" in may[role]} == {"board", "secretary"}
    assert may["secretary"] == {roles.ANY, "assembly.minutes"}
    conduct = {"assembly_meeting_open", "assembly_meeting_unopen", "assembly_meeting_close",
               "assembly_checkin", "assembly_guest",
               "assembly_item_vote", "assembly_candidates", "assembly_election_vote", "assembly_candidate_accept",
               "assembly_minutes_update", "assembly_minutes_sign", "assembly_minutes_pdf", "assembly_checkin_list",
               "assembly_people"}
    reads = {"assembly_bodies", "assembly_terms", "assembly_meetings", "assembly_meeting", "assembly_invite_preview",
             "assembly_invitations", "assembly_attachment_file", "assembly_settings"}
    board_only = {"assembly_settings_update", "assembly_body_save", "assembly_body_delete", "assembly_office_save",
                  "assembly_office_delete", "assembly_term_save", "assembly_term_end", "assembly_term_delete",
                  "assembly_meeting_save", "assembly_meeting_delete", "assembly_meeting_cancel", "assembly_item_save",
                  "assembly_item_delete", "assembly_attachment_add", "assembly_attachment_delete",
                  "assembly_motion_save", "assembly_motion_delete", "assembly_invite", "assembly_letters",
                  "assembly_meeting_tell", "assembly_election_apply", "assembly_minutes_send",
                  "assembly_minutes_website"}
    assert {c.name for c in REGISTRY.values() if c.tags[0] == "assembly"} == conduct | reads | board_only
    for name in conduct | reads:
        assert REGISTRY[name].right == "assembly.minutes", name
    for name in board_only:
        assert REGISTRY[name].right == "assembly", name
    # halls and inventory (decisions 2026-12-21): the board and the new role "facilities" (hall and equipment
    # manager), nobody else; coaches only through their link under /public/coach/; strangers see the occupancy of
    # public facilities and calendars by their link, never an administration command
    assert {role for role in roles.ROLES if "facilities" in may[role]} == {"board", "facilities"}
    assert may["facilities"] == {roles.ANY, "facilities"}
    # qualifications (decisions 2026-12-21): licences and the dashboard for board, membership role and the child
    # protection officer (new role "childprotection"); police certificate notes, requirements, letters and the
    # settings only for board and child protection officer; the lead check for whoever changes members' groups; the
    # coach's own view only through the link
    assert {role for role in roles.ROLES if "qualifications" in may[role]} == {"board", "members", "childprotection"}
    assert {role for role in roles.ROLES if "qualifications.certificates" in may[role]} == {"board", "childprotection"}
    assert may["childprotection"] == {roles.ANY, "qualifications", "qualifications.certificates"}
    certificates = {"qualification_certificate_save", "qualification_certificate_delete", "qualification_letter",
                    "qualification_requirement_set", "qualification_settings_update"}
    for cmd in REGISTRY.values():
        if cmd.tags[0] != "qualifications":
            continue
        if cmd.access == "link":
            assert cmd.name == "coach_qualifications" and cmd.path.startswith("/public/coach/"), cmd.name
            assert not cmd.write and cmd.audit
        elif cmd.name in certificates:
            assert cmd.right == "qualifications.certificates", cmd.name
        elif cmd.name == "qualification_lead_check":
            assert cmd.right == "members" and not cmd.write, cmd.name
        else:
            assert cmd.access == "admin" and cmd.right == "qualifications", cmd.name
    assert REGISTRY["qualification_letter"].audit and REGISTRY["qualification_scan"].audit
    for cmd in REGISTRY.values():
        if cmd.tags[0] != "facilities":
            continue
        if cmd.access == "admin":
            assert cmd.right == "facilities", cmd.name
        elif cmd.access == "link":
            assert cmd.path.startswith("/public/coach/") or cmd.name == "facility_feed", cmd.name
        else:
            assert cmd.name in ("facility_public_occupancy", "facility_public_ics"), cmd.name
    for cmd in REGISTRY.values():
        if cmd.tags[0] != "training":
            continue
        if cmd.access == "admin":
            assert cmd.right == "training", cmd.name
        elif cmd.path.startswith("/public/coach/"):
            assert cmd.name.startswith("coach_training"), cmd.name
        else:
            assert cmd.name in ("training_feedback_page", "training_feedback_send", "my_training_plan",
                                "my_training_picture"), cmd.name
    # work hours (decisions 2026-12-21): board and membership role; closing a year (further claims) and opening it
    # again the board alone; members through their helper link and coaches through theirs, under /public/
    assert {role for role in roles.ROLES if "workhours" in may[role]} == {"board", "members"}
    assert {role for role in roles.ROLES if "workhours.charge" in may[role]} == {"board"}
    charge = {"workhours_close", "workhours_reopen"}
    workhours = {"workhours_settings", "workhours_settings_update", "workhours_tasks", "workhours_task",
                 "workhours_task_create", "workhours_task_update", "workhours_task_delete", "workhours_slot_create",
                 "workhours_slot_update", "workhours_slot_delete", "workhours_signup_add", "workhours_signup_remove",
                 "workhours_slot_confirm", "workhours_bookings", "workhours_booking_create", "workhours_booking_update",
                 "workhours_booking_confirm", "workhours_booking_delete", "workhours_exemptions",
                 "workhours_exemption_set", "workhours_exemption_delete", "workhours_links", "workhours_links_create",
                 "workhours_link_block", "workhours_balances", "workhours_statement", "workhours_export",
                 "workhours_task_pdf"}
    assert {c.name for c in REGISTRY.values() if c.tags[0] == "workhours" and c.access == "admin"} == \
        workhours | charge
    for name in workhours:
        assert REGISTRY[name].right == "workhours", name
    for name in charge:
        assert REGISTRY[name].right == "workhours.charge", name
    helper = {"helper_page", "helper_signup", "helper_cancel", "helper_report", "helper_confirm"}
    coach = {"coach_workhours_page", "coach_workhours_confirm"}
    assert {c.name for c in REGISTRY.values() if c.tags[0] == "workhours" and c.access == "link"} == helper | coach
    for name in helper:
        assert REGISTRY[name].path.startswith("/public/helper/"), name
    for name in coach:
        assert REGISTRY[name].path.startswith("/public/coach/"), name
    # honours (decisions 2026-12-21): board and membership role; birthdays (birth dates of a whole age) the board
    # alone; the consent topic for congratulations needs the right to manage consents
    assert {role for role in roles.ROLES if "honours" in may[role]} == {"board", "members"}
    assert {role for role in roles.ROLES if "honours.birthdays" in may[role]} == {"board"}
    for cmd in REGISTRY.values():
        if cmd.tags[0] != "honours":
            continue
        assert cmd.access == "admin", cmd.name
        expected = {"honours_birthdays": "honours.birthdays", "honours_topic_update": "members",
                    "honours_topic_from_template": "members"}.get(cmd.name, "honours")
        assert cmd.right == expected, cmd.name
    # members' area (decisions 2026-12-22): board and membership role manage it; before signing in two public commands;
    # everything a signed-in member calls lives under /public/my/ (by name: each must keep to the viewer's people)
    assert {role for role in roles.ROLES if "memberarea" in may[role]} == {"board", "members"}
    area = {c.name: c for c in REGISTRY.values() if c.tags[0] == "memberarea"}
    assert {n for n, c in area.items() if c.access == "admin"} == {
        "memberarea_settings", "memberarea_settings_update", "memberarea_access", "memberarea_invite",
        "memberarea_link", "memberarea_block", "memberarea_unblock"}
    assert all(c.right == "memberarea" for c in area.values() if c.access == "admin")
    assert {n for n, c in area.items() if c.access == "public"} == {"my_options", "my_mail_link"}
    assert {c.name for c in REGISTRY.values() if c.access == "member"} == {
        "my_start", "my_profile", "my_dates", "my_date_attachment", "my_date_photo",
        "my_access", "my_password", "my_sign_out_others",
        "my_proof", "my_training", "my_absence", "my_training_plan", "my_training_picture", "my_results", "my_badges"}
    # the Sports Badge (decisions 2026-12-22): board and membership role; coaches through their link
    assert {role for role in roles.ROLES if "badges" in may[role]} == {"board", "members"}
    assert all(c.right == "badges" for c in REGISTRY.values() if c.tags[0] == "badges" and c.access == "admin")
    for cmd in REGISTRY.values():
        if cmd.access == "member":
            assert cmd.path.startswith("/public/my/"), cmd.name
    for cmd in REGISTRY.values():
        # the privacy notice generator (decisions 2026-12-21): what the club tells everyone, so the board's
        if cmd.tags[0] in ("mail", "admins", "settings", "setup", "privacy", "docs", "vpn") and cmd.access == "admin":
            assert cmd.right in ("club", roles.ANY), cmd.name  # accounts, look, modules, mail server: board only
        if cmd.tags[0] in ("privacy", "docs"):
            # the search is for everyone, but finds only what the caller may download (decisions 2026-12-22)
            expected = roles.ANY if cmd.name == "documents_search" else "club"
            assert cmd.access == "admin" and cmd.right == expected, cmd.name
        if cmd.tags[0] == "backup":
            assert cmd.right == "backup", cmd.name


# --- rights, sites and sessions over HTTP ----------------------------------------------------------------------------

@pytest.mark.parametrize("who", [*roles.ROLES, "none", "token:treasurer"])
def test_role_matrix_for_every_command(admin, who):
    """Each role (and an account without roles, and an API token) calls every administration command: refused with
    403 exactly when roles.py says so, before the input is read. One test per caller, so they run side by side."""
    role_list = [] if who == "none" else [who.split(":")[-1]]
    if who.startswith("token:"):
        token = admin.post("/api/v1/api-tokens", json={"name": "t", "roles": role_list}).json()["token"]
        c = make_client()
        c.headers["Authorization"] = f"Bearer {token}"
    else:
        c = account(admin, f"r-{who}", role_list)
    rights = roles.rights_of(role_list)
    wrong = []
    for cmd in ADMIN_COMMANDS:
        r = call(c, cmd)
        refused = r.status_code == 403 and r.json().get("code") == "forbidden"
        if refused == roles.allows(rights, cmd.right) or r.status_code >= 500:
            wrong.append((cmd.name, r.status_code, r.json().get("code")))
    assert wrong == []


def test_export_column_rights_for_every_role(admin):
    """Rights inside the export command (decisions 2026-12-21): every bank column needs "exports.bank", the full
    IBAN also "exports.iban", a consent filter "members"; for each role, refused exactly where roles.py says."""
    from app import exports, worker

    bank_columns = sorted(k for k, c in exports.COLUMNS.items() if c.bank)
    assert {"iban", "account_holder"} <= set(bank_columns)
    wrong = []
    for role in roles.ROLES:
        c = account(admin, f"x-{role}", [role])
        rights = roles.rights_of([role])
        if not roles.allows(rights, "exports"):
            continue  # the command itself is refused (role matrix above)
        tries = [({"columns": ["last_name", col]}, "exports.bank") for col in bank_columns]
        tries.append(({"columns": ["last_name", "iban"], "full_iban": True}, "exports.iban"))
        tries.append(({"columns": ["last_name"], "consent_topic": "photos"}, "members"))
        for body, needs in tries:
            r = c.post("/api/v1/exports", json={"format": "csv", **body})
            allowed = roles.allows(rights, needs) and (needs != "exports.iban" or roles.allows(rights, "exports.bank"))
            if (r.status_code == 403) == allowed or r.status_code >= 500:
                wrong.append((role, body, r.status_code))
    assert worker.wait(20)
    assert wrong == []
    options = account(admin, "x-office", ["members"]).get("/api/v1/exports/options").json()
    assert {o["key"] for o in options["columns"] if not o["allowed"]} == set(bank_columns)


@pytest.mark.parametrize("bogus", [True, False])
def test_admin_routes_refuse_the_public_site(admin, bogus):
    """Caddy marks requests of the public site; no administration route answers them, signed in or not, with or
    without input (404 as if the route did not exist)."""
    for cmd in ADMIN_COMMANDS:
        r = call(admin, cmd, bogus=bogus, headers={"X-Vereinsheim-Site": "public"})
        assert r.status_code == 404 and r.json()["code"] == "not_found", (cmd.name, r.status_code)
    for path in ("/api/v1/auth/login", "/api/v1/auth/setup"):
        assert admin.post(path, json={}, headers={"X-Vereinsheim-Site": "public"}).status_code == 404
    # neither from outside the administration networks
    from fastapi.testclient import TestClient

    from app.main import create_app

    far = TestClient(create_app(), client=("203.0.113.9", 40000), cookies=admin.cookies)
    far.headers["X-Vereinsheim"] = "1"
    for cmd in ADMIN_COMMANDS:
        assert call(far, cmd).status_code == 404, cmd.name


def test_public_routes_answer_on_the_public_site(client):
    """Public and link routes are reached through the public site (only /api/v1/public/* passes Caddy): none needs a
    session, and link routes refuse a made-up token as an invalid link, not as a missing route."""
    public = {"X-Vereinsheim-Site": "public"}
    spec = client.get("/api/openapi.json").json()
    for path, ops in spec["paths"].items():
        for op in ops.values():
            cmd = REGISTRY.get(op.get("operationId", ""))
            if cmd is not None:
                assert path.startswith("/api/v1/public/") == (cmd.access != "admin"), path
    for cmd in PUBLIC_COMMANDS:
        if cmd.method == "GET":
            r = client.get(url(cmd), headers=public)
            # the same answer as on the administration site; 404 for a module that is off in a new installation
            # (nothing tells strangers its state) and for logo and icon until the club has one
            same = client.get(url(cmd))
            assert (r.status_code, r.content) == (same.status_code, same.content), cmd.name
            missing = off_by_default(cmd) or cmd.access == "member" or cmd.name in ("club_logo", "club_icon")
            assert r.status_code == (404 if missing else 200), (cmd.name, r.status_code)
        else:
            r = client.request(cmd.method, url(cmd), json={"token": "x" * 43}, headers=public)
            assert r.status_code in (404, 409, 422), (cmd.name, r.status_code)  # demo_reset: 409 outside the demo
            codes = ("demo_off",) if cmd.name == "demo_reset" else (
                "link_invalid", "invalid_input", "module_off", "not_found")
            assert r.json()["code"] in codes, (cmd.name, r.json())


def test_changing_commands_need_the_csrf_header(admin):
    """With the session cookie every changing request needs X-Vereinsheim: 1, which another site cannot send."""
    del admin.headers["X-Vereinsheim"]
    for cmd in ADMIN_COMMANDS:
        r = call(admin, cmd)
        if cmd.method == "GET":  # (a file such as the letterhead preview is no JSON, and no refusal either)
            assert r.status_code != 403 or r.json().get("code") != "csrf", cmd.name
        else:
            assert r.status_code == 403 and r.json()["code"] == "csrf", (cmd.name, r.status_code)


def test_no_command_answers_500_to_empty_or_odd_input(admin):
    """Every command with an empty input, an input it does not know and made-up ids answers with an error of its
    own (4xx) or works; never 500. Runs on an empty database, so lists and overviews of nothing are covered too."""
    admin.patch("/api/v1/club/modules", json={"mail": True})  # its commands get past the module check
    failed = []
    for cmd in [*ADMIN_COMMANDS, *PUBLIC_COMMANDS]:
        for bogus in (False, True):
            r = call(admin, cmd, bogus=bogus)
            if r.status_code >= 500:
                failed.append((cmd.name, bogus, r.status_code))
    # what the empty calls started (a backup without key fails at once, jobs of other modules) ends here
    from app import backup, worker

    backup.wait_for_job(30)
    assert worker.wait(20)
    assert failed == []


# GETs without input that answer 404 on purpose in a new installation, with the reason
NOT_A_LIST = {"payment_import_sample": "a made-up bank statement exists only in a demo or sample club"}


def test_every_list_works_on_an_empty_database(admin):
    """The first start: every GET without required input answers 200 (or 409 for a module that is off)."""
    for cmd in ADMIN_COMMANDS:
        if cmd.method != "GET" or "{" in cmd.path or cmd.name in NOT_A_LIST:
            continue
        if any(f.is_required() for f in cmd.input.model_fields.values()):
            continue
        r = admin.get(url(cmd))
        expected = 409 if off_by_default(cmd) else 200  # mail, homepage: off in a new installation
        assert r.status_code == expected, (cmd.name, r.status_code, r.text[:200])


# --- audit log --------------------------------------------------------------------------------------------------------

# Changing commands that write no audit entry, each with its reason. A new one must be added here on purpose.
NOT_AUDITED = {
    "application_list": "a read; the GET clears old sign-ups (housekeeping)",
    "join_link_list": "a read; the GET clears used links (housekeeping)",
    "member_import": "each member it makes is audited as member_create",
    "member_import_preview": "reads the file, changes nothing",
    "setup_preview": "reads the file, changes nothing",
    "backup_repo_test": "tries the connection, changes nothing in the data",
    "message_preview": "lists the recipients, changes nothing",
    "demo_reset": "only with VH_DEMO=1; replaces the whole demo database, its audit log included",
    "homepage_preview": "renders the Markdown being typed, stores nothing",
    "privacy_preview": "renders the Markdown being typed, stores nothing",
    "homepage_coach_preview": "renders the Markdown a coach is typing, stores nothing",
    "text_preview": "renders the Markdown being typed, stores nothing",
    "coach_text_preview": "renders the Markdown a coach is typing, stores nothing",
    "coach_message_preview": "lists the recipients, changes nothing",
    "training_feedback_send": "the participants' anonymous answer: an entry would hold its time of day",
    "qualification_lead_check": "asks whether a proof is missing before saving, changes nothing",
    "own_text_preview": "fills a text with made-up values, stores nothing",
    "own_text_invite": "fills the text of a personal link the caller already holds, stores nothing",
    "my_absence": "the log stays for good, an absence told ahead goes after 90 days (no trace of who missed what)",
    "facility_booking_check": "checks a booking for conflicts, stores nothing",
}


def _audits_by_hand(cmd) -> bool:
    source = inspect.getsource(cmd.handler)
    return bool(re.search(r"\baudit\(|_commit\(ctx|run\(ctx, \"", source))


def test_every_change_is_audited():
    missing = []
    for cmd in REGISTRY.values():
        changes = cmd.method != "GET" or cmd.write
        if not changes or cmd.audit or cmd.name in NOT_AUDITED or _audits_by_hand(cmd):
            continue
        if cmd.access != "admin" and cmd.method == "POST" and cmd.name.endswith("_page"):
            continue  # link pages are reads sent as POST (the token goes in the body, never in the address)
        missing.append(cmd.name)
    assert missing == [], "audit these commands or explain in NOT_AUDITED"
    assert set(NOT_AUDITED) <= set(REGISTRY), "NOT_AUDITED names commands that are gone"


def test_audit_entries_hold_field_names_never_values(admin):
    """The audit log of a busy session (members with bank data, families, structure, fees, consents, accounts)
    holds who, which command, a target id and field names; none of the values that were sent."""
    from tests.test_scenarios import SECRETS, audit_rows, busy_club

    busy_club(admin)
    rows = audit_rows()
    assert len(rows) > 10
    for row in rows:
        blob = f"{row.target} {row.detail}"
        for value in SECRETS:
            assert value not in blob, (row.command, value)


# --- texts ------------------------------------------------------------------------------------------------------------

def _app_source() -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted(Path(__file__).parents[1].glob("app/*.py")))


def test_every_error_code_has_a_text_in_every_language():
    src = _app_source()
    codes = set(re.findall(r'(?:CommandError|Error|_fail|_refuse|fail|refuse)\(\s*"([a-z][a-z0-9_]+)"', src))
    codes = {c for c in codes if not c.startswith("vh_")}  # pydantic's own errors, mapped to val_* below
    codes |= set(re.findall(r'message\(\s*"([a-z0-9_]+)"', src))
    codes |= {f"val_{c}" for c in re.findall(r'PydanticCustomError\(\s*"vh_([a-z0-9_]+)"', src)}
    codes |= {code for code, _ in i18n._VALIDATION.values()}
    assert len(codes) > 150
    for code in sorted(codes):
        assert code in i18n.MESSAGES, f"no text for {code}"
        for lang in i18n.LANGUAGES:
            assert i18n.MESSAGES[code].get(lang), f"{code} has no {lang}"


def test_errors_come_in_the_readers_language(client):
    for lang, word in (("de", "anmelden"), ("en", "sign in")):
        r = client.get("/api/v1/members", headers={"Accept-Language": lang})
        assert word in r.json()["detail"]


def test_openapi_builds_and_names_every_route(client):
    spec = client.get("/api/openapi.json").json()
    assert spec["openapi"].startswith("3.")
    ops = {op["operationId"]: op for path in spec["paths"].values() for op in path.values()}
    assert set(REGISTRY) <= set(ops)
    for name, cmd in REGISTRY.items():
        assert ops[name]["summary"] == cmd.summary


# --- modules ----------------------------------------------------------------------------------------------------------

# tag -> module whose commands carry it; tags not here belong to the core (never switched off).
MODULE_OF_TAG = {"fees": "fees", "payments": "fees", "cash": "fees", "portal": "portal", "messages": "messages",
                 "mail": "mail", "exports": "exports", "statistics": "exports", "homepage": "homepage",
                 "attendance": "attendance",
                 # the coach link serves the attendance lists, the website, competitions, training and the halls:
                 # refused only when all are off (coachlinks.py), so the attendance run below switches the others off
                 "coaches": "attendance",
                 "pettycash": "pettycash", "coachpay": "coachpay", "competitions": "competitions",
                 "training": "training", "donations": "donations",
                 "workhours": "workhours", "honours": "honours", "assembly": "assembly",
                 "facilities": "facilities", "qualifications": "qualifications",
                 "memberarea": "memberarea", "badges": "badges"}
CORE_TAGS = {"members", "families", "structure", "consents", "documents", "settings", "setup", "admins", "auth",
             "system", "jobs", "backup", "privacy", "shared", "guides", "docs", "vpn", "releases"}
NOT_BUILT_YET: set[str] = set()  # modules without commands so far
# While its module is off, a public command answers 404 (strangers learn nothing about the module), a link command
# module_off or "invalid link", an administration command 409 module_off. Exceptions, with the reason:
OPEN_WHEN_OFF = {
    # consents are core (decisions 2026-12-20); their settings (prefill, keeping sign-ups) stay reachable
    "portal_settings": "holds the consent settings, which are core",
    "portal_settings_update": "holds the consent settings, which are core",
}


def off_by_default(cmd) -> bool:
    """The command belongs to a module that a new installation has switched off (modules.MODULES)."""
    module = MODULE_OF_TAG.get(cmd.tags[0])
    return module is not None and not modules.MODULES[module]


def test_every_tag_is_core_or_a_module():
    for cmd in REGISTRY.values():
        assert cmd.tags[0] in CORE_TAGS | set(MODULE_OF_TAG), f"{cmd.name}: classify tag {cmd.tags[0]}"
    with_commands = set(MODULE_OF_TAG.values())
    assert set(modules.MODULES) == with_commands | NOT_BUILT_YET


@pytest.mark.parametrize("module", sorted(set(MODULE_OF_TAG.values())))
def test_module_commands_refuse_when_switched_off(admin, module):
    """With the module off, each of its commands stops at modules.require before it looks at its input (the input
    here is empty and unvalidated, so anything that runs before the check fails the test)."""
    # the coach link (tag "coaches") also opens other modules' parts: it is off only with all of them off
    admin.patch("/api/v1/club/modules", json={
        m: m != module and not (module == "attendance" and m in coachlinks.MODULES)
        for m in modules.MODULES})
    wrong = []
    for cmd in REGISTRY.values():
        if MODULE_OF_TAG.get(cmd.tags[0]) != module:
            continue
        with db.session(write=True) as s:
            ctx = Context(session=s, actor="test")
            try:
                given = {"token": "x" * 43} if "token" in cmd.input.model_fields else {}
                cmd.handler(ctx, cmd.input.model_construct(**given))
                if cmd.name not in OPEN_WHEN_OFF:
                    wrong.append((cmd.name, "ran"))
            except CommandError as exc:
                allowed = {"public": {"not_found"}, "link": {"module_off", "link_invalid"},
                           "admin": {"module_off"}, "member": {"module_off"}}[cmd.access]
                if exc.code not in allowed:
                    wrong.append((cmd.name, exc.code))
            except Exception as exc:  # noqa: BLE001 - anything else ran before the module check
                wrong.append((cmd.name, type(exc).__name__))
            s.rollback()
    assert wrong == []
    # over HTTP: 409 module_off for the administration commands (with valid ids, input or not)
    for cmd in REGISTRY.values():
        if MODULE_OF_TAG.get(cmd.tags[0]) == module and cmd.access == "admin" and cmd.method == "GET" \
                and cmd.name not in OPEN_WHEN_OFF \
                and "{" not in cmd.path and not any(f.is_required() for f in cmd.input.model_fields.values()):
            r = admin.get(url(cmd))
            assert r.status_code == 409 and r.json()["code"] == "module_off", (cmd.name, r.status_code)


def test_core_commands_work_with_every_module_off(admin):
    admin.patch("/api/v1/club/modules", json={m: False for m in modules.MODULES})
    for cmd in ADMIN_COMMANDS:
        if cmd.tags[0] in CORE_TAGS and cmd.method == "GET" and "{" not in cmd.path \
                and not any(f.is_required() for f in cmd.input.model_fields.values()):
            r = admin.get(url(cmd))
            assert r.status_code == 200, (cmd.name, r.status_code, r.text[:200])
