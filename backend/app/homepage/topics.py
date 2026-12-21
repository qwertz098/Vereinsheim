"""Which consent topics the website follows (Settings of the module): one for photos on the website, one for being
shown publicly as a contact. The club's topics are keyed from their titles (Consents), so the website does not
guess keys: whoever manages consents (right "members": board, membership) chooses existing topics or creates them
from the shipped templates with one click; the role "Homepage" only sees the state and a warning. Unset or
retired: nobody counts as agreed (no photos with people, no member as public contact), and the overview warns."""

import json
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import consent_templates, consents, modules
from .. import settings as club_settings
from ..commands import CommandError, Context, command
from ..models import ConsentText
from ..schemas import Empty, In, Out

TAG = "homepage"
TEMPLATE_KEYS = {"photos": "photos_website", "contact": "contact_public"}


class Topics(BaseModel):
    photos_topic: str | None = None
    contact_topic: str | None = None


def load(s: Session) -> Topics:
    return club_settings.load(s, "homepage_topics", Topics)


def active(s: Session) -> dict[str, consents.ConsentText]:
    return {t.topic: t for t in consents.current_texts(s)}


def photos_topic(s: Session) -> str | None:
    t = load(s).photos_topic
    return t if t and t in active(s) else None


def contact_topic(s: Session) -> str | None:
    t = load(s).contact_topic
    return t if t and t in active(s) else None


class TopicChoice(Out):
    topic: str
    title: str


class TopicsOut(Out):
    photos_topic: str | None
    contact_topic: str | None
    photos_ok: bool  # set and asked (not retired)
    contact_ok: bool
    choices: list[TopicChoice]  # topics in use, by title


def _out(s: Session, lang: str) -> TopicsOut:
    t = load(s)
    current = active(s)
    return TopicsOut(photos_topic=t.photos_topic, contact_topic=t.contact_topic,
                     photos_ok=bool(t.photos_topic and t.photos_topic in current),
                     contact_ok=bool(t.contact_topic and t.contact_topic in current),
                     choices=[TopicChoice(topic=k, title=consents.wording(v, lang).title) for k, v in current.items()])


@command("homepage_topics", "Which consent topics the website follows: photos on the website, public contact.",
         input=Empty, output=TopicsOut, method="GET", path="/homepage/topics", tag=TAG)
def homepage_topics(ctx: Context, _: Empty) -> TopicsOut:
    modules.require(ctx, "homepage")
    return _out(ctx.session, ctx.lang)


class TopicsUpdate(In):
    photos_topic: str | None = None
    contact_topic: str | None = None


@command("homepage_topics_update", "Choose the consent topics the website follows (null: none). Fields left out "
         "stay. Needs the right to manage consents (members), not only the website's.", input=TopicsUpdate,
         output=TopicsOut, method="PATCH", path="/homepage/topics", tag=TAG, right="members")
def homepage_topics_update(ctx: Context, p: TopicsUpdate) -> TopicsOut:
    modules.require(ctx, "homepage")
    s = ctx.session
    current = active(s)
    changes = p.model_dump(exclude_unset=True)
    for value in changes.values():
        if value is not None and value not in current:
            raise CommandError("hp_unknown_topic", 400)
    club_settings.store(s, "homepage_topics", load(s).model_copy(update=changes))
    return _out(s, ctx.lang)


class FromTemplate(In):
    which: Literal["photos", "contact"]


@command("homepage_topic_from_template", "Publish the shipped consent text for photos on the website or for being "
         "shown as contact (or ask an existing one again) and let the website follow it.", input=FromTemplate,
         output=TopicsOut, method="POST", path="/homepage/topics/from-template", tag=TAG, right="members")
def homepage_topic_from_template(ctx: Context, p: FromTemplate) -> TopicsOut:
    modules.require(ctx, "homepage")
    s = ctx.session
    key = TEMPLATE_KEYS[p.which]
    rows = list(s.scalars(select(ConsentText).where(ConsentText.topic == key)))
    if rows:
        for t in rows:
            t.retired_at = None
    else:
        texts = dict(consent_templates.TEMPLATES)[key]
        content = {lang: {"title": title, "body": body} for lang, (title, body) in texts.items()}
        version = (s.scalar(select(func.max(ConsentText.version)).where(ConsentText.topic == key)) or 0) + 1
        s.add(ConsentText(topic=key, version=version, content=json.dumps(content, ensure_ascii=False)))
    s.flush()
    field = "photos_topic" if p.which == "photos" else "contact_topic"
    club_settings.store(s, "homepage_topics", load(s).model_copy(update={field: key}))
    return _out(s, ctx.lang)


