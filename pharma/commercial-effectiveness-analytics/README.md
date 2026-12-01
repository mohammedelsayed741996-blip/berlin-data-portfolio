# Pharma commercial effectiveness: segmentation, territories and AI in sales

The analyses a commercial effectiveness team runs for a field force: which doctors to visit and how often, whether the representatives actually do that, whether the territories give everyone a fair workload, whether calls move sales, and how to bring LLM tools into sales work without creating compliance or safety problems.

Everything is synthetic. Lindenhof Pharma and its diabetes injectable Velorin are invented, and so are the 24 territories, 420 bricks, 6,200 doctors and 88,884 calls. Doctors appear only as pseudonymous IDs with specialty and practice attributes. Prescription sales exist only per brick (region), which is how German market data is delivered. [docs/data_protection.md](docs/data_protection.md) explains the choices.

| Notebook | What it shows | Open |
|---|---|---|
| 1. Segmentation and KPIs | potential x adoption segments, call allocation against plan, territory scorecard from SQL views | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/mohammedelsayed741996-blip/berlin-data-portfolio/blob/main/pharma/commercial-effectiveness-analytics/notebooks/01_segmentation_and_kpis.ipynb) |
| 2. Territory alignment and response | workload rebalancing, headcount by region, call response with fixed effects | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/mohammedelsayed741996-blip/berlin-data-portfolio/blob/main/pharma/commercial-effectiveness-analytics/notebooks/02_territory_alignment_and_response.ipynb) |
| 3. LLM use cases and compliance | German prompts, a guard on prompt inputs, a compliance check, an evaluation set for call notes | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/mohammedelsayed741996-blip/berlin-data-portfolio/blob/main/pharma/commercial-effectiveness-analytics/notebooks/03_llm_use_cases_and_compliance.ipynb) |

## Kurzfassung (Deutsch)

Die Segmentierung nach Patientenpotenzial und Adoption Ladder zeigt: 17 % der Besuche gehen an D-Ärzte ohne Besuchsplan, während A-Ärzte mit einem Viertel des Patientenpotenzials nur 16 % der Besuche bekommen. Der Neuzuschnitt der Gebiete senkt die Streuung der Arbeitslast von 0,66 auf 0,25 (Variationskoeffizient); innerhalb jeder Region liegt jedes Gebiet danach höchstens 10 % vom Mittel entfernt. Dafür wechseln 112 von 420 Bricks das Gebiet. Die Wirkung der Besuche auf den Marktanteil ist mit Brick- und Monatseffekten nur halb so groß wie in einer einfachen Regression. Für KI im Vertrieb gibt es deutsche Prompts, eine Compliance-Prüfung und einen Prüfstand für Besuchsnotizen. Die Management-Präsentation (`outputs/management_summary_de.pptx`) ist auf Deutsch.

## Segmentation and where the calls go

Potential is a doctor's diabetes patients per quarter, ranked within the specialty: the top 20% are High and the next 30% Mid. Adoption comes from the adoption ladder that representatives record in the CRM. The two combine into segments with a call plan of 12, 8, 4 and 0 calls a year.

![Segmentation](outputs/figures/segmentation_matrix.png)

![Call allocation](outputs/figures/call_allocation.png)

| Segment | Doctors | Share of patients | Share of calls in the plan | Share of calls made | Calls per doctor |
|---|---|---|---|---|---|
| A (grow) | 882 | 25% | 31% | 16% | 8.0 |
| B (maintain) | 1,734 | 34% | 40% | 28% | 7.3 |
| C (keep warm) | 2,473 | 32% | 29% | 38% | 6.9 |
| D (no plan) | 1,111 | 9% | 0% | 17% | 6.9 |

Representatives visit almost everyone about seven times a year, so the highest-potential doctors get barely more attention than doctors with no call plan at all. The data generator builds this in on purpose, because it is the most common pattern in field data: calls follow relationships more than potential.

The territory scorecard comes from SQL views in [sql/views.sql](sql/views.sql). For each territory it reports:
- last-12-months growth and share, ranked within the region;
- reach and frequency on A/B targets;
- share of calls on D doctors;
- calls against plan.

The same definitions are in [powerbi/measures.dax](powerbi/measures.dax). Velorin grew 47% over the last 12 months to a 21.8% market share.

