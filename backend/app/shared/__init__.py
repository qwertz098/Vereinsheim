"""One club on several computers through a folder they all reach: OneDrive, Nextcloud, a network drive (Kristian,
2026-12-22: „wenn einer arbeitet, ist für andere gesperrt“). Desktop app only.

SQLite must never lie in such a folder: the services copy files while they change. So every computer works on its own
database, and the folder holds finished **states**: encrypted backups of the database (backupfile.py), written once and
never changed. Beside them lie the documents, each once and readable where the club wants it.

- `folder.py`: what lies in the folder: states and their order, who is working. No database.
- `documents.py`: the club's files in the folder: readable names, sending, fetching.
- `core.py`: what this computer does: work or only read, write a state, take one over, two states at once.
- `admin.py`: the commands.

Who works is written into the folder, but a cloud delivers that late, so it is a courtesy. What protects the data is
that every state names the ones it comes from: two that do not come from each other are never merged or overwritten,
the app asks which one counts.
"""
