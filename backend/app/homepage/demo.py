"""The website of the demo club (`app.demo` calls `demo_seed` once the rest of the club is seeded): a start page, the
club with its board, a page per department, a calendar with three dates, a blog with two posts (one with a photo of
the pitch, one without). Pictures are drawn here and show no people; the layout is "classic". Everything goes through
the usual commands, so the demo shows what a club would see."""

import base64
import io
from datetime import timedelta
from typing import Any

from PIL import Image, ImageDraw
from sqlalchemy import select

from ..commands import Context, run
from ..dates import today
from ..models import Department, Member

TEXTS: dict[str, dict[str, Any]] = {
    "de": {
        "hero": "Sport, Spiel und Schach seit 1902",
        "description": "Der Demo-Sportverein von Vereinsheim: Ballsport, Turnen und Schach in Musterstadt.",
        "home": ("Willkommen", "Wir sind ein kleiner Verein mit großem Herz: **Ballsport**, **Turnen** und **Schach** "
                 "für alle Generationen.\n\nSchau beim Training vorbei, das erste Mal ist immer kostenlos. "
                 "(Demo-Text.)"),
        "club": ("Verein", "Gegründet 1902, heute mit drei Bereichen und einem Vereinsheim am Sportplatz.\n\n"
                 "| Jahr | Ereignis |\n|---|---|\n| 1902 | Gründung als Turnverein |\n"
                 "| 1968 | Neues Vereinsheim |\n| 2026 | Eigene Homepage mit Vereinsheim |"),
        "board": ("Vorstand", "Der Vorstand wird alle zwei Jahre von der Mitgliederversammlung gewählt. Schreib uns "
                  "über die Funktionsadresse des Vorstands. (Demo-Text.)"),
        "calendar": "Kalender", "blog": "Neuigkeiten",
        "imprint": ("Impressum", "Dies ist der Demo-Verein von Vereinsheim, kein echter Verein. (Demo-Text.)"),
        "events": [
            ("Sommerfest am Vereinsheim", 12, "15:00", "22:00", "Am Vereinsheim 1, Musterstadt",
             "Grill, Kuchen und ein Turnier für alle.", None),
            ("Schach-Simultan", 26, "18:00", None, "Clubraum", "Unser Vorsitzender spielt gegen alle.", "chess"),
            ("Kinderturnen offen für alle", 40, None, None, "Halle an der Schulstraße",
             "Ein Tag zum Ausprobieren.", "gym"),
        ],
        "posts": [
            ("Neuer Rasen auf dem Sportplatz", "Der Platz hinter dem Vereinsheim ist fertig.",
             "Nach drei Wochen Arbeit ist der neue Rasen fertig. Danke an alle Helfer!", "ball", True),
            ("Schachturnier: zweiter Platz", "Ein knappes Finale im Kreisturnier.",
             "Im Kreisturnier fehlte am Ende nur ein halber Punkt. Glückwunsch an alle!", "chess", False),
        ],
        "contact": "Vorstand, vorstand@vereinsheimer.example.org",
        "photo": "Der neue Rasen",
    },
    "en": {
        "hero": "Sport, games and chess since 1902",
        "description": "Vereinsheim's demo sports club: ball games, gymnastics and chess in Sampleton.",
        "home": ("Welcome", "We are a small club with a big heart: **ball games**, **gymnastics** and **chess** for "
                 "all ages.\n\nCome along to a training session, the first one is always free. (Demo text.)"),
        "club": ("Club", "Founded in 1902, today with three departments and a clubhouse by the pitch.\n\n"
                 "| Year | Event |\n|---|---|\n| 1902 | Founded as a gymnastics club |\n"
                 "| 1968 | New clubhouse |\n| 2026 | Own website with Vereinsheim |"),
        "board": ("Board", "The members' meeting elects the board every two years. Write to us at the board's "
                  "function address. (Demo text.)"),
        "calendar": "Calendar", "blog": "News",
        "imprint": ("Imprint", "This is Vereinsheim's demo club, not a real club. (Demo text.)"),
        "events": [
            ("Summer party at the clubhouse", 12, "15:00", "22:00", "Clubhouse Lane 1, Sampleton",
             "Barbecue, cakes and a tournament for everyone.", None),
            ("Simultaneous chess", 26, "18:00", None, "Club room", "Our chair plays against everybody.", "chess"),
            ("Kids' gym open day", 40, None, None, "Hall on School Street", "A day to give it a try.", "gym"),
        ],
        "posts": [
            ("New turf on the pitch", "The pitch behind the clubhouse is ready.",
             "After three weeks of work the new turf is ready. Thanks to all helpers!", "ball", True),
            ("Chess tournament: second place", "A close final in the county tournament.",
             "Half a point was all that was missing in the county tournament. Well done, everybody!", "chess",
             False),
        ],
        "contact": "Board, board@sportingchance.example.org",
        "photo": "The new turf",
    },
}


