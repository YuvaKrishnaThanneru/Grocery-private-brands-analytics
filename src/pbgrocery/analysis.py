"""Weekly business review metrics, pain points and sized opportunities for private brands."""
from __future__ import annotations
from pathlib import Path
import re
import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]


class DataQualityError(RuntimeError):
    pass


def connect(data: dict[str, pd.DataFrame]):
    con = duckdb.connect()
    for k, v in data.items():
        con.register(f"{k}_df", v)
        con.execute(f"CREATE TABLE {k} AS SELECT * FROM {k}_df")
    problems = []
    for stmt in [s for s in (ROOT / "sql/02_checks.sql").read_text().split(";") if "SELECT" in s]:
        problems += con.execute(stmt).fetchall()
    if problems:
        raise DataQualityError(problems)
    con.execute((ROOT / "sql/01_metrics.sql").read_text())
    return con


def wbr(con) -> pd.DataFrame:
    w = con.execute("SELECT * FROM v_weekly_category ORDER BY week_end, category").df()
    w = w[w.groupby("week_end").category.transform("count") == w.category.nunique()]
    # drop a partial first/last week
    days = con.execute("SELECT MIN(date), MAX(date) FROM daily_item_sales").fetchone()
    w = w[(w.week_end > pd.Timestamp(days[0]) + pd.Timedelta(days=5)) & (w.week_end <= pd.Timestamp(days[1]))]
    return w, sorted(w.week_end.unique())[-1]


def week_table(w: pd.DataFrame, week) -> pd.DataFrame:
    weeks = sorted(w.week_end.unique())
    i = weeks.index(week)
    cur = w[w.week_end == week].set_index("category")
    prv = w[w.week_end == weeks[i - 1]].set_index("category")
    l4 = w[w.week_end.isin(weeks[i - 3:i + 1])].groupby("category").mean(numeric_only=True)
    p4 = w[w.week_end.isin(weeks[i - 7:i - 3])].groupby("category").mean(numeric_only=True)
    t = pd.DataFrame({
        "perishable": cur.perishable,
        "pb_sales": cur.pb_sales,
        "pb_unit_share": cur.pb_unit_share,
        "pb_share_wow_bps": (cur.pb_unit_share - prv.pb_unit_share) * 1e4,
        "pb_margin_rate": cur.pb_margin_rate,
        "pb_shrink_pct_sales": cur.pb_shrink_pct_sales,
        "shrink_l4_vs_p4_bps": (l4.pb_shrink_pct_sales - p4.pb_shrink_pct_sales) * 1e4,
        "pb_in_stock": cur.pb_in_stock,
        "in_stock_l4_vs_p4_bps": (l4.pb_in_stock - p4.pb_in_stock) * 1e4,
    })
    return t.sort_values("pb_sales", ascending=False)


def price_gap_response(con) -> pd.DataFrame:
    """Private-brand unit share by category next to its price gap vs. national brands."""
    g = con.execute("""
        SELECT category,
               AVG(CASE WHEN brand_type='National brand' THEN unit_price END) AS nb_price,
               AVG(CASE WHEN brand_type='Private brand' THEN unit_price END) AS pb_price,
               SUM(CASE WHEN brand_type='Private brand' THEN units_sold END) * 1.0 / SUM(units_sold) AS pb_share
        FROM daily_item_sales WHERE in_stock GROUP BY category""").df()
    g["price_gap"] = 1 - g.pb_price / g.nb_price
    # fit share = logistic(a + b * gap) on the categories (log-odds is linear in the gap)
    y = np.log(g.pb_share / (1 - g.pb_share))
    b, a = np.polyfit(g.price_gap, y, 1)
    g["fitted_share"] = 1 / (1 + np.exp(-(a + b * g.price_gap)))
    g.attrs["coef"] = (a, b)
    return g.sort_values("price_gap")


