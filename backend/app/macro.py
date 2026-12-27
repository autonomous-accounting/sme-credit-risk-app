"""Macro data store (SQLite) with provenance, plus live fetchers for public sources.

Every value carries its source and when it was recorded. The store is seeded with the real monthly history the
models were trained on (to December 2025). After that:
  - USD/LKR: fetched from open.er-api.com (free, no key; latest daily rate stored for the current month).
  - District rainfall: fetched from the Open-Meteo ERA5 archive (free, no key), the same source used to build
    the training data, and converted to a z-score against each district's 1991-2020 monthly normal.
  - Other CBSL / SLTDA / CEB series (inflation, AWPR, fuel, tariffs, arrivals, GDP, unemployment, credit,
    exports, remittances) have no stable public API. They are entered by an analyst with the source cited.
When a series has no value for the scoring month, its latest value is carried forward and flagged as stale.
Fetchers send only coordinates and currency codes, never borrower data.
"""
import datetime as dt
import sqlite3
import time
from pathlib import Path

import httpx
import numpy as np
import pandas as pd

from .features import RAW_MACRO

SERIES = RAW_MACRO + ["petrol92_rs_l"]
LABELS = {
    "ccpi_yoy_pct": ("Inflation (CCPI, % y/y)", "CBSL / DCS"), "awpr_pct": ("Lending rate (AWPR, %)", "CBSL"),
    "usd_lkr": ("USD/LKR exchange rate", "CBSL"), "diesel_rs_l": ("Auto diesel price (Rs/l)", "CPC"),
    "petrol92_rs_l": ("Petrol 92 price (Rs/l)", "CPC"), "electricity_tariff_index": ("Electricity tariff index (2015=100)", "PUCSL / CEB"),
    "power_cut_hours": ("Scheduled power cuts (hours/day)", "CEB"), "tourist_arrivals": ("Tourist arrivals (month)", "SLTDA"),
    "gdp_growth_total": ("GDP growth (% y/y, quarterly)", "DCS"), "gdp_growth_agriculture": ("Agriculture growth (%)", "DCS"),
    "gdp_growth_industry": ("Industry growth (%)", "DCS"), "gdp_growth_services": ("Services growth (%)", "DCS"),
    "unemployment_rate": ("Unemployment rate (%)", "DCS"), "private_credit_growth_pct": ("Private credit growth (% y/y)", "CBSL"),
    "exports_usd_mn": ("Merchandise exports (USD mn)", "CBSL / EDB"), "remittances_usd_mn": ("Workers' remittances (USD mn)", "CBSL"),
}
USER_AGENT = "sme-credit-risk-app/0.1"
SEED_SOURCE = "Research reference data (official releases compiled to Dec 2025)"


