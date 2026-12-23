"""Review of the assemblies (Fable, 2026-12-21): one regression test per finding that changes behaviour, numbered like
the findings (docs/testing.md maps them)."""

import io
import smtplib
from datetime import date, timedelta

import pytest
from pypdf import PdfReader
from sqlalchemy import event, select

from app import db, filestore, worker
from app.assembly import core, papers, rules
from app.assembly.models import AsmInvitation, AsmItem
from app.commands import REGISTRY
from app.dates import today
from app.models import StoredFile

from .conftest import delete_member
from .test_assembly import (  # noqa: F401 - club and quiet are fixtures
    API,
    SIGNED,
    FakeSmtp,
    _meeting_in,
    body_in,
    club,
    code,
    iso,
    items,
    ok,
    pdf_text,
    quiet,
    signed_once,
)
from .test_pettycash import data_url, pdf_bytes

# pytest finds the fixtures by the parameter's name, which hides the import
# ruff: noqa: F811


def present(c, mid, *members, **kw):
    for who in members:
        out = ok(c.a.post(f"{API}/assembly/meetings/{mid}/checkin", json={"member_id": who, "state": "present"} | kw))
    return out


def opened(c, *members, **kw):
    """An open meeting with a resolution and these members present; (meeting id, item id)."""
    mid = c.meeting(day=today(), **kw)["id"]
    item = items(c.item(mid, "Budget", kind="resolution"))["Budget"]["id"]
    ok(c.a.post(f"{API}/assembly/meetings/{mid}/open"))
    if members:
        present(c, mid, *members)
    return mid, item


def mails():
    assert worker.wait(10)
    return {x["To"].addresses[0].addr_spec: x for x in FakeSmtp.sent}


def text_of(mail) -> str:
    return mail.get_body(("plain",)).get_content()


def attached_pdf(mail, n: int = 0) -> str:
    return " ".join(pdf_text(list(mail.iter_attachments())[n].get_content()).split())


def test_1_the_rules_of_a_meeting_are_fixed_when_it_opens(club):
    a = club.a
    ids, mid = signed_once(club)
    url = f"{API}/assembly/meetings/{mid}"
    ok(a.post(f"{url}/sign", json={"role": "chair", "name": "Ann", "signature": SIGNED}))
    before = ok(a.get(url))
    assert before["quorum_met"] is True
    ok(a.post(f"{API}/assembly/bodies", json=body_in(
        club.general, name="Renamed body", quorum_kind="count", quorum_value=50, abstentions_count=True, min_age=70,
        invite_days=200, proxies=False)))
    ok(a.post(f"{API}/assembly/offices", json={"id": club.chair["id"], "body_id": club.board["id"],
                                                 "name": "President", "kind": "chair"}))
    now = ok(a.get(url))
    assert now["chair_signed"] and (now["body_name"], now["quorum_needed"]) == (before["body_name"],
                                                                               before["quorum_needed"])
    assert ok(a.get(f"{url}/checkin"))["entitled"] == before["entitled_count"]
    m = ok(a.post(f"{url}/sign", json={"role": "taker", "name": "Ben", "signature": SIGNED}))
    assert m["locked_at"] and m["quorum_met"] is True
    text = pdf_text(a.get(f"{url}/minutes.pdf").content)
    assert "General assembly" in text and "Chair (1)" in text and "Renamed" not in text and "President" not in text
    assert "50" not in text.split("Attendance")[1][:200] and "abstentions count" not in text
    # the next meeting follows the new rules
    other = ok(a.post(f"{API}/assembly/meetings/{club.meeting()['id']}/open"))
    assert other["body_name"] == "Renamed body" and other["quorum_needed"] == 50


def test_1_an_invitation_in_time_stays_in_time(club):
    a = club.a
    mid = club.meeting()["id"]
    ok(a.post(f"{API}/assembly/bodies", json=body_in(club.general, invite_forms=["post"])))
    ok(a.post(f"{API}/assembly/meetings/{mid}/invite", json={}))
    ok(a.post(f"{API}/assembly/bodies", json=body_in(club.general, invite_forms=["post"], invite_days=60)))
    assert ok(a.get(f"{API}/assembly/meetings/{mid}"))["late"] is False
    assert ok(a.get(f"{API}/assembly/meetings"))["items"][0]["late"] is False


def test_2_the_invitation_holds_the_items_text_and_the_motion(club):
    a = club.a
    club.mail_on()
    mid = club.meeting()["id"]
    club.item(mid, "Change of the statutes", kind="statute", description="§ 5 now reads:\nThe board has five members.")
    m = ok(a.post(f"{API}/assembly/motions", json={"meeting_id": mid, "name": "Judo", "title": "New mats",
                                                     "text": "Forty mats for the hall.", "received_on": iso(today())}))
    club.item(mid, "Mats", kind="resolution", motion_id=m["motions"][0]["id"])
    ok(a.post(f"{API}/assembly/meetings/{mid}/invite", json={}))
    mail = mails()["ann@example.org"]
    letter = " ".join(pdf_text(a.get(f"{API}/assembly/meetings/{mid}/letters").content).split())
    for text in (" ".join(text_of(mail).split()), attached_pdf(mail), letter):
        for part in ("§ 5 now reads:", "The board has five members.", "Motion: New mats", "Forty mats for the hall."):
            assert part in text, part


