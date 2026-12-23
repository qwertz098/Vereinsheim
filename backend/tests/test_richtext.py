"""Messages as Markdown: what an e-mail, its text part and WhatsApp get, and the files that go along."""

import base64
import io
import random
import re

import pytest
from PIL import Image
from sqlalchemy import select

from app import db, filestore, messages, pdfs, richtext, worker
from app.models import Message, StoredFile
from tests.test_messages import FakeSmtp, club, compose, fakes, setup_mail  # noqa: F401 (fakes: a fixture)


def pdf() -> bytes:
    from pypdf import PdfWriter

    out = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(100, 100)
    writer.write(out)
    return out.getvalue()


def png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (30, 20), (200, 30, 30)).save(out, "PNG")
    return out.getvalue()


def data_url(raw: bytes, kind: str) -> str:
    return f"data:{kind};base64,{base64.b64encode(raw).decode()}"


def text_of(source: str, style="plain") -> str:
    return richtext.text(source, style)


def test_plain_typing_stays_as_it_was():
    for typed in ("Training fällt aus.\nBis Donnerstag!", "Hallo,\n\n5 * 3 = 15, a_b_c und 2 < 3 & 4 > 1\n\nGruß"):
        assert text_of(typed) == typed and text_of(typed, "whatsapp") == typed


def test_marks_as_text_and_for_whatsapp():
    source = "# Fest\n\n**Samstag** und *Sonntag*\n\n- Kuchen\n- Salat\n  1. Nudel\n  2. Kartoffel\n\n" \
             "[Anmelden](https://x.example/a) ![Plan](picture:1)\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\nEnde"
    assert text_of(source) == ("Fest\n\nSamstag und Sonntag\n\n- Kuchen\n- Salat\n  1. Nudel\n  2. Kartoffel\n\n"
                               "Anmelden (https://x.example/a) [Plan]\n\nA | B\n1 | 2\n\nEnde")
    assert text_of(source, "whatsapp").startswith("*Fest*\n\n*Samstag* und _Sonntag_\n\n- Kuchen")


def test_html_is_safe_and_loads_nothing():
    out = richtext.html('<script>x</script> [a](javascript:alert(1)) [b](/admin) ![c](https://evil.example/x.png) '
                        '![d](picture:7) https://x.example/a?b=1&c="2".', {1: "cid:1"}.get)
    assert "<script" not in out and "javascript:" not in out.replace("[a](javascript:", "") and "<img" not in out
    assert "/admin" not in out and 'href="https://x.example/a?b=1&amp;c="' in out  # ends before the quote


def test_what_somebody_typed_never_becomes_formatting():
    """Names, amounts and values put into a Markdown text come out as typed, in every shape."""
    def level(x: str) -> str:
        return re.sub(r"\n{2,}", "\n\n", "\n".join(re.sub(" +", " ", line).strip() for line in x.split("\n"))).strip()

    rnd = random.Random(1)  # noqa: S311 - test data
    marks = "ab1. )-+=#*_~`[]()<>&!|\\:/\n  äß;0x{}'\"^$"
    for _ in range(4000):
        typed = "".join(rnd.choice(marks) for _ in range(rnd.randint(1, 14)))
        made = richtext.escape_marks(typed)
        assert level(text_of(made)) == level(typed), typed
        assert not re.search(r"<(?!/?p>|br ?/?>)", richtext.html(made)), typed
        assert isinstance(richtext.paper(made), str), typed
    joined = richtext.join(["Hello *Ann*,", richtext.Markdown("**now** ![P](picture:4)", {4: ("image/png", b"x")})])
    assert joined == "Hello \\*Ann\\*,\n\n**now** ![P](picture:4)" and joined.pictures == {4: ("image/png", b"x")}


def test_an_open_fence_or_a_reference_swallows_nothing():
    assert text_of("```\nsoon\n\n[1]: https://x.example\n\nEnd") == "```\nsoon\n\n[1]: https://x.example\n\nEnd"


def printed(source: str, pictures=None) -> tuple[list[str], bytes]:
    """The lines of a PDF with this text, and the file."""
    text = richtext.paper(richtext.Markdown(source, pictures))
    doc = pdfs.Document("Title", "Club", sections=[pdfs.Section("Part", [("", text), ("After", "it")])])
    made = pdfs.render(doc)
    return [line for _, line in made.lines], made.data


def test_a_formatted_text_on_paper():
    from pypdf import PdfReader

    source = ("## Budget\n\nWe spend **more** and *less*.\nSee [the plan](https://x.example/plan) or "
              "https://y.example.\n\n1. first\n2. second\n   - deep\n\n| Item | Costs |\n|---|---|\n| Balls | "
              + "very " * 60 + "much |\n\n![Hall](picture:3) ![Gone](picture:4)\n\n> quoted\n\n---\n\nEnd")
    lines, data = printed(source, {3: ("image/png", png())})
    text = "\n".join(lines)
    assert "#" not in text and "**" not in text and "|" not in text and "picture:" not in text
    for line in ("Budget", "We spend more and less.", "See the plan (https://x.example/plan) or https://y.example.",
                 "first", "deep", "Item", "Balls", "quoted", "End", "it"):
        assert line in lines, line
    page = PdfReader(io.BytesIO(data)).pages[0]
    links = {a.get_object()["/A"]["/URI"] for a in page["/Annots"]}
    assert links == {"https://x.example/plan", "https://y.example"} and len(page.images) == 1
    assert richtext.paper("Typed\nas ever.\n\nNext") == "Typed\nas ever.\n\nNext"  # nothing formatted: as before


