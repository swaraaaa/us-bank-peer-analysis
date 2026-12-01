"""Charts for the bank peer analysis (matplotlib, saved as PNG). Called from bank_peer_analysis.py."""
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

BANKS = ["JPM", "BAC", "C", "WFC", "GS", "MS"]
# one fixed colour per bank, used in every chart (colour follows the bank, never its rank)
COLOR = {"JPM": "#257de0", "BAC": "#f47230", "C": "#00b894", "WFC": "#f2a600", "GS": "#ee7fac", "MS": "#008a17"}
TEXT, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
LTM = "LTM Sep-26"
PERIODS = ["2021", "2022", "2023", "2024", "2025", LTM]
SOURCE = "Source: SEC 10-K/10-Q XBRL filings; LTM = 12 months to Sep 30, 2026."

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": MUTED,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
                     "axes.titleweight": "bold", "axes.titlesize": 12, "axes.titlecolor": TEXT, "axes.titlelocation": "left"})


def _pct(ax, axis="y", decimals=0):
    fmt = matplotlib.ticker.PercentFormatter(1.0, decimals=decimals)
    (ax.yaxis if axis == "y" else ax.xaxis).set_major_formatter(fmt)


def _foot(fig, text=SOURCE):
    fig.text(0.01, -0.07, text, fontsize=8, color=MUTED, ha="left", va="top")


def _trend(ax, ratios, metric, title, label_fmt="{:.1%}", spread=0.004, decimals=0):
    piv = ratios.pivot(index="period", columns="bank", values=metric).loc[PERIODS]
    x = np.arange(len(PERIODS))
    ends = []
    for b in BANKS:
        ax.plot(x, piv[b], color=COLOR[b], lw=2, marker="o", ms=4, label=b)
        ends.append([piv[b].iloc[-1], b])
    # direct labels at the right end, nudged apart so they don't overlap
    ends.sort()
    for i in range(1, len(ends)):
        if ends[i][0] - ends[i - 1][0] < spread:
            ends[i][0] = ends[i - 1][0] + spread
    for y, b in ends:
        ax.text(x[-1] + 0.12, y, f"{b} {label_fmt.format(piv[b].iloc[-1])}", va="center", fontsize=8.5, color=TEXT)
    ax.set_xticks(x, ["FY21", "FY22", "FY23", "FY24", "FY25", "LTM\nSep-26"])
    ax.set_xlim(-0.2, len(PERIODS) - 1 + 0.9)
    ax.set_title(title)
    _pct(ax, decimals=decimals)
    if metric == "rotce":
        ax.yaxis.set_major_locator(matplotlib.ticker.MultipleLocator(0.05))
    ax.legend(ncol=6, fontsize=8, frameon=False, loc="upper left", bbox_to_anchor=(0, -0.13))


def _bars(ax, values, title, fmt="{:.1%}", ascending=False, note=None):
    v = values.sort_values(ascending=not ascending)   # best bar at the top
    y = np.arange(len(v))
    ax.barh(y, v.values, color=[COLOR[b] for b in v.index], height=0.6, edgecolor="white", linewidth=2)
    for i, (b, val) in enumerate(v.items()):
        ax.text(val + (abs(v).max() * 0.01), i, fmt.format(val), va="center", fontsize=9, color=TEXT)
    ax.set_yticks(y, v.index)
    ax.grid(axis="y", visible=False)
    ax.set_title(title)
    ax.set_xlim(min(0, v.min() * 1.15), v.max() * 1.18)
    _pct(ax, "x")
    if note:
        ax.text(0, -0.18, note, transform=ax.transAxes, fontsize=8, color=MUTED)


def _scatter(ax, val):
    ax.scatter(val.rotce_ltm, val.p_tbv, s=90, c=[COLOR[b] for b in val.bank], edgecolor="white", linewidth=2, zorder=3)
    for _, r in val.iterrows():
        ax.annotate(f"{r.bank}  ({r.p_tbv:.2f}x)", (r.rotce_ltm, r.p_tbv), xytext=(7, -3), textcoords="offset points",
                    fontsize=9, color=TEXT)
    m, c = np.polyfit(val.rotce_ltm, val.p_tbv, 1)
    xs = np.linspace(val.rotce_ltm.min() - 0.01, val.rotce_ltm.max() + 0.01, 20)
    ax.plot(xs, m * xs + c, color=MUTED, lw=1, ls="--", zorder=2)
    r2 = np.corrcoef(val.rotce_ltm, val.p_tbv)[0, 1] ** 2
    ax.text(0.02, 0.95, f"Trend line R² = {r2:.2f}", transform=ax.transAxes, fontsize=9, color=MUTED, va="top")
    ax.set_xlabel("LTM return on tangible common equity (ROTCE)")
    ax.set_ylabel("Price / tangible book value")
    ax.set_xlim(val.rotce_ltm.min() - 0.015, val.rotce_ltm.max() + 0.035)
    _pct(ax, "x")
    ax.xaxis.set_major_locator(matplotlib.ticker.MultipleLocator(0.05))
    ax.yaxis.set_major_formatter(matplotlib.ticker.FormatStrFormatter("%.1fx"))
    ax.set_title("Higher returns earn a higher valuation")
    return r2


