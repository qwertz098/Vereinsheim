# Downloads

**Das Programm selbst:** Den Installer der Desktop-App für Windows, Mac und Linux beschreibt [Desktop-App](ops/desktop.md#den-installer-holen).

Dateien für den [Umstieg auf Vereinsheim](guide/switching-to-vereinsheim.md). Dieselben Dateien gibt es in der App unter *Einstellungen › Einrichtung* und *Mitglieder › Import*; die hier entstehen beim Bauen dieser Dokumentation aus demselben Code.

| Datei | Wofür |
|---|---|
| [KI-Prompt (Deutsch)](files/vereinsheim-setup-prompt-de.txt) | Zusammen mit Vereinsseite, Flyern und Beitragsordnung in einen KI-Assistenten einfügen; er antwortet mit einer Einrichtungsdatei für Vereinsheim. |
| [Schema der Einrichtungsdatei](files/{{SETUP_SCHEMA}}) | Das genaue Format der Einrichtungsdatei (JSON Schema), um eine Datei außerhalb der App zu prüfen. |
| [Vorlage Mitgliederliste (Excel)](files/{{TEMPLATE_XLSX}}) | Öffnet in Excel, LibreOffice und OpenOffice; das Blatt *Hinweise* erklärt jede Spalte. |
| [Vorlage Mitgliederliste (CSV)](files/{{TEMPLATE_CSV}}) | Dieselben Spalten als CSV-Datei; die Beispielzeile mit `#` am Anfang wird übersprungen. |
| [OpenAPI-Beschreibung](files/openapi.json) | Die HTTP-API dieser Version, wie sie `/api/openapi.json` eines laufenden Vereinsheims liefert. |

Mitgliederdaten gehen nie durch die KI: Die Mitgliederliste wird in Vereinsheim importiert (Handbuch, *Umstieg auf Vereinsheim › Die Mitgliederliste*).
