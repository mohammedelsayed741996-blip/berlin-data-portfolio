"""Build and execute the project notebooks without Jupyter.

Each code cell runs in one shared namespace, like a kernel, and its printed
output, last expression and images are saved as real notebook outputs, so the
files open with results in Jupyter, on GitHub and in Google Colab.

Run from the project folder:  python scripts/build_notebooks.py
"""

from __future__ import annotations

import ast
import base64
import contextlib
import io
import json
import os
from pathlib import Path

os.environ.setdefault("MPLBACKEND", "Agg")
PROJECT = Path(__file__).resolve().parents[1]
NB_DIR = PROJECT / "notebooks"
BASE = "https://colab.research.google.com/github/mohammedelsayed741996-blip/berlin-data-portfolio/blob/main/pharma/commercial-effectiveness-analytics/notebooks"

SETUP = """import os, sys, subprocess, warnings
from pathlib import Path

REPO = "https://github.com/mohammedelsayed741996-blip/berlin-data-portfolio.git"
PROJECT = "pharma/commercial-effectiveness-analytics"

if "google.colab" in sys.modules:
    if not Path("/content/berlin-data-portfolio").exists():
        subprocess.run(["git", "clone", "--depth", "1", REPO, "/content/berlin-data-portfolio"], check=True)
    os.chdir(f"/content/berlin-data-portfolio/{PROJECT}")
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "xlsxwriter"], check=True)
else:
    here = Path.cwd()
    while not (here / "src" / "commex").exists() and here != here.parent:
        here = here.parent
    os.chdir(here)

sys.path.insert(0, str(Path.cwd() / "src"))
warnings.filterwarnings("ignore")
import pandas as pd
pd.set_option("display.max_columns", 20)
pd.set_option("display.width", 160)
pd.set_option("display.max_colwidth", 80)
from IPython.display import Image, display
print("Project folder:", Path.cwd().name)"""


def md(text: str) -> dict:
    return {"cell_type": "markdown", "metadata": {}, "source": text.strip("\n")}


def code(text: str) -> dict:
    return {"cell_type": "code", "metadata": {}, "source": text.strip("\n"), "execution_count": None, "outputs": []}


def badge(name: str) -> str:
    return f"[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)]({BASE}/{name})"


LOAD = """from commex import generate as G, segment as S, kpi as K, territory as T, response as R, llm as L
from commex.config import REP_CAPACITY_CALLS
d = G.load()
seg = S.segment(d["hcp"])
print({k: len(v) for k, v in d.items()})"""

NB1 = [
    md(f"""# 1. Segmentation and territory KPIs

{badge("01_segmentation_and_kpis.ipynb")}

Lindenhof Pharma and its diabetes product Velorin are invented. 6,200 doctors appear only as pseudonymous IDs; prescriptions exist only per brick (region), as German market data is delivered. Everything is synthetic."""),
    code(SETUP),
    code(LOAD),
    md("## Potential x adoption\n\nPotential: patients per quarter ranked within the specialty (top 20% High, next 30% Mid). Adoption: the rep-assessed adoption ladder."),
    code("""seg.pivot_table(index="potential_tier", columns="adoption_tier", values="segment", aggfunc="first").reindex(["High", "Mid", "Low"])[["Low", "Mid", "High"]]"""),
    code("""seg.segment.value_counts().sort_index()"""),
    md("## Where the calls go"),
    code("""S.call_allocation(seg, d["calls"]).round(3)"""),
    code("""display(Image("outputs/figures/call_allocation.png"))"""),
    md("## Territory scorecard (SQL views on SQLite)"),
    code("""con = K.connect(d, seg)
print(open("sql/views.sql").read()[:900])"""),
    code("""K.scorecard(con)[["territory_id", "region", "growth", "share_l12m", "ab_reach", "ab_frequency", "share_of_calls_on_d", "calls_vs_plan"]].head(12)"""),
]

NB2 = [
    md(f"""# 2. Territory alignment and call response

{badge("02_territory_alignment_and_response.ipynb")}

Workload per brick is the planned calls for its doctors. The optimiser moves border bricks between neighbouring territories in the same region until every representative is close to the regional mean."""),
    code(SETUP),
    code(LOAD),
    code("""wl = T.workload(d["bricks"], seg)
a0 = d["bricks"].set_index("brick_id").territory_id
a1, moves = T.optimise(d["bricks"], d["territories"], wl, tolerance=0.10)
before = T.summary(d["bricks"], a0, wl, d["territories"], REP_CAPACITY_CALLS)
after = T.summary(d["bricks"], a1, wl, d["territories"], REP_CAPACITY_CALLS)
print("bricks moved:", int((a1 != a0).sum()))
{k: round(v, 3) for k, v in T.compare(before, after).items()}"""),
    code("""display(Image("outputs/figures/territory_balance.png"))"""),
    md("Balancing inside regions cannot fix the gap between regions. The workload justifies a different split of the 24 representatives:"),
    code("""T.headcount(after, REP_CAPACITY_CALLS).round(2)"""),
    code("""pd.read_csv("outputs/alignment_options.csv")"""),
    md("## Do calls move market share?\n\nBrick-month panel, share on log(1 + calls per doctor in the last three months), with brick and month fixed effects."),
    code("""p = R.panel(d["sales"], d["calls"], d["hcp"])
fit = R.fit(p)
fit"""),
    md("Without fixed effects the estimate nearly doubles, because calls and share both rise over time. The fixed-effects estimate is close to the response built into the data (0.035)."),
    code("""display(Image("outputs/figures/call_response.png"))"""),
]

