"""The training part of the demo club: an exercise library of 15 exercises across the departments, a template for
the kids' gymnastics slot, a season with a macro and a meso cycle for the volleyball group, plans for the past and the
coming week of every group, the coaches' feedback on the past ones and a few anonymous answers of participants."""

from datetime import timedelta
from typing import Any

from sqlalchemy import select

from ..commands import Context, run
from ..dates import today
from ..models import Department, SportGroup

# (key, department key, category, minutes, intensity, min age, max age, tags, equipment)
EXERCISES: list[tuple[str, str | None, str, int, str, int | None, int | None, list[str], str]] = [
    ("jog", None, "warmup", 10, "low", None, None, ["endurance"], ""),
    ("mobility", None, "warmup", 8, "low", None, None, ["mobility"], ""),
    ("stretch", None, "cooldown", 10, "low", None, None, ["mobility"], "mats"),
    ("rondo", "ball", "technique", 15, "medium", 6, None, ["passing", "ball"], "balls, cones"),
    ("dribble", "ball", "technique", 15, "medium", 6, 12, ["ball", "coordination"], "balls, cones"),
    ("smallgame", "ball", "game", 20, "high", 6, None, ["game"], "bibs, small goals"),
    ("shooting", "ball", "technique", 15, "high", 8, None, ["ball", "shooting"], "balls, goal"),
    ("serve", "ball", "technique", 15, "medium", 10, None, ["ball", "serve"], "volleyballs, net"),
    ("dig", "ball", "technique", 15, "medium", 10, None, ["ball", "defence"], "volleyballs"),
    ("rotation", "ball", "tactics", 20, "medium", 12, None, ["game", "team"], "volleyballs, net"),
    ("circuit", "gym", "fitness", 20, "high", 8, None, ["strength", "endurance"], "benches, mats, ropes"),
    ("balance", "gym", "coordination", 15, "low", 4, 10, ["balance", "coordination"], "balance beam, benches"),
    ("roll", "gym", "technique", 15, "medium", 4, 12, ["floor"], "mats"),
    ("chairgym", "gym", "fitness", 20, "low", 50, None, ["strength", "mobility"], "chairs, bands"),
    ("tactics", "chess", "tactics", 30, "low", 7, None, ["puzzles"], "boards, puzzle sheets"),
]

