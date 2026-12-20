# Settings

Everything is set in `.env` next to `compose.yaml`; [`.env.example`](https://github.com/qwertz098/Vereinsheim/blob/main/.env.example) lists every key with an explanation, and `start.bat` copies it once. After a change: `docker compose up -d` (the containers whose settings changed are recreated).

Settings a club changes in daily use (fees, texts, mail server, modules, look) are not here: they are stored in the app under *Settings*.

The table below is generated from `.env.example` of this version.

<!-- ENV_TABLE -->

Two more keys are set by the image and need no change: `VH_DATA_DIR=/data` (database and files, the volume `data`) and `VH_WEB_DIR=/app/web` (the built web app and this help).