def _score_table(ax, scorecard):
    ax.axis("off")
    cols = ["overall_rank", "bank", "rank_profitability", "rank_efficiency", "rank_credit", "rank_capital",
            "rank_consistency", "rank_funding", "average_rank"]
    head = ["#", "Bank", "Profit", "Effic.", "Credit", "Capital", "Consist.", "Funding", "Avg"]
    widths = [0.06, 0.1, 0.11, 0.11, 0.11, 0.12, 0.13, 0.13, 0.09]
    data = [[f"{r[c]:.2f}" if c == "average_rank" else str(r[c]) for c in cols] for _, r in scorecard.iterrows()]
    t = ax.table(cellText=data, colLabels=head, loc="center", cellLoc="center", colWidths=widths)
    t.auto_set_font_size(False)
    t.set_fontsize(10)
    t.scale(1, 1.7)
    for (i, j), cell in t.get_celld().items():
        cell.set_edgecolor(GRID)
        if i == 0:
            cell.set_text_props(weight="bold", color=TEXT)
            cell.set_facecolor("#f4f4f4")
        elif j == 1:
            cell.set_text_props(weight="bold", color=TEXT)
    ax.set_title("Peer scorecard, LTM (1 = best; ranks from SQL RANK())")


def _metrics_table(ax, ratios, val):
    """Neutral key-metrics table (no ranks) for the summary image."""
    ax.axis("off")
    l = ratios[ratios.period == LTM].set_index("bank")
    v = val.set_index("bank")
    head = ["Bank", "ROTCE", "Efficiency", "NCO ratio", "CET1", "P/TBV"]
    data = [[b, f"{l.rotce[b]:.1%}", f"{l.efficiency_ratio[b]:.1%}", f"{l.nco_ratio[b]:.2%}", f"{l.cet1_ratio[b]:.1%}",
             f"{v.p_tbv[b]:.2f}x"] for b in BANKS]
    t = ax.table(cellText=data, colLabels=head, loc="center", cellLoc="center")
    t.auto_set_font_size(False)
    t.set_fontsize(10.5)
    t.scale(1, 1.8)
    for (i, j), cell in t.get_celld().items():
        cell.set_edgecolor(GRID)
        if i == 0:
            cell.set_text_props(weight="bold", color=TEXT)
            cell.set_facecolor("#f4f4f4")
        elif j == 0:
            cell.set_text_props(weight="bold", color=TEXT)
    ax.set_title("Key metrics, LTM to Sep 30, 2026 (CET1 at Sep 30)")
    ax.text(0, 0.02, "Efficiency = costs / revenue. NCO = net charge-offs / avg loans. P/TBV at Nov 30, 2026 close.",
            transform=ax.transAxes, fontsize=8, color=MUTED)