NB3 = [
    md(f"""# 3. LLM use cases and compliance

{badge("03_llm_use_cases_and_compliance.ipynb")}

Three prompts in German (`prompts/`), a guard that only lets pseudonymous fields into a prompt, a compliance check for generated text, and an evaluation set for turning call notes into CRM fields. No model is called here; the harness accepts any function that takes a note and returns the fields."""),
    code(SETUP),
    code(LOAD),
    code("""row = seg.iloc[0]
print(L.briefing_prompt({"hcp_id": row.hcp_id, "specialty": row.specialty, "segment": row.segment, "adoption_ladder": row.adoption_ladder,
                         "practice_type": row.practice_type})[:900])"""),
    code("""try:
    L.briefing_prompt({"hcp_id": row.hcp_id, "name": "Dr. Beispiel"})
except ValueError as e:
    print("blocked:", e)"""),
    md("## Compliance check on generated text"),
    code("""for t in ["Velorin wird einmal wöchentlich injiziert.", "Velorin ist das beste Mittel, auch für Kinder.", "Bitte Dr. Schulz unter 030 1234567 anrufen."]:
    print(L.compliance(t), "<-", t)"""),
    md("## Call notes to CRM fields\n\nThe keyword rules handle notes written in the expected phrasing, and fail on notes written the way reps actually type. The number that matters is missed adverse events: each must reach drug safety within 24 hours."),
    code("""messy = L.eval_set(messy=True)
messy.head(4)"""),
    code("""pd.DataFrame({"clean notes": L.evaluate(L.baseline_extractor), "messy notes": L.evaluate(L.baseline_extractor, messy)})"""),
    code("""display(Image("outputs/figures/llm_extraction_eval.png"))"""),
]

class _CapturedImage:
    def __init__(self, filename: str) -> None:
        self.data = Path(filename).read_bytes()


def _execute(cells: list[dict], workdir: Path) -> None:
    """Run code cells in a shared namespace and store their outputs."""
    shown: list = []
    # Stand-ins for IPython.display; the import line is skipped when executing here.
    ns: dict = {"__name__": "__main__", "Image": lambda filename: _CapturedImage(filename),
                "display": lambda obj: shown.append(obj)}
    old_cwd = os.getcwd()
    os.chdir(workdir)
    count = 0
    try:
        for cell in cells:
            if cell["cell_type"] != "code":
                continue
            count += 1
            shown.clear()
            src = cell["source"].replace("from IPython.display import Image, display", "pass")
            tree = ast.parse(src)
            last_expr = None
            if tree.body and isinstance(tree.body[-1], ast.Expr):
                last_expr = ast.Expression(tree.body.pop().value)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                exec(compile(tree, f"<cell {count}>", "exec"), ns)
                result = eval(compile(last_expr, f"<cell {count}>", "eval"), ns) if last_expr else None
            outputs = []
            printed = buf.getvalue()
            for obj in list(shown):
                outputs.append(_display_output(obj))
            if printed:
                # Keep print output ahead of images, like a real kernel would for this code.
                outputs.insert(0, {"name": "stdout", "output_type": "stream", "text": printed})
            if result is not None:
                out = _display_output(result)
                out["output_type"] = "execute_result"
                out["execution_count"] = count
                outputs.append(out)
            cell["outputs"] = outputs
            cell["execution_count"] = count
    finally:
        os.chdir(old_cwd)


def _display_output(obj) -> dict:
    if isinstance(obj, _CapturedImage):
        return {"output_type": "display_data", "metadata": {},
                "data": {"image/png": base64.b64encode(obj.data).decode(), "text/plain": "<IPython.core.display.Image object>"}}
    data = {"text/plain": repr(obj)}
    if hasattr(obj, "_repr_html_"):
        html = obj._repr_html_()
        if html:
            data["text/html"] = html
    return {"output_type": "display_data", "metadata": {}, "data": data}


def _write(cells: list[dict], path: Path) -> None:
    for c in cells:
        lines = c["source"].splitlines(keepends=True)
        c["source"] = lines
        for o in c.get("outputs", []):
            if "text" in o:
                o["text"] = o["text"].splitlines(keepends=True)
            for k in ("text/plain", "text/html"):
                if k in o.get("data", {}):
                    o["data"][k] = o["data"][k].splitlines(keepends=True)
    nb = {
        "cells": cells,
        "metadata": {
            "colab": {"provenance": []},
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python", "version": "3.11"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    for i, c in enumerate(cells):
        c["id"] = f"cell-{i:02d}"
    path.write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    NB_DIR.mkdir(exist_ok=True)
    books = {
        "01_segmentation_and_kpis.ipynb": NB1,
        "02_territory_alignment_and_response.ipynb": NB2,
        "03_llm_use_cases_and_compliance.ipynb": NB3,
    }
    for name, cells in books.items():
        _execute(cells, NB_DIR)
        _write(cells, NB_DIR / name)
        print(f"built and executed {name}: {sum(c['cell_type'] == 'code' for c in cells)} code cells")


if __name__ == "__main__":
    main()
