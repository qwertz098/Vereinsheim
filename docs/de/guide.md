# Handbuch

*English version: [../guide.md](../guide.md)*

## Erste Schritte

**Was du brauchst:** die Adresse der Verwaltung (z. B. `https://verein.example.org:8443/admin`) und ein Login. Die Verwaltung enthält Bankdaten und öffnet sich deshalb nur über das VPN des Vereins (WireGuard) oder im lokalen Netz. Anderswo sagt die Seite das: VPN einschalten und neu laden.

**Beim allerersten Mal** fragt die Seite nach dem ersten Verwaltungsnutzer: Benutzername, Name und Passwort (mindestens 10 Zeichen, zweimal). Weitere Verwaltungsnutzer kommen später unter *Einstellungen › Verwaltungsnutzer* dazu.

**Anmelden** mit Benutzername und Passwort. Du bleibst auf diesem Gerät 30 Tage angemeldet oder bis du dich abmeldest (oben rechts). Nach fünf falschen Passwörtern für einen Benutzernamen pausiert dessen Anmeldung 15 Minuten.

**Passwort vergessen?** Ein anderer Verwaltungsnutzer setzt ein neues (*Bearbeiten* in deiner Zeile). Bist du der einzige, führt der Betreiber des Servers `docker compose exec app python -m app.cli set-password <Benutzername>` aus.

**Sprache:** Der Umschalter oben wechselt die Sprache sofort und merkt sie sich für dein Konto.

## Einstellungen

### Aussehen

Name, Kurzname, zwei Farben und das Logo des Vereins. Sie erscheinen im Aufnahmeportal, in den Anwesenheitslisten, in E-Mails und auf der Homepage. Die Hauptfarbe färbt Knöpfe und Linien; Schrift darauf wird schwarz oder weiß, je nachdem, was besser lesbar ist.

- **Ändern:** bearbeiten und *Speichern*; gespeichert wird nur, was du geändert hast. **Logo entfernen:** *Logo entfernen*, dann *Speichern*.
- Das Logo darf höchstens 200 KB groß sein (PNG, JPEG, WebP oder SVG).

### Module

Alles außer der Mitgliederliste ist ein Modul, das du ausschalten kannst, wenn dein Verein es nicht nutzt: Beiträge und SEPA, Aufnahmeportal, Anwesenheitslisten, Nachrichten. Ein ausgeschaltetes Modul verschwindet aus der App; seine Daten bleiben und sind beim Einschalten wieder da.

### Verwaltungsnutzer

Wer in der Verwaltung arbeitet, hat ein eigenes Login. Vorerst haben alle Verwaltungsnutzer dieselben Rechte.

- **Hinzufügen:** Benutzername, Name, E-Mail und ein erstes Passwort (mindestens 10 Zeichen, zweimal), dann *Hinzufügen*. Das Passwort der Person mitteilen; sie ändert es unter *Mein Konto*.
- Name oder E-Mail **ändern** oder ein **neues Passwort** vergeben, wenn jemand seins vergessen hat: *Bearbeiten* in seiner Zeile. Ein neues Passwort beendet seine Anmeldungen.
- Deine eigene Zeile führt zu *Mein Konto*: Dein eigenes Passwort änderst du dort, und dich selbst kannst du weder sperren noch entfernen.
- Jemanden zeitweise **sperren:** *Sperren*. Die Person ist sofort abgemeldet, ihre API-Tokens wirken nicht mehr; *Entsperren* stellt alles wieder her.
- **Entfernen:** *Löschen*. Anmeldungen und API-Tokens enden.

**Gut zu wissen:** Die letzte aktive Verwaltungsperson kann weder gesperrt noch entfernt werden, damit sich der Verein nie selbst aussperrt.

### API-Tokens

Mit einem API-Token kann ein Skript oder ein KI-Agent jede Funktion von Vereinsheim nutzen, im Namen der Person, die es angelegt hat. So werden Mitgliederdaten aus einer Excel-Datei einmalig übernommen: Eine KI liest die Datei und legt die Mitglieder über die API an.

- **Anlegen:** ein Name, der sagt, wofür es ist, dann *Token anlegen*. Das Token sofort kopieren; es wird nur dieses eine Mal angezeigt.
- Ein nicht mehr gebrauchtes Token **löschen:** Was es benutzt, funktioniert sofort nicht mehr.
- Alle Funktionen stehen unter *Einstellungen › API-Referenz*; Skripte lesen die vollständige Beschreibung aus `/api/openapi.json`.

### Mein Konto

Dein Name, deine E-Mail, deine Sprache und dein Passwort (zum Ändern wird das aktuelle gebraucht, das neue zweimal). Ein neues Passwort meldet dich auf deinen anderen Geräten ab.
