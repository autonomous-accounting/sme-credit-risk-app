"""Import official macro figures from a CSV (columns: series, period, value, source). Preview by default.

    python scripts/import_macro.py macro_updates/2026-12-backfill.csv           # show what would change
    python scripts/import_macro.py macro_updates/2026-12-backfill.csv --apply   # write it

Imported values count as analyst entries: they replace estimates and API values for the same month, and the
automatic fetchers never overwrite them.
"""
import argparse
import os
import sys
from pathlib import Path

import pandas as pd

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from app.macro import SERIES, MacroStore  # noqa: E402


def preview(store: MacroStore, rows: pd.DataFrame) -> pd.DataFrame:
    until = max(pd.Period(p, "M") for p in rows.period)
    values, method = store.national_filled(until)
    long = store.national_long().set_index(["series", "period"])
    out = []
    for r in rows.itertuples():
        p = pd.Period(r.period, "M")
        if (r.series, r.period) in long.index:
            cur = long.loc[(r.series, r.period)]
            same = abs(cur.value - r.value) < 1e-9
            action = "same" if same else f"revises {cur.origin} value {cur.value:g}"
        elif p in values.index and pd.notna(values.loc[p, r.series]):
            action = f"replaces estimate {values.loc[p, r.series]:.4g} ({method.loc[p, r.series]})"
        else:
            action = "new"
        out.append({"series": r.series, "period": r.period, "value": r.value, "action": action})
    return pd.DataFrame(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--data-dir", default=os.environ.get("DATA_DIR", BACKEND / "var"))
    a = ap.parse_args()
    rows = pd.read_csv(a.csv, dtype={"period": str})
    bad = rows[~rows.series.isin(SERIES) | rows.value.isna() | rows.source.fillna("").str.len().lt(3)]
    if len(bad):
        sys.exit(f"rejected rows (unknown series, missing value or source):\n{bad.to_string()}")
    ref = BACKEND / "bundles" / "s2-2026.04" / "reference"
    store = MacroStore(Path(a.data_dir) / "macro.sqlite", ref)
    pv = preview(store, rows)
    pd.set_option("display.width", 200)
    print(pv.to_string(index=False))
    print("\n" + pv.action.str.split(" ").str[0].value_counts().to_string())
    if not a.apply:
        print("\nPreview only. Re-run with --apply to write these values.")
        return
    for r in rows.itertuples():
        store.set_national(r.period, r.series, float(r.value), r.source, origin="manual")
    print(f"\nWrote {len(rows)} values.")


if __name__ == "__main__":
    main()
