---
title: Start
hide:
  - navigation
  - toc
---

<div class="vh-hero" markdown>

![](assets/logo.svg){ .vh-hero-logo }

# Vereinsheim

**Vereinsverwaltung für Sportvereine: Mitglieder, Beiträge mit SEPA-Lastschrift, Anmeldungen und Nachrichten, auf dem eigenen Server oder auf einem Rechner.**

Für Vorstand und Kasse eines Vereins mit einigen Dutzend bis einigen Tausend Mitgliedern, die ihre Daten in der eigenen Hand haben wollen, ohne Monatsgebühr und ohne herumgereichte Tabellen.

[Was passt zu dir?](#was-passt-zu-dir){ .md-button .md-button--primary } {{ demo_button: Demo ausprobieren | Demo folgt bald }} [Handbuch](guide/index.md){ .md-button }

</div>

<!-- if demo_url -->
Die Demo zeigt den erfundenen Verein *Die Vereinsheimer*, auf Deutsch und Englisch. Seine Mitglieder sind ausgedacht; dort bitte keine echten Daten eingeben.
<!-- endif -->

## Was passt zu dir?

**Noch nie einen Server betreut? Dann nimm die Desktop-App.** Sie ist ein gewöhnliches Programm mit Installer: ohne Docker, ohne Befehlszeile, ohne Internetadresse. Braucht der Verein später mehr, zieht er mit einer Sicherung auf einen Server um.

<div class="grid cards" markdown>

-   **Desktop-App: für den einfachen Einstieg**

    ---

    Eine Person macht die Verwaltung an ihrem Rechner, oder wenige wechseln sich über einen gemeinsamen Ordner ab. Windows 10 oder 11, Mac mit Apple-Chip, Debian oder Ubuntu.

    [Desktop-App installieren](ops/desktop.md){ .md-button .md-button--primary }

-   **Eigener Server: für Vereine, in denen sich jemand mit Docker auskennt**

    ---

    Mehrere arbeiten gleichzeitig; Mitglieder, Eltern und Übungsleiter nutzen ihr Handy; mit Aufnahmeportal, Mitgliederbereich und Homepage. Jemand muss sich um den Server, seine Aktualisierungen und Sicherungen kümmern.

    [Auf einem Server installieren](ops/installation.md){ .md-button } [So ist es aufgebaut](ops/containers.md){ .md-button }

</div>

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

Außerdem als Module: Mitgliederbereich, Vereins-Homepage, Anwesenheitslisten für Übungsleiter, Trainingsplan, Wettkämpfe, Sportabzeichen, Übungsleiter-Abrechnung, Qualifikationen, Handkasse, Spenden mit Zuwendungsbestätigung, Hallen und Inventar, Arbeitsstunden, Ehrungen, Versammlungen, Exporte und Statistik. Geführte Abläufe leiten durch Ersteinrichtung, neue Übungsleitung, Übungsleiterwechsel und Vorstandswechsel.

## Ein Blick hinein

<div class="vh-shots" markdown>

![Die Mitgliederliste](assets/screenshots/members-de.webp){ loading=lazy width=1360 height=760 }

![Ein Beitragslauf mit SEPA-Datei](assets/screenshots/fees-de.webp){ loading=lazy width=1360 height=760 }

![Der geführte Übungsleiterwechsel](assets/screenshots/procedures-de.webp){ loading=lazy width=1360 height=760 }

![Die Woche aller Hallen](assets/screenshots/facilities-de.webp){ loading=lazy width=1360 height=760 }

![Eine Nachricht schreiben](assets/screenshots/messages-de.webp){ loading=lazy width=1360 height=760 }

![Das Aufnahmeportal auf dem Handy](assets/screenshots/join-de.webp){ loading=lazy .vh-phone width=780 height=1300 }

![Anwesenheit auf dem Handy der Übungsleitung](assets/screenshots/coach-de.webp){ loading=lazy .vh-phone width=780 height=1300 }

![Der Mitgliederbereich auf dem Handy](assets/screenshots/my-de.webp){ loading=lazy .vh-phone width=780 height=1300 }

</div>

## Auf Sicherheit gebaut

- **Zwei Türen:** Ins Internet zeigen nur die öffentlichen Seiten (Homepage, Aufnahmeportal, Mitgliederbereich, persönliche Links). Die Verwaltung mit Bankdaten antwortet nur über ein VPN (WireGuard) oder das LAN des Vereins. Mit dem freiwilligen [VPN-Container](ops/vpn.md) lädt der Vorstand per QR-Code ein.
- **Verschlüsselt:** IBANs, wartende Anmeldungen und gespeicherte Passwörter sind mit einem Schlüssel verschlüsselt, der beim Verein bleibt.
- **Eigener Server:** Ein kleiner Server reicht; ein `docker compose up` startet alles. Keine Daten gehen an die Macher von Vereinsheim.
- **Offen:** Jede Funktion ist eine HTTP-Route ([API-Referenz](api/index.md)), nutzbar von Skripten und KI-Agenten mit einem Token.

## Loslegen

1. **Installieren:** die [Desktop-App](ops/desktop.md) auf dem eigenen Rechner, oder Vereinsheim [mit Docker auf einem Server](ops/installation.md), wenn sich im Verein jemand mit Servern auskennt.
2. **Umsteigen** mit Hilfe eines KI-Assistenten: Der [KI-Prompt](downloads.md) macht aus Vereinsseite, Flyern und Beitragsordnung eine Einrichtungsdatei; die Mitgliederliste kommt aus Excel oder CSV ([Vorlage](downloads.md)).
3. Das [Handbuch](guide/index.md) lesen; in der App öffnet *Hilfe* es.

!!! warning "Ohne Gewähr"
    Vereinsheim ist freie Software unter der GNU Affero General Public License v3.0 und wird **ohne Garantie und ohne Gewährleistung** bereitgestellt; der Betrieb erfolgt **auf eigenes Risiko** (Abschnitte 15 und 16 der Lizenz). Wer Vereinsheim betreibt, ist selbst für Server, Sicherungen und den Schutz der Mitgliederdaten verantwortlich.

[Quellcode auf GitHub](https://github.com/qwertz098/Vereinsheim) · [Betrieb](ops/index.md) · [API-Referenz](api/index.md) · [Downloads](downloads.md) · Lizenz: [AGPL-3.0](https://github.com/qwertz098/Vereinsheim/blob/main/LICENSE)
