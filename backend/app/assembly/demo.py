"""The assemblies part of the demo club: the general assembly and the board with its offices and holders, last
spring's general assembly with signed minutes, a resolution and an election that made today's chair, and the coming
general assembly with its agenda, a motion and invitations made."""

from datetime import date, timedelta
from typing import Any

from sqlalchemy import select

from ..commands import CommandError, Context, run
from ..dates import today
from ..members import member_current
from ..models import Member

TEXT: dict[str, dict[str, Any]] = {
    "de": {"general": "Mitgliederversammlung", "board": "Vorstand", "youth": "Jugendversammlung",
           "chair": "1. Vorsitz", "deputy": "2. Vorsitz", "treasurer": "Kassenwart", "secretary": "Schriftführung",
           "warden": "Jugendwart", "auditor": "Kassenprüfung", "past": "Mitgliederversammlung {0}",
           "next": "Mitgliederversammlung {0}", "place": "Vereinsheim, Am Vereinsheim 1",
           "items": ["Begrüßung und Feststellung der Beschlussfähigkeit", "Bericht des Vorstands",
                     "Bericht der Kassenprüfung", "Entlastung des Vorstands", "Wahl des 1. Vorsitzes",
                     "Beitragsordnung: Familienbeitrag", "Verschiedenes"],
           "budget": "Die Beitragsordnung wird um einen Familienbeitrag von 20 € im Halbjahr ergänzt.",
           "motion": "Neue Tore für die Knirpse", "motion_text": "Der Verein schafft zwei Minitore an.",
           "intro": "Der 1. Vorsitz eröffnet um 19:05 Uhr, begrüßt die Anwesenden und stellt fest, dass "
                    "ordnungsgemäß eingeladen wurde.",
           "end": "Schluss der Versammlung um 20:40 Uhr.",
           "report": "Bericht über das Vereinsjahr: neue Gruppe Fit ab 50, Turnfest, Vereinsheim gestrichen.",
           "note": "Getränke gibt es an der Theke."},
    "en": {"general": "General assembly", "board": "Board", "youth": "Youth assembly", "chair": "Chair",
           "deputy": "Deputy chair", "treasurer": "Treasurer", "secretary": "Secretary", "warden": "Youth warden",
           "auditor": "Auditor", "past": "General assembly {0}", "next": "General assembly {0}",
           "place": "Club house, 1 Club Lane",
           "items": ["Welcome and quorum", "Report of the board", "Report of the auditors", "Discharge of the board",
                     "Election of the chair", "Fee rules: family fee", "Any other business"],
           "budget": "The fee rules get a family fee of 20 per half-year.",
           "motion": "New goals for the little kickers", "motion_text": "The club buys two small goals.",
           "intro": "The chair opens at 7:05 pm, welcomes everyone and finds the meeting properly invited.",
           "end": "The meeting closes at 8:40 pm.",
           "report": "The club's year: a new group Fit over 50, the gymnastics festival, the club house painted.",
           "note": "Drinks at the bar."},
}

SIGNATURE = [[[0.08, 0.62], [0.16, 0.3], [0.24, 0.66], [0.32, 0.34], [0.42, 0.58], [0.55, 0.4], [0.7, 0.52],
              [0.9, 0.45]]]


def _adults(ctx: Context) -> list[int]:
    day = today()
    limit = date(day.year - 20, day.month, 1).isoformat()
    return list(ctx.session.scalars(select(Member.id).where(
        member_current(day.isoformat()), Member.archived_on.is_(None), Member.birth_date.is_not(None),
        Member.birth_date <= limit, Member.joined_on <= (day - timedelta(days=400)).isoformat()).order_by(Member.id)))


