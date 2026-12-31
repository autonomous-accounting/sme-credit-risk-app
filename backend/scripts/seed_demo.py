"""Load the invented sample borrowers in demo/sample_borrowers.json into a demo's assessment store.

    python scripts/seed_demo.py                  # score and show them, save nothing
    python scripts/seed_demo.py --apply          # save them, for administrators and managers of the branch "Demo"

It writes to the same store as the API (DATABASE_URL, else SQLite in DATA_DIR), skips samples already there, and
refuses a store that holds any other assessment, because sample loans must never mix with a bank's real ones. Pass
--allow-existing to add them next to your own tests. The app never deletes assessments, so samples stay once saved.
No decisions or outcomes are added: invented outcomes would look like evidence on the Models page.
"""
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from app.auth import User  # noqa: E402
from app.schemas import AssessRequest  # noqa: E402
from app.service import Service  # noqa: E402

SAMPLES = json.loads((BACKEND / "demo" / "sample_borrowers.json").read_text(encoding="utf-8"))


def seed(service: Service, branch: str = "Demo", allow_existing: bool = False) -> list[dict]:
    """Score and save the samples that are not in the store yet. Returns the new assessments."""
    refs = {s["loan_ref"] for s in SAMPLES}
    # Counted in full, not through recent(), which stops at a limit
    total = len(service.audit.scores())
    have = {r["loan_ref"] for r in service.recent(limit=10_000, q="demo-")} & refs
    if total > len(have) and not allow_existing:
        raise SystemExit(f"This store holds {total - len(have)} assessment(s) that are not samples, so nothing was saved. "
                         "Never load samples into a bank's store. For your own test store, add --allow-existing.")
    user = User("demo-samples", "officer", "Sample data (invented)", branch=branch)
    out = []
    for s in SAMPLES:
        if s["loan_ref"] in have:
            continue
        req = AssessRequest(**{k: s.get(k) for k in ("loan_ref", "inputs", "repayment_history")})  # same checks as the API
        hist = [m.model_dump() for m in req.repayment_history] if req.repayment_history else None
        out.append(service.assess(s["kind"], req.inputs, hist, user=user, loan_ref=req.loan_ref))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="save the samples; without it they are only shown")
    ap.add_argument("--branch", default="Demo", help='branch whose managers see the samples (default "Demo")')
    ap.add_argument("--allow-existing", action="store_true", help="save even if the store holds other assessments")
    a = ap.parse_args()
    bundle = Path(os.environ.get("BUNDLE_DIR", BACKEND / "bundles" / "s2-2026.02"))
    with tempfile.TemporaryDirectory() as tmp:
        s = (Service(bundle, Path(os.environ.get("DATA_DIR", BACKEND / "var")), os.environ.get("DATABASE_URL"))
             if a.apply else Service(bundle, Path(tmp)))
        rows = seed(s, a.branch, a.allow_existing)
    for r in rows:
        print(f"{r['loan_ref']}  {r['kind']:<12} PD {r['pd']:6.1%}  {r['tier']}")
    print(f"{len(rows)} saved, {len(SAMPLES) - len(rows)} already there." if a.apply else "Nothing saved. Add --apply to save them.")
