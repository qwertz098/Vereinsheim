"""Tables of the training plan (module "training"); appended to migration 1 until the first release, like the other
modules' (PLAN.md, checklist before 0.1.0). `models.py` mirrors them (tests/test_basics.py checks both agree).

- `tr_exercise`: the exercise library (Markdown description, default minutes, intensity, equipment, ages, category,
  tags, department, optionally a discipline of competitions, links, a picture made anew by the image helper).
- `tr_template`: a reusable plan (for any group, or for one weekly slot of the attendance plan: `schedule_id`).
- `tr_plan`: the plan of one training session: by its weekly slot and day (`schedule_id`, `day`), by an added session
  of the attendance lists (`session_id`), or free (group, day and times only). The times are copied when it is made, so
  a plan keeps them when its slot goes; the trigger `tr_plan_keeps_record` then moves it to the record of its day, if
  there is one (that stays as a single session), so a held session keeps its plan. The coach's feedback lives on the
  plan; `coach_member_id` is who leads it (`coach_forgotten`: a deleted person). `feedback_link_id`: the participants'
  link (a personal link of kind "feedback", hashed like every link). `shared`: the participants see its parts in the
  members' area (closed again when the session it stood for is deleted: triggers).
- `tr_item`: one part of a plan or template in its phase (warm-up, main part, cool-down …): an exercise or free text,
  planned minutes, done minutes (the coach's feedback), note.
- `tr_cycle`: the season plan of a group: macro cycles and meso cycles inside them, with goals.
- `tr_answer`: anonymous feedback of participants: per plan and device (the device's key hashed with the plan, so
  answers to different sessions cannot be linked), a rating, an optional comment and only the day.
"""

SQL = """
CREATE TABLE tr_exercise (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL UNIQUE COLLATE NOCASE,
    description TEXT NOT NULL DEFAULT '',
    minutes INTEGER CHECK (minutes IS NULL OR minutes BETWEEN 1 AND 600),
    intensity TEXT NOT NULL DEFAULT '' CHECK (intensity IN ('', 'low', 'medium', 'high')),
    equipment TEXT NOT NULL DEFAULT '',
    min_age INTEGER,
    max_age INTEGER,
    category TEXT NOT NULL DEFAULT '',
    tags TEXT NOT NULL DEFAULT '[]',
    links TEXT NOT NULL DEFAULT '[]',
    department_id INTEGER REFERENCES department(id) ON DELETE SET NULL,
    discipline_id INTEGER REFERENCES comp_discipline(id) ON DELETE SET NULL,
    picture_file_id INTEGER REFERENCES stored_file(id) ON DELETE SET NULL,
    active INTEGER NOT NULL DEFAULT 1,
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK (min_age IS NULL OR max_age IS NULL OR min_age <= max_age)
);

CREATE TABLE tr_template (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    note TEXT NOT NULL DEFAULT '',
    schedule_id INTEGER REFERENCES att_schedule(id) ON DELETE SET NULL,
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE tr_plan (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id INTEGER NOT NULL REFERENCES sport_group(id) ON DELETE CASCADE,
    day TEXT NOT NULL,
    schedule_id INTEGER REFERENCES att_schedule(id) ON DELETE SET NULL,
    session_id INTEGER UNIQUE REFERENCES att_session(id) ON DELETE SET NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    coach_member_id INTEGER REFERENCES member(id) ON DELETE SET NULL,
    coach_forgotten INTEGER NOT NULL DEFAULT 0,
    rating INTEGER CHECK (rating IS NULL OR rating BETWEEN 1 AND 5),
    feedback_note TEXT NOT NULL DEFAULT '',
    feedback_worked TEXT NOT NULL DEFAULT '',
    feedback_at TEXT,
    feedback_by TEXT NOT NULL DEFAULT '',
    feedback_link_id INTEGER REFERENCES personal_link(id) ON DELETE SET NULL,
    shared INTEGER NOT NULL DEFAULT 0,
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (schedule_id, day)
);
CREATE INDEX ix_tr_plan_group_day ON tr_plan(group_id, day);
CREATE INDEX ix_tr_plan_coach ON tr_plan(coach_member_id);
CREATE TRIGGER tr_plan_keeps_record BEFORE DELETE ON att_schedule
BEGIN
    UPDATE tr_plan SET schedule_id = NULL,
        session_id = (SELECT r.id FROM att_session r WHERE r.schedule_id = OLD.id AND r.day = tr_plan.day),
        shared = shared AND EXISTS (SELECT 1 FROM att_session r WHERE r.schedule_id = OLD.id AND r.day = tr_plan.day)
    WHERE schedule_id = OLD.id;
END;
CREATE TRIGGER tr_plan_closes_with_session BEFORE DELETE ON att_session
BEGIN
    UPDATE tr_plan SET shared = 0 WHERE session_id = OLD.id AND schedule_id IS NULL;
END;

CREATE TABLE tr_item (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_id INTEGER REFERENCES tr_plan(id) ON DELETE CASCADE,
    template_id INTEGER REFERENCES tr_template(id) ON DELETE CASCADE,
    sort INTEGER NOT NULL DEFAULT 0,
    phase TEXT NOT NULL DEFAULT '',
    exercise_id INTEGER REFERENCES tr_exercise(id) ON DELETE SET NULL,
    title TEXT NOT NULL DEFAULT '',
    minutes INTEGER NOT NULL DEFAULT 0 CHECK (minutes BETWEEN 0 AND 600),
    done_minutes INTEGER CHECK (done_minutes IS NULL OR done_minutes BETWEEN 0 AND 600),
    note TEXT NOT NULL DEFAULT '',
    CHECK ((plan_id IS NULL) <> (template_id IS NULL))
);
CREATE INDEX ix_tr_item_plan ON tr_item(plan_id);
CREATE INDEX ix_tr_item_template ON tr_item(template_id);
CREATE INDEX ix_tr_item_exercise ON tr_item(exercise_id);

CREATE TABLE tr_cycle (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id INTEGER NOT NULL REFERENCES sport_group(id) ON DELETE CASCADE,
    parent_id INTEGER REFERENCES tr_cycle(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('macro', 'meso')),
    name TEXT NOT NULL,
    first_day TEXT NOT NULL,
    last_day TEXT NOT NULL,
    goals TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    CHECK (last_day >= first_day)
);
CREATE INDEX ix_tr_cycle_group ON tr_cycle(group_id);

CREATE TABLE tr_answer (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_id INTEGER NOT NULL REFERENCES tr_plan(id) ON DELETE CASCADE,
    device_hash TEXT NOT NULL,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment TEXT NOT NULL DEFAULT '',
    created_on TEXT NOT NULL,
    UNIQUE (plan_id, device_hash)
);
"""
