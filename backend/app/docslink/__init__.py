"""Docs (qwertz098/Docs) as a second place for the club's documents (decisions 2026-12-20 and 2026-12-22). Optional:
without a link nothing here does anything, and Vereinsheim works in full.

The file in the data folder (`filestore.py`) always stays the original. Docs gets a readable copy of the kinds the board
switched on, so they can be found by their text; it keeps copies unencrypted, which is why each kind is chosen. SEPA
files, bank statements, pictures and prepared downloads are never sent.

- `schema.py`, `models.py`: the table `docs_copy` (one row per copy; made by migration 2; changes are new entries in
  `app/migrations.py`)
- `kinds.py`: the kinds of documents, where they are referenced, what they are called, who may open them and where
- `client.py`: the calls to Docs with this app's service token
- `sync.py`: the thread that sends new documents and removes copies whose document is gone or whose kind is off now
- `search.py`: searching the documents by their text, with Docs' help and by the rights here
- `reading.py`: the date and amount on a receipt, suggested while it is booked; nothing is stored for it
- `admin.py`: connecting, choosing the kinds, disconnecting (Settings › Docs)
"""
