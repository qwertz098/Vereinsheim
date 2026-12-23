"""Build the documentation site (MkDocs + Material) for Read the Docs and for the help inside the app.

    python scripts/build_docs.py                      prepare the sources and build into build/docs/site (strict)
    python scripts/build_docs.py --prepare            only prepare the sources (build/docs/src, build/docs/nav.yml)
    python scripts/build_docs.py --site-dir DIR       build into DIR
    python scripts/build_docs.py --in-app DIR         build the help of the app into DIR (served under /help/)

Run it with the interpreter of an environment that has the server's packages (without dev tools) and the
documentation tools: `uv sync --frozen --no-dev --group docs` in backend/. The API reference and the member list
templates come from the server's own code. ci.sh, the Dockerfile, .readthedocs.yaml and the Pages workflow do that.

The guide stays one file per language (docs/guide.md, docs/de/guide.md); this script splits it at its `##` chapters
into pages. Hand-written pages come from docs/ (index, downloads, ops/), the rest is generated:
- guide/<chapter>.md       from the guide, per language
- ops/environment.md       the table of settings from .env.example, put where the page has <!-- ENV_TABLE -->
- api/*.md                 the API reference from the command registry (English only, German falls back)
- files/*                  downloads: AI prompt, setup file schema, member list templates (per language), openapi.json

Nothing generated is committed: build/ is ignored. Only the standard library is used for the parts that do not need
the server.
"""

import argparse
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
BUILD = ROOT / "build" / "docs"
SRC = BUILD / "src"
LANGS = ("en", "de")  # English is the default (conventions, section 1), German the first translation
REPO_URL = "https://github.com/qwertz098/Vereinsheim/blob/main/"
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")


def fenced(lines: list[str]) -> list[tuple[str, bool]]:
    """Each line with whether it is inside a code fence (or is a fence line). A fence closes only with the same
    character, at least as long as the opening (CommonMark), so ```` around ``` stays one block."""
    out: list[tuple[str, bool]] = []
    opening = ""
    for line in lines:
        m = FENCE.match(line)
        if opening:
            out.append((line, True))
            if m and m.group(1)[0] == opening[0] and len(m.group(1)) >= len(opening) \
                    and not line.strip()[len(m.group(1)):].strip():
                opening = ""
        elif m:
            opening = m.group(1)
            out.append((line, True))
        else:
            out.append((line, False))
    return out


def lang_dir(lang: str) -> Path:
    return DOCS if lang == "en" else DOCS / lang


