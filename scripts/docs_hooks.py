"""MkDocs hooks of the documentation site (mkdocs.yml, hooks:): a core MkDocs feature, no plugin.

- `{{ extra.<key> }}` in a page becomes the value of `extra.<key>` in mkdocs.yml, so a link is set in one place.
- `{{ demo_button: <label> | <label without demo> }}` becomes the demo button when `extra.demo_url` is set, else a
  plain note; `<!-- if demo_url -->…<!-- endif -->` is kept only when it is set.
"""

import re

DEMO_BUTTON = re.compile(r"\{\{ demo_button: ([^|}]+?) \| ([^}]+?) \}\}")
DEMO_BLOCK = re.compile(r"<!-- if demo_url -->\n?(.*?)<!-- endif -->\n?", re.S)


def on_page_markdown(markdown, page, config, files, **kwargs):  # noqa: ARG001 - MkDocs' hook signature
    extra = config.extra or {}
    demo = str(extra.get("demo_url") or "").strip()
    if demo:
        markdown = DEMO_BUTTON.sub(lambda m: f"[{m.group(1)}]({demo}){{ .md-button .md-button--primary }}", markdown)
        markdown = DEMO_BLOCK.sub(lambda m: m.group(1), markdown)
    else:
        markdown = DEMO_BUTTON.sub(lambda m: f'<span class="md-button vh-soon">{m.group(2)}</span>', markdown)
        markdown = DEMO_BLOCK.sub("", markdown)
    for key, value in extra.items():
        if isinstance(value, str):
            markdown = markdown.replace("{{ extra." + key + " }}", value)
    return markdown
