"""Macro data store (SQLite) with provenance, plus live fetchers for public sources.

Every value carries its source, its origin (seed / manual / api) and when it was recorded. The store is seeded
with the real monthly history the models were trained on (to December 2025). After that, public sources fill in:
  - Inflation (CCPI % y/y), real GDP growth and merchandise exports: IMF SDMX API (free, no key). The IMF
    republishes the DCS / CBSL / Customs figures; each fetch is checked against the official values it overlaps.
  - USD/LKR: FRED (US Federal Reserve H.10), the source of the training data: monthly averages, plus the mean of
    the daily rates so far for the latest month.
  - Auto diesel and petrol 92 prices: Ceylon Petroleum Corporation's public price feed (the one its website uses).
  - District rainfall: Open-Meteo ERA5 archive, the same source used to build the training data, converted to a
    z-score against each district's 1991-2020 monthly normal.
  - The rest (AWPR, tourist arrivals, remittances, private credit, unemployment, sector GDP, electricity
    tariff, power cuts) have no usable public API and are entered by an analyst with the source cited.
API values never overwrite seed or analyst values. When a series has no published value for a month, it is
estimated and flagged: seasonal series (arrivals, exports, remittances) as the same month last year times their
recent year-on-year growth; other series by interpolation between published values, or by carrying the last one
forward. Fetchers send only fixed query parameters (country codes, coordinates), never borrower data.
"""
import csv
import datetime as dt
import io
import re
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
SEASONAL = {"tourist_arrivals", "exports_usd_mn", "remittances_usd_mn"}
OFFICIAL = ("seed", "manual")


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
            cols = {r[1] for r in c.execute("PRAGMA table_info(national)")}
            if "origin" not in cols:
                c.execute("ALTER TABLE national ADD COLUMN origin TEXT")
            c.execute("""UPDATE national SET origin = CASE WHEN source = ? THEN 'seed'
                         WHEN source LIKE 'open.er-api%' THEN 'api' ELSE 'manual' END WHERE origin IS NULL""", (SEED_SOURCE,))

    def _seed(self, c):
        now = _now()
        m = pd.read_csv(self.ref / "macro_national_monthly.csv")
        rows = [(r.period, s, float(getattr(r, s)), SEED_SOURCE, now) for r in m.itertuples() for s in SERIES
                if not pd.isna(getattr(r, s))]
        c.executemany("INSERT INTO national (period, series, value, source, recorded_at) VALUES (?,?,?,?,?)", rows)
        rain = pd.read_csv(self.ref / "district_rainfall_history.csv")
        c.executemany("INSERT INTO rainfall VALUES (?,?,?,?,?,?)",
                      [(r.period, r.district, r.rain_mm, r.rain_z, "Open-Meteo ERA5 archive (seed)", now) for r in rain.itertuples()])

    # ------------------------------------------------------------------ writes
    def set_national(self, period: str, series: str, value: float, source: str, origin: str = "manual") -> bool:
        """Store one monthly value. API values never replace seed or analyst values; returns whether it was written."""
        if series not in SERIES:
            raise KeyError(f"unknown series {series}")
        pd.Period(period, "M")  # validates the format
        if not np.isfinite(value):
            raise ValueError("value must be a finite number")
        with self._conn() as c:
            if origin == "api":
                row = c.execute("SELECT origin FROM national WHERE period = ? AND series = ?", (period, series)).fetchone()
                if row and row[0] in OFFICIAL:
                    return False
            c.execute("INSERT OR REPLACE INTO national (period, series, value, source, recorded_at, origin) VALUES (?,?,?,?,?,?)",
                      (period, series, float(value), source, _now(), origin))
        return True

    def last_official(self, series: str) -> pd.Period | None:
        with self._conn() as c:
            p = c.execute("SELECT MAX(period) FROM national WHERE series = ? AND origin IN ('seed', 'manual')", (series,)).fetchone()[0]
        return pd.Period(p, "M") if p else None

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

    def national_filled(self, until: pd.Period) -> tuple[pd.DataFrame, pd.DataFrame]:
        """Monthly frame from the start of the history to `until` with every gap estimated (see module docstring).
        Returns (values, method) where method holds None for published values, otherwise how the value was estimated."""
        long = self.national_long()
        w = long.pivot(index="period", columns="series", values="value")
        w.index = pd.PeriodIndex(w.index, freq="M")
        idx = pd.period_range(w.index.min(), max(until, w.index.max()), freq="M")
        w = w.reindex(idx)
        values, method = w.copy(), pd.DataFrame(None, index=idx, columns=w.columns, dtype=object)
        for s in w.columns:
            values[s], method[s] = _fill_series(w[s], s in SEASONAL)
        return values.loc[:until], method.loc[:until]

    def national_wide(self, until: pd.Period) -> tuple[pd.DataFrame, dict]:
        """Monthly frame to `until` with gaps estimated. Returns (frame, last published period per series)."""
        values, _ = self.national_filled(until)
        long = self.national_long()
        last_real = {s: (pd.Period(long.loc[long.series == s, "period"].max(), "M") if (long.series == s).any() else None)
                     for s in SERIES}
        return values, last_real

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

    def scoring_default(self, today: dt.date | None = None) -> pd.Period:
        """Month assessments use unless another is chosen: the last full calendar month, but never later than the
        newest published value and never earlier than the month in which every series is published."""
        last_full = pd.Period(today or dt.date.today(), "M") - 1
        return max(self.complete_period(), min(last_full, self.latest_period()))

    def latest_period(self) -> pd.Period:
        with self._conn() as c:
            p = c.execute("SELECT MAX(period) FROM national").fetchone()[0]
        return pd.Period(p, "M")

    def status(self, at: pd.Period | None = None) -> list[dict]:
        """Per series: the value used for month `at` (published or estimated) and the latest published value."""
        at = at or self.scoring_default()
        long = self.national_long()
        values, method = self.national_filled(at)
        out = []
        for s in SERIES:
            d = long[(long.series == s) & (long.period <= str(at))].sort_values("period")
            if d.empty:
                continue
            last = d.iloc[-1]
            age = (at - pd.Period(last.period, "M")).n
            m = method[s].iloc[-1] if s in method else None
            m = None if m is None or (isinstance(m, float) and np.isnan(m)) else str(m)
            out.append({"series": s, "label": LABELS[s][0], "publisher": LABELS[s][1],
                        "value": float(values[s].iloc[-1]), "published_value": float(last.value),
                        "period": last.period, "source": last.source, "origin": last.origin or "manual",
                        "recorded_at": last.recorded_at, "months_stale": int(age), "stale": age >= 3,
                        "estimated": m is not None, "estimate_method": m})
        return out

    def estimated(self, at: pd.Period) -> list[dict]:
        return [{"series": m["series"], "label": m["label"], "last": m["period"], "method": m["estimate_method"]}
                for m in self.status(at) if m["estimated"]]


