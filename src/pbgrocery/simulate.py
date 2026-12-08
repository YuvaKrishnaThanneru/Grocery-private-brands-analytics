"""Simulated daily grocery sales, ordering and shrink for private-brand and national-brand items.

Everything is synthetic, built to look like a grocery business that sells in stores and through
online delivery. A few problems are planted on purpose (see PLANTED) so the reporting can be
checked against a known answer.
"""
from __future__ import annotations
import numpy as np
import pandas as pd

START, DAYS = "2026-06-01", 182
REGIONS = {"Central": 4, "West": 4, "East": 4}
CHANNELS = {"In-store": 1.0, "Online delivery": 0.35}
# category: (perishable, shelf_life_days, base_daily_units, nb_price, pb_price_gap, unused, nb_margin)
CATEGORIES = {
    "Produce":        (True, 6, 60, 2.99, 0.18, 0.42, 0.30),
    "Bakery":         (True, 4, 35, 4.49, 0.20, 0.48, 0.34),
    "Dairy":          (True, 10, 55, 3.79, 0.22, 0.38, 0.26),
    "Meat & seafood": (True, 5, 25, 9.99, 0.15, 0.30, 0.22),
    "Prepared foods": (True, 3, 20, 7.99, 0.18, 0.50, 0.40),
    "Pantry":         (False, 365, 45, 3.49, 0.25, 0.40, 0.28),
    "Snacks":         (False, 180, 50, 4.29, 0.05, 0.42, 0.30),
    "Beverages":      (False, 270, 40, 2.79, 0.20, 0.36, 0.25),
}
PLANTED = {
    "bakery_over_order_stores": ["C02", "W03", "E04"],   # order 35% above forecast
    "short_code_dairy_supplier": "Supplier 07",          # private-brand dairy arrives with 6 days of life, not 10
    "snacks_narrow_gap": 0.05,                           # private-brand snacks priced only 5% under national brands
    "online_produce_stockouts_region": "West",           # online produce in-stock drops from Sept 1
}


def pb_choice_share(gap: float) -> float:
    """Share of shoppers choosing the private brand at a given price gap (true response curve)."""
    return 1 / (1 + np.exp(-(gap * 12 - 1.6)))


def simulate(seed: int = 21) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    dates = pd.date_range(START, periods=DAYS, freq="D")
    dow = np.array([1.0, 0.9, 0.9, 0.95, 1.1, 1.35, 1.25])[dates.dayofweek]
    trend = 1 + np.linspace(0, 0.06, DAYS)
    stores = [f"{r[0]}{i+1:02d}" for r, n in REGIONS.items() for i in range(n)]
    region_of = {s: r for r, n in REGIONS.items() for s in [f"{r[0]}{i+1:02d}" for i in range(n)]}
    rows, reviews = [], []
    for store in stores:
        size = rng.uniform(0.7, 1.4)
        for ch, ch_scale in CHANNELS.items():
            for cat, (per, life, base, nb_price, gap, pb_m, nb_m) in CATEGORIES.items():
                pb_price = nb_price * (1 - gap)
                nb_cost = nb_price * (1 - nb_m)
                pb_cost = nb_cost * 0.72          # private brands source for less, so each unit earns more
                share = pb_choice_share(gap)
                for brand, price, cost, b_share in (("Private brand", pb_price, pb_cost, share), ("National brand", nb_price, nb_cost, 1 - share)):
                    demand = base * size * ch_scale * b_share * dow * trend * rng.lognormal(0, 0.18, DAYS)
                    over = 1.12 if per else 1.05
                    if cat == "Bakery" and brand == "Private brand" and store in PLANTED["bakery_over_order_stores"]:
                        over = 1.35
                    received = np.round(demand.mean() * dow * trend * over * rng.lognormal(0, 0.05, DAYS))
                    supplier = "Supplier 07" if (cat == "Dairy" and brand == "Private brand") else f"Supplier {rng.integers(1, 7):02d}"
                    eff_life = 6 if supplier == PLANTED["short_code_dairy_supplier"] else life
                    in_stock = np.ones(DAYS, bool)
                    if (ch == "Online delivery" and cat == "Produce" and region_of[store] == PLANTED["online_produce_stockouts_region"]):
                        in_stock = ~((dates >= "2026-09-01") & (rng.random(DAYS) < 0.22))
                    sold = np.minimum(np.round(demand), received) * in_stock
                    unsold = received - sold
                    # perishables: the unsold share that ages out before it sells, faster with shorter life
                    if per:
                        expire_rate = np.clip(1.6 / eff_life, 0, 0.6)
                        shrink = np.round(unsold * expire_rate + received * 0.006)
                    else:
                        shrink = rng.binomial(received.astype(int), 0.004)
                    for k, d in enumerate(dates):
                        rows.append((d.date(), store, region_of[store], ch, cat, per, brand, supplier,
                                     int(received[k]), int(sold[k]), int(shrink[k]), bool(in_stock[k]),
                                     round(price, 2), round(cost, 2)))
    daily = pd.DataFrame(rows, columns=["date", "store_id", "region", "channel", "category", "perishable", "brand_type",
                                        "supplier", "units_received", "units_sold", "units_shrink", "in_stock",
                                        "unit_price", "unit_cost"])
    return {"daily_item_sales": daily, "reviews": simulate_reviews(rng)}


THEMES = {
    "Freshness": ["Went bad two days after I bought it.", "Expiration date was too close when it arrived.", "Not fresh, had to throw half away."],
    "Value": ["Great price for the quality.", "Much cheaper than the name brand and tastes the same.", "Good value, will buy again."],
    "Taste": ["Tastes better than the brand I used to buy.", "Flavor was a little bland.", "Really good taste."],
    "Packaging": ["Package was crushed in delivery.", "Lid leaked in the bag.", "Packaging is easy to open and recycle."],
}


def simulate_reviews(rng, n: int = 4000) -> pd.DataFrame:
    cats = list(CATEGORIES)
    out = []
    for i in range(n):
        cat = cats[rng.integers(len(cats))]
        p = {"Freshness": 0.15, "Value": 0.4, "Taste": 0.3, "Packaging": 0.15}
        if cat == "Dairy":
            p = {"Freshness": 0.45, "Value": 0.25, "Taste": 0.2, "Packaging": 0.1}
        if cat == "Bakery":
            p = {"Freshness": 0.3, "Value": 0.3, "Taste": 0.3, "Packaging": 0.1}
        theme = rng.choice(list(p), p=list(p.values()))
        text = rng.choice(THEMES[theme])
        neg = theme in ("Freshness", "Packaging") and "easy" not in text
        rating = int(np.clip(round(rng.normal(2.3 if neg else 4.4, 0.7)), 1, 5))
        out.append({"review_id": i + 1, "category": cat, "brand_type": "Private brand", "rating": rating, "text": text})
    return pd.DataFrame(out)
