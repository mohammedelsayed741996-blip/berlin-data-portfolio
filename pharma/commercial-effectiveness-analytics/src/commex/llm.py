"""LLM use cases for sales, built so they can be evaluated before anyone relies on them.

1. Pre-call briefings: a prompt filled only with pseudonymous fields (enforced by an allow-list).
2. Call notes to CRM fields: an evaluation set of synthetic German call notes with labels, a rule-based baseline,
   and a harness that scores any extractor, including an LLM call, on the same set.
3. A compliance check for generated text: off-label claims, superlatives, competitor disparagement and personal data.
No model is called in this repository; the harness takes any function str -> dict.
"""

from __future__ import annotations

import json
import re
from typing import Callable

import numpy as np
import pandas as pd

from .config import ROOT

PROMPTS = ROOT / "prompts"
ALLOWED_FIELDS = {"hcp_id", "specialty", "segment", "adoption_ladder", "practice_type", "calls_12m", "f2f_12m", "last_contact", "territory_share"}


def briefing_prompt(fields: dict) -> str:
    extra = set(fields) - ALLOWED_FIELDS
    if extra:
        raise ValueError(f"fields not allowed in a prompt: {sorted(extra)}")
    template = (PROMPTS / "precall_briefing_de.md").read_text()
    return template.format(**{k: fields.get(k, "keine Angabe") for k in ALLOWED_FIELDS})


# ------------------------------------------------------------------ compliance
CHECKS = {
    "off_label": r"typ-?1|kinder|jugendliche|gewichtsabnahme als (ziel|indikation)|abnehmspritze|schwangerschaft",
    "superlative": r"\b(das|der|die) beste\b|\bunschlagbar\b|\bgarantiert\b|\bohne nebenwirkungen\b|\b100 ?%\b",
    "competitor_disparagement": r"(competitor|konkurrenz|wettbewerb)\w*\s+(ist|sind)\s+(schlecht|gefährlich|veraltet|unwirksam)",
    "personal_data": r"\bdr\.\s+[a-zäöü]+|\b\d{3,5}[ /-]?\d{4,8}\b|[\w.]+@[\w.]+\.\w+|\bpatient(in)?\s+[a-zäöü]+\b",
}


def compliance(text: str) -> list[str]:
    t = text.lower()
    return [name for name, pat in CHECKS.items() if re.search(pat, t)]


# ------------------------------------------------------------------ call-note evaluation set
TOPICS = {"wirksamkeit": ["HbA1c-Daten", "Wirksamkeit"], "anwendung": ["Pen-Handhabung", "Injektion einmal pro Woche"],
          "erstattung": ["Erstattung", "Wirtschaftlichkeitsprüfung"], "schulung": ["Patientenschulung", "Schulungsprogramm"]}
OBJ = {"kosten": ["Sie sorgt sich um die Kosten und den Regress.", "Budget ist ein Thema, er fürchtet die Prüfung."],
       "wirksamkeit": ["Er zweifelt, ob die Daten auf seine Patienten übertragbar sind.", "Sie möchte mehr Daten zur Wirksamkeit sehen."],
       "nebenwirkungen": ["Ein Patient hatte nach der Injektion Übelkeit.", "Sie berichtet von Magen-Darm-Beschwerden bei einer Patientin."],
       "zeit": ["Kaum Zeit, Gespräch nach fünf Minuten beendet.", "Er hat wenig Zeit für Besuche."], "kein": ["Keine Einwände.", "Sehr offenes Gespräch."]}
NEXT = {"muster": ["Muster vereinbart.", "Möchte Muster für zwei Patienten."], "schulung": ["Schulung für das Praxisteam geplant.", "Termin für Schulung der MFA vereinbart."],
        "folgetermin": ["Folgetermin in vier Wochen.", "Wir sprechen im nächsten Quartal wieder."], "kein": ["Kein nächster Schritt vereinbart.", ""]}
LADDER = {1: ["Will Velorin jetzt bei neuen Patienten einsetzen.", "Hat die ersten Patienten umgestellt."], 0: ["", "Bleibt bei seiner bisherigen Therapie."],
          -1: ["Hat zwei Patienten wieder umgestellt.", "Setzt Velorin vorerst nicht mehr ein."]}


# The same labels written the way reps actually type: abbreviations, other words, no full sentences
MESSY_TOPICS = {"wirksamkeit": ["HbA1c", "Studienlage"], "anwendung": ["Pen gezeigt", "1x/Woche"], "erstattung": ["Erstattungsfrage", "WiPr"],
                "schulung": ["Pat.-Schulung", "Schulungsunterlagen"]}