def test_3_the_majority_is_fixed_once_voted(club):
    a = club.a
    mid, item = opened(club, club.ann, club.ben, club.cem)
    assert items(ok(a.post(f"{API}/assembly/items/{item}/vote", json={"yes": 2, "no": 1})))["Budget"]["outcome"] \
        == "adopted"
    base = {"id": item, "meeting_id": mid, "title": "Budget 2027", "kind": "resolution"}
    for change in ({"majority": "three_quarters"}, {"abstentions_count": True}, {"kind": "info"}):
        assert code(a.post(f"{API}/assembly/items", json=base | change)) == "asm_item_voted", change
    m = ok(a.post(f"{API}/assembly/items", json=base))  # the title may still be corrected
    assert items(m)["Budget 2027"]["outcome"] == "adopted"
    ok(a.post(f"{API}/assembly/items/{item}/vote", json={"clear": True}))
    ok(a.post(f"{API}/assembly/items", json=base | {"majority": "three_quarters"}))


def test_4_votes_need_votes_present_and_the_quorum(club):
    a = club.a
    ok(a.post(f"{API}/assembly/bodies", json=body_in(club.general, quorum_kind="count", quorum_value=3)))
    mid, item = opened(club)
    vote = f"{API}/assembly/items/{item}/vote"
    # nobody checked in: 500 votes are not "adopted"
    assert code(a.post(vote, json={"yes": 500, "no": 1, "quorum_ok": True})) == "asm_more_votes"
    present(club, mid, club.ann)
    r = a.post(vote, json={"yes": 1})
    assert code(r) == "asm_no_quorum" and "1 votes present, 3 needed" in r.text
    m = ok(a.post(vote, json={"yes": 1, "quorum_ok": True}))
    assert items(m)["Budget"]["quorum_met"] is False
    assert "not reached (3" in " ".join(pdf_text(a.get(
        f"{API}/assembly/meetings/{mid}/minutes.pdf").content).split("Budget")[-1].split()).lower()
    # a body that does not use the check-in states the votes present
    m = ok(a.post(vote, json={"yes": 20, "no": 5, "present_votes": 30}))
    assert (items(m)["Budget"]["present_votes"], items(m)["Budget"]["quorum_met"]) == (30, True)
    # elections alike
    m = club.item(mid, "Chair", kind="election", office_id=club.chair["id"])
    el = items(m)["Chair"]["id"]
    m = ok(a.post(f"{API}/assembly/items/{el}/candidates", json={"candidates": [{"member_id": club.ann}]}))
    votes = {str(items(m)["Chair"]["candidates"][0]["id"]): 1}
    assert code(a.post(f"{API}/assembly/items/{el}/election", json={"votes": votes})) == "asm_no_quorum"
    ok(a.post(f"{API}/assembly/items/{el}/election", json={"votes": votes, "quorum_ok": True}))


def test_5_the_minutes_change_only_the_fields_sent(club):
    a = club.a
    mid, item = opened(club, club.ann, club.ben)
    other = items(club.item(mid, "Report"))["Report"]["id"]
    ok(a.post(f"{API}/assembly/items/{item}/vote", json={"yes": 2, "resolution": "Decided on the phone."}))
    ok(a.post(f"{API}/assembly/meetings/{mid}/minutes", json={"items": [{"id": other, "notes": "Long."}]}))
    # recording again without a wording keeps it
    m = ok(a.post(f"{API}/assembly/items/{item}/vote", json={"yes": 1, "no": 1}))
    assert items(m)["Budget"]["resolution"] == "Decided on the phone." and items(m)["Report"]["notes"] == "Long."


def test_6_minutes_go_to_guardians_once_and_opted_out_are_named(club):
    a = club.a
    club.mail_on()
    ok(a.post(f"{API}/assembly/bodies", json=body_in(club.general, minors="guardians_vote")))
    ok(a.patch(f"{API}/members/{club.kid}", json={"email": "kai@example.org"}))
    ok(a.patch(f"{API}/members/{club.cem}", json={"info_opt_out": True}))
    mid, _ = opened(club, club.ann)
    ok(a.post(f"{API}/assembly/meetings/{mid}/checkin", json={"member_id": club.kid, "state": "guardian",
                                                               "guardian_name": "Gina Kind"}))
    ok(a.post(f"{API}/assembly/meetings/{mid}/close"))
    for role in ("chair", "taker"):
        ok(a.post(f"{API}/assembly/meetings/{mid}/sign", json={"role": role, "name": "Ann", "signature": SIGNED}))
    url = f"{API}/assembly/meetings/{mid}/send"
    out = ok(a.post(url, json={"to": "entitled"}))
    assert set(mails()) == {"ann@example.org", "gina@example.org"}  # not Kai's own address
    assert (out["emails"], out["without_email"], out["opted_out"]) == (2, 1, 1)  # Ben has no address, Cem opted out
    assert out["meeting"]["minutes_sent_at"]
    assert code(a.post(url, json={"to": "present"})) == "asm_sent_already"
    FakeSmtp.sent = []
    assert ok(a.post(url, json={"to": "present", "again": True}))["emails"] == 2  # Ann, and Gina who voted for Kai
    assert set(mails()) == {"ann@example.org", "gina@example.org"}


def pages_of(r) -> list[str]:
    assert r.status_code == 200, r.text
    return [p.extract_text() for p in PdfReader(io.BytesIO(r.content)).pages]