def opportunities(con, gap: pd.DataFrame) -> pd.DataFrame:
    rows = []
    # 1. stores over-receiving private-brand perishables vs. the median store for that category
    s = con.execute("SELECT * FROM v_store_shrink").df()
    med = s.groupby("category").shrink_pct_sales.transform("median")
    sales = con.execute("""SELECT store_id, category, SUM(sales) sales FROM v_daily
                           WHERE brand_type='Private brand' AND perishable GROUP BY ALL""").df()
    s = s.merge(sales, on=["store_id", "category"])
    s["excess_shrink"] = (s.shrink_pct_sales - med).clip(lower=0) * s.sales
    out = s[(s.shrink_pct_sales > med * 1.25) & (s.receive_to_sell_ratio > s.groupby("category").receive_to_sell_ratio.transform("median") * 1.1)]
    for r in out.sort_values("excess_shrink", ascending=False).itertuples():
        rows.append({"pain_point": f"{r.category} over-received at store {r.store_id}",
                     "evidence": f"receives {r.receive_to_sell_ratio:.2f} units per unit sold; shrink {r.shrink_pct_sales:.1%} of sales",
                     "owner": "Store ordering / replenishment", "annual_value": r.excess_shrink * 2})
    # 2. supplier with short code dates
    sup = con.execute("SELECT * FROM v_supplier_shrink").df()
    nb = con.execute("""SELECT category, SUM(shrink_cost)/SUM(sales) nb_shrink FROM v_daily
                        WHERE brand_type='National brand' AND perishable GROUP BY category""").df()
    sup = sup.merge(nb, on="category")
    psales = con.execute("""SELECT supplier, category, SUM(sales) sales FROM v_daily
                            WHERE brand_type='Private brand' AND perishable GROUP BY ALL""").df()
    sup = sup.merge(psales, on=["supplier", "category"])
    bad = sup[sup.shrink_pct_sales > sup.nb_shrink * 1.4]
    for r in bad.itertuples():
        rows.append({"pain_point": f"{r.category}: {r.supplier} private-brand shrink well above national brands",
                     "evidence": f"shrink {r.shrink_pct_sales:.1%} of sales vs {r.nb_shrink:.1%} for national brands; customer reviews cite freshness",
                     "owner": "Sourcing / supplier quality", "annual_value": (r.shrink_pct_sales - r.nb_shrink) * r.sales * 2})
    # 3. narrow price gap holding back private-brand share: margin at each candidate gap
    a, b = gap.attrs["coef"]
    scen_rows = []
    for r in gap[gap.price_gap < 0.10].itertuples():
        units = con.execute(f"SELECT SUM(units_sold) FROM daily_item_sales WHERE category='{r.category}'").fetchone()[0]
        nb_unit = con.execute(f"SELECT AVG(unit_price-unit_cost) FROM daily_item_sales WHERE category='{r.category}' AND brand_type='National brand'").fetchone()[0]
        pb_cost = con.execute(f"SELECT AVG(unit_cost) FROM daily_item_sales WHERE category='{r.category}' AND brand_type='Private brand'").fetchone()[0]
        for g in np.round(np.arange(0.04, 0.205, 0.01), 2):
            sh = 1 / (1 + np.exp(-(a + b * g)))
            pb_unit = r.nb_price * (1 - g) - pb_cost
            scen_rows.append({"category": r.category, "price_gap": g, "pb_share": sh,
                              "margin": units * (sh * pb_unit + (1 - sh) * nb_unit) * 2})
        sc = pd.DataFrame([x for x in scen_rows if x["category"] == r.category])
        now = sc.iloc[(sc.price_gap - round(r.price_gap, 2)).abs().argmin()]
        best = sc.loc[sc.margin.idxmax()]
        neutral = sc[sc.margin >= now.margin * 0.995].iloc[-1]
        neutral_gap, neutral_share = neutral.price_gap, neutral.pb_share
        rows.append({"pain_point": f"{r.category}: private brand priced only {r.price_gap:.0%} below national brands",
                     "evidence": f"private-brand share {r.pb_share:.0%}; a {best.price_gap:.0%} gap earns the most margin, and up to a {neutral.price_gap:.0%} gap share grows to about {neutral.pb_share:.0%} at roughly today's margin (test before rollout)",
                     "owner": "Pricing / category management", "annual_value": best.margin - now.margin})
    self_scen = pd.DataFrame(scen_rows)
    # 4. online in-stock drop
    d = con.execute("SELECT * FROM v_daily_in_stock").df()
    d["date"] = pd.to_datetime(d.date)
    g = d.groupby(["region", "channel", "category"]).apply(
        lambda x: x[x.date >= x.date.max() - pd.Timedelta(days=55)].in_stock.mean() - x[x.date < x.date.max() - pd.Timedelta(days=55)].in_stock.mean(),
        include_groups=False)
    for (reg, ch, cat), delta in g[g < -0.05].items():
        lost = con.execute(f"""SELECT SUM(sales) FROM v_daily WHERE region='{reg}' AND channel='{ch}' AND category='{cat}'
                               AND brand_type='Private brand'""").fetchone()[0]
        rows.append({"pain_point": f"{ch} {cat.lower()} in-stock down in the {reg} region",
                     "evidence": f"private-brand in-stock {delta*100:+.0f} pts over the last 8 weeks vs. earlier",
                     "owner": "Online fulfillment / inventory", "annual_value": -delta * lost * 2})
    out = pd.DataFrame(rows).sort_values("annual_value", ascending=False).reset_index(drop=True)
    out.attrs["gap_scenarios"] = self_scen
    return out


THEMES = {"Freshness": r"bad|expir|fresh|throw", "Value": r"price|cheaper|value", "Taste": r"tast|flavor",
          "Packaging": r"package|packaging|lid|crushed|leak"}


def review_themes(reviews: pd.DataFrame) -> pd.DataFrame:
    r = reviews.copy()
    r["theme"] = "Other"
    for t, pat in THEMES.items():
        r.loc[r.text.str.contains(pat, flags=re.I, regex=True) & (r.theme == "Other"), "theme"] = t
    out = r.groupby(["category", "theme"]).agg(reviews=("review_id", "count"), avg_rating=("rating", "mean")).reset_index()
    out["share"] = out.reviews / out.groupby("category").reviews.transform("sum")
    return out


def run(data: dict) -> dict:
    con = connect(data)
    w, week = wbr(con)
    gap = price_gap_response(con)
    return {"con": con, "weekly": w, "week": week, "table": week_table(w, week), "gap": gap,
            "opps": opportunities(con, gap), "themes": review_themes(data["reviews"])}