class MacroStore:
    def __init__(self, db_path: Path, reference_dir: Path):
        self.db_path, self.ref = Path(db_path), Path(reference_dir)
        self.normals = pd.read_csv(self.ref / "district_rainfall_normals.csv")
        self._init()

    def _conn(self):
        return sqlite3.connect(self.db_path)

    def _init(self):
        with self._conn() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS national (period TEXT, series TEXT, value REAL, source TEXT,
                         recorded_at TEXT, PRIMARY KEY (period, series))""")
            c.execute("""CREATE TABLE IF NOT EXISTS rainfall (period TEXT, district TEXT, rain_mm REAL, rain_z REAL,
                         source TEXT, recorded_at TEXT, PRIMARY KEY (period, district))""")
            if c.execute("SELECT COUNT(*) FROM national").fetchone()[0] == 0:
                self._seed(c)

    def _seed(self, c):
        now = _now()
        m = pd.read_csv(self.ref / "macro_national_monthly.csv")
        rows = [(r.period, s, float(getattr(r, s)), SEED_SOURCE, now) for r in m.itertuples() for s in SERIES
                if not pd.isna(getattr(r, s))]
        c.executemany("INSERT INTO national VALUES (?,?,?,?,?)", rows)
        rain = pd.read_csv(self.ref / "district_rainfall_history.csv")
        c.executemany("INSERT INTO rainfall VALUES (?,?,?,?,?,?)",
                      [(r.period, r.district, r.rain_mm, r.rain_z, "Open-Meteo ERA5 archive (seed)", now) for r in rain.itertuples()])

    # ------------------------------------------------------------------ writes
    def set_national(self, period: str, series: str, value: float, source: str):
        if series not in SERIES:
            raise KeyError(f"unknown series {series}")
        pd.Period(period, "M")  # validates the format
        with self._conn() as c:
            c.execute("INSERT OR REPLACE INTO national VALUES (?,?,?,?,?)", (period, series, float(value), source, _now()))

    def set_rainfall(self, period: str, district: str, rain_mm: float, source: str):
        month = int(period[5:7])
        n = self.normals[(self.normals.district == district) & (self.normals.month == month)].iloc[0]
        z = (rain_mm - n.normal_mm) / n.sd_mm
        with self._conn() as c:
            c.execute("INSERT OR REPLACE INTO rainfall VALUES (?,?,?,?,?,?)", (period, district, rain_mm, float(z), source, _now()))

    # ------------------------------------------------------------------ reads
    def national_long(self) -> pd.DataFrame:
        with self._conn() as c:
            return pd.read_sql("SELECT * FROM national", c)

    def national_wide(self, until: pd.Period) -> tuple[pd.DataFrame, dict]:
        """Monthly frame from 2015-01 to `until`, carrying each series forward. Returns (frame, last real period per series)."""
        long = self.national_long()
        w = long.pivot(index="period", columns="series", values="value")
        w.index = pd.PeriodIndex(w.index, freq="M")
        idx = pd.period_range(w.index.min(), max(until, w.index.max()), freq="M")
        last_real = {s: (w[s].last_valid_index() if s in w else None) for s in SERIES}
        w = w.reindex(idx).ffill()
        return w.loc[:until], last_real

    def rainfall(self) -> pd.DataFrame:
        with self._conn() as c:
            r = pd.read_sql("SELECT period, district, rain_mm, rain_z, source FROM rainfall", c)
        r["period"] = pd.PeriodIndex(r.period, freq="M")
        return r

    def complete_period(self, required: list[str] = RAW_MACRO) -> pd.Period:
        """Latest month in which every required series has a published value.

        Scoring later than this would carry stale levels forward, and the 12-month change features would compare
        a stale level with a fresh one, inventing movements that never happened.
        """
        long = self.national_long()
        last = long.groupby("series").period.max()
        return min(pd.Period(last[s], "M") for s in required)

    def behind(self, at: pd.Period, required: list[str] = RAW_MACRO) -> list[dict]:
        long = self.national_long()
        last = long.groupby("series").period.max()
        return [{"series": s, "label": LABELS[s][0], "last": last[s]} for s in required if pd.Period(last[s], "M") < at]

    def latest_period(self) -> pd.Period:
        with self._conn() as c:
            p = c.execute("SELECT MAX(period) FROM national").fetchone()[0]
        return pd.Period(p, "M")

    def status(self, at: pd.Period | None = None) -> list[dict]:
        at = at or self.latest_period()
        long = self.national_long()
        out = []
        for s in SERIES:
            d = long[(long.series == s) & (long.period <= str(at))].sort_values("period")
            if d.empty:
                continue
            last = d.iloc[-1]
            age = (at - pd.Period(last.period, "M")).n
            out.append({"series": s, "label": LABELS[s][0], "publisher": LABELS[s][1], "value": float(last.value),
                        "period": last.period, "source": last.source, "recorded_at": last.recorded_at,
                        "months_stale": int(age), "stale": age >= 3})
        return out


# ---------------------------------------------------------------------- fetchers
def fetch_usd_lkr(store: MacroStore, client: httpx.Client | None = None) -> dict:
    client = client or httpx.Client(timeout=20, headers={"User-Agent": USER_AGENT})
    r = client.get("https://open.er-api.com/v6/latest/USD")
    r.raise_for_status()
    j = r.json()
    rate = float(j["rates"]["LKR"])
    period = str(pd.Period(dt.datetime.utcfromtimestamp(j["time_last_update_unix"]), "M"))
    store.set_national(period, "usd_lkr", rate, f"open.er-api.com daily rate {j.get('time_last_update_utc', '')}".strip())
    return {"series": "usd_lkr", "period": period, "value": rate}


def fetch_rainfall(store: MacroStore, months_back: int = 3, client: httpx.Client | None = None) -> dict:
    """Monthly rainfall for every district from the Open-Meteo ERA5 archive: every complete month since the last
    stored one (at most 24), and always at least the last `months_back` months (ERA5 revises recent days)."""
    client = client or httpx.Client(timeout=60, headers={"User-Agent": USER_AGENT})
    today = dt.date.today()
    last_complete = pd.Period(today, "M") - 1
    # ERA5 lags about 5 days; a month is complete once its last day is at least 6 days old
    if (today - last_complete.end_time.date()).days < 6:
        last_complete -= 1
    have = set(store.rainfall().period.unique())
    gap = min(have)
    while gap in have:  # first month missing after the start of the stored history
        gap += 1
    first = min(last_complete - (months_back - 1), max(gap, last_complete - 23))
    coords = store.normals.drop_duplicates("district")[["district", "lat", "lon"]].reset_index(drop=True)
    written = 0
    for start in range(0, len(coords), 5):
        chunk = coords.iloc[start:start + 5]
        params = {"latitude": ",".join(map(str, chunk.lat)), "longitude": ",".join(map(str, chunk.lon)),
                  "start_date": str(first.start_time.date()), "end_date": str(last_complete.end_time.date()),
                  "daily": "precipitation_sum", "timezone": "Asia/Colombo"}
        r = client.get("https://archive-api.open-meteo.com/v1/archive", params=params)
        r.raise_for_status()
        j = r.json()
        j = j if isinstance(j, list) else [j]
        for loc, district in zip(j, chunk.district):
            s = pd.Series(loc["daily"]["precipitation_sum"], index=pd.to_datetime(loc["daily"]["time"]), dtype=float)
            for p, mm in s.groupby(s.index.to_period("M")).sum(min_count=20).items():
                if not np.isnan(mm):
                    store.set_rainfall(str(p), district, float(mm), "Open-Meteo ERA5 archive")
                    written += 1
        time.sleep(1.0)
    return {"series": "rainfall", "months": f"{first} to {last_complete}", "values_written": written}


def _now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