def test_7_letters_once_and_rendered_without_the_write_lock(club, monkeypatch):
    a = club.a
    ok(a.post(f"{API}/assembly/bodies", json=body_in(club.general, invite_forms=["post"])))
    mid = club.meeting()["id"]
    url = f"{API}/assembly/meetings/{mid}/letters"
    ok(a.post(f"{API}/assembly/meetings/{mid}/invite", json={}))
    assert not REGISTRY["assembly_letters"].write

    seen, real = [], papers.invitation

    def while_rendering(*args):
        def touch(s):
            seen.append(s.get(AsmInvitation, args[2].id).printed_at)
            s.get(AsmInvitation, args[2].id).name += ""
            s.connection().exec_driver_sql("UPDATE asm_invitation SET made_on = made_on")

        worker.write(touch)  # another writer gets through meanwhile
        return real(*args)

    monkeypatch.setattr(papers, "invitation", while_rendering)
    assert len(pages_of(a.get(url))) == 3 and seen == [None] * 3
    monkeypatch.undo()
    assert code(a.get(url)) == "asm_letters_printed"
    club.member("Dora", "Neu", "1999-09-09")
    ok(a.post(f"{API}/assembly/meetings/{mid}/invite", json={"again": True}))
    new = pages_of(a.get(url))
    assert len(new) == 1 and "Dora Neu" in new[0]
    assert len(pages_of(a.get(url, params={"all": True}))) == 4
    ok(a.post(f"{API}/assembly/meetings/{mid}/cancel", json={"reason": "storm"}))
    assert code(a.get(url)) == "asm_cancelled"


def test_8_who_is_no_longer_entitled_can_be_taken_off_the_list(club):
    a = club.a
    mid, _ = opened(club, club.ann, club.ben)
    url = f"{API}/assembly/meetings/{mid}/checkin"
    ok(a.patch(f"{API}/members/{club.ann}", json={"birth_date": iso(today() - timedelta(days=3000))}))
    ck = ok(a.get(url))
    assert [(o["name"], o["member_id"], o["role"]) for o in ck["others"]] == [("Ann Adult", club.ann, "member")]
    assert ck["present_votes"] == 2
    assert code(a.post(url, json={"member_id": club.ann, "state": "present"})) == "asm_not_entitled"
    ck = ok(a.post(url, json={"member_id": club.ann, "state": "left"}))
    assert ck["present_votes"] == 1 and ck["others"][0]["left"] is True
    ck = ok(a.post(url, json={"member_id": club.ann, "state": "absent"}))
    assert ck["present_votes"] == 1 and ck["others"] == []


def elected(club, *names, office=None, seats=1, day=None):
    """A meeting where these members are elected and accept; (meeting id, item id)."""
    a = club.a
    office = office or club.chair
    mid = club.meeting(day=day or today())["id"]
    m = club.item(mid, "Election", kind="election", office_id=office["id"], seats=seats)
    el = items(m)["Election"]["id"]
    m = ok(a.post(f"{API}/assembly/items/{el}/candidates", json={"candidates": [{"member_id": n} for n in names]}))
    ok(a.post(f"{API}/assembly/meetings/{mid}/open"))
    present(club, mid, club.ben, club.cem)
    cands = items(m)["Election"]["candidates"]
    ok(a.post(f"{API}/assembly/items/{el}/election", json={"votes": {str(c["id"]): 2 for c in cands}, "ballots": 2}))
    for c in cands:
        ok(a.post(f"{API}/assembly/candidates/{c['id']}/accept", json={"accepted": True}))
    return mid, el


def test_9_applying_looks_at_the_member_the_start_and_who_makes_room(club):
    a = club.a
    mid, el = elected(club, club.ann)
    url = f"{API}/assembly/items/{el}/apply"
    for start in (today() - timedelta(days=1), today() + timedelta(days=400)):
        assert code(a.post(url, json={"start_on": iso(start)})) == "asm_bad_start"
    ok(a.patch(f"{API}/members/{club.ann}", json={"left_on": iso(today() + timedelta(days=5))}))
    assert code(a.post(url, json={"start_on": iso(today() + timedelta(days=30))})) == "asm_candidate_gone"
    ok(a.patch(f"{API}/members/{club.ann}", json={"left_on": iso(today() - timedelta(days=1))}))
    ok(a.post(f"{API}/members/{club.ann}/archive"))
    assert code(a.post(url, json={"confirm": True})) == "member_archived"
    # two seats held, one new holder: the longest-serving by default, or the one chosen
    terms = [ok(a.post(f"{API}/assembly/terms", json={"office_id": club.deputy["id"], "member_id": who,
                                                       "start_on": start}))
             for who, start in ((club.ben, "2023-01-01"), (club.cem, "2024-01-01"))]
    dora = club.member("Dora", "Neu", "1999-09-09")
    _, el = elected(club, dora, office=club.deputy)
    url = f"{API}/assembly/items/{el}/apply"
    plan = ok(a.post(url, json={}))
    assert plan["must_end"] == 1 and [t["name"] for t in plan["ending"]] == ["Ben Bauer"]
    assert [t["name"] for t in plan["running"]] == ["Ben Bauer", "Cem Cetin"]
    assert code(a.post(url, json={"end_terms": [t["id"] for t in terms]})) == "asm_pick_terms"
    done = ok(a.post(url, json={"end_terms": [terms[1]["id"]], "confirm": True}))
    assert [t["name"] for t in done["ending"]] == ["Cem Cetin"]


