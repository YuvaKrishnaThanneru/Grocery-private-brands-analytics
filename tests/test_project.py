import sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from pbgrocery.simulate import simulate, PLANTED
from pbgrocery.analysis import run, connect, DataQualityError


@pytest.fixture(scope="module")
def data():
    return simulate()


@pytest.fixture(scope="module")
def result(data):
    return run(data)


def test_checks_catch_bad_data(data):
    bad = {k: v.copy() for k, v in data.items()}
    bad["daily_item_sales"].loc[0, "units_sold"] = bad["daily_item_sales"].loc[0, "units_received"] + 5
    with pytest.raises(DataQualityError):
        connect(bad)


def test_weekly_shares_are_valid(result):
    w = result["weekly"]
    assert w.pb_unit_share.between(0, 1).all()
    assert w.pb_in_stock.between(0, 1).all()


def test_latest_week_is_a_full_saturday_week(result):
    import pandas as pd
    assert pd.Timestamp(result["week"]).dayofweek == 5


def test_finds_all_planted_problems(result):
    text = " ".join(result["opps"].pain_point)
    for store in PLANTED["bakery_over_order_stores"]:
        assert f"store {store}" in text
    assert PLANTED["short_code_dairy_supplier"] in text
    assert "Snacks" in text
    assert "West" in text


def test_no_false_bakery_stores(result):
    flagged = [p for p in result["opps"].pain_point if p.startswith("Bakery over-received")]
    assert len(flagged) == len(PLANTED["bakery_over_order_stores"])


def test_price_gap_curve_increases(result):
    a, b = result["gap"].attrs["coef"]
    assert b > 0


def test_dairy_reviews_flag_freshness(result):
    t = result["themes"]
    dairy = t[(t.category == "Dairy") & (t.theme == "Freshness")].share.iloc[0]
    other = t[(t.category == "Pantry") & (t.theme == "Freshness")].share.iloc[0]
    assert dairy > 2 * other
