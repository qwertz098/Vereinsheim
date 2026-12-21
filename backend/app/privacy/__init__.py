"""Privacy notice generator (plan, "Datenschutzerklärung (DSGVO)": "Mitgelieferter Generator bzw. ein Prompt-Text für
eine KI, die Vereinsname und weitere Angaben abfragt und daraus eine brauchbare Datenschutzerklärung erstellt").

The app knows which modules are on and what each processes (`facts.py`); a questionnaire fills in what it cannot
know (`answers.py`: controller, data protection officer, hosting, providers, supervisory authority). `texts.py` writes
a privacy notice per GDPR Art. 13/14 in German and English, with a paragraph per module only when the module is on;
every module of `modules.MODULES` has one (a test fails for a new module without). `prompt.py` wraps the facts and the
draft into a prompt for an AI that improves the wording (never member data). Versions are stored (`schema.py`), can
be compared, and one is published as the club's privacy notice (`terms.publish_info`, page /terms/privacy). German texts
address the reader in the club's form (Sie or Du). It is a template, not legal advice.

- `authorities.py`: German supervisory authorities per federal state (non-public sector)
- `admin.py`: the commands (board only, tag "privacy")
"""