def test_10_terms_are_corrected_without_losing_history(club):
    a = club.a
    _, el = elected(club, club.ann)
    ok(a.post(f"{API}/assembly/items/{el}/apply", json={"confirm": True}))
    term = next(t for t in ok(a.get(f"{API}/assembly/terms"))["items"] if t["name"] == "Ann Adult")
    url = f"{API}/assembly/terms/{term['id']}"
    ok(a.post(f"{url}/end", json={"ended_on": iso(today()), "reason": "removed"}))
    assert code(a.delete(url)) == "asm_term_ended"
    back = ok(a.post(f"{url}/end", json={"ended_on": None}))  # ended by mistake
    assert (back["ended_on"], back["end_reason"], back["state"]) == (None, "", "current")
    ok(a.delete(url))
    assert ok(a.post(f"{API}/assembly/items/{el}/apply", json={"confirm": True}))["applied"]  # can be applied again
    # taking an end back does not make two terms at once
    old = ok(a.post(f"{API}/assembly/terms", json={"office_id": club.deputy["id"], "member_id": club.ben,
                                                     "start_on": "2020-01-01"}))
    ok(a.post(f"{API}/assembly/terms/{old['id']}/end", json={"ended_on": "2021-12-31"}))
    ok(a.post(f"{API}/assembly/terms", json={"office_id": club.deputy["id"], "member_id": club.ben,
                                               "start_on": "2022-01-01"}))
    assert code(a.post(f"{API}/assembly/terms/{old['id']}/end", json={"ended_on": None})) == "asm_term_overlap"


def statements(fn, containing: str) -> int:
    found = []

    def count(conn, cursor, statement, params, context, many):
        if containing in statement:
            found.append(statement)

    engine = db.engine()
    event.listen(engine, "before_cursor_execute", count)
    try:
        fn()
    finally:
        event.remove(engine, "before_cursor_execute", count)
    return len(found)


def test_12_a_tap_reads_the_members_once(club):
    mid, _ = opened(club)
    assert statements(lambda: present(club, mid, club.ann), "FROM member \nWHERE") == 1


def test_13_attachments_fit_a_mail_and_are_read_once(club, monkeypatch):
    a = club.a
    club.mail_on()
    mid = club.meeting()["id"]
    raw = pdf_bytes()
    pad = b"\n%" + b"x" * (4 * 1024 * 1024) + b"\n"  # 8 MB together: more than 10 MB encoded
    big = raw[:raw.rindex(b"startxref")] + pad + raw[raw.rindex(b"startxref"):]
    for name in ("one.pdf", "two.pdf"):
        ok(a.post(f"{API}/assembly/attachments", json={"meeting_id": mid, "file": data_url(big), "name": name}))
    reads, real = [], filestore.read
    monkeypatch.setattr(filestore, "read", lambda f: reads.append(f.name) or real(f))
    ok(a.post(f"{API}/assembly/meetings/{mid}/invite", json={}))
    got = mails()
    assert len(got) == 2 and reads == ["one.pdf"]
    for mail in got.values():
        assert [p.get_filename() for p in mail.iter_attachments()][1:] == ["one.pdf"] and "two.pdf" in text_of(mail)
        assert len(mail.as_bytes()) < 10_000_000


def test_14_the_summary_shows_typed_names_as_typed_and_resolutions_as_written(club):
    from app.homepage import markdown

    a = club.a
    ok(a.patch(f"{API}/club/modules", json={"homepage": True}))
    mid, item = opened(club, club.ann, club.ben)
    ok(a.post(f"{API}/assembly/items", json={"id": item, "meeting_id": mid, "title": "Budget *2027* <b>",
                                               "kind": "resolution"}))
    ok(a.post(f"{API}/assembly/items/{item}/vote", json={
        "yes": 2, "resolution": "We decide\nboth:\n\n- first\n- [x](https://example.org) <b>\n\n![Plan](picture:1)"}))
    ok(a.post(f"{API}/assembly/meetings/{mid}/close"))
    for role in ("chair", "taker"):
        ok(a.post(f"{API}/assembly/meetings/{mid}/sign", json={"role": role, "name": "Ann", "signature": SIGNED}))
    m = ok(a.post(f"{API}/assembly/meetings/{mid}/website", json={}))
    body = ok(a.get(f"{API}/homepage/posts/{m['post_id']}"))["body"]
    page = markdown.render(body)
    assert "<em>" not in page and "Budget *2027* &lt;b&gt;: " in page  # a title is no Markdown, a resolution is
    assert "We decide<br />" in page and page.count("<li>") == 3 and 'href="https://example.org"' in page
    assert "Plan" not in page and "<b>" not in page  # the meeting's pictures stay in the club


def test_16_a_motions_member_can_be_taken_off(club):
    a = club.a
    mid = club.meeting()["id"]
    base = {"meeting_id": mid, "title": "Pitch", "received_on": iso(today())}
    x = ok(a.post(f"{API}/assembly/motions", json=base | {"member_id": club.cem}))["motions"][0]
    x = ok(a.post(f"{API}/assembly/motions", json=base | {"id": x["id"], "member_id": None,
                                                           "name": "Judo"}))["motions"][0]
    assert (x["member_id"], x["name"]) == (None, "Judo")
    ok(a.patch(f"{API}/members/{club.ben}", json={"left_on": iso(today() - timedelta(days=1))}))
    ok(a.post(f"{API}/members/{club.ben}/archive"))
    assert code(a.post(f"{API}/assembly/motions", json=base | {"member_id": club.ben})) == "member_archived"


def test_17_a_successor_settles_one_expiring_term(club):
    a = club.a
    soon = iso(today() + timedelta(days=20))
    for who, end in ((club.ann, today() + timedelta(days=10)), (club.ben, today() + timedelta(days=20))):
        ok(a.post(f"{API}/assembly/terms", json={"office_id": club.deputy["id"], "member_id": who,
                                                   "start_on": "2024-01-01", "end_on": iso(end)}))
    ok(a.post(f"{API}/assembly/terms", json={"office_id": club.deputy["id"], "member_id": club.cem,
                                               "start_on": iso(today() + timedelta(days=11))}))
    left = ok(a.get(f"{API}/assembly/bodies"))["expiring"]
    assert [(t["name"], t["end_on"]) for t in left] == [("Ben Bauer", soon)]