## Territory alignment

Workload is the planned calls for the doctors in each brick. The current alignment has drifted: the busiest territory has 18 times the workload of the quietest. The optimiser moves border bricks to neighbouring territories in the same region, preferring moves that add little travel, until every territory is within 10% of its regional mean.

![Territory balance](outputs/figures/territory_balance.png)

| | Before | After |
|---|---|---|
| Spread of workload between territories (CV) | 0.66 | 0.25 |
| Busiest / quietest territory | 18.2x | 2.1x |
| Largest gap to the regional mean | | 9.7% |
| Mean distance from rep base, weighted by workload | 53 km | 74 km |

The trade-off is disruption. 112 of 420 bricks change territory, so 2,036 doctors get a new representative. Relaxing the target to 30% still moves 99 bricks, which shows how far the old alignment has drifted. In practice I would phase the moves and exclude bricks with long-standing key relationships.

Balancing inside regions cannot fix the gap between regions. Nordost has 1,980 planned calls per representative and Suedost 1,039, so by workload the 24 positions would split 8 / 5 / 5 / 6 instead of 6 / 6 / 6 / 6.

## Do calls move market share?

Sales are only known per brick, so the model runs on a brick-month panel: share against log(1 + calls per doctor in the last three months), with brick and month fixed effects.

![Call response](outputs/figures/call_response.png)

The fixed-effects estimate is 3.47 share points per log unit (standard error 0.09). The response built into the generator is 3.5. A plain regression without fixed effects says 6.79, almost double, because calls and share both rose over the two years. The log form means an extra call is worth most where call intensity is low. This is still observational data; on real data I would confirm it with a planned test in matched bricks before moving budget.

## LLM use cases in sales

The job asks for evaluating tools like ChatGPT, Copilot or Claude for sales use cases. The project sets up the evaluation rather than calling a model:

- Three German prompts in [prompts/](prompts): pre-call briefing, call note to CRM fields, monthly KPI commentary.
- A guard that only lets pseudonymous fields into a prompt. Passing a name raises an error.
- A compliance check for generated text. It flags off-label claims, superlatives, disparaging competitors and personal data such as names, phone numbers and emails.
- An evaluation set of labelled German call notes, with a harness that scores any extractor: keyword rules today, an LLM call tomorrow.

![LLM evaluation](outputs/figures/llm_extraction_eval.png)

Keyword rules get 95% of notes fully right when the notes use the expected phrasing, and 0% when they are written the way representatives type ("Pat. klagt über Brechreiz", "2 Starterpacks"). On those notes the rules missed all 18 mentions of a possible adverse event. Every such mention must reach drug safety within 24 hours. So the release rule for any model is zero missed adverse events on this set, whatever its other accuracy.

## Outputs

| File | For |
|---|---|
| `outputs/management_summary_de.pptx` | management, in German: six slides from segmentation to recommendations |
| `outputs/commercial_effectiveness_kpis.xlsx` | territory scorecard with conditional formatting, call allocation, alignment, brick moves, headcount |
| `powerbi/` | DAX measures, Power Query for the call log, model notes |
| [docs/power_automate_flow.md](docs/power_automate_flow.md) | a design for monthly KPI distribution with a compliance gate |

There is no .pbix file and no running flow, because the repository was built on Linux without Power BI Desktop or a Microsoft 365 tenant.

## Run it

```bash
pip install -r requirements.txt
PYTHONPATH=src python -m pytest -q                      # 15 tests, data regenerated in a temp folder
PYTHONPATH=src python -m commex.pipeline --regenerate   # everything into outputs/
PYTHONPATH=src python scripts/build_notebooks.py
```

## Layout

```
src/commex/
  generate.py    synthetic bricks, pseudonymous HCP master, CRM calls, brick-level sales
  segment.py     potential x adoption segments, call allocation against plan
  kpi.py         SQLite load and territory scorecard from sql/views.sql
  territory.py   workload, rebalancing optimiser, headcount by region
  response.py    brick-month panel, fixed-effects response, value of an extra call
  llm.py         prompt guard, compliance check, call-note evaluation set and harness
  reporting.py   figures, Excel workbook, German deck
  pipeline.py    one command for everything
prompts/         German prompt templates
sql/views.sql    territory month, growth, activity
```
