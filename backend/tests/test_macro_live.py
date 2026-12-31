"""Public-data fetchers and gap estimates. Every HTTP call is answered by a mock transport: no network."""
import datetime as dt

import httpx
import numpy as np
import pandas as pd
import pytest

from app import macro
from conftest import BACKEND

REF = BACKEND / "bundles" / "s2-2026.04" / "reference"


@pytest.fixture
def store(tmp_path):
    return macro.MacroStore(tmp_path / "macro.sqlite", REF)


def _csv(rows):
    return "DATAFLOW,COUNTRY,TIME_PERIOD,OBS_VALUE\n" + "".join(f"IMF.STA:X,LKA,{p},{v}\n" for p, v in rows)


def _imf_client(cpi, gdp, exports=()):
    def handler(req: httpx.Request):
        path = req.url.path
        if ",CPI/" in path:
            return httpx.Response(200, text=_csv(cpi))
        if ",QNEA/" in path:
            return httpx.Response(200, text=_csv(gdp))
        if ",IMTS/" in path:
            return httpx.Response(200, text=_csv(exports))
        return httpx.Response(404)
    return httpx.Client(transport=httpx.MockTransport(handler))


# official (seed) values for late 2025, used as the overlap the fetchers are checked against
CPI_OK = [("2025-M09", 1.5), ("2025-M10", 2.1), ("2025-M11", 2.1), ("2025-M12", 2.1), ("2026-M01", 2.3), ("2026-M02", 1.6)]
EXPORTS_OK = [("2025-M10", 1247.7e6), ("2025-M11", 1099.0e6), ("2025-M12", 1104.5e6), ("2026-M01", 1025.7e6)]
GDP_OK = ([(f"2024-Q{q}", 100.0) for q in range(1, 5)]
          + [("2025-Q1", 104.7), ("2025-Q2", 105.0), ("2025-Q3", 105.3), ("2025-Q4", 104.8), ("2026-Q1", 104.7 * 1.051)])


def test_imf_fetch_checks_the_overlap_then_writes_only_new_months(store):
    out = macro.fetch_imf(store, _imf_client(CPI_OK, GDP_OK, EXPORTS_OK))
    assert all(r["ok"] for r in out), out
    long = store.national_long().set_index(["series", "period"])
    assert long.loc[("ccpi_yoy_pct", "2026-02"), "value"] == 1.6
    assert long.loc[("ccpi_yoy_pct", "2026-02"), "origin"] == "api"
    assert long.loc[("ccpi_yoy_pct", "2025-12"), "origin"] == "seed"  # official value untouched
    assert [long.loc[("gdp_growth_total", f"2026-0{m}"), "value"] for m in (1, 2, 3)] == [5.1, 5.1, 5.1]
    assert long.loc[("exports_usd_mn", "2026-01"), "value"] == 1025.7


def test_imf_series_that_disagrees_with_official_figures_is_rejected(store):
    bad_cpi = [(p, v - 6.0) for p, v in CPI_OK]  # e.g. a base-year splice error
    out = {r["series"]: r for r in macro.fetch_imf(store, _imf_client(bad_cpi, GDP_OK, EXPORTS_OK))}
    assert not out["ccpi_yoy_pct"]["ok"] and "differs from the official series" in out["ccpi_yoy_pct"]["error"]
    assert out["exports_usd_mn"]["ok"] and out["gdp_growth_total"]["ok"]
    assert store.national_long().query("series == 'ccpi_yoy_pct'").period.max() == "2025-12"


def test_api_values_never_replace_analyst_values(store):
    store.set_national("2026-01", "ccpi_yoy_pct", 2.4, "DCS press release")
    assert store.set_national("2026-01", "ccpi_yoy_pct", 9.9, "api", origin="api") is False
    macro.fetch_imf(store, _imf_client(CPI_OK, GDP_OK))
    long = store.national_long().set_index(["series", "period"])
    assert long.loc[("ccpi_yoy_pct", "2026-01"), "value"] == 2.4
    assert long.loc[("ccpi_yoy_pct", "2026-02"), "value"] == 1.6  # later months still filled


def _fuel_row(key, values):
    return {"kind": "fuel", "sortKey": key, "values": values}


ARCHIVE = [
    _fuel_row(20251001, ["335", "299", "277", "313"]),
    _fuel_row(20251101, ["335", "294", "277", "313"]),
    _fuel_row(20260110, ["340", "", "290", ""]),     # blank = unchanged
    _fuel_row(20260120, ["340", "310", "", ""]),     # after the 15th: counts from February
    {"kind": "bitumen", "sortKey": 20260101, "values": ["1", "2", "3"]},
]


def test_fuel_price_is_the_one_in_effect_on_the_15th():
    m = macro.fuel_monthly(ARCHIVE, dt.date(2026, 2, 20))
    assert m["petrol92_rs_l"]["2025-10"] == 299 and m["petrol92_rs_l"]["2025-11"] == 294
    assert m["petrol92_rs_l"]["2026-01"] == 294 and m["petrol92_rs_l"]["2026-02"] == 310
    assert m["diesel_rs_l"]["2026-01"] == 290 and m["diesel_rs_l"]["2026-02"] == 290
    assert "2026-03" not in m["diesel_rs_l"]
    assert "2026-02" not in macro.fuel_monthly(ARCHIVE, dt.date(2026, 2, 10))["diesel_rs_l"]