def slug(text: str) -> str:
    """A file name from an English heading: "Fees and SEPA" -> "fees-and-sepa"."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def github_slug(text: str) -> str:
    """The anchor GitHub gives a heading (links inside guide.md are written for GitHub)."""
    text = re.sub(r"[^\w\- ]", "", text.strip().lower())
    return text.replace(" ", "-")


# --- the guide -------------------------------------------------------------------------------------------------------

def split_chapters(text: str) -> tuple[str, list[tuple[str, list[str]]]]:
    """The title, and the chapters as (heading, lines without the heading). Lines in code fences are never headings.
    The intro before the first chapter is dropped except the title: it only links the other language."""
    title = ""
    chapters: list[tuple[str, list[str]]] = []
    for line, in_fence in fenced(text.splitlines()):
        if not in_fence and line.startswith("# ") and not title:
            title = line[2:].strip()
            continue
        if not in_fence and line.startswith("## "):
            chapters.append((line[3:].strip(), []))
            continue
        if chapters:
            chapters[-1][1].append(line)
    return title, chapters


def promote(lines: list[str]) -> list[str]:
    """One heading level up (### -> ##), outside code fences."""
    return [line[1:] if not in_fence and re.match(r"^#{3,6} ", line) else line for line, in_fence in fenced(lines)]


def fix_links(lines: list[str], anchors: dict[str, str], source: str) -> list[str]:
    """Links between chapters of the one file become links between pages, links to ops/ and downloads.md links to those
    pages; links to other files of the repository become links to GitHub. Raises on an anchor that names no heading,
    so a broken link fails the build."""

    def repl(m: re.Match[str]) -> str:
        label, target = m.group(1), m.group(2)
        if re.match(r"^[a-z]+:", target) or target.startswith("/"):
            return m.group(0)
        if target.startswith("#"):
            page = anchors.get(target[1:])
            if page is None:
                raise SystemExit(f"{source}: link to #{target[1:]}, but no heading has that anchor")
            return f"[{label}]({page}.md{target})"
        if target.startswith("ops/") or target.split("#")[0] == "downloads.md":  # pages of this site
            return f"[{label}](../{target})"
        path = (Path(source).parent / target.split("#")[0]).as_posix()
        return f"[{label}]({REPO_URL}{os.path.normpath(path)})"

    return [line if in_fence else re.sub(r"(?<!!)\[([^\]]+)\]\(([^)\s]+)\)", repl, line)
            for line, in_fence in fenced(lines)]


def write_help_home(chapters: list[str]) -> None:
    """In the app the start page is the help (docs/help.md) with the guide's chapters, not the product home page with
    its demo button."""
    for lang in LANGS:
        guide_index = (SRC / lang / "guide" / "index.md").read_text(encoding="utf-8").splitlines()
        listing = [line.replace("](", "](guide/", 1) for line in guide_index if line.startswith("- [")]
        text = (lang_dir(lang) / "help.md").read_text(encoding="utf-8")
        if "<!-- GUIDE_CHAPTERS -->" not in text:
            raise SystemExit(f"{lang_dir(lang) / 'help.md'}: the marker <!-- GUIDE_CHAPTERS --> is missing")
        (SRC / lang / "index.md").write_text(text.replace("<!-- GUIDE_CHAPTERS -->", "\n".join(listing)),
                                             encoding="utf-8")


def write_guide() -> list[str]:
    """Split both guides into guide/<chapter>.md. Chapters are paired by position, named after the English one, so
    the language switch finds the same page. Returns the page names in order."""
    parsed = {lang: split_chapters((lang_dir(lang) / "guide.md").read_text(encoding="utf-8")) for lang in LANGS}
    en_chapters = parsed["en"][1]
    names = [slug(heading) for heading, _ in en_chapters]
    for (heading, _), name in zip(en_chapters, names, strict=True):
        if not name or name == "index":
            raise SystemExit(f"docs/guide.md: the chapter '{heading}' gives no usable page name ({name or 'empty'})")
    if len(set(names)) != len(names):
        raise SystemExit(f"docs/guide.md: two chapters give the same page name: {sorted(names)}")
    if not en_chapters:
        raise SystemExit("docs/guide.md has no chapters (##)")
    for lang, (title, chapters) in parsed.items():
        if len(chapters) != len(en_chapters):
            raise SystemExit(f"docs/{'' if lang == 'en' else lang + '/'}guide.md has {len(chapters)} chapters (##), "
                             f"the English one {len(en_chapters)}: both languages need the same chapters")
        anchors: dict[str, str] = {}
        for name, (heading, lines) in zip(names, chapters, strict=True):
            anchors[github_slug(heading)] = name
            for line in lines:
                if line.startswith("### "):
                    anchors.setdefault(github_slug(line[4:]), name)
        out = SRC / lang / "guide"
        out.mkdir(parents=True, exist_ok=True)
        source = f"docs/{'' if lang == 'en' else lang + '/'}guide.md"
        index = [f"# {title}", ""]
        for name, (heading, lines) in zip(names, chapters, strict=True):
            body = fix_links(promote(lines), anchors, source)
            note = f"<!-- generated from {source} by scripts/build_docs.py; edit the guide, not this file -->"
            # the heading first: MkDocs takes a page's title from a first-line heading
            (out / f"{name}.md").write_text("\n".join([f"# {heading}", note, *body]).rstrip() + "\n",
                                            encoding="utf-8")
            index.append(f"- [{heading}]({name}.md)")
        (out / "index.md").write_text("\n".join(index) + "\n", encoding="utf-8")
    return names


# --- hand-written pages ----------------------------------------------------------------------------------------------

def copy_pages() -> None:
    """index.md, downloads.md, help.md and ops/ of each language. Both languages must have the same pages (German is
    always complete, conventions section 1); the API reference is English only and generated."""
    sets = {}
    for lang in LANGS:
        base = lang_dir(lang)
        found = {n for n in ("index.md", "downloads.md", "help.md") if (base / n).is_file()}
        found |= {p.relative_to(base).as_posix() for p in (base / "ops").rglob("*.md")} if (base / "ops").is_dir() \
            else set()
        sets[lang] = found
    if sets["en"] != sets["de"]:
        raise SystemExit("English and German pages differ: only English " + str(sorted(sets["en"] - sets["de"]))
                         + ", only German " + str(sorted(sets["de"] - sets["en"])))
    for lang in LANGS:
        base = lang_dir(lang)
        for name in ("index.md", "downloads.md"):
            if (base / name).is_file():
                shutil.copy2(base / name, SRC / lang / name)
        if (base / "ops").is_dir():
            shutil.copytree(base / "ops", SRC / lang / "ops", dirs_exist_ok=True)
    assets = SRC / "en" / "assets"
    shutil.copytree(DOCS / "assets", assets)  # styles and screenshots; German pages fall back to them
    shutil.copy2(ROOT / "frontend" / "public" / "favicon.svg", assets / "logo.svg")


# --- settings from .env.example --------------------------------------------------------------------------------------

# A key line: "KEY=value" or "# KEY=value" with no spaces in the value; "# VH_DEV=1 allows …" is prose.
KEY_LINE = re.compile(r"^(#\s?)?([A-Z][A-Z0-9_]+)=(\S*)$")

EnvKey = tuple[str, str, bool]  # key, value, set (not commented out)


def env_entries() -> list[tuple[str, list[tuple[list[EnvKey], str]]]]:
    """Sections of .env.example: (title, [(keys, meaning)]). Keys right after another key share its explanation
    (VH_ADMIN_LOGIN, VH_ADMIN_PASSWORD), each with its own value. A key twice fails the build."""
    sections: list[tuple[str, list[tuple[list[EnvKey], str]]]] = []
    pending: list[str] = []
    seen: set[str] = set()
    for raw in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines():
        line = raw.rstrip()
        head = re.match(r"^# -+ (.+?) -+$", line)
        if head:
            sections.append((head.group(1), []))
            pending = []
            continue
        if not sections:
            continue
        key = KEY_LINE.match(line)
        if key:
            name = key.group(2)
            if name in seen:
                raise SystemExit(f".env.example: {name} is listed twice")
            seen.add(name)
            item = (name, key.group(3), key.group(1) is None)
            entries = sections[-1][1]
            if not pending and entries:
                entries[-1][0].append(item)
            else:
                entries.append(([item], _meaning(pending)))
            pending = []
        elif line.startswith("#"):
            pending.append(line[1:])
        else:
            pending = []
    return sections


def cell(text: str) -> str:
    """Text for a Markdown table cell: no line breaks, pipes escaped."""
    return text.replace("\n", " ").replace("|", "\\|")


def _meaning(lines: list[str]) -> str:
    parts: list[str] = []
    for line in lines:
        if line.startswith("   "):  # an indented command
            parts.append(f"`{line.strip()}`")
        else:
            parts.append(html.escape(line.strip(), quote=False))
    return cell(" ".join(p for p in parts if p))


def env_table(lang: str) -> str:
    head = {"en": "| Setting in .env.example | Meaning |", "de": "| Einstellung in .env.example | Bedeutung |"}[lang]
    off = {"en": "commented out", "de": "auskommentiert"}[lang]
    fill = {"en": "fill in", "de": "ausfüllen"}[lang]
    out = []
    for title, entries in env_entries():
        out += [f"### {title}", "", head, "|---|---|"]
        for keys, text in entries:
            shown = []
            for name, value, is_set in keys:
                note = off if not is_set else (fill if not value else "")
                shown.append(f"`{cell(name + '=' + value)}`" + (f" ({note})" if note else ""))
            out.append(f"| {'<br>'.join(shown)} | {text} |")
        out.append("")
    return "\n".join(out)


def fill_env_tables() -> None:
    for lang in LANGS:
        page = SRC / lang / "ops" / "environment.md"
        if page.is_file():
            text = page.read_text(encoding="utf-8")
            if "<!-- ENV_TABLE -->" not in text:
                raise SystemExit(f"{page}: the marker <!-- ENV_TABLE --> is missing")
            page.write_text(text.replace("<!-- ENV_TABLE -->", env_table(lang)), encoding="utf-8")


# --- from the server: API reference and downloads --------------------------------------------------------------------

def load_backend():
    sys.path.insert(0, str(ROOT / "backend"))
    from app.main import load_commands

    load_commands()
    from app import commands

    return commands


def openapi() -> dict:
    """The same description the server gives at /api/openapi.json, without starting it."""
    from fastapi import FastAPI

    from app import __version__, api

    app = FastAPI(title="Vereinsheim", version=__version__, openapi_url="/api/openapi.json")
    app.include_router(api.auth_router())
    app.include_router(api.command_router())
    return app.openapi()


def _type(schema: dict, defs: dict) -> str:
    if "$ref" in schema:
        name = schema["$ref"].split("/")[-1]
        target = defs.get(name, {})
        if "enum" in target:
            return " or ".join(f"`{v}`" for v in target["enum"])
        return name
    if "anyOf" in schema:
        return " or ".join(_type(s, defs) for s in schema["anyOf"])
    if "enum" in schema:
        return " or ".join(f"`{v}`" for v in schema["enum"])
    if "const" in schema:
        return f"`{schema['const']}`"
    kind = schema.get("type", "any")
    if kind == "array":
        return f"list of {_type(schema.get('items', {}), defs)}"
    if kind == "null":
        return "null"
    extra = []
    if "format" in schema:
        extra.append(schema["format"])
    for key, label in (("minLength", "min. length"), ("maxLength", "max. length"), ("minimum", "≥"),
                       ("maximum", "≤"), ("pattern", "pattern")):
        if key in schema:
            value = schema[key]
            extra.append(f"{label} `{value}`" if key == "pattern" else f"{label} {value}")
    return kind + (f" ({', '.join(extra)})" if extra else "")


def _field_rows(model, path_names: set[str], where: str) -> list[str]:
    schema = model.model_json_schema(mode="serialization" if where == "out" else "validation")
    defs = schema.get("$defs", {})
    required = set(schema.get("required", []))
    rows = []
    for name, prop in schema.get("properties", {}).items():
        text = cell(html.escape(prop.get("description") or "", quote=False))
        if where == "out":
            rows.append(f"| `{name}` | {cell(_type(prop, defs))} | {text} |")
            continue
        place = "path" if name in path_names else where
        need = "yes" if name in required or name in path_names else ""
        default = ""
        if "default" in prop and prop["default"] not in (None, "", [], {}):
            default = cell(f"default `{json.dumps(prop['default'], ensure_ascii=False)}`")
        notes = "; ".join(x for x in (default, text) if x)
        rows.append(f"| `{name}` | {place} | {need} | {cell(_type(prop, defs))} | {notes} |")
    return rows


def _nested(model) -> list[str]:
    """Objects used inside the output (lists of rows and the like), each with its fields."""
    schema = model.model_json_schema(mode="serialization")
    defs = schema.get("$defs", {})
    out = []
    for name, sub in defs.items():
        if "properties" not in sub:
            continue
        out += [f"`{name}`", "", "| Field | Type | |", "|---|---|---|"]
        for field, prop in sub["properties"].items():
            text = cell(html.escape(prop.get("description") or "", quote=False))
            out.append(f"| `{field}` | {cell(_type(prop, defs))} | {text} |")
        out.append("")
    return out


ACCESS = {
    "admin": "administrators and API tokens, only through the administration site",
    "public": "anyone (public site)",
    "link": "anyone with a personal link; the command checks the link's token",
    "member": "members and parents signed in to the members' area (public site)",
}


def _roles_of(right: str) -> str:
    from app import roles

    granted = roles.RIGHTS.get(right, frozenset())
    if right == roles.ANY:
        return "every administrator"
    return "roles " + ", ".join(f"`{r}`" for r in roles.ROLES if r in granted)


def _rights_table() -> list[str]:
    from app import roles

    out = ["| Right | Roles that grant it |", "|---|---|"]
    out += [f"| `{right}` | {_roles_of(right)} |" for right in roles.RIGHTS]
    return out


def write_api(commands) -> list[str]:
    """api/index.md and one page per tag (English only: reference docs are English, conventions section 1)."""
    from app.api import PREFIX

    out = SRC / "en" / "api"
    out.mkdir(parents=True, exist_ok=True)
    by_tag: dict[str, list] = {}
    for cmd in commands.REGISTRY.values():
        by_tag.setdefault(cmd.tags[0], []).append(cmd)
    tags = sorted(by_tag)
    for tag in tags:
        lines = [
            f"# {tag.capitalize()}",
            "<!-- generated from the command registry by scripts/build_docs.py -->",
            "",
            f"Commands with the tag `{tag}`. Paths are below `{PREFIX}`.",
            "",
        ]
        for cmd in sorted(by_tag[tag], key=lambda c: (c.path, c.method)):
            path_names = set(re.findall(r"{(\w+)}", cmd.path))
            where = "query" if cmd.method == "GET" else "body"
            lines += [f"## `{cmd.name}`", "", f"`{cmd.method} {PREFIX}{cmd.path}`", "", cmd.summary, ""]
            facts = [f"**Who:** {ACCESS[cmd.access]}"]
            if cmd.access == "admin":
                facts.append(f"**Right:** `{cmd.right}` ({_roles_of(cmd.right)})")
            facts.append("**Changes data:** " + ("yes" if cmd.write else "no"))
            if cmd.audit:
                facts.append("**Audit log:** yes (names of the given fields, never values)")
            lines += [" · ".join(facts), ""]
            rows = _field_rows(cmd.input, path_names, where)
            if rows:
                lines += ["**Input**", "", "| Field | In | Required | Type | Notes |", "|---|---|---|---|---|", *rows,
                          ""]
            if cmd.output is None:
                lines += ["**Answer:** a file (download).", ""]
            else:
                rows = _field_rows(cmd.output, set(), "out")
                lines += [f"**Answer** (`{cmd.output.__name__}`)", ""]
                if rows:
                    lines += ["| Field | Type | |", "|---|---|---|", *rows, ""]
                nested = _nested(cmd.output)
                if nested:
                    lines += ['??? note "Objects in the answer"', ""]
                    lines += [f"    {x}" if x else "" for x in nested]
                    lines.append("")
        (out / f"{tag}.md").write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    intro = (DOCS / "api.md").read_text(encoding="utf-8")
    listing = [f"- [{t.capitalize()}]({t}.md): {len(by_tag[t])} commands" for t in tags]
    intro = intro.replace("<!-- API_RIGHTS -->", "\n".join(_rights_table()))
    (out / "index.md").write_text(intro.replace("<!-- API_TAGS -->", "\n".join(listing)), encoding="utf-8")
    return tags


def write_files(commands) -> None:
    """Downloads per language: the AI prompt, the setup file schema, the member list templates; openapi.json."""
    from app import setup, setup_prompt

    for lang in LANGS:
        files = SRC / lang / "files"
        files.mkdir(parents=True, exist_ok=True)
        (files / f"vereinsheim-setup-prompt-{lang}.txt").write_text(setup_prompt.prompt(lang), encoding="utf-8")
        ctx = commands.Context(session=None, actor="docs", lang=lang)  # type: ignore[arg-type]
        result = setup.schema_file()  # not the command: it asks the settings, which need the data key
        (files / result.filename).write_bytes(result.content)
        template = commands.REGISTRY["member_import_template"]
        for fmt in ("xlsx", "csv"):
            result = template.handler(ctx, template.input(format=fmt, lang=lang))
            # the server's file name, in the reader's language ("Mitgliederliste-Vorlage.xlsx")
            (files / result.filename).write_bytes(result.content)
    spec = json.dumps(openapi(), ensure_ascii=False, indent=1)
    for lang in LANGS:
        (SRC / lang / "files" / "openapi.json").write_text(spec, encoding="utf-8")


def fill_download_names() -> None:
    """downloads.md names the files with placeholders, so the page follows the server's file names."""
    for lang in LANGS:
        page = SRC / lang / "downloads.md"
        if not page.is_file():
            continue
        names = sorted(p.name for p in (SRC / lang / "files").iterdir())
        text = page.read_text(encoding="utf-8")
        for marker, suffix in (("TEMPLATE_XLSX", ".xlsx"), ("TEMPLATE_CSV", ".csv"),
                               ("SETUP_SCHEMA", ".schema.json")):
            match = [n for n in names if n.endswith(suffix)]
            if len(match) != 1:
                raise SystemExit(f"{lang}/files: expected one {suffix} file, found {match}")
            text = text.replace(f"{{{{{marker}}}}}", match[0])
        page.write_text(text, encoding="utf-8")


# --- navigation ------------------------------------------------------------------------------------------------------

# the simplest way first, so that people without a server find it before Docker
OPS_ORDER = ("index.md", "desktop.md", "installation.md", "containers.md", "vpn.md", "environment.md", "updates.md",
             "data.md", "mail.md", "docs.md", "demo.md")


def write_nav(chapters: list[str], tags: list[str]) -> None:
    """build/docs/nav.yml, inherited by mkdocs.yml. Paths are relative to a language folder (mkdocs-static-i18n);
    pages without a title take their first heading, section titles are translated in mkdocs.yml."""
    ops = [p for p in OPS_ORDER if (SRC / "en" / "ops" / p).is_file()]
    extra = sorted(p.name for p in (SRC / "en" / "ops").glob("*.md") if p.name not in OPS_ORDER)
    lines = ["# generated by scripts/build_docs.py", "nav:", "  - index.md",
             "  - User guide:", "      - guide/index.md"]
    lines += [f"      - guide/{c}.md" for c in chapters]
    lines += ["  - Operations:"] + [f"      - ops/{p}" for p in ops + extra]
    lines += ["  - API reference:", "      - api/index.md"] + [f"      - api/{t}.md" for t in tags]
    lines += ["  - downloads.md", ""]
    (BUILD / "nav.yml").write_text("\n".join(lines), encoding="utf-8")


# --- after the build -------------------------------------------------------------------------------------------------

INLINE_SCRIPT = re.compile(r"<script>(.*?)</script>", re.S)
EXTERNAL = re.compile(r"""(?:src|href)=["'](?:https?:)?//(?!github\.com/qwertz098/)""")


def externalise_scripts(site: Path) -> None:
    """Move inline scripts (Material's small start-up scripts) into files, so the pages run under the app's
    Content-Security-Policy (script-src 'self'). Same content, same file."""
    folder = site / "assets" / "javascripts"
    folder.mkdir(parents=True, exist_ok=True)
    for page in site.rglob("*.html"):
        text = page.read_text(encoding="utf-8")
        rel = os.path.relpath(folder, page.parent).replace(os.sep, "/")

        def repl(m: re.Match[str], rel: str = rel) -> str:
            code = m.group(1)
            name = f"inline-{hashlib.sha256(code.encode()).hexdigest()[:12]}.js"
            target = folder / name
            if not target.exists():
                target.write_text(code, encoding="utf-8")
            return f'<script src="{rel}/{name}"></script>'

        new = INLINE_SCRIPT.sub(repl, text)
        if new != text:
            page.write_text(new, encoding="utf-8")


CONFIG = re.compile(r'(<script id="__config" type="application/json">)(.*?)(</script>)', re.S)


def split_search(site: Path) -> None:
    """One search index per language: mkdocs-static-i18n builds one index for all languages, so a German search would
    also list the English pages. The German pages get de/search/search_index.json (their own entries, plus the
    English-only pages such as the API reference, which exist under de/ as fallback copies), and their search base
    moves to de/."""
    index_file = site / "search" / "search_index.json"
    if not index_file.is_file() or not (site / "de").is_dir():
        return
    index = json.loads(index_file.read_text(encoding="utf-8"))
    en, de = [], []
    de_pages = {p.relative_to(site / "de").parent.as_posix() + "/" for p in (site / "de").rglob("index.html")}
    for doc in index["docs"]:
        loc = doc["location"]
        if loc.startswith("de/"):
            de.append({**doc, "location": loc[3:]})
        else:
            en.append(doc)
    have = {d["location"].split("#")[0] for d in de}
    # English-only pages (no German text): searchable in German too, at their fallback copy under de/
    for doc in en:
        page = doc["location"].split("#")[0]
        if page not in have and page in de_pages and not page.startswith(("guide/", "ops/")) and page:
            de.append(doc)
    index_file.write_text(json.dumps({**index, "config": {**index["config"], "lang": ["en"]}, "docs": en},
                                      ensure_ascii=False), encoding="utf-8")
    (site / "de" / "search").mkdir(exist_ok=True)
    (site / "de" / "search" / "search_index.json").write_text(
        json.dumps({**index, "config": {**index["config"], "lang": ["de", "en"]}, "docs": de}, ensure_ascii=False),
        encoding="utf-8")
    for page in (site / "de").rglob("*.html"):
        text = page.read_text(encoding="utf-8")

        def repl(m: re.Match[str], page: Path = page) -> str:
            config = json.loads(m.group(2))
            config["base"] = os.path.relpath(site / "de", page.parent).replace(os.sep, "/")
            return m.group(1) + json.dumps(config, ensure_ascii=False) + m.group(3)

        page.write_text(CONFIG.sub(repl, text, count=1), encoding="utf-8")


def drop_canonical(site: Path) -> None:
    """The app's help is a copy for one installation: no canonical address, no alternate language links to the
    public site."""
    for page in site.rglob("*.html"):
        text = page.read_text(encoding="utf-8")
        new = re.sub(r'<link rel="(?:canonical|alternate)"[^>]*>\s*', "", text)
        if new != text:
            page.write_text(new, encoding="utf-8")


def check_offline(site: Path) -> None:
    """The help works without the internet and asks no other server: no fonts, scripts or styles from elsewhere."""
    problems = []
    for page in site.rglob("*.html"):
        for line_no, line in enumerate(page.read_text(encoding="utf-8").splitlines(), 1):
            for m in re.finditer(r"<(?:script|link|img|iframe)\b[^>]*>", line):
                if EXTERNAL.search(m.group(0)) and 'rel="canonical"' not in m.group(0) \
                        and 'rel="alternate"' not in m.group(0):
                    problems.append(f"{page.relative_to(site)}:{line_no}: {m.group(0)[:120]}")
    for css in site.rglob("*.css"):
        if re.search(r"@import\s+url\(\s*['\"]?https?:|fonts\.googleapis|fonts\.gstatic", css.read_text("utf-8")):
            problems.append(f"{css.relative_to(site)}: loads from another server")
    if problems:
        raise SystemExit("the documentation loads from other servers:\n  " + "\n  ".join(problems[:20]))


# --- main ------------------------------------------------------------------------------------------------------------

def prepare(in_app: bool = False) -> None:
    if SRC.exists():
        shutil.rmtree(SRC)
    for lang in LANGS:
        (SRC / lang).mkdir(parents=True)
    chapters = write_guide()
    copy_pages()
    fill_env_tables()
    commands = load_backend()
    tags = write_api(commands)
    write_files(commands)
    fill_download_names()
    if in_app:
        write_help_home(chapters)
    write_nav(chapters, tags)


def build(site_dir: Path, in_app: bool) -> None:
    # Material prints a large notice about its end of life (2027-05-05) on every build; one line instead, the move to
    # Zensical is decided (docs/decisions.md, "Sobald Zensical stabil ist")
    print("note: Material for MkDocs ends 2027-05-05; move to Zensical once it is stable (docs/decisions.md)")
    env = dict(os.environ, NO_MKDOCS_2_WARNING="1")
    if in_app:
        env["DOCS_REPO_URL"] = ""  # no repository box: it would fetch the stars from api.github.com
    cmd = [sys.executable, "-m", "mkdocs", "build", "--strict", "--clean", "--quiet",
           "--config-file", str(ROOT / "mkdocs.yml"), "--site-dir", str(site_dir)]
    subprocess.run(cmd, check=True, env=env, cwd=ROOT)  # noqa: S603 - our own interpreter and arguments
    externalise_scripts(site_dir)
    split_search(site_dir)
    check_offline(site_dir)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--prepare", action="store_true", help="only prepare the sources")
    parser.add_argument("--site-dir", type=Path, default=BUILD / "site")
    parser.add_argument("--in-app", type=Path, metavar="DIR", help="build the help of the app into DIR")
    args = parser.parse_args()
    prepare(in_app=bool(args.in_app))
    if args.prepare:
        return 0
    if args.in_app:
        # served under /help/ by the app (backend/app/main.py), which sends unknown addresses to /help/ instead of a
        # 404 page; links are relative, the canonical address stays the public documentation
        build(args.in_app.resolve(), True)
        drop_canonical(args.in_app.resolve())
        (args.in_app / "404.html").unlink(missing_ok=True)
        (args.in_app / "sitemap.xml").unlink(missing_ok=True)
        (args.in_app / "sitemap.xml.gz").unlink(missing_ok=True)
    else:
        build(args.site_dir.resolve(), False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
