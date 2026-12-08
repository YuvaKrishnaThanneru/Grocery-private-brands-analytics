"""Simulate data, build the reporting layer, size opportunities, write the WBR, Excel and charts."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parent / "src"))
from pbgrocery.simulate import simulate
from pbgrocery.analysis import run
from pbgrocery.report import charts, excel, markdown

ROOT = Path(__file__).parent
data = simulate()
(ROOT / "data/raw").mkdir(parents=True, exist_ok=True)
for k, v in data.items():
    v.to_csv(ROOT / f"data/raw/{k}.csv", index=False)
r = run(data)
out = ROOT / "data/out"; out.mkdir(parents=True, exist_ok=True)
r["weekly"].to_csv(out / "weekly_category.csv", index=False)
r["con"].execute("SELECT * FROM v_daily").df().to_csv(out / "daily_facts.csv", index=False)
r["opps"].to_csv(out / "pain_points.csv", index=False)
r["opps"].attrs["gap_scenarios"].to_csv(out / "price_gap_scenarios.csv", index=False)
r["themes"].to_csv(out / "review_themes.csv", index=False)
charts(r, ROOT / "docs/images")
excel(r, ROOT / "excel/private_brands_wbr.xlsx")
(ROOT / "docs/weekly-business-review.md").write_text(markdown(r))
print((ROOT / "docs/weekly-business-review.md").read_text())
