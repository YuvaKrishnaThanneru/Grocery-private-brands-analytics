"""Weekly business review (markdown), Excel workbook and charts."""
from __future__ import annotations
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

BLUE, ORANGE, INK, MUTED, GRID = "#257de0", "#f47230", "#1f2937", "#6b7280", "#e5e7eb"


def _style(ax, title, axis="y"):
    ax.set_title(title, loc="left", fontsize=12, color=INK, pad=10, fontweight="bold")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.grid(axis=axis, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def charts(r: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    d = r["con"].execute("""
        SELECT CAST(date + ((6 - DAYOFWEEK(date)) % 7) * INTERVAL 1 DAY AS DATE) AS week_end, brand_type,
               SUM(shrink_cost) / SUM(sales) AS shrink
        FROM v_daily WHERE category = 'Dairy' GROUP BY ALL ORDER BY 1""").df()
    d = d[d.week_end.isin(r["weekly"].week_end.unique())]
    fig, ax = plt.subplots(figsize=(7.8, 3.6), dpi=150)
    for brand, col in (("Private brand", ORANGE), ("National brand", BLUE)):
        x = d[d.brand_type == brand]
        ax.plot(x.week_end, x.shrink * 100, color=col, linewidth=2, label=f"{brand} dairy")
    ax.set_ylabel("Shrink (% of sales)", color=MUTED, fontsize=9)
    ax.set_ylim(0, None)
    ax.legend(frameon=False, fontsize=9, loc="lower left")
    _style(ax, "Private-brand dairy shrinks faster than national brands every week")
    fig.autofmt_xdate(); fig.tight_layout(); fig.savefig(out / "shrink-trend.png"); plt.close(fig)

    g = r["gap"]
    fig, ax = plt.subplots(figsize=(7.8, 3.6), dpi=150)
    xs = np.linspace(0.03, 0.27, 100); a, b = g.attrs["coef"]
    ax.plot(xs * 100, 100 / (1 + np.exp(-(a + b * xs))), color=MUTED, linewidth=1.2, linestyle="--")
    ax.scatter(g.price_gap * 100, g.pb_share * 100, color=BLUE, s=40, zorder=3)
    offsets = {"Bakery": (6, 6), "Beverages": (6, -11), "Produce": (6, 6), "Prepared foods": (6, -11)}
    for row in g.itertuples():
        ax.annotate(row.category, (row.price_gap * 100, row.pb_share * 100), textcoords="offset points",
                    xytext=offsets.get(row.category, (6, -3)), fontsize=8.5, color=INK)
    ax.set_xlabel("Private-brand price gap vs. national brands (%)", color=MUTED, fontsize=9)
    ax.set_ylabel("Private-brand unit share (%)", color=MUTED, fontsize=9)
    _style(ax, "Snacks has the narrowest price gap and the lowest private-brand share")
    fig.tight_layout(); fig.savefig(out / "price-gap-vs-share.png"); plt.close(fig)

    o = r["opps"].copy()
    o = o[o.annual_value > 0].sort_values("annual_value")
    fig, ax = plt.subplots(figsize=(7.8, 3.6), dpi=150)
    ax.barh(o.pain_point.str.replace(r"^(.{58}).+$", r"\1...", regex=True), o.annual_value / 1000, color=BLUE, height=0.55)
    ax.set_xlabel("Estimated value per year ($ thousands, simulated 12 stores)", color=MUTED, fontsize=9)
    _style(ax, "Fix the dairy supplier and online produce stock first", axis="x")
    ax.tick_params(axis="y", labelsize=8)
    fig.tight_layout(); fig.savefig(out / "opportunities.png"); plt.close(fig)


def excel(r: dict, path: Path) -> None:
    """Weekly business review workbook: WBR table, weekly history, pain points. Refresh with excel/RefreshWBR.bas."""
    wb = Workbook()
    head = Font(bold=True, color="FFFFFF"); fill = PatternFill("solid", fgColor="1F3A5F")
    def sheet(ws, df, pct_cols=(), money_cols=(), bps_cols=()):
        ws.append(list(df.columns))
        for c in ws[1]:
            c.font, c.fill, c.alignment = head, fill, Alignment(wrap_text=True, vertical="center")
        for row in df.itertuples(index=False):
            ws.append([v.item() if hasattr(v, "item") else v for v in row])
        for i, col in enumerate(df.columns, 1):
            L = get_column_letter(i)
            ws.column_dimensions[L].width = max(12, min(48, len(str(col)) + 4))
            fmt = "0.0%" if col in pct_cols else "$#,##0" if col in money_cols else "+#,##0;-#,##0" if col in bps_cols else None
            if fmt:
                for cell in ws[L][1:]:
                    cell.number_format = fmt
        ws.freeze_panes = "B2"
    t = r["table"].reset_index().rename(columns={
        "category": "Category", "perishable": "Perishable", "pb_sales": "PB sales", "pb_unit_share": "PB unit share",
        "pb_share_wow_bps": "PB share WoW (bps)", "pb_margin_rate": "PB margin rate", "pb_shrink_pct_sales": "PB shrink % sales",
        "shrink_l4_vs_p4_bps": "Shrink L4W vs P4W (bps)", "pb_in_stock": "PB in-stock", "in_stock_l4_vs_p4_bps": "In-stock L4W vs P4W (bps)"})
    ws = wb.active; ws.title = "WBR"
    sheet(ws, t, pct_cols=("PB unit share", "PB margin rate", "PB shrink % sales", "PB in-stock"), money_cols=("PB sales",),
          bps_cols=("PB share WoW (bps)", "Shrink L4W vs P4W (bps)", "In-stock L4W vs P4W (bps)"))
    n = len(t) + 1
    red = PatternFill("solid", fgColor="F8D7DA"); green = PatternFill("solid", fgColor="D4EDDA")
    ws.conditional_formatting.add(f"G2:G{n}", CellIsRule(operator="greaterThan", formula=["0.06"], fill=red))
    ws.conditional_formatting.add(f"I2:I{n}", CellIsRule(operator="lessThan", formula=["0.98"], fill=red))
    ws.conditional_formatting.add(f"E2:E{n}", CellIsRule(operator="greaterThan", formula=["0"], fill=green))
    wk = r["weekly"].copy(); wk["week_end"] = pd.to_datetime(wk.week_end).dt.date
    sheet(wb.create_sheet("Weekly history"), wk, pct_cols=("pb_unit_share", "pb_margin_rate", "pb_shrink_pct_sales", "pb_in_stock"),
          money_cols=("pb_sales", "total_sales"))
    sheet(wb.create_sheet("Pain points"), r["opps"].rename(columns=str.title), money_cols=("Annual_Value",))
    wb.save(path)


def markdown(r: dict) -> str:
    t, o, g, th = r["table"], r["opps"], r["gap"], r["themes"]
    week = pd.Timestamp(r["week"]).strftime("%b %d, %Y")
    per = t[t.perishable]
    total_pb = t.pb_sales.sum()
    pb_share_total = (t.pb_unit_share * t.pb_sales).sum() / total_pb
    dairy_fresh = th[(th.category == "Dairy") & (th.theme == "Freshness")].iloc[0]
    other_fresh = th[(th.category != "Dairy") & (th.theme == "Freshness")]
    other_fresh_share = (other_fresh.reviews.sum() / th[th.category != "Dairy"].reviews.sum())
    pos = o[o.annual_value > 0]
    top_m = t.sort_values("pb_margin_rate", ascending=False).index.tolist()
    sc = o.attrs["gap_scenarios"]; snacks = sc[sc.category == "Snacks"]
    now_m = snacks.iloc[(snacks.price_gap - round(g.set_index("category").loc["Snacks", "price_gap"], 2)).abs().argmin()].margin
    neutral = snacks[snacks.margin >= now_m * 0.995].iloc[-1]
    def pct(x): return f"{x:.1%}"
    rows = "\n".join(f"| {c} | ${r_.pb_sales:,.0f} | {pct(r_.pb_unit_share)} | {r_.pb_share_wow_bps:+.0f} | {pct(r_.pb_margin_rate)} | "
                     f"{pct(r_.pb_shrink_pct_sales)} | {r_.shrink_l4_vs_p4_bps:+.0f} | {pct(r_.pb_in_stock)} |" for c, r_ in t.iterrows())
    pp = "\n".join(f"| {i+1} | {x.pain_point} | {x.evidence} | {x.owner} | ${x.annual_value:,.0f} |" for i, x in pos.reset_index(drop=True).iterrows())
    return f"""# Private Brands weekly business review: week ending {week}

*Simulated data: 12 stores in 3 regions, in-store and online delivery, 8 grocery categories, June to November 2026. It shows the reporting and the method, not real results.*

## Summary
- Private brands are **{pb_share_total:.0%} of units** in the categories tracked, with the highest margin rates in {top_m[0].lower()} and {top_m[1].lower()}.
- **Dairy** is the biggest perishables issue: private-brand shrink is {pct(t.loc['Dairy','pb_shrink_pct_sales'])} of sales, traced to one supplier whose product arrives with fewer days of shelf life. {dairy_fresh.share:.0%} of dairy reviews mention freshness, vs. {other_fresh_share:.0%} in other categories.
- **Online produce in the West** has lost in-stock since September, which customers feel as substitutions and cancellations.
- **Snacks** carries the lowest private-brand share ({pct(t.loc['Snacks','pb_unit_share'])}) because it is priced only {g.set_index('category').loc['Snacks','price_gap']:.0%} below national brands.

## Category scorecard (private brand)
| Category | Sales | Unit share | Share WoW (bps) | Margin rate | Shrink % sales | Shrink L4W vs P4W (bps) | In-stock |
|---|---|---|---|---|---|---|---|
{rows}

## Pain points and opportunities (ranked by estimated annual value)
| # | Pain point | Evidence | Owner | Est. value / yr |
|---|---|---|---|---|
{pp}

## Recommendations
1. **Dairy supplier:** require a minimum days-of-life at receipt in the supplier agreement, and track it daily until shrink matches national brands.
2. **Online produce, West region:** review the replenishment settings that changed around September 1; add a daily in-stock alert for online perishables.
3. **Bakery ordering:** reset forecasts at the three over-receiving stores and cap receipts at 1.2 units per unit sold.
4. **Snacks pricing:** test a wider price gap in a few stores before any rollout; the curve says share can grow to about {neutral.pb_share:.0%} at roughly today's margin with a gap up to {neutral.price_gap:.0%}.

## Definitions
- **Unit share:** private-brand units sold ÷ all units sold in the category.
- **Shrink % sales:** cost of units that expired or were damaged ÷ private-brand sales.
- **In-stock:** share of store-days where the private-brand item was available to order.
- **WoW:** week over week. **L4W vs P4W:** average of the last 4 weeks vs. the 4 weeks before. **bps:** basis points (1 pt = 100 bps).
"""