def test_18_a_further_ballot_between_those_tied(club):
    a = club.a
    mid = club.meeting(day=today())["id"]
    el = items(club.item(mid, "Deputies", kind="election", office_id=club.deputy["id"], seats=2))["Deputies"]["id"]
    ok(a.post(f"{API}/assembly/meetings/{mid}/open"))
    present(club, mid, club.ann, club.ben, club.cem)
    dora = club.member("Dora", "Neu", "1999-09-09")
    url = f"{API}/assembly/items/{el}"
    m = ok(a.post(f"{url}/candidates", json={"candidates": [{"member_id": x} for x in (club.ann, club.ben, club.cem,
                                                                                       dora)]}))
    ids = {c["name"]: str(c["id"]) for c in items(m)["Deputies"]["candidates"]}
    m = ok(a.post(f"{url}/election", json={"ballots": 3, "votes": {
        ids["Ann Adult"]: 3, ids["Ben Bauer"]: 1, ids["Cem Cetin"]: 1, ids["Dora Neu"]: 0}}))
    assert items(m)["Deputies"]["outcome"] == "tie"
    between = [{"member_id": club.ben}, {"member_id": club.cem}]
    assert code(a.post(f"{url}/candidates", json={"candidates": between})) == "asm_item_voted"
    m = ok(a.post(f"{url}/candidates", json={"candidates": between, "new_round": True}))
    item = items(m)["Deputies"]
    assert item["outcome"] == "" and [c["name"] for c in item["candidates"]] == ["Ann Adult", "Ben Bauer", "Cem Cetin"]
    first = item["rounds"][0]
    assert (first["present_votes"], first["ballots"], first["outcome"]) == (3, 3, "tie")
    ids = {c["name"]: str(c["id"]) for c in item["candidates"]}
    m = ok(a.post(f"{url}/election", json={"ballots": 3, "votes": {ids["Ben Bauer"]: 2, ids["Cem Cetin"]: 1}}))
    assert [c["name"] for c in items(m)["Deputies"]["candidates"] if c["elected"]] == ["Ann Adult", "Ben Bauer"]
    text = " ".join(pdf_text(a.get(f"{API}/assembly/meetings/{mid}/minutes.pdf").content).split())
    assert "Dora Neu: 0" in text and "Valid ballots 3" in text and text.count("Dora Neu") == 1


def test_who_is_elected_does_not_stand_in_a_further_ballot(club):
    """Two seats, one filled: the further ballot is for the other seat only. The first one's old votes neither count
    against the others (majority of the votes cast) nor have to be typed again, and nothing takes the seat away."""
    a = club.a
    mid = club.meeting(day=today())["id"]
    m = club.item(mid, "Deputies", kind="election", office_id=club.deputy["id"], seats=2, majority="two_thirds")
    el = items(m)["Deputies"]["id"]
    ok(a.post(f"{API}/assembly/meetings/{mid}/open"))
    present(club, mid, club.ann, club.ben, club.cem)
    url = f"{API}/assembly/items/{el}"

    def cands(got):
        return {c["name"]: c for c in items(got)["Deputies"]["candidates"]}

    m = ok(a.post(f"{url}/candidates", json={"candidates": [{"member_id": x} for x in (club.ann, club.ben,
                                                                                       club.cem)]}))
    ids = {k: str(c["id"]) for k, c in cands(m).items()}
    # Ann reaches two thirds, one seat stays open
    m = ok(a.post(f"{url}/election", json={"ballots": 3, "votes": {ids["Ann Adult"]: 3, ids["Ben Bauer"]: 1,
                                                                  ids["Cem Cetin"]: 1}}))
    ok(a.post(f"{API}/assembly/candidates/{ids['Ann Adult']}/accept", json={"accepted": True}))
    # votes for her in the further ballot are refused (and nothing is changed by the try)
    again = {"new_round": True, "votes": {ids["Ann Adult"]: 3, ids["Ben Bauer"]: 2, ids["Cem Cetin"]: 1}}
    assert code(a.post(f"{url}/election", json=again)) == "asm_elected_stays"
    # one vote per ballot for the seat left: 2 of 3 are two thirds (with Ann's 3 votes it would be 2 of 6); 3 seats'
    # worth of votes are more than the 3 present may give
    del again["votes"][ids["Ann Adult"]]
    assert code(a.post(f"{url}/election", json={**again, "votes": {ids["Ben Bauer"]: 3, ids["Cem Cetin"]: 1}})) \
        == "asm_more_votes"
    m = ok(a.post(f"{url}/election", json=again))
    now = cands(m)
    assert items(m)["Deputies"]["outcome"] == "elected"
    assert (now["Ann Adult"]["votes"], now["Ann Adult"]["elected_in"], now["Ann Adult"]["accepted"]) == (3, 1, True)
    assert now["Ben Bauer"]["elected"] and now["Ben Bauer"]["elected_in"] is None and not now["Cem Cetin"]["elected"]
    # taken back: the running ballot only; the seats behind it stay as they are
    m = ok(a.post(f"{url}/election", json={"clear": True}))
    assert [k for k, c in cands(m).items() if c["elected"]] == ["Ann Adult"] and cands(m)["Ann Adult"]["votes"] == 3
    fewer = {"id": el, "meeting_id": mid, "title": "Deputies", "kind": "election", "office_id": club.deputy["id"],
             "seats": 1, "majority": "two_thirds"}
    assert code(a.post(f"{API}/assembly/items", json=fewer)) == "asm_item_voted"
    # nobody in the further ballot: the seat stays open, Ann is applied
    m = ok(a.post(f"{url}/election", json={"votes": {ids["Ben Bauer"]: 1, ids["Cem Cetin"]: 1}, "abstain": 1}))
    assert items(m)["Deputies"]["outcome"] == "none"
    assert ok(a.post(f"{url}/apply", json={}))["new_terms"] == ["Ann Adult"]
    text = " ".join(pdf_text(a.get(f"{API}/assembly/meetings/{mid}/minutes.pdf").content).split())
    assert "elected, accepted (in ballot 1)" in text


