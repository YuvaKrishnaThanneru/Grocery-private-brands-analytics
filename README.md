# Grocery Private Brands: Daily and Weekly Business Reporting

A grocery private-brands team needs to know, every day and every week, **how its own brands are doing against national brands, where perishables are being wasted, and which problems are worth fixing first.** This project builds that reporting end to end: SQL metric definitions, a weekly business review, an Excel workbook for the team, and a ranked list of pain points with an owner and an estimated annual value for each.

> **The data is simulated.** 12 stores in 3 regions, in-store and online delivery, 8 grocery categories (5 perishable), private and national brands, daily from June to November 2026, plus 4,000 private-brand customer reviews. A few problems are planted on purpose, so the reporting can be checked against a known answer. None of the numbers are real company results.

**Read the weekly business review:** [docs/weekly-business-review.md](docs/weekly-business-review.md)

## What the reporting finds

![Opportunities ranked by value](docs/images/opportunities.png)

- **Private-brand dairy shrinks faster than national brands every week.** The SQL traces it to one supplier whose product arrives with fewer days of shelf life, and customer reviews say the same thing: freshness complaints are about 3x the other categories.
- **Online produce in one region lost in-stock from September**, which shows up first in the daily in-stock view.
- **Three stores over-receive private-brand bakery**, receiving about 1.5 units for every unit sold.
- **Snacks has the lowest private-brand share because its price gap is the narrowest.** A margin scenario shows how far the gap can widen before margin drops, and the recommendation is to test before rolling out.

![Dairy shrink, private vs. national brand](docs/images/shrink-trend.png)
![Price gap vs. private-brand share](docs/images/price-gap-vs-share.png)

## How it works

| Step | File |
|---|---|
| Simulated daily sales, receipts, shrink, in-stock and reviews | `src/pbgrocery/simulate.py` |
| Metric definitions: private-brand unit share, margin rate, shrink % of sales, in-stock; weekly roll-up (weeks end Saturday); store and supplier views | `sql/01_metrics.sql` |
| Data checks (sold ≤ received, no negatives, price ≥ cost, no duplicates) | `sql/02_checks.sql` |
| WoW and last-4-weeks comparisons, pain-point detection, price-gap scenarios, review themes, opportunity sizing | `src/pbgrocery/analysis.py` |
| Weekly business review, Excel workbook and charts | `src/pbgrocery/report.py` |
| Excel macros to refresh, sort and export the WBR to PDF | `excel/RefreshWBR.bas` |
| Tests (7) | `tests/test_project.py` |

The Excel workbook (`excel/private_brands_wbr.xlsx`) has the WBR scorecard with conditional formatting, the weekly history, and the pain-point list. The CSVs in `data/out` are ready to load into Tableau for daily dashboards.

## Run it

```bash
pip install -r requirements.txt
python run.py          # writes data/raw, data/out, docs/weekly-business-review.md, docs/images, excel/private_brands_wbr.xlsx
python -m pytest -q    # 7 tests
```

**Stack:** SQL (DuckDB), Python (pandas, NumPy), Excel (openpyxl, VBA), matplotlib
