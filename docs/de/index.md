---
title: Start
hide:
  - navigation
  - toc
---

<div class="vh-hero" markdown>

![](assets/logo.svg){ .vh-hero-logo }

# Vereinsheim

**Vereinsverwaltung für Sportvereine: Mitglieder, Beiträge mit SEPA-Lastschrift, Anmeldungen und Nachrichten, auf dem eigenen Server.**

Für Vorstand und Kasse eines Vereins mit einigen Dutzend bis einigen Tausend Mitgliedern, die ihre Daten in der eigenen Hand haben wollen, ohne Monatsgebühr und ohne herumgereichte Tabellen.

{{ demo_button: Demo ausprobieren | Demo folgt bald }} [Loslegen](#loslegen){ .md-button } [Handbuch](guide/index.md){ .md-button }

</div>

<!-- if demo_url -->
Die Demo zeigt den erfundenen Verein *Die Vereinsheimer*, auf Deutsch und Englisch. Seine Mitglieder sind ausgedacht; dort bitte keine echten Daten eingeben.
<!-- endif -->

## Was es kann

<div class="grid cards" markdown>

-   **Mitglieder und Familien**

    ---

    Jede Person mit Anschrift, Kontakten (Eltern, Notfallkontakte) und verschlüsselten Bankdaten; Familien mit einem Zahler; Bereiche und Gruppen mit ihren Ansprechpartnern.

-   **Beiträge mit SEPA-Lastschrift**

    ---

    Beitragssätze nach Bereich und Alter, Familienbeiträge, Aufnahmegebühren, Barzahler. Ein Beitragslauf erstellt die SEPA-Datei (pain.008) für die Bank, als Entwurf, den man erst prüft.

-   **Aufnahmeportal**

    ---

    Neue Mitglieder melden sich mit einem persönlichen Link online an, erteilen das SEPA-Mandat mit Unterschrift und stimmen den Texten des Vereins zu; der Vorstand nimmt sie an.

-   **Zustimmungen**

    ---

    Texte mit Fassungen (Fotos, Datenschutz, Nachrichten) in mehreren Sprachen; jede Antwort bleibt mit Datum und Weg erhalten, neue Fassungen bestätigen Mitglieder per Link.

-   **Nachrichten per E-Mail und WhatsApp**

    ---

    An Gruppen, Bereiche oder den ganzen Verein, über das Vereinspostfach oder WhatsApp, auch vom eigenen Handy eines Übungsleiters; mit Protokoll, wer was bekommen hat.

-   **Mailserver, Sicherungen, Rollen**

    ---

    Ein optionaler eigener Mailserver mit Funktionsadressen und Verteilern, verschlüsselte nächtliche Sicherungen (geprüft, auch in ein Git-Repository) und Rollen: Vorstand, Kasse, Mitgliederverwaltung, Nachrichten, Sicherung. Alles außer der Mitgliederliste ist ein Modul, das man einschaltet, wenn man es braucht.

</div>

Bald: die Vereins-Homepage als Modul, mit eigener Rolle. Geplant: Anwesenheitslisten für Übungsleiter, Übungsleiter-Abrechnung, Handkasse, Exporte und Statistik.

## Ein Blick hinein

<div class="vh-shots" markdown>

![Die Mitgliederliste](assets/screenshots/members-de.webp){ loading=lazy width=1360 height=760 }

![Ein Beitragslauf mit SEPA-Datei](assets/screenshots/fees-de.webp){ loading=lazy width=1360 height=760 }

![Eine Nachricht schreiben](assets/screenshots/messages-de.webp){ loading=lazy width=1360 height=760 }

![Das Aufnahmeportal auf dem Handy](assets/screenshots/join-de.webp){ loading=lazy .vh-phone width=780 height=1300 }

</div>

## Auf Sicherheit gebaut

- **Zwei Türen:** Ins Internet zeigen nur die öffentlichen Seiten (Aufnahmeportal, Bestätigungslinks, später die Homepage). Die Verwaltung mit Bankdaten antwortet nur über ein VPN (WireGuard) oder das LAN des Vereins.
- **Verschlüsselt:** IBANs, wartende Anmeldungen und gespeicherte Passwörter sind mit einem Schlüssel verschlüsselt, der beim Verein bleibt.
- **Eigener Server:** Ein kleiner Server reicht; ein `docker compose up` startet alles. Keine Daten gehen an die Macher von Vereinsheim.
- **Offen:** Jede Funktion ist eine HTTP-Route ([API-Referenz](api/index.md)), nutzbar von Skripten und KI-Agenten mit einem Token.

## Loslegen

1. Vereinsheim mit Docker auf einem Server [installieren](ops/installation.md), oder unter Windows mit `start.bat` ausprobieren.
2. **Umsteigen** mit Hilfe eines KI-Assistenten: Der [KI-Prompt](downloads.md) macht aus Vereinsseite, Flyern und Beitragsordnung eine Einrichtungsdatei; die Mitgliederliste kommt aus Excel oder CSV ([Vorlage](downloads.md)).
3. Das [Handbuch](guide/index.md) lesen; in der App öffnet *Hilfe* es.

!!! warning "Ohne Gewähr"
    Vereinsheim ist freie Software unter der GNU Affero General Public License v3.0 und wird **ohne Garantie und ohne Gewährleistung** bereitgestellt; der Betrieb erfolgt **auf eigenes Risiko** (Abschnitte 15 und 16 der Lizenz). Wer Vereinsheim betreibt, ist selbst für Server, Sicherungen und den Schutz der Mitgliederdaten verantwortlich.

[Quellcode auf GitHub](https://github.com/qwertz098/Vereinsheim) · [Betrieb](ops/index.md) · [API-Referenz](api/index.md) · [Downloads](downloads.md) · Lizenz: [AGPL-3.0](https://github.com/qwertz098/Vereinsheim/blob/main/LICENSE)