def _fill_series(x: pd.Series, seasonal: bool) -> tuple[pd.Series, pd.Series]:
    """Estimate the gaps after a series' first published value. Seasonal: same month last year times the growth of
    the last three published months over the same months a year earlier (clipped to 0.5-2). Otherwise: linear
    interpolation between published values, or the last value carried forward after the final one."""
    vals, how = x.copy(), pd.Series([None] * len(x), index=x.index, dtype=object)
    real = x.dropna()
    if real.empty:
        return vals, how
    pos = {p: i for i, p in enumerate(x.index)}
    for i, p in enumerate(x.index):
        if p <= real.index[0] or not np.isnan(x.iloc[i]):
            continue
        prev = real[real.index < p]
        nxt = real[real.index > p]
        if seasonal and i >= 12 and not np.isnan(vals.iloc[i - 12]):
            recent = [q for q in prev.index[::-1] if q - 12 in pos and not np.isnan(x.iloc[pos[q - 12]])][:3]
            base = sum(x.iloc[pos[q - 12]] for q in recent)
            g = float(np.clip(sum(prev[q] for q in recent) / base, 0.5, 2.0)) if recent and base > 0 else 1.0
            vals.iloc[i], how.iloc[i] = vals.iloc[i - 12] * g, "seasonal estimate"
        elif len(nxt):
            a, b = prev.index[-1], nxt.index[0]
            vals.iloc[i] = prev.iloc[-1] + (nxt.iloc[0] - prev.iloc[-1]) * (p - a).n / (b - a).n
            how.iloc[i] = "interpolated"
        else:
            vals.iloc[i], how.iloc[i] = vals.iloc[i - 1], "carried forward"
    return vals, how


# ---------------------------------------------------------------------- fetchers
def _client(timeout: float = 60) -> httpx.Client:
    return httpx.Client(timeout=timeout, headers={"User-Agent": USER_AGENT}, follow_redirects=True)


def _write_checked(store: MacroStore, series: str, new: dict[str, float], source: str, tol: float, relative: bool,
                   overlap: int = 4) -> dict:
    """Check `new` against the official values it overlaps, then write the months after the last official value."""
    long = store.national_long()
    off = long[(long.series == series) & long.origin.isin(OFFICIAL)].set_index("period").value
    common = sorted(set(off.index) & set(new))[-overlap:]
    if common:
        gaps = [abs(new[p] - off[p]) / (abs(off[p]) if relative else 1) for p in common]
        gap = float(np.mean(gaps))
        if gap > tol:
            unit = "%" if relative else ""
            raise ValueError(f"{series}: {source} differs from the official series by {gap * (100 if relative else 1):.2f}{unit} "
                             f"on average over {common[0]} to {common[-1]}; not used")
    last = store.last_official(series)
    now = pd.Period(dt.date.today(), "M")
    written = [p for p, v in sorted(new.items()) if (last is None or pd.Period(p, "M") > last) and pd.Period(p, "M") <= now
               and store.set_national(p, series, v, source, origin="api")]
    return {"series": series, "source": source, "months": f"{written[0]} to {written[-1]}" if written else "nothing new",
            "period": written[-1] if written else None, "value": new[written[-1]] if written else None,
            "values_written": len(written)}