def test_final_b1_b2_an_open_further_ballot_and_a_term_made_again(club):
    """A further ballot is open: the minutes and the terms know whom the earlier one elected. A term removed and made
    again brings nobody back whose own term has ended since."""
    a = club.a
    mid = club.meeting(day=today())["id"]
    m = club.item(mid, "Deputies", kind="election", office_id=club.deputy["id"], seats=2)
    el = items(m)["Deputies"]["id"]
    url = f"{API}/assembly/items/{el}"
    ok(a.post(f"{API}/assembly/meetings/{mid}/open"))
    present(club, mid, club.ann, club.ben, club.cem)
    m = ok(a.post(f"{url}/candidates", json={"candidates": [{"member_id": x} for x in (club.ann, club.ben,
                                                                                       club.cem)]}))
    ids = {c["name"]: str(c["id"]) for c in items(m)["Deputies"]["candidates"]}
    assert code(a.post(f"{url}/apply", json={})) == "asm_nobody_elected"
    ok(a.post(f"{url}/election", json={"votes": {ids["Ann Adult"]: 3, ids["Ben Bauer"]: 1, ids["Cem Cetin"]: 1}}))
    ok(a.post(f"{API}/assembly/candidates/{ids['Ann Adult']}/accept", json={"accepted": True}))
    m = ok(a.post(f"{url}/candidates", json={"new_round": True, "candidates": [{"member_id": club.ben},
                                                                             {"member_id": club.cem}]}))
    assert items(m)["Deputies"]["voted_at"] is None
    text = " ".join(pdf_text(a.get(f"{API}/assembly/meetings/{mid}/minutes.pdf").content).split())
    assert "elected, accepted (in ballot 1)" in text and text.count("Ben Bauer") == 2  # present, earlier ballot
    assert ok(a.post(f"{url}/apply", json={}))["new_terms"] == ["Ann Adult"]
    # Ben gets the other seat, both are applied
    ids = {c["name"]: str(c["id"]) for c in items(m)["Deputies"]["candidates"]}
    ok(a.post(f"{url}/election", json={"votes": {ids["Ben Bauer"]: 2, ids["Cem Cetin"]: 1}}))
    ok(a.post(f"{API}/assembly/candidates/{ids['Ben Bauer']}/accept", json={"accepted": True}))
    assert len(ok(a.post(f"{url}/apply", json={"confirm": True}))["new_terms"]) == 2
    terms = {t["name"]: t["id"] for t in ok(a.get(f"{API}/assembly/terms"))["items"]}
    ok(a.post(f"{API}/assembly/terms/{terms['Ann Adult']}/end", json={"ended_on": iso(today())}))
    ok(a.post(f"{API}/assembly/terms", json={"office_id": club.deputy["id"], "member_id": club.cem,
                                             "start_on": iso(today())}))  # took Ann's seat
    ok(a.delete(f"{API}/assembly/terms/{terms['Ben Bauer']}"))
    again = ok(a.post(f"{url}/apply", json={}))
    assert again["new_terms"] == ["Ben Bauer"] and again["must_end"] == 0  # Ann's seat is Cem's, not Ann's


def test_the_same_name_with_an_umlaut_is_one_body_and_one_office(club):
    """SQLite's lower() leaves "Ö" as it is, so the check missed it and the table's own rule answered with a 500."""
    a = club.a
    body = {"name": "Öffentlichkeit", "kind": "committee"}
    ok(a.post(f"{API}/assembly/bodies", json=body))
    assert code(a.post(f"{API}/assembly/bodies", json=body)) == "asm_body_exists"
    assert code(a.post(f"{API}/assembly/bodies", json={**body, "name": "öffentlichkeit"})) == "asm_body_exists"
    office = {"body_id": club.board["id"], "name": "Ältestenrat"}
    ok(a.post(f"{API}/assembly/offices", json=office))
    assert code(a.post(f"{API}/assembly/offices", json={**office, "name": "ältestenrat"})) == "asm_office_exists"


