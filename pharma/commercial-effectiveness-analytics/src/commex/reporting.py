"""Figures, the Excel KPI workbook and the German management deck."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from .config import CALL_PLAN, FIGURES, OUTPUTS, REP_CAPACITY_CALLS  # noqa: E402

BLUE, ORANGE, GREEN, YELLOW, PURPLE, GREY = "#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#8a5cd1", "#9a9893"
INK, MUTED, GRID, SURFACE = "#1d1d1b", "#5f5e5a", "#e4e3df", "#fcfcfb"
REGION_COLORS = {"Nordost": BLUE, "Nordwest": GREEN, "Suedost": ORANGE, "Suedwest": PURPLE}
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": MUTED, "xtick.color": MUTED,
                     "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False, "figure.facecolor": SURFACE,
                     "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE, "axes.titleweight": "bold", "axes.titlesize": 12,
                     "axes.titlelocation": "left"})


def _title(ax, title, sub):
    ax.set_title(title, color=INK, pad=24)
    ax.text(0, 1.02, sub, transform=ax.transAxes, color=MUTED, fontsize=9)


def _save(fig, name):
    fig.tight_layout()
    fig.savefig(FIGURES / name, dpi=150)
    plt.close(fig)


def figures(ctx):
    FIGURES.mkdir(parents=True, exist_ok=True)

    # 1. call allocation
    al = ctx["alloc"]
    fig, ax = plt.subplots(figsize=(8.6, 4.4))
    x = np.arange(len(al))
    for k, (col, lab, c) in enumerate([("share_of_patients", "Share of patients (potential)", GREY), ("share_of_calls_plan", "Share of calls in the plan", BLUE),
                                       ("share_of_calls_actual", "Share of calls made, last 12 months", ORANGE)]):
        ax.bar(x + (k - 1) * 0.26, al[col] * 100, width=0.25, color=c, label=lab)
        for i, v in enumerate(al[col] * 100):
            ax.text(i + (k - 1) * 0.26, v + 0.8, f"{v:.0f}", ha="center", fontsize=8.5, color=INK)
    ax.set_xticks(x, [f"Segment {s}\n({CALL_PLAN[s]} calls/yr planned)" for s in al.segment])
    ax.set_ylabel("%")
    ax.legend(frameon=False, fontsize=9, ncols=3, loc="upper center", bbox_to_anchor=(0.5, -0.17))
    ax.grid(axis="y", color=GRID)
    ax.set_axisbelow(True)
    d = al.set_index("segment").share_of_calls_actual["D"]
    _title(ax, "Calls follow habit, not potential", f"{d:.0%} of calls go to D doctors, who have no call plan; A doctors get about as many calls as anyone else")
    _save(fig, "call_allocation.png")

    # 2. segmentation matrix
    seg = ctx["seg"]
    t = seg.pivot_table(index="potential_tier", columns="adoption_tier", values="hcp_id", aggfunc="count").reindex(index=["High", "Mid", "Low"], columns=["Low", "Mid", "High"])
    from .segment import MATRIX
    fig, ax = plt.subplots(figsize=(6.4, 4.6))
    seg_col = {"A": PURPLE, "B": BLUE, "C": GREEN, "D": GREY}
    for i, p in enumerate(t.index):
        for j, a in enumerate(t.columns):
            s = MATRIX[(p, a)]
            ax.add_patch(plt.Rectangle((j, 2 - i), 0.96, 0.96, color=seg_col[s], alpha=0.85))
            ax.text(j + 0.48, 2 - i + 0.58, s, ha="center", va="center", color="white", fontsize=18, fontweight="bold")
            ax.text(j + 0.48, 2 - i + 0.28, f"{int(t.loc[p, a]):,} HCPs", ha="center", va="center", color="white", fontsize=9)
    ax.set_xlim(0, 3)
    ax.set_ylim(0, 3)
    ax.set_xticks([0.48, 1.48, 2.48], ["Low (1-2)", "Mid (3)", "High (4-5)"])
    ax.set_yticks([2.48, 1.48, 0.48], ["High\n(top 20%)", "Mid\n(next 30%)", "Low"])
    ax.set_xlabel("Adoption ladder (rep assessment)")
    ax.set_ylabel("Patient potential within specialty")
    ax.spines[:].set_visible(False)
    _title(ax, "Segmentation: potential x adoption", "A = grow, B = maintain and develop, C = keep warm, D = no call plan")
    _save(fig, "segmentation_matrix.png")

    # 3. territory balance before/after
    b, a = ctx["terr_before"].set_index("territory_id"), ctx["terr_after"].set_index("territory_id")
    order = b.sort_values(["region", "workload"]).index
    fig, ax = plt.subplots(figsize=(11, 4.6))
    xs = np.arange(len(order))
    for i, tid in enumerate(order):
        ax.plot([i, i], [b.workload[tid], a.workload[tid]], color=GRID, linewidth=2, zorder=1)
    ax.scatter(xs, b.workload[order], color=GREY, s=36, label="Current alignment", zorder=2)
    ax.scatter(xs, a.workload[order], color=[REGION_COLORS[r] for r in a.region[order]], s=46, label="After rebalancing (colour = region)", zorder=3)
    ax.axhline(REP_CAPACITY_CALLS, color=ORANGE, linestyle="--", linewidth=1)
    ax.text(len(order) - 0.5, REP_CAPACITY_CALLS + 60, "capacity of one rep", color=ORANGE, fontsize=8.5, ha="right")
    ax.set_xticks(xs, order, rotation=90, fontsize=8)
    ax.set_ylabel("Planned calls per year")
    ax.legend(frameon=False, loc="upper left", fontsize=9)
    ax.grid(axis="y", color=GRID)
    c = ctx["terr_compare"]
    _title(ax, "Territory workload before and after rebalancing", f"Spread between territories (CV) {c['workload_cv_before']:.2f} -> {c['workload_cv_after']:.2f}; "
           f"{ctx['bricks_moved']} of {len(ctx['d']['bricks'])} bricks move; within each region every rep is now within "
           f"{ctx['options'].set_index('tolerance').max_deviation_in_region[0.10]:.0%} of the regional mean")
    _save(fig, "territory_balance.png")

    # 4. map of bricks after alignment
    br = ctx["d"]["bricks"].set_index("brick_id")
    moved = set(m["brick_id"] for m in ctx["moves"])
    fig, ax = plt.subplots(figsize=(6.2, 7.2))
    for r, g in br.groupby("region"):
        ax.scatter(g.lon, g.lat, s=8 + g.population_k / 4, color=REGION_COLORS[r], alpha=0.55, label=r, edgecolor="none")
    mv = br.loc[list(moved)]
    ax.scatter(mv.lon, mv.lat, s=26, facecolor="none", edgecolor=INK, linewidth=0.9, label="Brick moved to another territory")
    tb = ctx["d"]["territories"]
    ax.scatter(tb.base_lon, tb.base_lat, marker="^", s=50, color=INK, label="Rep base")
    ax.set_aspect(1 / 0.62)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.spines[:].set_visible(False)
    ax.legend(frameon=False, fontsize=8, loc="lower left")
    _title(ax, "Bricks by region", "Synthetic geography; size = population")
    _save(fig, "territory_map.png")

    # 5. response
    p, fit = ctx["panel"], ctx["fit"]
    d = p[["brick_id", "month", "x", "share"]].copy()
    for col in ("x", "share"):
        d[col] = d[col] - d.groupby("brick_id")[col].transform("mean") - d.groupby("month")[col].transform("mean") + d[col].mean()
    d["bin"] = pd.qcut(d.x, 20, labels=False, duplicates="drop")
    bins = d.groupby("bin").agg(x=("x", "mean"), share=("share", "mean"))
    fig, ax = plt.subplots(figsize=(7.6, 4.4))
    ax.scatter(bins.x, bins.share * 100, color=BLUE, s=36, zorder=3)
    xx = np.linspace(bins.x.min(), bins.x.max(), 20)
    ax.plot(xx, (bins.share.mean() + fit["fe_beta"] * (xx - bins.x.mean())) * 100, color=BLUE, linewidth=1.6)
    ax.set_xlabel("log(1 + calls per HCP in the last 3 months), brick and month effects removed")
    ax.set_ylabel("Velorin share, brick and month effects removed (%)")
    ax.grid(color=GRID)
    _title(ax, "More calls, more share, with diminishing returns",
           f"Fixed-effects slope {fit['fe_beta'] * 100:.2f} share points per log unit; a naive regression says {fit['pooled_beta'] * 100:.2f}")
    _save(fig, "call_response.png")

    # 6. LLM evaluation
    e1, e2 = ctx["llm_clean"], ctx["llm_messy"]
    fields = ["themen", "einwand", "naechster_schritt", "adoption_ladder_aenderung", "all_fields"]
    labels = ["Topics", "Objection", "Next step", "Adoption change", "All fields right"]
    fig, ax = plt.subplots(figsize=(8.4, 4.2))
    x = np.arange(len(fields))
    ax.bar(x - 0.2, [e1[f] * 100 for f in fields], width=0.38, color=GREY, label="Notes written like the rules expect")
    ax.bar(x + 0.2, [e2[f] * 100 for f in fields], width=0.38, color=ORANGE, label="Notes written the way reps type")
    for i, f in enumerate(fields):
        ax.text(i - 0.2, e1[f] * 100 + 1.5, f"{e1[f]:.0%}", ha="center", fontsize=8.5, color=INK)
        ax.text(i + 0.2, e2[f] * 100 + 1.5, f"{e2[f]:.0%}", ha="center", fontsize=8.5, color=INK)
    ax.set_xticks(x, labels)
    ax.set_ylabel("Accuracy (%)")
    ax.set_ylim(0, 112)
    ax.legend(frameon=False, fontsize=9, ncols=2, loc="upper center", bbox_to_anchor=(0.5, -0.12))
    ax.grid(axis="y", color=GRID)
    ax.set_axisbelow(True)
    _title(ax, "Keyword rules break on real call notes", f"On messy notes the rules missed {e2['adverse_events_missed']} adverse-event mentions. "
           "Any LLM replacing them must miss none")
    _save(fig, "llm_extraction_eval.png")


def excel(ctx):
    path = OUTPUTS / "commercial_effectiveness_kpis.xlsx"
    with pd.ExcelWriter(path, engine="xlsxwriter") as xw:
        wb = xw.book
        pct = wb.add_format({"num_format": "0.0%"})
        sc = ctx["scorecard"]
        sc.to_excel(xw, sheet_name="Territory scorecard", index=False)
        ws = xw.sheets["Territory scorecard"]
        ws.set_column(0, len(sc.columns), 14)
        n = len(sc)
        for col in ["growth", "share_l12m", "ab_reach", "share_of_calls_on_d", "f2f_share", "calls_vs_plan"]:
            j = sc.columns.get_loc(col)
            ws.set_column(j, j, 14, pct)
            ws.conditional_format(1, j, n, j, {"type": "3_color_scale", "min_color": "#f8d7cc", "mid_color": "#fcfcfb", "max_color": "#d3eedf"}
                                  if col != "share_of_calls_on_d" else {"type": "3_color_scale", "min_color": "#d3eedf", "mid_color": "#fcfcfb", "max_color": "#f8d7cc"})
        ws.freeze_panes(1, 1)
        ctx["alloc"].to_excel(xw, sheet_name="Call allocation", index=False)
        ctx["terr_before"].merge(ctx["terr_after"][["territory_id", "bricks", "workload", "utilisation", "mean_km"]], on="territory_id",
                                 suffixes=("_now", "_new")).to_excel(xw, sheet_name="Territory alignment", index=False)
        pd.DataFrame(ctx["moves"]).to_excel(xw, sheet_name="Brick moves", index=False)
        ctx["headcount"].to_excel(xw, sheet_name="Headcount by region", index=False)
        ctx["mv"].head(60).to_excel(xw, sheet_name="Value of an extra call", index=False)
        for s in ["Call allocation", "Territory alignment", "Brick moves", "Headcount by region", "Value of an extra call"]:
            xw.sheets[s].set_column(0, 15, 15)
    return path


def deck(ctx):
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.util import Inches, Pt

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]
    navy, ink, muted = RGBColor(0x10, 0x1E, 0x3A), RGBColor(0x1D, 0x1D, 0x1B), RGBColor(0x5F, 0x5E, 0x5A)

    def text(sl, x, y, w, h, s, size=16, bold=False, color=ink):
        tf = sl.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)).text_frame
        tf.word_wrap = True
        for i, line in enumerate(s if isinstance(s, list) else [s]):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.text, p.font.size, p.font.bold, p.font.color.rgb = line, Pt(size), bold, color
            p.space_after = Pt(8)

    def slide(title, msg, bullets=None, image=None, w=7.4):
        sl = prs.slides.add_slide(blank)
        text(sl, 0.6, 0.35, 12, 0.6, title, 26, True, navy)
        text(sl, 0.6, 1.0, 12, 0.6, msg, 15, False, muted)
        if image:
            sl.shapes.add_picture(str(FIGURES / image), Inches(0.6), Inches(1.75), width=Inches(w))
        if bullets:
            text(sl, 0.6 + (w + 0.3 if image else 0), 1.9, 12.1 - (w + 0.3 if image else 0), 5, [f"• {b}" for b in bullets], 14)
        text(sl, 0.6, 7.0, 12, 0.3, "Fiktives Unternehmen und Produkt, synthetische und pseudonymisierte Daten · github.com/mohammedelsayed741996-blip/berlin-data-portfolio", 9, False, muted)

    sl = prs.slides.add_slide(blank)
    bg = sl.shapes.add_shape(1, 0, 0, prs.slide_width, prs.slide_height)
    bg.fill.solid()
    bg.fill.fore_color.rgb = navy
    bg.line.fill.background()
    text(sl, 0.8, 2.3, 11.5, 1.2, "Commercial Effectiveness: Segmentierung, Gebiete und KI im Vertrieb", 34, True, RGBColor(255, 255, 255))
    text(sl, 0.8, 3.7, 11.5, 1.0, "Lindenhof Pharma (fiktiv) · Velorin (fiktiv), Typ-2-Diabetes · 24 Gebiete, 6.200 Ärztinnen und Ärzte, Nov 2024 bis Okt 2026", 17, False, RGBColor(0xC8, 0xCD, 0xD7))
    text(sl, 0.8, 6.6, 11.5, 0.5, "Alle Daten synthetisch. Ärzte nur als pseudonyme IDs, Verordnungen nur auf Brick-Ebene.", 12, False, RGBColor(0xC8, 0xCD, 0xD7))

    al = ctx["alloc"].set_index("segment")
    slide("Besuche folgen Gewohnheit, nicht Potenzial",
          f"{al.share_of_calls_actual['D']:.0%} der Besuche gehen an D-Ärzte ohne Besuchsplan; A-Ärzte werden kaum häufiger besucht als andere",
          [f"Segmentierung nach Patientenpotenzial (innerhalb der Fachrichtung) und Adoption Ladder",
           f"A: {int(al.hcps['A'])} Ärzte mit {al.share_of_patients['A'] * 100:.0f} % der Patienten, Plan 12 Besuche pro Jahr",
           f"Tatsächlich {al.calls_per_hcp_actual['A']:.1f} Besuche pro A-Arzt und {al.calls_per_hcp_actual['D']:.1f} pro D-Arzt".replace(".", ","),
           "Empfehlung: Besuchsplan pro Segment im CRM hinterlegen und monatlich die Abweichung zeigen"], "call_allocation.png", 7.2)
    c = ctx["terr_compare"]
    hc = ctx["headcount"].set_index("region")
    slide("Gebiete: gleiche Arbeit für alle Außendienstler",
          f"Streuung der Arbeitslast zwischen Gebieten von {c['workload_cv_before']:.2f} auf {c['workload_cv_after']:.2f} gesenkt (Variationskoeffizient)".replace(".", ","),
          [f"{ctx['bricks_moved']} von {len(ctx['d']['bricks'])} Bricks wechseln das Gebiet; Regionen bleiben unverändert",
           f"Innerhalb jeder Region liegt jedes Gebiet nun höchstens {ctx['options'].set_index('tolerance').max_deviation_in_region[0.10] * 100:.0f} % vom Regionsmittel entfernt",
           f"{ctx['result']['territory']['hcps_changing_rep']:,} Ärzte bekommen einen neuen Ansprechpartner; selbst bei 30 % Toleranz wären es noch "
           f"{ctx['options'].set_index('tolerance').hcps_changing_rep[0.30]:,}: der alte Zuschnitt ist stark verschoben".replace(",", "."),
           f"Preis dafür: mittlere Anfahrt steigt von {c['mean_km_before']:.0f} auf {c['mean_km_after']:.0f} km",
           f"Zwischen Regionen bleibt ein Ungleichgewicht: Nordost bräuchte {int(hc.justified_reps['Nordost'])} statt {int(hc.reps['Nordost'])} Außendienstler, "
           f"Südost {int(hc.justified_reps['Suedost'])} statt {int(hc.reps['Suedost'])}"], "territory_balance.png", 7.6)
    f = ctx["fit"]
    slide("Wirkt der Außendienst?", "Marktanteil steigt mit der Besuchsintensität, mit abnehmendem Grenznutzen",
          [f"Schätzung mit Brick- und Monatseffekten: +{f['fe_beta'] * 100:.1f} Prozentpunkte Marktanteil pro Log-Einheit Besuchsintensität".replace(".", ","),
           f"Eine einfache Regression ohne diese Effekte zeigt fast das Doppelte ({f['pooled_beta'] * 100:.1f}), weil sie den Markttrend mitzählt".replace(".", ","),
           "Beobachtungsdaten: vor einer großen Umschichtung mit einem Test in vergleichbaren Bricks bestätigen",
           "Der Zusatznutzen eines Besuchs ist dort am höchsten, wo heute wenig besucht wird"], "call_response.png", 6.6)
    e2 = ctx["llm_messy"]
    slide("KI im Vertrieb: erst messen, dann einsetzen", "Besuchsnotizen automatisch ins CRM übertragen, mit einem Prüfstand für jedes Modell",
          ["Prompts für Besuchsvorbereitung, Notizen und KPI-Kommentare auf Deutsch, nur mit pseudonymen Feldern",
           "Compliance-Prüfung jeder generierten Antwort: Off-Label, Superlative, Herabsetzung von Wettbewerbern, personenbezogene Daten",
           f"Schlüsselwort-Regeln scheitern an echten Notizen: {e2['adverse_events_missed']} Hinweise auf Nebenwirkungen übersehen",
           "Ein Sprachmodell kommt nur in den Einsatz, wenn es auf demselben Prüfstand keinen einzigen Nebenwirkungshinweis übersieht"],
          "llm_extraction_eval.png", 7.0)
    slide("Empfehlungen und nächste Schritte", "Was ich in den ersten Wochen mit dem Team angehen würde",
          ["Segmente und Besuchsplan ins CRM übernehmen; monatlicher Report zu Reichweite und Frequenz bei A- und B-Ärzten",
           "Neuzuschnitt der Gebiete mit den Regionalleitern prüfen, Bricks mit langjährigen Arztbeziehungen ausnehmen",
           "Personalplanung: zwei Stellen von Nordwest und Südost nach Nordost verlagern",
           "Testdesign für Besuchsfrequenz in vergleichbaren Bricks, bevor Budgets verschoben werden",
           "Pilot für KI-gestützte Besuchsnotizen mit Prüfstand und Meldeweg für Nebenwirkungen",
           "KPI-Versand per Power Automate (Entwurf in docs/power_automate_flow.md)"])
    path = OUTPUTS / "management_summary_de.pptx"
    prs.save(path)
    return path
