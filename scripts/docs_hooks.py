"""MkDocs hooks of the documentation site (mkdocs.yml, hooks:): a core MkDocs feature, no plugin.

`{{ extra.<key> }}` in a page becomes the value of `extra.<key>` in mkdocs.yml, so a link such as the demo's address
is set in one place.
"""


def on_page_markdown(markdown, page, config, files, **kwargs):  # noqa: ARG001 - MkDocs' hook signature
    for key, value in (config.extra or {}).items():
        if isinstance(value, str):
            markdown = markdown.replace("{{ extra." + key + " }}", value)
    return markdown