def seed(ctx: Context, lang: str) -> None:
    n = TEXT.get(lang, TEXT["en"])
    t = today()
    run(ctx, "club_modules_update", {"assembly": True})
    people = _adults(ctx)
    if len(people) < 6:
        return
    general = run(ctx, "assembly_body_save", {
        "name": n["general"], "kind": "general", "min_age": 16, "min_months": 3, "minors": "guardians_invited",
        "proxies": True, "proxy_limit": 2, "quorum_kind": "percent", "quorum_value": 10, "invite_days": 14,
        "invite_forms": ["email", "post", "website"], "motion_days": 7, "sort": 1})
    board = run(ctx, "assembly_body_save", {"name": n["board"], "kind": "board", "voters": "offices",
                                            "quorum_kind": "count", "quorum_value": 3, "invite_days": 7,
                                            "invite_forms": ["email"], "motion_days": 0, "sort": 2})
    run(ctx, "assembly_body_save", {"name": n["youth"], "kind": "youth", "min_age": 10, "max_age": 26,
                                    "invite_days": 14, "invite_forms": ["email", "post"], "sort": 3})

    def office(key: str, kind: str, body: int = board.id, **kw: object) -> int:
        return int(run(ctx, "assembly_office_save", {"body_id": body, "name": n[key], "kind": kind, **kw}).id)

    chair = office("chair", "chair", sort=1)
    deputy = office("deputy", "deputy", sort=2)
    treasurer = office("treasurer", "treasurer", sort=3)
    secretary = office("secretary", "secretary", sort=4)
    warden = office("warden", "youth_warden", sort=5)
    auditor = office("auditor", "auditor", general.id, seats=2, term_years=1, until_successor=False)
    two_years = (t - timedelta(days=700)).isoformat()

    def holder(office_id: int, member_id: int, start: str) -> None:
        run(ctx, "assembly_term_save", {"office_id": office_id, "member_id": member_id, "start_on": start})

    holder(chair, people[0], two_years)  # replaced by the election in spring
    holder(deputy, people[1], two_years)  # ends within the reminder
    holder(treasurer, people[2], (t - timedelta(days=300)).isoformat())
    holder(secretary, people[3], (t - timedelta(days=300)).isoformat())
    holder(warden, people[4], (t - timedelta(days=500)).isoformat())
    holder(auditor, people[5], (t - timedelta(days=250)).isoformat())

    # last spring: held, an election and a resolution, signed minutes
    past_day = t - timedelta(days=250)
    past = run(ctx, "assembly_meeting_save", {"body_id": general.id, "title": n["past"].format(past_day.year),
                                              "day": past_day.isoformat(), "start_time": "19:00",
                                              "end_time": "21:00", "place": n["place"]})
    for i, title in enumerate(n["items"]):
        kind = "election" if i == 4 else "resolution" if i in (3, 5) else "info"
        run(ctx, "assembly_item_save", {"meeting_id": past.id, "title": title, "kind": kind,
                                        **({"office_id": chair} if kind == "election" else {})})
    items = {i.title: i.id for i in run(ctx, "assembly_meeting", {"id": past.id}).items}
    run(ctx, "assembly_meeting_open", {"id": past.id})
    present = people[:10]
    for mid in present:
        try:
            run(ctx, "assembly_checkin", {"id": past.id, "member_id": mid, "state": "present"})
        except CommandError:
            continue  # not entitled on that day (joined later)
    if len(people) > 11:
        try:
            run(ctx, "assembly_checkin", {"id": past.id, "member_id": people[11], "state": "proxy",
                                          "holder_member_id": people[1]})
        except CommandError:
            pass
    run(ctx, "assembly_guest", {"id": past.id, "name": "Presse" if lang == "de" else "Press"})
    votes = run(ctx, "assembly_checkin_list", {"id": past.id}).present_votes
    against = 1 if votes > 2 else 0
    abstain = 1 if votes > 3 else 0
    run(ctx, "assembly_item_vote", {"id": items[n["items"][3]], "yes": votes - abstain, "no": 0,
                                    "abstain": abstain})
    run(ctx, "assembly_item_vote", {"id": items[n["items"][5]], "yes": votes - against - abstain, "no": against,
                                    "abstain": abstain, "resolution": n["budget"]})
    election = items[n["items"][4]]
    run(ctx, "assembly_candidates", {"id": election, "candidates": [{"member_id": people[6]},
                                                                    {"member_id": people[0]}]})
    cands = {c.member_id: c.id for c in next(i for i in run(ctx, "assembly_meeting", {"id": past.id}).items
                                             if i.id == election).candidates}
    loser = min(2, max(votes - 1, 0) // 2)
    run(ctx, "assembly_election_vote", {"id": election, "votes": {str(cands[people[6]]): votes - loser,
                                                                  str(cands[people[0]]): loser}})
    run(ctx, "assembly_candidate_accept", {"id": cands[people[6]], "accepted": True})
    run(ctx, "assembly_election_apply", {"id": election, "confirm": True})
    run(ctx, "assembly_minutes_update", {
        "id": past.id, "intro": n["intro"], "end": n["end"],
        "items": [{"id": items[n["items"][1]], "notes": n["report"]}]})
    run(ctx, "assembly_meeting_close", {"id": past.id})
    chair_member = ctx.session.get(Member, people[6])
    taker_member = ctx.session.get(Member, people[3])
    if chair_member is None or taker_member is None:
        return
    for role, who, sig in (("chair", chair_member, {"strokes": SIGNATURE, "ratio": 3}),
                           ("taker", taker_member, {"typed": f"{taker_member.first_name} {taker_member.last_name}",
                                                    "typed_confirmed": True})):
        run(ctx, "assembly_minutes_sign", {"id": past.id, "role": role,
                                           "name": f"{who.first_name} {who.last_name}", "signature": sig})

    # the coming general assembly: agenda, a motion, invitations made
    next_day = t + timedelta(days=24)
    coming = run(ctx, "assembly_meeting_save", {
        "body_id": general.id, "title": n["next"].format(next_day.year), "day": next_day.isoformat(),
        "start_time": "19:00", "place": n["place"], "invite_note": n["note"]})
    for i, title in enumerate(n["items"]):
        if i == 4:
            run(ctx, "assembly_item_save", {"meeting_id": coming.id, "title": n["deputy"], "kind": "election",
                                            "office_id": deputy})
        elif i != 5:
            run(ctx, "assembly_item_save", {"meeting_id": coming.id, "title": title,
                                            "kind": "resolution" if i == 3 else "info"})
    run(ctx, "assembly_motion_save", {"meeting_id": coming.id, "member_id": people[7], "title": n["motion"],
                                      "text": n["motion_text"], "received_on": (t - timedelta(days=1)).isoformat()})
    try:
        run(ctx, "assembly_invite", {"id": coming.id})
    except CommandError:
        pass  # nobody reachable in a club without members: the meeting stays planned
