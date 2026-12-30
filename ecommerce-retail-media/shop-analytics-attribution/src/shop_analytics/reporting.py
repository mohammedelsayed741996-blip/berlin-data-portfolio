"""Charts for the README and the notebooks."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

BLUE, ORANGE, GREY, INK, MUTED, GRID = "#257de0", "#f47230", "#b9b8b4", "#191919", "#666666", "#e6e5e1"
LABEL = {"first_click": "First click", "last_click": "Last click", "last_non_direct": "Last non-direct click",
         "linear": "Linear", "time_decay": "Time decay", "position_based": "Position based", "markov": "Markov chain"}
plt.rcParams.update({"font.family": ["Inter", "DejaVu Sans"], "font.size": 10.5, "text.color": INK,
                     "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": INK})


def _axes(height: float, title: str, subtitle: str):
    fig, ax = plt.subplots(figsize=(8.4, height), dpi=140)
    fig.text(0.02, 0.97, title, fontsize=13.5, weight="bold", va="top")
    fig.text(0.02, 0.97 - 0.30 / height, subtitle, color=MUTED, va="top", fontsize=9.5)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(length=0)
    ax.grid(axis="x", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    return fig, ax


def _save(fig, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, facecolor="white")
    plt.close(fig)
    return path


def plot_roas(table: pd.DataFrame, path: Path) -> Path:
    """Return on ad spend per paid channel: last click next to what the ads really caused."""
    t = table[["last_click", "truth"]].div(table.spend, axis=0).loc[table.spend > 0].sort_values("truth")
    fig, ax = _axes(4.3, "Last click pays the wrong channels",
                    "Net revenue after returns per euro of ad spend, November 2026, simulated shop")
    y = range(len(t))
    ax.hlines(y, t.min(axis=1), t.max(axis=1), color=GREY, lw=2, zorder=1)
    ax.scatter(t.last_click, y, s=90, color=ORANGE, zorder=2, label="Reported by last click", edgecolor="white", lw=1.5)
    ax.scatter(t.truth, y, s=90, color=BLUE, zorder=3, label="Really caused (simulator)", edgecolor="white", lw=1.5)
    for i, (a, b) in enumerate(zip(t.last_click, t.truth)):
        hi, lo = max(a, b), min(a, b)
        ax.text(hi + 0.13, i, f"{hi:.2f}", va="center", color=INK, fontsize=9.5)
        ax.text(lo - 0.13, i, f"{lo:.2f}", va="center", ha="right", color=INK, fontsize=9.5)
    ax.set_yticks(list(y), t.index)
    ax.set_xlim(-0.35, t.max().max() + 0.8)
    ax.legend(loc="lower right", frameon=False)
    fig.subplots_adjust(left=0.2, right=0.97, top=0.83, bottom=0.09)
    return _save(fig, path)


def plot_model_error(errors: pd.DataFrame, path: Path) -> Path:
    """Share of paid credit in the wrong channel, one dot per simulated shop, bar = mean."""
    m = errors.mean(axis=1).sort_values(ascending=False)
    fig, ax = _axes(4.0, "How much credit lands on the wrong channel?",
                    f"Share of paid-channel credit misplaced against the simulated truth, mean and {errors.shape[1]} separate runs")
    y = range(len(m))
    ax.barh(y, m * 100, height=0.55, color=[ORANGE if i == "last_click" else BLUE for i in m.index])
    for i, name in enumerate(m.index):
        ax.scatter(errors.loc[name] * 100, [i] * errors.shape[1], s=16, color=INK, alpha=0.55, zorder=3, lw=0)
        ax.text(errors.loc[name].max() * 100 + 1, i, f"{m[name] * 100:.0f}%", va="center", fontsize=10)
    ax.set_yticks(list(y), [LABEL[i] for i in m.index])
    ax.set_xlim(0, 55)
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
    fig.subplots_adjust(left=0.22, right=0.97, top=0.82, bottom=0.1)
    return _save(fig, path)


def plot_payment_pages(table: pd.DataFrame, path: Path) -> Path:
    t = table.sort_values("revenue_net_kept")
    fig, ax = _axes(4.4, "Before the repair, payment pages look like the best channel",
                    "Last-click net revenue after returns, trackable orders, November 2026, simulated shop")
    pay = t.channel_before_repair == "Payment pages"
    ax.barh(t.channel_before_repair, t.revenue_net_kept / 1000, height=0.6, color=[ORANGE if p else BLUE for p in pay])
    for i, v in enumerate(t.revenue_net_kept):
        ax.text(v / 1000 + 0.3, i, f"€{v / 1000:.1f}k", va="center", fontsize=9.5)
    ax.xaxis.set_major_formatter(lambda v, _: f"€{v:.0f}k")
    ax.set_xlim(0, t.revenue_net_kept.max() / 1000 * 1.12)
    fig.subplots_adjust(left=0.22, right=0.97, top=0.83, bottom=0.09)
    return _save(fig, path)