def test_19_a_moved_meeting_says_so(club, monkeypatch):
    a = club.a
    club.mail_on()
    m = club.meeting()
    mid, old = m["id"], date.fromisoformat(m["day"])
    ok(a.post(f"{API}/assembly/meetings/{mid}/invite", json={}))
    mails()
    pages_of(a.get(f"{API}/assembly/meetings/{mid}/letters"))
    new = {**_meeting_in(m), "day": iso(old + timedelta(days=7)), "reinvite": True}
    m = ok(a.post(f"{API}/assembly/meetings", json=new))
    assert (m["status"], m["invited_on"], sum(m["invitations"].values())) == ("planned", None, 0)
    from app.assembly.meetings import withdrawn

    rows = ok(a.get(f"{API}/assembly/meetings/{mid}/invitations"))["items"]
    assert len(rows) == 3 and {r["replaced_day"] for r in rows} == {iso(old)}  # the record of who was invited stays
    with db.session() as s:
        assert withdrawn(s, next(r["id"] for r in rows if r["channel"] == "email")) == "asm_moved"
    FakeSmtp.sent = []
    out = ok(a.post(f"{API}/assembly/meetings/{mid}/invite", json={}))
    assert (out["emails"], out["letters"], out["failed"]) == (2, 1, 0)
    from app.dates import shown

    said = f"replaces the one for {shown(iso(old), 'en')}"
    ann = mails()["ann@example.org"]
    assert said in text_of(ann) and said in attached_pdf(ann)
    assert said in " ".join(pages_of(a.get(f"{API}/assembly/meetings/{mid}/letters"))[0].split())


def test_19_those_invited_are_told_of_a_cancellation(club):
    a = club.a
    club.mail_on()
    ok(a.post(f"{API}/assembly/bodies", json=body_in(club.general, minors="guardians_vote")))
    mid = club.meeting()["id"]
    url = f"{API}/assembly/meetings/{mid}"
    ok(a.post(f"{url}/invite", json={}))
    mails()
    pages_of(a.get(f"{url}/letters"))
    assert code(a.post(f"{url}/tell")) == "asm_not_cancelled"
    assert code(a.get(f"{url}/letters", params={"cancelled": True})) == "asm_not_cancelled"
    m = ok(a.post(f"{url}/cancel", json={"reason": "Burst pipe in the hall"}))
    assert m["to_tell"] == {"email": 3, "post": 1} and m["told_at"] is None
    FakeSmtp.sent = []
    out = ok(a.post(f"{url}/tell"))
    assert out["emails"] == 3 and out["meeting"]["told_at"]
    got = mails()
    assert set(got) == {"ann@example.org", "cem@example.org", "gina@example.org"}
    assert "Burst pipe" in text_of(got["ann@example.org"]) and "Kai Kind" in text_of(got["gina@example.org"])
    assert "findet nicht statt" in text_of(got["cem@example.org"]) and "abgesagt" in got["cem@example.org"]["Subject"]
    assert code(a.post(f"{url}/tell")) == "asm_told"
    letters = pages_of(a.get(f"{url}/letters", params={"cancelled": True}))
    assert len(letters) == 1 and "Ben Bauer" in letters[0] and "Burst pipe" in letters[0]


def test_20_letters_without_an_address_and_reasons_of_refused_files(club):
    a = club.a
    ok(a.post(f"{API}/assembly/bodies", json=body_in(club.general, invite_forms=["email", "post"])))
    mid = club.meeting()["id"]
    p = ok(a.get(f"{API}/assembly/meetings/{mid}/invite"))
    assert (p["letters"], p["letters_without_address"]) == (1, 1)
    ok(a.patch(f"{API}/members/{club.ben}", json={"street": "Ring 1", "postcode": "1010", "city": "Wien",
                                                   "country": "AT"}))
    assert ok(a.get(f"{API}/assembly/meetings/{mid}/invite"))["letters_without_address"] == 0
    ok(a.post(f"{API}/assembly/meetings/{mid}/invite", json={}))  # no mail server: letters for all
    letters = pages_of(a.get(f"{API}/assembly/meetings/{mid}/letters"))
    assert any("1010 Wien\nAUSTRIA" in x for x in letters)
    heic = b"\x00\x00\x00\x18ftypheic" + b"\x00" * 40
    r = a.post(f"{API}/assembly/attachments", json={"meeting_id": mid, "file": data_url(heic), "name": "x.heic"})
    assert code(r) == "file_heic" and "HEIC" in r.text


def test_21_invite_again_reaches_those_whose_mail_failed(club, monkeypatch):
    a = club.a
    club.mail_on()
    ok(a.post(f"{API}/assembly/bodies", json=body_in(club.general, minors="guardians_vote")))
    real = FakeSmtp.send_message

    def refuse(self, msg):
        address = msg["To"].addresses[0].addr_spec
        if address in ("ann@example.org", "cem@example.org"):
            raise smtplib.SMTPRecipientsRefused({address: (550, b"unknown user")})
        real(self, msg)

    monkeypatch.setattr(FakeSmtp, "send_message", refuse)
    mid = club.meeting()["id"]
    url = f"{API}/assembly/meetings/{mid}"
    ok(a.post(f"{url}/invite", json={}))
    assert set(mails()) == {"gina@example.org"}
    ok(a.patch(f"{API}/members/{club.cem}", json={"email": "cem@new.example.org"}))
    # the guardian invited is gone, another takes over
    ok(a.patch(f"{API}/members/{club.kid}", json={"contacts": [
        {"kind": "guardian", "name": "Gerd Kind", "email": "gerd@example.org"}]}))
    out = ok(a.post(f"{url}/invite", json={"again": True}))
    assert (out["emails"], out["letters"], out["failed"]) == (2, 1, 2)  # Cem's new address and Gerd; Ann by letter
    assert set(mails()) == {"gina@example.org", "cem@new.example.org", "gerd@example.org"}
    assert any("Ann Adult" in x for x in pages_of(a.get(f"{url}/letters")))
    rows = {r["name"]: (r["channel"], r["status"]) for r in ok(a.get(f"{url}/invitations"))["items"]}
    assert rows["Cem Cetin"] == ("email", "sent") and rows["Ann Adult"] == ("post", "printed")