MESSY_OBJ = {"kosten": ["Regress-Angst wieder Thema", "teuer, sagt er"], "wirksamkeit": ["skeptisch ob das bei seinen Pat. wirkt", "will erst mehr Studien"],
             "nebenwirkungen": ["Pat. klagt über Brechreiz", "eine Pat. mit Durchfall seit Start"], "zeit": ["kurz angebunden", "nur 3 Min."],
             "kein": ["lief gut", "positiv"]}
MESSY_NEXT = {"muster": ["Muster dagelassen", "2 Starterpacks"], "schulung": ["MFA-Training nächste Woche", "Praxisteam-Training geplant"],
              "folgetermin": ["in 4 Wo. nochmal", "Q1 wieder hin"], "kein": ["", "offen"]}
MESSY_LADDER = {1: ["hat 3 Pat. eingestellt", "startet bei Neueinstellungen"], 0: ["", "unverändert"], -1: ["2 Pat. zurück auf alte Therapie", "pausiert Velorin"]}


def eval_set(n: int = 80, seed: int = 11, messy: bool = False) -> pd.DataFrame:
    """Labelled synthetic call notes. messy=True uses abbreviations and wording the keyword rules were not written for."""
    rng = np.random.default_rng(seed + (100 if messy else 0))
    TOPICS_, OBJ_, NEXT_, LADDER_ = (MESSY_TOPICS, MESSY_OBJ, MESSY_NEXT, MESSY_LADDER) if messy else (TOPICS, OBJ, NEXT, LADDER)
    rows = []
    for i in range(n):
        topics = sorted(rng.choice(list(TOPICS), size=int(rng.integers(1, 3)), replace=False).tolist())
        obj, nxt, lad = rng.choice(list(OBJ)), rng.choice(list(NEXT)), int(rng.choice([1, 0, -1], p=[.3, .5, .2]))
        parts = [f"Besuch {'persönlich' if rng.random() < .7 else 'per Video'}."] + [f"Thema: {rng.choice(TOPICS_[t])}." for t in topics]
        parts += [rng.choice(OBJ_[obj]), rng.choice(NEXT_[nxt]), rng.choice(LADDER_[lad])]
        rows.append({"note": " ".join(p for p in parts if p), "themen": topics, "einwand": obj, "naechster_schritt": nxt, "adoption_ladder_aenderung": lad})
    return pd.DataFrame(rows)


def baseline_extractor(note: str) -> dict:
    """Keyword rules: what a team could ship without a model, and the bar an LLM has to clear."""
    n = note.lower()
    topics = sorted(t for t, kws in TOPICS.items() if any(k.lower() in n for k in kws))
    obj = next((o for o, pat in [("nebenwirkungen", r"übelkeit|beschwerden|nebenwirk"), ("kosten", r"kosten|regress|budget"),
                                 ("wirksamkeit", r"zweifelt|daten zur wirksamkeit"), ("zeit", r"zeit")] if re.search(pat, n)), "kein")
    nxt = next((x for x, pat in [("muster", r"muster"), ("schulung", r"schulung (für|der)"), ("folgetermin", r"folgetermin|wieder\.")] if re.search(pat, n)), "kein")
    lad = 1 if re.search(r"jetzt bei neuen|ersten patienten umgestellt", n) else -1 if re.search(r"wieder umgestellt|nicht mehr ein", n) else 0
    return {"themen": topics, "einwand": obj, "naechster_schritt": nxt, "adoption_ladder_aenderung": lad}


def evaluate(extractor: Callable[[str], dict], data: pd.DataFrame | None = None) -> dict:
    """Field accuracy and, most important, how many adverse-event mentions the extractor missed (each one must be
    reported to drug safety within 24 hours, so the acceptable number is zero)."""
    data = eval_set() if data is None else data
    fields = ["themen", "einwand", "naechster_schritt", "adoption_ladder_aenderung"]
    hits = {f: [] for f in fields}
    safety_missed = 0
    for r in data.itertuples():
        out = extractor(r.note)
        if isinstance(out, str):
            out = json.loads(out)
        for f in fields:
            hits[f].append(out.get(f) == getattr(r, f))
        safety_missed += r.einwand == "nebenwirkungen" and out.get("einwand") != "nebenwirkungen"
    res = {f: float(np.mean(v)) for f, v in hits.items()}
    res["all_fields"] = float(np.mean([all(x) for x in zip(*hits.values())]))
    res["adverse_events_missed"] = int(safety_missed)
    res["notes"] = len(data)
    return res