IMF_DATA = "https://api.imf.org/external/sdmx/2.1/data"


def _imf(client: httpx.Client, flow: str, key: str, start: str) -> dict[str, float]:
    r = client.get(f"{IMF_DATA}/IMF.STA,{flow}/{key}", params={"startPeriod": start},
                   headers={"Accept": "application/vnd.sdmx.data+csv;version=1.0.0"})
    r.raise_for_status()
    return {row["TIME_PERIOD"]: float(row["OBS_VALUE"]) for row in csv.DictReader(io.StringIO(r.text))
            if row.get("TIME_PERIOD") and row.get("OBS_VALUE")}


def fetch_imf(store: MacroStore, client: httpx.Client | None = None) -> list[dict]:
    """CCPI inflation, real GDP growth and merchandise exports for Sri Lanka from the IMF SDMX API."""
    client = client or _client(120)
    start = str(dt.date.today().year - 3)
    out = []

    def run(series, fn):
        try:
            out.append({"ok": True, **fn()})
        except Exception as e:  # one failing series must not stop the others
            out.append({"ok": False, "series": series, "source": "IMF", "error": str(e)[:300]})

    def cpi():
        raw = _imf(client, "CPI", "LKA.CPI._T.YOY_PCH_PA_PT.M", start)
        return _write_checked(store, "ccpi_yoy_pct", {k.replace("-M", "-"): round(v, 2) for k, v in raw.items()},
                              "IMF CPI dataset (DCS CCPI, % y/y), api.imf.org", tol=0.3, relative=False)

    def gdp():
        q = pd.Series(_imf(client, "QNEA", "LKA.B1GQ.Q.NSA.XDC.Q", start))
        q.index = pd.PeriodIndex(q.index.str.replace("-Q", "Q"), freq="Q")
        g = ((q / q.shift(4) - 1) * 100).dropna().round(1)
        monthly = {str(m): float(v) for p, v in g.items() for m in pd.period_range(p.asfreq("M", "s"), p.asfreq("M", "e"))}
        return _write_checked(store, "gdp_growth_total", monthly, "IMF quarterly national accounts (DCS real GDP, % y/y)",
                              tol=0.3, relative=False)

    def exports():
        raw = _imf(client, "IMTS", "LKA.XG_FOB_USD.G001.M", start)  # reported in US dollars
        return _write_checked(store, "exports_usd_mn", {k.replace("-M", "-"): round(v / 1e6, 1) for k, v in raw.items()},
                              "IMF IMTS merchandise exports (fob, USD mn), api.imf.org", tol=0.01, relative=True)

    run("ccpi_yoy_pct", cpi)
    run("gdp_growth_total", gdp)
    run("exports_usd_mn", exports)
    return out


CPC_ARCHIVE = "https://api.ceypetco.gov.lk/api/admin/historical-prices/active"
CPC_CURRENT = "https://api.ceypetco.gov.lk/api/admin/fuel-prices/active"
CPC_COLUMNS = {"petrol92_rs_l": (1, "Lanka Petrol 92 Octane"), "diesel_rs_l": (2, "Lanka Auto Diesel")}


def _price(v) -> float | None:
    m = re.match(r"\s*([0-9]+(?:\.[0-9]+)?)", str(v or ""))
    return float(m.group(1)) if m else None


def fuel_monthly(archive: list[dict], today: dt.date) -> dict[str, dict[str, float]]:
    """Monthly price per series: the price in effect on the 15th, for every month whose 15th has passed.
    Archive rows list each revision; a blank cell means that product did not change."""
    rows = sorted((r for r in archive if r.get("kind") == "fuel"), key=lambda r: int(r["sortKey"]))
    out = {}
    for series, (col, _) in CPC_COLUMNS.items():
        changes, cur = [], None
        for r in rows:
            v = _price(r["values"][col]) if col < len(r["values"]) else None
            if v is not None and v != cur:
                cur = v
                changes.append((int(r["sortKey"]), v))
        if not changes:
            continue
        first = pd.Period(str(changes[0][0])[:6], "M")
        last = pd.Period(today, "M") if today.day >= 15 else pd.Period(today, "M") - 1
        monthly = {}
        for p in pd.period_range(first, last, freq="M"):
            day = p.year * 10000 + p.month * 100 + 15
            eff = [v for d, v in changes if d <= day]
            if eff:
                monthly[str(p)] = eff[-1]
        out[series] = monthly
    return out