def test_23_refusals_no_test_covered(club):
    a = club.a
    mid, _ = opened(club, club.ann)
    url = f"{API}/assembly/meetings/{mid}/checkin"
    ok(a.post(url, json={"member_id": club.cem, "state": "proxy", "holder_member_id": club.ann}))
    assert code(a.post(url, json={"member_id": club.ann, "state": "absent"})) == "asm_carries_proxies"
    present(club, mid, club.ben)
    assert code(a.post(url, json={"member_id": club.ann, "state": "proxy", "holder_member_id": club.ben})) \
        == "asm_carries_proxies"
    past = club.meeting(day=today() - timedelta(days=1))["id"]
    assert code(a.post(f"{API}/assembly/meetings/{past}/invite", json={"late_ok": True})) == "asm_meeting_past"


def test_28_the_list_loads_the_settings_once(club, monkeypatch):
    for n in range(5):
        club.meeting(title=f"Meeting {n}")
    calls, real = [], core.load_settings
    monkeypatch.setattr(core, "load_settings", lambda s: calls.append(1) or real(s))
    assert len(ok(club.a.get(f"{API}/assembly/meetings"))["items"]) == 5
    assert len(calls) == 1


def test_29_a_term_that_never_began_leaves_no_history(club):
    a = club.a
    _, el = elected(club, club.ann)
    ok(a.post(f"{API}/assembly/items/{el}/apply", json={"confirm": True,
                                                         "start_on": iso(today() + timedelta(days=30))}))
    ok(a.patch(f"{API}/members/{club.ann}", json={"left_on": iso(today() - timedelta(days=1))}))
    ok(a.post(f"{API}/members/{club.ann}/archive"))
    assert ok(a.get(f"{API}/assembly/terms"))["items"] == []
    with db.session() as s:
        assert s.get(AsmItem, el).applied_at is None


def test_30_holidays_of_the_state_count_every_year(club):
    corpus_christi = date(2027, 5, 27)
    for state, free in (("NW", True), ("BE", False), ("", False)):
        assert rules.is_workday(corpus_christi, set(), True, state) is not free, state
        assert rules.latest_invite_day(corpus_christi + timedelta(days=15), 14, state=state) \
            == corpus_christi - timedelta(days=1 if free else 0)
    assert date(2026, 11, 18) in rules.holidays_state(2026, "SN") and date(2028, 11, 22) in rules.holidays_state(
        2028, "SN")  # the Day of Repentance
    a = club.a
    assert ok(a.patch(f"{API}/assembly/settings", json={"state": "NW"}))["state"] == "NW"
    assert a.patch(f"{API}/assembly/settings", json={"state": "XX"}).status_code == 422
    # the setting reaches the meeting's latest day
    ok(a.post(f"{API}/assembly/bodies", json=body_in(club.general, invite_forms=["email"])))
    m = club.meeting(day=corpus_christi + timedelta(days=15))
    assert m["latest_invite_day"] == "2027-05-26"


def test_32_a_guest_leaves_without_a_name(club):
    a = club.a
    mid, _ = opened(club)
    url = f"{API}/assembly/meetings/{mid}/guests"
    assert code(a.post(url, json={})) == "asm_guest_name"
    guest = ok(a.post(url, json={"name": "Press"}))["guests"][0]["attendee_id"]
    assert ok(a.post(url, json={"attendee_id": guest, "left": True}))["guests"][0]["left"] is True
    assert ok(a.post(url, json={"attendee_id": guest, "remove": True}))["guests"] == []


@pytest.mark.parametrize("lang", ["en", "de"])
def test_24_25_wording_of_letters_and_minutes(club, lang):
    a = club.a
    ok(a.patch(f"{API}/members/{club.ben}", json={"language": lang}))
    ok(a.post(f"{API}/assembly/bodies", json=body_in(club.general, invite_forms=["post"])))
    mid = club.meeting()["id"]
    item = items(club.item(mid, "Budget", kind="resolution"))["Budget"]["id"]
    ok(a.post(f"{API}/assembly/meetings/{mid}/invite", json={}))
    page = next(" ".join(p.split()) for p in pages_of(a.get(f"{API}/assembly/meetings/{mid}/letters"))
                if "Ben Bauer" in p)
    for part in (("Hello Ben Bauer", "Kind regards") if lang == "en" else ("Guten Tag Ben Bauer", "Grüße")):
        assert part in page, part
    ok(a.post(f"{API}/assembly/meetings/{mid}/open"))
    present(club, mid, club.ann, club.ben)
    ok(a.post(f"{API}/assembly/items/{item}/vote", json={"yes": 2}))
    text = pdf_text(a.get(f"{API}/assembly/meetings/{mid}/minutes.pdf", headers={"Accept-Language": lang}).content)
    labels = ("Counts", "Outcome") if lang == "en" else ("Stimmen", "Ergebnis")
    votes = text.split("Budget")[-1]
    assert votes.count(labels[1]) == 1 and labels[0] in votes


def test_forgetting_a_member_and_files_still_works(club):
    """The columns added with the review do not stand in the way of deletion for good."""
    a = club.a
    mid, _ = opened(club, club.ann)
    ok(a.patch(f"{API}/members/{club.ann}", json={"left_on": iso(today() - timedelta(days=1))}))
    ok(a.post(f"{API}/members/{club.ann}/archive"))
    ok(delete_member(a, club.ann))
    ck = ok(a.get(f"{API}/assembly/meetings/{mid}/checkin"))
    assert [(o["name"], o["member_id"]) for o in ck["others"]] == [("Ann Adult", None)]
    with db.session() as s:
        assert s.scalars(select(StoredFile)).first() is None