def _cpc_client(current):
    def handler(req: httpx.Request):
        if req.url.path.endswith("historical-prices/active"):
            return httpx.Response(200, json={"success": True, "data": ARCHIVE})
        return httpx.Response(200, json={"success": True, "data": [{"product": k, "price": v} for k, v in current.items()]})
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_fuel_fetch_confirms_columns_against_the_current_price_list(store):
    ok = {r["series"]: r for r in macro.fetch_fuel(store, _cpc_client({"Lanka Petrol 92 Octane": 310, "Lanka Auto Diesel": 290}))}
    assert ok["petrol92_rs_l"]["ok"] and ok["diesel_rs_l"]["ok"]
    assert store.national_long().query("series == 'diesel_rs_l' and period == '2026-01'").value.iloc[0] == 290
    swapped = {r["series"]: r for r in macro.fetch_fuel(store, _cpc_client({"Lanka Petrol 92 Octane": 290, "Lanka Auto Diesel": 310}))}
    assert not swapped["petrol92_rs_l"]["ok"] and "layout may have changed" in swapped["petrol92_rs_l"]["error"]


def test_gap_estimates():
    idx = pd.period_range("2024-01", "2026-03", freq="M")
    # seasonal: Jan-Dec pattern, 2025 is 10% above 2024; published to 2025-12
    pattern = np.array([10, 8, 9, 7, 6, 5, 6, 7, 6, 8, 9, 12], dtype=float)
    x = pd.Series(np.r_[pattern, pattern * 1.1, [np.nan] * 3], index=idx)
    v, how = macro._fill_series(x, seasonal=True)
    assert how["2026-02"] == "seasonal estimate" and v["2026-02"] == pytest.approx(8 * 1.1 * 1.1)
    # non-seasonal: interpolate inside a gap, carry forward after the last value
    y = pd.Series([1.0] + [np.nan] * 3 + [5.0] + [np.nan] * 2, index=pd.period_range("2026-01", "2026-07", freq="M"))
    v, how = macro._fill_series(y, seasonal=False)
    assert list(v) == [1, 2, 3, 4, 5, 5, 5]
    assert list(how) == [None, "interpolated", "interpolated", "interpolated", None, "carried forward", "carried forward"]


def test_scoring_month_defaults_to_last_full_month_within_published_data(store):
    store.set_national("2026-04", "usd_lkr", 316.0, "test", origin="api")
    assert store.complete_period() == pd.Period("2025-12", "M")
    assert store.scoring_default(dt.date(2026, 12, 27)) == pd.Period("2026-04", "M")  # newest published value
    assert store.scoring_default(dt.date(2026, 3, 2)) == pd.Period("2026-02", "M")    # last full month
    est = {e["series"]: e for e in store.estimated(pd.Period("2026-04", "M"))}
    assert est["awpr_pct"]["method"] == "carried forward"
    assert est["tourist_arrivals"]["method"] == "seasonal estimate"
    assert "usd_lkr" not in est


def test_import_preview_then_apply(store):
    import importlib.util
    spec = importlib.util.spec_from_file_location("import_macro", BACKEND / "scripts" / "import_macro.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    store.set_national("2026-02", "usd_lkr", 309.3, "api test", origin="api")
    rows = pd.DataFrame([{"series": "awpr_pct", "period": "2026-01", "value": 8.88, "source": "CBSL WEI"},
                         {"series": "awpr_pct", "period": "2025-12", "value": 8.94, "source": "CBSL WEI"},
                         {"series": "usd_lkr", "period": "2026-02", "value": 309.29, "source": "CBSL"}])
    actions = list(mod.preview(store, rows).action)
    assert actions[0].startswith("replaces estimate 8.94 (carried forward)")
    assert actions[1] == "same" and actions[2] == "revises api value 309.3"
    for r in rows.itertuples():
        store.set_national(r.period, r.series, r.value, r.source)
    assert store.estimated(pd.Period("2026-01", "M"))[0]["series"] != "awpr_pct"
    assert store.set_national("2026-01", "awpr_pct", 1.0, "api", origin="api") is False


def _fred_client(monthly, daily):
    def handler(req: httpx.Request):
        rows = monthly if req.url.params["id"] == "EXSLUS" else daily
        return httpx.Response(200, text="observation_date,value\n" + "".join(f"{d},{v}\n" for d, v in rows))
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_usd_lkr_from_fred_monthly_then_partial_daily_mean(store):
    monthly = [("2025-11-01", 306.14), ("2025-12-01", 309.10), ("2026-01-01", 309.46), ("2026-02-01", 309.29)]
    daily = [("2026-02-27", 309.0), ("2026-03-02", 310.0), ("2026-03-03", "."), ("2026-03-04", 312.0)]
    out = macro.fetch_usd_lkr(store, _fred_client(monthly, daily))[0]
    assert out["ok"] is not False and out["values_written"] == 3 and out["months"] == "2026-01 to 2026-03 (partial)"
    long = store.national_long().set_index(["series", "period"])
    assert long.loc[("usd_lkr", "2026-02"), "value"] == 309.29
    assert long.loc[("usd_lkr", "2026-03"), "value"] == 311.0  # mean of 2 published days; "." is a holiday
    assert "partial month" in long.loc[("usd_lkr", "2026-03"), "source"]
    bad = [(d, v * 1.05) for d, v in monthly]
    import pytest as _p
    with _p.raises(ValueError, match="differs from the official series"):
        macro.fetch_usd_lkr(store, _fred_client(bad, daily))
