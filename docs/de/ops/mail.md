# Mailserver

Vereinsheim versendet E-Mails (Nachrichten, Anmelde- und Bestätigungslinks, Tests) über einen SMTP-Server, das Postfach des Vereins bei seinem Anbieter. Eingestellt wird das in der App, nicht in der `.env`: *Nachrichten › Einstellungen › E-Mail (SMTP)* mit Server, Port, Verschlüsselung (STARTTLS auf 587 oder TLS auf 465), Benutzername, Passwort, Absender und einer Grenze je Minute. Das Passwort wird mit `VH_DATA_KEY` verschlüsselt gespeichert. Siehe das Kapitel *Nachrichten* im [Handbuch](../guide/messages.md).

Der Server muss den Mailserver erreichen können (ausgehend Port 587 oder 465). Eine Anmeldung ohne Verschlüsselung wird verweigert, außer der Mailserver läuft auf demselben Rechner.

Ein optionaler eigener Mailserver, der mit Vereinsheim startet, entsteht gerade; seine Einrichtung wird hier beschrieben.