TEXTS = {
    "de": {
        "jog": ("Einlaufen", "Lockeres Laufen in der Runde, alle zwei Minuten **Richtungswechsel**."),
        "mobility": ("Mobilisation", "Arme kreisen, Hüfte kreisen, Ausfallschritte: je 30 Sekunden."),
        "stretch": ("Dehnen und Ausklang", "Große Muskelgruppen je 30 Sekunden, ruhig atmen, kurze Runde: "
                                           "Was war heute gut?"),
        "rondo": ("Rondo 4 gegen 1", "Vier spielen im Quadrat, einer in der Mitte jagt den Ball.\n\n"
                                     "- zwei Kontakte\n- wer den Ball verliert, geht in die Mitte"),
        "dribble": ("Dribbel-Parcours", "Slalom durch Hütchen, mit rechts hin, mit links zurück."),
        "smallgame": ("Spiel 3 gegen 3", "Kleine Tore, kein Torwart, Spielzeit 3 Minuten, dann Wechsel."),
        "shooting": ("Torschuss nach Pass", "Pass von außen, Ballannahme, Schuss aufs Tor."),
        "serve": ("Aufschlag in Zonen", "Zonen auf dem Feld markieren, jede Person zielt nacheinander in "
                                       "jede Zone."),
        "dig": ("Baggern zu zweit", "Zuwerfen und baggern, nach zehn sauberen Bällen wechseln."),
        "rotation": ("Rotation und Läufe", "Aufstellung 5-1, jede Rotation zweimal mit Ansage durchlaufen."),
        "circuit": ("Zirkeltraining", "Sechs Stationen je 40 Sekunden, 20 Sekunden Pause, zwei Runden."),
        "balance": ("Balancier-Landschaft", "Bank, Balken und Seil als Weg; wer sicher ist, trägt einen "
                                           "Sandsack."),
        "roll": ("Rolle vorwärts", "Auf der schiefen Ebene beginnen, Kinn auf die Brust, Hilfe am Nacken."),
        "chairgym": ("Kräftigung am Stuhl", "Aufstehen und Hinsetzen, Bänder ziehen, Fersen heben: je zehnmal."),
        "tactics": ("Taktik-Aufgaben", "Matt in zwei Zügen: jede Person löst fünf Aufgaben, dann gemeinsam "
                                      "besprechen."),
    },
    "en": {
        "jog": ("Warm-up jog", "Easy running in a circle, **change direction** every two minutes."),
        "mobility": ("Mobility", "Arm circles, hip circles, lunges: 30 seconds each."),
        "stretch": ("Stretching and wind-down", "Large muscle groups 30 seconds each, breathe calmly, a short "
                                                "round: what went well today?"),
        "rondo": ("Rondo 4 against 1", "Four play in a square, one in the middle chases the ball.\n\n"
                                       "- two touches\n- who loses the ball goes into the middle"),
        "dribble": ("Dribbling course", "Slalom through cones, right foot there, left foot back."),
        "smallgame": ("3 against 3 game", "Small goals, no keeper, 3 minutes per game, then change."),
        "shooting": ("Shot after a pass", "Pass from the side, first touch, shot at goal."),
        "serve": ("Serving into zones", "Mark zones on the court, everybody aims at each zone in turn."),
        "dig": ("Digging in pairs", "Throw and dig, change after ten clean balls."),
        "rotation": ("Rotation and runs", "5-1 line-up, walk through every rotation twice with calls."),
        "circuit": ("Circuit training", "Six stations of 40 seconds, 20 seconds rest, two rounds."),
        "balance": ("Balancing landscape", "Bench, beam and rope as a path; who is safe carries a sandbag."),
        "roll": ("Forward roll", "Start on the slope, chin on the chest, help at the neck."),
        "chairgym": ("Strength with a chair", "Stand up and sit down, pull bands, raise heels: ten times each."),
        "tactics": ("Tactics puzzles", "Mate in two: everybody solves five puzzles, then talk them through."),
    },
}
# tags and equipment of EXERCISES (written in English there) in the club's language
TERMS = {"de": {
    "endurance": "Ausdauer", "mobility": "Beweglichkeit", "passing": "Passen", "ball": "Ball",
    "coordination": "Koordination", "game": "Spiel", "shooting": "Torschuss", "serve": "Aufschlag",
    "defence": "Abwehr", "team": "Mannschaft", "strength": "Kraft", "balance": "Gleichgewicht", "floor": "Boden",
    "puzzles": "Aufgaben", "mats": "Matten", "balls": "Bälle", "cones": "Hütchen", "bibs": "Leibchen",
    "small goals": "kleine Tore", "goal": "Tor", "volleyballs": "Volleybälle", "net": "Netz", "benches": "Bänke",
    "ropes": "Seile", "balance beam": "Schwebebalken", "chairs": "Stühle", "bands": "Bänder", "boards": "Bretter",
    "puzzle sheets": "Aufgabenblätter"}}
WORDS: dict[str, dict[str, Any]] = {
    "de": {"template": "Kinderturnen Montag", "macro": "Saison 2026/27", "meso": "Aufschlag und Annahme",
           "goals_macro": "Klassenerhalt in der Kreisliga, alle spielen jede Position.",
           "goals_meso": "Sichere Annahme, 70 % der Aufschläge im Feld.", "worked": "Die Spiele zum Schluss",
           "note": "Halle war voll, Gruppe lebhaft.", "comments": ["Hat Spaß gemacht!", "Mehr Spiele bitte",
                                                                    "Das Dehnen war zu lang"]},
    "en": {"template": "Kids' gym Monday", "macro": "Season 2026/27", "meso": "Serve and reception",
           "goals_macro": "Stay up in the district league, everybody plays every position.",
           "goals_meso": "Safe reception, 70 % of serves in.", "worked": "The games at the end",
           "note": "Full hall, lively group.", "comments": ["Great fun!", "More games please",
                                                             "The stretching was too long"]},
}
# per group (football, volleyball, kids' gym, fit over 50, chess): (phase, exercise key, minutes)
PLANS: list[list[tuple[str, str | None, int]]] = [
    [("warmup", "jog", 10), ("main", "dribble", 15), ("main", "rondo", 15), ("cooldown", "smallgame", 20)],
    [("warmup", "mobility", 10), ("main", "dig", 20), ("main", "serve", 25), ("main", "rotation", 45),
     ("cooldown", "stretch", 10)],
    [("warmup", "jog", 10), ("main", "balance", 20), ("main", "roll", 20), ("cooldown", "stretch", 10)],
    [("warmup", "mobility", 10), ("main", "chairgym", 35), ("cooldown", "stretch", 15)],
    [("main", "tactics", 60), ("main", None, 45), ("cooldown", None, 15)],
]