def picture(top: tuple[int, int, int], bottom: tuple[int, int, int]) -> str:
    """A landscape without people (sky over a field), as a data URL."""
    img = Image.new("RGB", (1200, 700), top)
    draw = ImageDraw.Draw(img)
    for y in range(700):
        t = y / 700
        draw.line([(0, y), (1200, y)], fill=tuple(int(a * (1 - t) + b * t) for a, b in zip(top, bottom, strict=True)))
    draw.rectangle([0, 460, 1200, 700], fill=(46, 125, 50))
    for x in range(0, 1200, 120):
        draw.rectangle([x, 460, x + 60, 700], fill=(56, 142, 60))
    draw.ellipse([980, 60, 1080, 160], fill=(255, 236, 179))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def seed(ctx: Context, lang: str) -> None:
    c = TEXTS[lang]
    s = ctx.session
    t = today()
    run(ctx, "club_modules_update", {"homepage": True})
    run(ctx, "homepage_topics_update", {"photos_topic": "photos_website", "contact_topic": "contact_public"})

    def publish(kind: str, item: Any) -> None:
        run(ctx, "homepage_status_set", {"kind": kind, "id": item.id, "status": "published",
                                         "updated_at": item.updated_at})

    hero = run(ctx, "homepage_photo_upload", {"large": picture((144, 202, 249), (227, 242, 253)), "no_people": True,
                                              "caption": c["photo"]})
    run(ctx, "homepage_design_update", {"layout": "classic", "hero_photo_id": hero.id, "hero_text": c["hero"],
                                        "description": c["description"]})
    pages = [run(ctx, "homepage_page_save", {"kind": "home", "title": c["home"][0], "body": c["home"][1]})]
    club = run(ctx, "homepage_page_save", {"title": c["club"][0], "body": c["club"][1]})
    pages += [club, run(ctx, "homepage_page_save", {"title": c["board"][0], "body": c["board"][1],
                                                    "parent_id": club.id})]
    by_department: dict[int, Any] = {}
    for d in s.scalars(select(Department).order_by(Department.sort, Department.id)):
        by_department[d.id] = run(ctx, "homepage_page_save", {"kind": "department", "department_id": d.id,
                                                              "title": d.name, "summary": d.description,
                                                              "body": d.description})
        pages.append(by_department[d.id])
    pages.append(run(ctx, "homepage_page_save", {"kind": "calendar", "title": c["calendar"]}))
    pages.append(run(ctx, "homepage_page_save", {"kind": "blog", "title": c["blog"]}))
    pages.append(run(ctx, "homepage_page_save", {"title": c["imprint"][0], "body": c["imprint"][1],
                                                 "in_menu": False, "in_footer": True}))
    for page in pages:
        publish("page", page)

    keys = {"ball": 0, "gym": 1, "chess": 2}
    ordered = [d.id for d in s.scalars(select(Department).order_by(Department.sort, Department.id))]

    def department(key: str | None) -> int | None:
        return ordered[keys[key]] if key and keys[key] < len(ordered) else None

    chair = s.scalar(select(Member.id).order_by(Member.id).limit(1))
    for title, days, start, end, place, body, dkey in c["events"]:
        run(ctx, "homepage_event_save", {
            "title": title, "start_date": (t + timedelta(days=days)).isoformat(), "start_time": start,
            "end_time": end, "place": place, "body": body, "department_id": department(dkey),
            "contact_text": c["contact"] if dkey is None else "",
            "contact_member_id": chair if dkey == "chess" else None, "publish": True})
    for title, summary, body, dkey, with_photo in c["posts"]:
        post = run(ctx, "homepage_post_save", {"title": title, "summary": summary, "body": body,
                                               "department_id": department(dkey),
                                               "post_date": (t - timedelta(days=5)).isoformat()})
        if with_photo:
            run(ctx, "homepage_photo_upload", {"large": picture((129, 212, 250), (200, 230, 201)),
                                               "post_id": post.id, "no_people": True, "caption": c["photo"]})
        current = run(ctx, "homepage_post_get", {"id": post.id})
        publish("post", current)
    # a coach who writes for the website, with a link, so the lists are not empty (the demo makes no new
    # public links: demoguard.REFUSED)
    coach = s.scalar(select(Member.id).where(Member.id.in_(
        select(Department.contact_member_id).where(Department.id == department("ball")))))
    if coach is not None:
        # the website part of their coach link (the attendance part makes the link itself, if it is on)
        run(ctx, "homepage_coach_set", {"member_id": coach, "department_ids": [department("ball")]})
        if not any(r.link for r in run(ctx, "coach_links", {}).items if r.member_id == coach):
            run(ctx, "coach_link_create", {"member_id": coach})