def make_charts(ratios, val, scorecard, w, chart_dir, image_dir):
    os.makedirs(chart_dir, exist_ok=True)
    os.makedirs(image_dir, exist_ok=True)
    ltm = ratios[ratios.period == LTM].set_index("bank")

    def save(fig, name):
        fig.savefig(os.path.join(chart_dir, name), dpi=160, bbox_inches="tight", facecolor="white")
        plt.close(fig)

    # 1. ROTCE trend
    fig, ax = plt.subplots(figsize=(9, 5))
    _trend(ax, ratios, "rotce", "Return on tangible common equity (ROTCE)", spread=0.006)
    _foot(fig); save(fig, "01_rotce_trend.png")

    # 2. Efficiency ratio (lower is better)
    fig, ax = plt.subplots(figsize=(8, 4.2))
    _bars(ax, ltm.efficiency_ratio, "Efficiency ratio, LTM (costs / revenue, lower is better)", ascending=True)
    _foot(fig); save(fig, "02_efficiency_ratio.png")

    # 3. DuPont: ROE = net margin x asset yield x equity multiplier
    fig, axes = plt.subplots(1, 4, figsize=(14, 4.2))
    parts = [("roe", "ROE (common)", "{:.1%}"), ("dupont_net_margin", "Net margin\n(NI to common / revenue)", "{:.1%}"),
             ("dupont_asset_yield", "Asset yield\n(revenue / avg assets)", "{:.2%}"),
             ("dupont_equity_multiplier", "Equity multiplier\n(avg assets / avg common equity)", "{:.1f}x")]
    for ax, (k, t, f) in zip(axes, parts):
        v = ltm[k].reindex(BANKS)
        ax.bar(v.index, v.values, color=[COLOR[b] for b in v.index], width=0.65, edgecolor="white", linewidth=2)
        for i, val_ in enumerate(v.values):
            ax.text(i, val_, f.format(val_), ha="center", va="bottom", fontsize=8.5, color=TEXT)
        ax.set_title(t, fontsize=10.5)
        ax.grid(axis="x", visible=False)
        if k != "dupont_equity_multiplier":
            _pct(ax, decimals=1 if k == "dupont_asset_yield" else 0)
            if k != "dupont_asset_yield":
                ax.yaxis.set_major_locator(matplotlib.ticker.MultipleLocator(0.05))
    fig.suptitle("DuPont breakdown of ROE, LTM:  ROE = net margin × asset yield × equity multiplier",
                 x=0.01, ha="left", fontweight="bold", color=TEXT)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    _foot(fig); save(fig, "03_dupont_roe.png")

    # 4. Net charge-off ratio trend
    fig, ax = plt.subplots(figsize=(9, 5))
    _trend(ax, ratios, "nco_ratio", "Net charge-offs / average loans (loan losses, lower is better)", "{:.2%}",
           spread=0.0007, decimals=1)
    _foot(fig); save(fig, "04_nco_ratio_trend.png")

    # 5. CET1 capital ratio
    fig, ax = plt.subplots(figsize=(8, 4.2))
    _bars(ax, ltm.cet1_ratio, "CET1 capital ratio, Sep 30, 2026 (Standardized approach)",
          note="BAC and C: typed from their Q3 2026 10-Q text (not XBRL-tagged); see data/manual_capital_ratios.csv")
    _foot(fig); save(fig, "05_cet1_ratio.png")

    # 6. P/TBV vs ROTCE
    fig, ax = plt.subplots(figsize=(8, 5))
    r2 = _scatter(ax, val)
    _foot(fig, "Prices: Nasdaq close Nov 30, 2026. Tangible book: Sep 30, 2026 10-Q. ROTCE: LTM to Sep 30, 2026.")
    save(fig, "06_ptbv_vs_rotce.png")

    # 7. Revenue mix
    fig, ax = plt.subplots(figsize=(8, 4.2))
    v = ltm.fee_share_of_revenue.sort_values()
    y = np.arange(len(v))
    ax.barh(y, 1 - v.values, color="#9c9c9c", height=0.6, label="Net interest income", edgecolor="white", linewidth=2)
    ax.barh(y, v.values, left=1 - v.values, color=[COLOR[b] for b in v.index], height=0.6,
            label="Fees & other (noninterest income)", edgecolor="white", linewidth=2)
    for i, (b, s) in enumerate(v.items()):
        ax.text(1 - s / 2, i, f"{s:.0%}", ha="center", va="center", fontsize=9, color=TEXT)
        ax.text((1 - s) / 2, i, f"{1 - s:.0%}", ha="center", va="center", fontsize=9, color="white")
    ax.set_yticks(y, v.index)
    ax.grid(visible=False)
    _pct(ax, "x")
    ax.set_title("Revenue mix, LTM: net interest income (grey) vs fees (colour)")
    _foot(fig); save(fig, "07_revenue_mix.png")

    # Summary image (README header): 2 x 2 dashboard
    fig = plt.figure(figsize=(15, 10.5))
    gs = fig.add_gridspec(2, 2, hspace=0.45, wspace=0.22)
    _trend(fig.add_subplot(gs[0, 0]), ratios, "rotce", "ROTCE, FY2021 to LTM Sep-26", spread=0.009)
    _bars(fig.add_subplot(gs[0, 1]), ltm.efficiency_ratio, "Efficiency ratio, LTM (lower is better)", ascending=True)
    _scatter(fig.add_subplot(gs[1, 0]), val)
    _metrics_table(fig.add_subplot(gs[1, 1]), ratios, val)
    fig.suptitle("Big US bank peer analysis: JPM, BAC, C, WFC, GS, MS", x=0.01, y=0.97, ha="left", fontsize=16,
                 fontweight="bold", color=TEXT)
    _foot(fig, SOURCE + " Prices: Nasdaq close Nov 30, 2026.")
    fig.savefig(os.path.join(image_dir, "summary.png"), dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return r2