def seed(ctx: Context, lang: str) -> None:
    s = ctx.session
    t = today()
    texts, words = TEXTS.get(lang, TEXTS["en"]), WORDS.get(lang, WORDS["en"])
    run(ctx, "club_modules_update", {"training": True})
    run(ctx, "training_settings_update", {"participant_feedback": True})
    deps = list(s.scalars(select(Department).order_by(Department.sort, Department.id)))
    dep = dict(zip(("ball", "gym", "chess"), (d.id for d in deps), strict=False))
    ids: dict[str, int] = {}
    terms = TERMS.get(lang, {})
    for key, d, category, minutes, intensity, lo, hi, tags, equipment in EXERCISES:
        title, description = texts[key]
        ids[key] = run(ctx, "training_exercise_save", {
            "title": title, "description": description, "minutes": minutes, "intensity": intensity,
            "min_age": lo, "max_age": hi, "category": category, "tags": [terms.get(x, x) for x in tags],
            "equipment": ", ".join(terms.get(x, x) for x in equipment.split(", ")),
            "department_id": dep.get(d) if d else None}).id
    groups = list(s.scalars(select(SportGroup).order_by(SportGroup.sort, SportGroup.id)))
    if len(groups) < 5:
        return
    free = {"de": ("Partien mit Uhr", "Analyse einer Partie"), "en": ("Games with a clock", "Review of a game")}
    extra = free.get(lang, free["en"])

    def items(n: int) -> list[dict[str, object]]:
        out: list[dict[str, object]] = []
        texts_left = list(extra)
        for phase, key, minutes in PLANS[n]:
            out.append({"phase": phase, "exercise_id": ids[key], "minutes": minutes} if key else
                       {"phase": phase, "title": texts_left.pop(0), "minutes": minutes})
        return out

    rows = run(ctx, "training_sessions", {"first": (t - timedelta(days=13)).isoformat(),
                                          "last": (t + timedelta(days=7)).isoformat()}).items
    kids_slot = next((r.schedule_id for r in rows if r.group_id == groups[2].id and r.schedule_id), None)
    if kids_slot is not None:
        run(ctx, "training_template_save", {"name": words["template"], "schedule_id": kids_slot, "items": items(2)})
    volley = groups[1].id
    macro = run(ctx, "training_cycle_save", {
        "group_id": volley, "kind": "macro", "name": words["macro"], "first_day": (t - timedelta(days=90)).isoformat(),
        "last_day": (t + timedelta(days=180)).isoformat(), "goals": words["goals_macro"]})
    run(ctx, "training_cycle_save", {
        "group_id": volley, "kind": "meso", "parent_id": macro.id, "name": words["meso"],
        "first_day": (t - timedelta(days=21)).isoformat(), "last_day": (t + timedelta(days=21)).isoformat(),
        "goals": words["goals_meso"]})
    index = {g.id: n for n, g in enumerate(groups[:5])}
    coaches = {r.member_id: r for r in run(ctx, "coach_links", {}).items}
    lead = {g.id: next((mid for mid, r in coaches.items() if any(x.id == g.id and x.role == "coach"
                                                                 for x in r.groups)), None) for g in groups[:5]}
    feedback_given = 0
    last_volley: int | None = None
    for r in rows:
        if r.cancelled or r.group_id not in index:
            continue
        ref = {"group_id": r.group_id, "day": r.day, "schedule_id": r.schedule_id, "session_id": r.session_id}
        plan = run(ctx, "training_plan_save", {**ref, "items": items(index[r.group_id]),
                                               **({"coach_member_id": lead[r.group_id]} if lead[r.group_id] else {})})
        if r.day > t.isoformat():
            continue
        feedback_given += 1
        done = [{"item_id": plan.items[-1].id, "done_minutes": max(0, plan.items[-1].minutes - 5)}] \
            if feedback_given % 3 == 0 else []
        run(ctx, "training_feedback_save", {"id": plan.id, "rating": 3 + feedback_given % 3,
                                            "worked": words["worked"], "note": words["note"] if feedback_given % 2
                                            else "", "done": done})
        if r.group_id == volley:
            last_volley = plan.id
    if last_volley is not None:  # the newest session: its link is still open the set days
        _answers(ctx, last_volley, words["comments"])


def _answers(ctx: Context, plan_id: int, comments: list[str]) -> None:
    """A few anonymous answers to one session, sent as the participants' page sends them."""
    actor = ctx.actor
    token = run(ctx, "training_feedback_link", {"id": plan_id}).path.split("#")[1]
    for n, (rating, comment) in enumerate(zip((5, 4, 3, 5), [*comments, ""], strict=True)):
        run(ctx, "training_feedback_send", {"token": token, "device": f"demo-device-{n:04d}-{plan_id:06d}",
                                            "rating": rating, "comment": comment})
    ctx.actor = actor
    run(ctx, "training_feedback_link_close", {"id": plan_id})
