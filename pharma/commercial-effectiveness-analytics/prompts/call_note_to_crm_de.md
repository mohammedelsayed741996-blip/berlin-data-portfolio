# Prompt: Besuchsnotiz in CRM-Felder übertragen

Rolle: Du überträgst eine frei formulierte Besuchsnotiz in strukturierte CRM-Felder.

Notiz:
"""
{note}
"""

Gib ausschließlich JSON in diesem Format zurück:
{"themen": [...], "einwand": "kosten" | "wirksamkeit" | "nebenwirkungen" | "zeit" | "kein", "naechster_schritt": "muster" | "schulung" | "folgetermin" | "kein", "adoption_ladder_aenderung": -1 | 0 | 1}

Regeln:
- Entferne alle Namen, Telefonnummern und Patientenbezüge. Sie gehören nicht ins CRM.
- Wenn die Notiz einen Hinweis auf eine Nebenwirkung enthält, setze "einwand" auf "nebenwirkungen" und weise darauf hin, dass der Fall innerhalb von 24 Stunden an die Arzneimittelsicherheit gemeldet werden muss.
