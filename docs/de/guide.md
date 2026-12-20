# Handbuch

*English version: [../guide.md](../guide.md)*

## Erste Schritte

**Was du brauchst:** die Adresse der Verwaltung (z. B. `https://verein.example.org:8443/admin`) und ein Login. Die Verwaltung enthält Bankdaten und öffnet sich deshalb nur über das VPN des Vereins (WireGuard) oder im lokalen Netz. Anderswo sagt die Seite das: VPN einschalten und neu laden.

**Anmelden** mit Login und Passwort. Du bleibst auf diesem Gerät 30 Tage angemeldet oder bis du dich abmeldest (oben rechts). Nach fünf falschen Passwörtern pausiert die Anmeldung einige Minuten.

**Sprache:** Der Umschalter oben wechselt die Sprache sofort. Deine feste Wahl steht unter *Einstellungen › Mein Konto*; ohne sie gilt die Sprache des Browsers.

## Einstellungen

### Aussehen

Name, Kurzname, zwei Farben und das Logo des Vereins. Sie erscheinen im Aufnahmeportal, in den Anwesenheitslisten, in E-Mails und auf der Homepage. Die Hauptfarbe färbt Knöpfe und Linien; Schrift darauf wird schwarz oder weiß, je nachdem, was besser lesbar ist.

- **Ändern:** bearbeiten und *Speichern*. **Logo entfernen:** *Logo entfernen*, dann *Speichern*.
- Das Logo darf höchstens 200 KB groß sein (PNG, JPEG, WebP oder SVG).

### Verwaltungsnutzer

Wer in der Verwaltung arbeitet, hat ein eigenes Login. Vorerst haben alle Verwaltungsnutzer dieselben Rechte.

- **Hinzufügen:** Login, Name, E-Mail und ein erstes Passwort (mindestens 10 Zeichen), dann *Hinzufügen*. Das Passwort der Person mitteilen; sie ändert es unter *Mein Konto*.
- **Neues Passwort** für jemanden, der seins vergessen hat: *Neues Passwort* in seiner Zeile. Seine Anmeldungen auf anderen Geräten enden.
- Jemanden zeitweise **sperren:** *Sperren*. Die Person ist sofort abgemeldet, ihre API-Tokens wirken nicht mehr; *Entsperren* stellt alles wieder her.
- **Entfernen:** *Löschen*. Anmeldungen und API-Tokens enden.

**Gut zu wissen:** Die letzte aktive Verwaltungsperson kann weder gesperrt noch entfernt werden, damit sich der Verein nie selbst aussperrt.

### API-Tokens

Mit einem API-Token kann ein Skript oder ein KI-Agent jede Funktion von Vereinsheim nutzen, im Namen der Person, die es angelegt hat. So werden Mitgliederdaten aus einer Excel-Datei einmalig übernommen: Eine KI liest die Datei und legt die Mitglieder über die API an.

- **Anlegen:** ein Name, der sagt, wofür es ist, dann *Token anlegen*. Das Token sofort kopieren; es wird nur dieses eine Mal angezeigt.
- Ein nicht mehr gebrauchtes Token **löschen:** Was es benutzt, funktioniert sofort nicht mehr.
- Die API ist unter `/api/docs` an der Adresse der Verwaltung beschrieben.

### Mein Konto

Dein Name, deine E-Mail, deine Sprache und dein Passwort (zum Ändern wird das aktuelle gebraucht).
