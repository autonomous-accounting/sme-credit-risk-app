"""The invented sample borrowers and the script that loads them."""
import pytest

from app.auth import User
from app.service import Service
from conftest import BACKEND
from scripts.seed_demo import SAMPLES, seed


@pytest.fixture()
def store(tmp_path):
    return Service(BACKEND / "bundles" / "s2-2026.02", tmp_path)


def test_samples_load_once_and_only_their_branch_sees_them(store):
    rows = seed(store)
    assert [r["loan_ref"] for r in rows] == [s["loan_ref"] for s in SAMPLES]
    assert seed(store) == []
    assert len(store.recent(user=User("m", "manager", branch="Demo"))) == len(SAMPLES)
    assert store.recent(user=User("m2", "manager", branch="Galle")) == []
    assert store.recent(user=User("o", "officer", branch="Demo")) == []
    assert all(not r["decisions"] and not r["outcomes"] for r in rows)


def test_samples_run_from_healthy_to_critical(store):
    pds = {r["loan_ref"]: r["pd"] for r in seed(store)}
    assert pds["DEMO-A01"] < 0.05 < 0.35 < pds["DEMO-A05"]
    assert pds["DEMO-B01"] < 0.05 < 0.35 < pds["DEMO-B05"]


def test_refuses_a_store_with_other_loans(store):
    s = SAMPLES[0]
    store.assess(s["kind"], s["inputs"], loan_ref="LN-2026-0001")
    with pytest.raises(SystemExit, match="not samples"):
        seed(store)
    assert len(store.recent()) == 1
    assert len(seed(store, allow_existing=True)) == len(SAMPLES)


def test_a_worse_payment_record_never_lowers_the_pd(store):
    """Each step is at least as bad as the one before: later, less paid, or late in more months."""
    ok = [(1.0, 0)]
    steps = [ok * 12, ok * 11 + [(1.0, 1)], ok * 11 + [(1.0, 10)], ok * 10 + [(1.0, 10)] * 2, ok * 10 + [(0.8, 12)] * 2,
             ok * 9 + [(0.7, 15)] * 3, ok * 9 + [(0.6, 25)] * 3, ok * 9 + [(0.5, 25)] + [(0.5, 40)] * 2,
             ok * 6 + [(0.4, 25)] + [(0.4, 50)] * 5, [(0.2, 80)] * 12]  # over 30 days late follows an overdue month
    for s in (x for x in SAMPLES if x["kind"] == "behavioural"):
        pds = [store.assess("behavioural", s["inputs"], [{"paid_share": a, "days_past_due": d} for a, d in h])["pd"] for h in steps]
        assert all(b >= a - 1e-9 for a, b in zip(pds, pds[1:])), (s["loan_ref"], pds)
        assert pds[1] < pds[0] + 0.05  # one day late, paid in full, is a small matter
