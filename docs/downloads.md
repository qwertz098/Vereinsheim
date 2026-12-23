# Downloads

**The program itself:** the installer of the desktop app for Windows, Mac and Linux is described under [Desktop app](ops/desktop.md#getting-the-installer).

Files for [switching to Vereinsheim](guide/switching-to-vereinsheim.md). The same files are offered in the app under *Settings › Setup* and *Members › Import*; these here are made from the same code when this documentation is built.

| File | What for |
|---|---|
| [AI prompt (English)](files/vereinsheim-setup-prompt-en.txt) | Paste it into an AI assistant together with your club's website, flyers and fee rules; it answers with a setup file for Vereinsheim. |
| [Setup file schema](files/{{SETUP_SCHEMA}}) | The exact format of the setup file (JSON Schema), for checking a file outside the app. |
| [Member list template (Excel)](files/{{TEMPLATE_XLSX}}) | Opens in Excel, LibreOffice and OpenOffice; the sheet *Notes* explains every column. |
| [Member list template (CSV)](files/{{TEMPLATE_CSV}}) | The same columns as a CSV file; the example row starting with `#` is skipped. |
| [OpenAPI description](files/openapi.json) | The HTTP API of this version, as `/api/openapi.json` of a running Vereinsheim gives it. |

Member data never goes through the AI: import the member list in Vereinsheim (guide, *Switching to Vereinsheim › The member list*).