def fetch_fuel(store: MacroStore, client: httpx.Client | None = None) -> list[dict]:
    """Auto diesel and petrol 92 retail prices from the Ceylon Petroleum Corporation's public price feed."""
    client = client or _client(60)
    try:
        a = client.get(CPC_ARCHIVE); a.raise_for_status()
        c = client.get(CPC_CURRENT, params={"limit": 100}); c.raise_for_status()
        archive, current = a.json()["data"], {x["product"]: float(x["price"]) for x in c.json()["data"]}
    except Exception as e:
        return [{"ok": False, "series": s, "source": "CPC", "error": str(e)[:300]} for s in CPC_COLUMNS]
    monthly = fuel_monthly(archive, dt.date.today())
    out = []
    for series, (col, product) in CPC_COLUMNS.items():
        try:
            m = monthly.get(series) or {}
            if not m:
                raise ValueError("no prices in the CPC archive")
            # the archive has no column headers: confirm the column against the current price list by product name
            cells = [_price(r["values"][col]) for r in sorted(archive, key=lambda r: int(r["sortKey"]))
                     if r.get("kind") == "fuel" and col < len(r["values"])]
            latest = [v for v in cells if v is not None][-1]
            if product in current and abs(current[product] - latest) > 0.5:
                raise ValueError(f"CPC archive column {col} ({latest}) does not match the current {product} price "
                                 f"({current[product]}); the feed layout may have changed")
            out.append({"ok": True, **_write_checked(store, series, m, "Ceylon Petroleum Corporation price feed "
                                                     "(price in effect on the 15th)", tol=1.0, relative=False)})
        except Exception as e:
            out.append({"ok": False, "series": series, "source": "CPC", "error": str(e)[:300]})
    return out


FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv"


def _fred(client: httpx.Client, series_id: str, start: str) -> dict[str, float]:
    r = client.get(FRED_CSV, params={"id": series_id, "cosd": start})
    r.raise_for_status()
    rows = list(csv.reader(io.StringIO(r.text)))[1:]
    return {d: float(v) for d, v in rows if v not in ("", ".")}


def fetch_usd_lkr(store: MacroStore, client: httpx.Client | None = None) -> list[dict]:
    """USD/LKR monthly averages from FRED (US Federal Reserve H.10 noon rates), the source of the training data.
    Months after the last published monthly average use the mean of the daily rates so far, labelled partial."""
    client = client or _client(60)
    start = f"{dt.date.today().year - 3}-01-01"
    monthly = {d[:7]: round(v, 2) for d, v in _fred(client, "EXSLUS", start).items()}
    out = _write_checked(store, "usd_lkr", monthly, "FRED EXSLUS monthly average (Federal Reserve H.10)", tol=0.005, relative=True)
    daily = pd.Series(_fred(client, "DEXSLUS", start))
    if len(daily):
        daily.index = pd.PeriodIndex(pd.to_datetime(daily.index), freq="D")
        last_month = max((pd.Period(m, "M") for m in monthly), default=None)
        for p, g in daily.groupby(daily.index.asfreq("M")):
            if last_month is not None and p <= last_month:
                continue
            v = round(float(g.mean()), 2)
            if store.set_national(str(p), "usd_lkr", v, f"FRED DEXSLUS mean of {len(g)} daily rates to {g.index.max()} "
                                  "(partial month)", origin="api"):
                first = out["months"].split(" to ")[0] if out["values_written"] else str(p)
                out.update(months=f"{first} to {p} (partial)", period=str(p), value=v, values_written=out["values_written"] + 1)
    return [{"ok": True, **out}]


def refresh_all(store: MacroStore) -> list[dict]:
    """Run every fetcher; failures are reported per series instead of raised."""
    out = []
    for name, f in [("IMF", fetch_imf), ("usd_lkr", fetch_usd_lkr), ("fuel", fetch_fuel), ("rainfall", fetch_rainfall)]:
        try:
            res = f(store)
            out.extend(res if isinstance(res, list) else [{"ok": True, **res}])
        except Exception as e:
            out.append({"ok": False, "series": name, "error": str(e)[:300]})
    return out


def fetch_rainfall(store: MacroStore, months_back: int = 3, client: httpx.Client | None = None) -> dict:
    """Monthly rainfall for every district from the Open-Meteo ERA5 archive: every complete month since the last
    stored one (at most 24), and always at least the last `months_back` months (ERA5 revises recent days)."""
    client = client or _client(60)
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
    return {"series": "rainfall", "source": "Open-Meteo ERA5 archive", "months": f"{first} to {last_complete}",
            "values_written": written}


def _now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
