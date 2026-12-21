"""The prompt a club gives an AI assistant to improve the wording of its generated privacy notice (plan: "ein
Prompt-Text für eine KI"). It carries the facts of the app, the answers of the questionnaire and the generated draft;
nothing from the member list (facts.py reads settings only, and the draft is made from those two). A generated
document in two languages, kept here as a whole like setup_prompt.py.
"""

import json

from .answers import Answers
from .facts import Facts

_EN = """You help a sports club in Germany with its privacy notice under the GDPR (Art. 13 and 14). Below are the
facts of its club software (which parts are used and how they are set up), the answers of the club's board, and a
draft that the software generated from both.

Your task:
1. Improve the wording of the draft: clear, friendly, plain language for members and parents, correct legal terms.
   Keep the structure (controller, purposes and legal bases, recipients, third countries, retention, rights, right
   to complain, whether data must be given, automated decisions).
2. Do not invent processing, recipients or legal bases that the facts and answers do not show. If something seems
   to be missing or wrong (e.g. a legal basis that does not fit, a recipient the club probably has), do not add it
   silently: list it under "Open questions for the board" at the end.
3. Keep every fact: retention periods, names, addresses, providers, the supervisory authority. Keep placeholders in
   […] and mention them in the open questions.
4. In German, address the reader as the facts say (address_form: "sie" formally, "du" informally), as the draft does.
5. Keep the note at the top that the text is a template and not legal advice.
6. Answer with the improved notice in Markdown (headings with #, lists with -, no HTML), in {language}, followed by
   the open questions.

Facts of the software (JSON):
{facts}

Answers of the board (JSON):
{answers}

Draft:
{draft}
"""

_DE = """Du hilfst einem Sportverein in Deutschland bei seiner Datenschutzerklärung nach der DSGVO (Art. 13 und 14).
Unten stehen die Fakten seiner Vereinssoftware (welche Teile genutzt werden und wie sie eingestellt sind), die
Angaben des Vorstands und ein Entwurf, den die Software aus beidem erzeugt hat.

Deine Aufgabe:
1. Verbessere die Formulierung des Entwurfs: klar, freundlich, verständlich für Mitglieder und Eltern, mit korrekten
   Fachbegriffen. Behalte den Aufbau (Verantwortlicher, Zwecke und Rechtsgrundlagen, Empfänger, Drittländer,
   Speicherdauer, Rechte, Beschwerderecht, Pflicht zur Angabe, automatisierte Entscheidungen).
2. Erfinde keine Verarbeitungen, Empfänger oder Rechtsgrundlagen, die Fakten und Angaben nicht zeigen. Scheint etwas
   zu fehlen oder falsch zu sein (z. B. eine unpassende Rechtsgrundlage, ein Empfänger, den der Verein vermutlich
   hat), ergänze es nicht stillschweigend, sondern liste es am Ende unter „Offene Fragen an den Vorstand“.
3. Behalte alle Fakten: Speicherfristen, Namen, Adressen, Anbieter, die Aufsichtsbehörde. Platzhalter in […] bleiben
   stehen und kommen in die offenen Fragen.
4. Sprich die Leser auf Deutsch so an, wie es in den Fakten steht (address_form: "sie" förmlich, "du" informell) und
   wie der Entwurf es tut.
5. Behalte den Hinweis oben, dass der Text eine Vorlage und keine Rechtsberatung ist.
6. Antworte mit der verbesserten Erklärung in Markdown (Überschriften mit #, Listen mit -, kein HTML) auf {language},
   danach die offenen Fragen.

Fakten der Software (JSON):
{facts}

Angaben des Vorstands (JSON):
{answers}

Entwurf:
{draft}
"""

_LANGUAGE = {"en": {"en": "English", "de": "German"}, "de": {"en": "Englisch", "de": "Deutsch"}}


def build(facts: Facts, answers: Answers, draft: str, lang: str, target: str) -> str:
    """The prompt in `lang` (the board's language) asking for the notice in `target`."""
    template = _DE if lang == "de" else _EN
    return template.format(language=_LANGUAGE["de" if lang == "de" else "en"][target],
                           facts=json.dumps(facts.model_dump(), ensure_ascii=False, indent=1),
                           answers=json.dumps(answers.model_dump(), ensure_ascii=False, indent=1), draft=draft)