def test_long_tables_and_words_stay_on_the_paper():
    from pypdf import PdfReader

    rows = "".join(f"| {n} | {'x' * 200} | [l](https://x.example/{'y' * 150}) |\n" for n in range(40))
    lines, data = printed(f"| No | Word | Link |\n|---|---|---|\n{rows}\n{'w' * 500}\n\n**bold**")
    pages = PdfReader(io.BytesIO(data)).pages
    assert len(pages) > 2 and lines.count("Word") >= len(pages) - 1  # the head again on every page of the table
    assert sum(line.count("w") for line in lines if set(line) == {"w"}) == 500
    # one row longer than a page runs on
    lines, _ = printed(f"| A |\n|---|\n| {'word ' * 3000} |")
    assert sum(line.split().count("word") for line in lines) == 3000


def send(admin, body: str, files: list[dict], **kw):
    c = club(admin)
    setup_mail(admin)
    return admin.post("/api/v1/messages", json={**compose("group", [c["u12"]["id"]], **kw), "body": body,
                                                "files": files})


PLAN = {"number": 1, "file": data_url(png(), "image/png"), "name": "plan.png"}
FORM = {"number": 2, "file": data_url(pdf(), "application/pdf"), "name": "Anmeldung.pdf"}


def test_pictures_travel_inside_and_files_are_attached(admin):
    other = {**PLAN, "number": 3, "name": "halle.png"}
    r = send(admin, "**Sommerfest**\n\n![Lageplan](picture:1)", [PLAN, FORM, other])
    assert r.status_code == 200, r.text
    sent = r.json()
    assert [(f["name"], f["in_text"]) for f in sent["files"]] == [("plan.jpg", True), ("Anmeldung.pdf", False),
                                                                  ("halle.jpg", False)]
    assert worker.wait(10)
    mail = FakeSmtp.sent[0]
    plain, page = (mail.get_body((kind,)).get_content() for kind in ("plain", "html"))
    assert plain.startswith("Sommerfest\n\n[Lageplan]") and "**" not in plain
    assert "<strong>Sommerfest</strong>" in page and 'src="cid:picture1@vereinsheim"' in page
    assert "http" not in page.split("<body>")[0] and page.count("src=") == 1  # nothing is loaded from elsewhere
    inside = [p for p in mail.walk() if p["Content-ID"]]
    assert [p["Content-ID"] for p in inside] == ["<picture1@vereinsheim>"]
    assert inside[0].get_content().startswith(b"\xff\xd8")  # made anew
    assert [p.get_filename() for p in mail.iter_attachments()] == ["Anmeldung.pdf", "halle.jpg"]
    # the footer says why, in both parts
    assert "reply to this e-mail" in plain and "reply to this e-mail" in page
    assert mail.get_content_type() == "multipart/mixed"
    # and the log shows it as it went out
    detail = admin.get(f"/api/v1/messages/{sent['id']}").json()
    src = f"/api/v1/messages/{sent['id']}/files/{detail['files'][0]['id']}"
    assert f'src="{src}"' in detail["body_html"]
    assert admin.get(src).headers["content-type"] == "image/jpeg"
    assert admin.get(f"/api/v1/messages/{sent['id'] + 1}/files/{detail['files'][0]['id']}").status_code == 404


def test_files_are_checked(admin, monkeypatch):
    c = club(admin)
    setup_mail(admin)

    def code(files, **kw):
        return admin.post("/api/v1/messages", json={**compose("group", [c["u12"]["id"]], **kw), "files": files}).json()[
            "code"]

    assert code([PLAN, {**FORM, "number": 1}]) == "message_file_numbers"
    assert code([{**PLAN, "file": data_url(b"<html>", "image/png")}]) != ""
    assert code([PLAN], route="whatsapp") == "message_files_need_email"
    monkeypatch.setattr(messages, "FILES_LIMIT", 100)
    assert code([PLAN]) == "message_files_too_large"
    with db.session() as s:
        assert s.scalars(select(StoredFile)).all() == [] and s.scalars(select(Message)).all() == []
    assert not [f for f in filestore.store().root.rglob("*") if f.is_file()]  # a refused one leaves nothing


@pytest.mark.parametrize("way", ["deleted", "retention"])
def test_files_go_with_the_message(admin, way):
    sent = send(admin, "Text", [PLAN]).json()
    assert worker.wait(10)
    if way == "deleted":
        assert admin.delete(f"/api/v1/messages/{sent['id']}").status_code == 200
    else:
        with db.session(write=True) as s:
            s.get_one(Message, sent["id"]).created_at = "2020-01-01T00:00:00+00:00"
        messages.clear_old_texts()
        assert admin.get(f"/api/v1/messages/{sent['id']}").json()["files"] == []
    with db.session() as s:
        assert s.scalars(select(StoredFile)).all() == []
    assert not [f for f in filestore.store().root.rglob("*") if f.is_file()]


def test_preview_is_for_everyone_signed_in(admin):
    out = admin.post("/api/v1/text/preview", json={"text": "a\nb ![x](picture:4)"}).json()["html"]
    assert "a<br" in out and 'src="picture:4"' in out
    assert "<br" not in admin.post("/api/v1/text/preview", json={"text": "a\nb", "kind": "page"}).json()["html"]
