# Einstellungen

Alles steht in der `.env` neben `compose.yaml`; [`.env.example`](https://github.com/qwertz098/Vereinsheim/blob/main/.env.example) nennt jeden Schlüssel mit Erklärung, `start.bat` kopiert sie einmal. Nach einer Änderung: `docker compose up -d` (Container mit geänderten Einstellungen werden neu angelegt).

Was ein Verein im Alltag ändert (Beiträge, Texte, Mailserver, Module, Aussehen), steht nicht hier, sondern in der App unter *Einstellungen*.

Die Tabelle entsteht aus der `.env.example` dieser Version; die Erklärungen sind deren englische Kommentare.

<!-- ENV_TABLE -->

Zwei weitere Schlüssel setzt das Image, sie brauchen keine Änderung: `VH_DATA_DIR=/data` (Datenbank und Dateien, das Volume `data`) und `VH_WEB_DIR=/app/web` (die gebaute Web-App und diese Hilfe).
