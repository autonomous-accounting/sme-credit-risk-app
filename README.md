# SME Credit Risk App (pilot)

A decision-support web app for Sri Lankan bank credit officers. It scores:

- **New loan applications**, with the application model.
- **Existing SME borrowers**, with the behavioural model.

It returns a 12-month probability of default (90+ days past due), a risk tier, a suggested action and the reasons behind the score.

Live macro data (exchange rate and district rainfall) feeds into the models alongside the borrower's data. Analysts enter the CBSL, SLTDA and CEB series monthly, with the source cited.

> **Status: pilot / demonstration.** The models were trained on a simulated Sri Lankan SME loan book driven by real macro data (research repo `SME-credit-risk-predictor`, tag `results-v2`, Study 2). They have **not** been validated on real bank data and must not be used for real lending decisions until they are. See each model card in `backend/bundles/*/*/MODEL_CARD.md`.

## How it works

```
Banker form (Next.js) ──► FastAPI backend ──► feature pipeline ──► model bundle ──► PD, tier, reasons
                               │                    ▲
                               ▼                    │
                         audit log (SQLite)    macro store (SQLite) ◄── open.er-api.com (USD/LKR)
                                                                   ◄── Open-Meteo ERA5 (district rainfall)
                                                                   ◄── analyst entry (CBSL / SLTDA / CEB)
```

| Part | Role |
|---|---|
| **Models** | `backend/bundles/s2-2026.01/`, converted from the research bundles by `scripts/convert_bundle.py` into plain scikit-learn / XGBoost / LightGBM objects. No research code is needed at runtime. |
| **Feature pipeline** | `backend/app/features.py` is a port of the research transforms. `tests/test_parity.py` proves the app reproduces the research models' predictions exactly, from raw inputs and stored macro data. |
| **Explanations** | Exact TreeSHAP contributions from XGBoost and LightGBM, scaled through the calibrator, so the contributions plus the base value equal the calibrated log-odds (also tested). Reason text comes from fixed templates, never from a language model. |
| **Macro data** | Every value carries its source and timestamp. Series older than 3 months are carried forward and flagged on the report. Fetchers send only coordinates and currency codes, never borrower data. |
| **Audit** | Every assessment is stored with its inputs, macro snapshot, model version and result. |

## Run locally

Backend (Python 3.10+):

```bash
cd backend
python -m venv .venv && .venv/Scripts/activate      # Windows; use .venv/bin/activate elsewhere
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000           # API docs at http://localhost:8000/docs
python -m pytest                                    # parity, feature and API tests
```

Frontend (Node 20+):

```bash
cd frontend
npm install
npm run dev                                         # http://localhost:3000
```

Set `NEXT_PUBLIC_API_URL` if the API is not at `http://localhost:8000`. Set `ADMIN_TOKEN` on the backend to protect the macro-update endpoints; clients then send it in the `X-Admin-Token` header.

## Updating the models

Retrain in the research repo (notebooks 07–13), then run:

```bash
python scripts/convert_bundle.py --research-repo ../SME-credit-risk-predictor
```

This writes a new versioned folder under `backend/bundles/`. The parity test must pass before the new bundle is deployed.

## Not yet built

These are required before any real-bank pilot:
- user accounts and roles;
- a PostgreSQL audit store;
- a PDF export (the report page prints to PDF from the browser);
- deployment;
- a data protection impact assessment under the Personal Data Protection Act No. 9 of 2022;
- revalidation on the bank's own data.
