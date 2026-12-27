# SME Credit Risk App (pilot)

A decision-support web app for Sri Lankan bank credit officers. It scores:

- **New loan applications**, with the application model.
- **Existing SME borrowers**, with the behavioural model.

It returns a 12-month probability of default (90+ days past due), a risk tier, a suggested action and the reasons behind the score.

Live macro data feeds into the models alongside the borrower's data. Inflation, GDP growth, USD/LKR, fuel prices and district rainfall update automatically from public APIs; the other series (lending rate, tourist arrivals, exports, remittances and so on) are entered by an analyst with the source cited, and estimated and flagged until they are.

> **Status: pilot / demonstration.** The models were trained on a simulated Sri Lankan SME loan book driven by real macro data (research repo `SME-credit-risk-predictor`, tag `results-v2`, Study 2). They have **not** been validated on real bank data and must not be used for real lending decisions until they are. See each model card in `backend/bundles/*/*/MODEL_CARD.md`.

## How it works

```
Banker form (Next.js) ──► FastAPI backend ──► feature pipeline ──► model bundle ──► PD, tier, reasons
                               │                    ▲
                               ▼                    │
                         audit log (SQLite)    macro store (SQLite) ◄── IMF SDMX API (CCPI, USD/LKR, real GDP)
                                                                   ◄── Ceylon Petroleum Corp. feed (diesel, petrol 92)
                                                                   ◄── open.er-api.com (USD/LKR, current month)
                                                                   ◄── Open-Meteo ERA5 (district rainfall)
                                                                   ◄── analyst entry (CBSL / SLTDA / CEB)
```

| Part | Role |
|---|---|
| **Models** | `backend/bundles/s2-2026.01/`, converted from the research bundles by `scripts/convert_bundle.py` into plain scikit-learn / XGBoost / LightGBM objects. No research code is needed at runtime. |
| **Feature pipeline** | `backend/app/features.py` is a port of the research transforms. `tests/test_parity.py` proves the app reproduces the research models' predictions exactly, from raw inputs and stored macro data. |
| **Explanations** | Exact TreeSHAP contributions from XGBoost and LightGBM, scaled through the calibrator, so the contributions plus the base value equal the calibrated log-odds (also tested). Reason text comes from fixed templates, never from a language model. |
| **Macro data** | Every value carries its source, origin (seed / analyst / API) and timestamp. The backend refreshes the public sources on start-up and every `MACRO_REFRESH_HOURS` (default 12; `0` turns it off). Each IMF and CPC fetch is checked against the official figures it overlaps and rejected if they disagree; API values never overwrite analyst entries. Assessments use the last full month; any series not yet published for it is estimated (seasonal series: same month last year × recent growth; others: interpolated or carried forward) and marked on the report. Fetchers send only fixed query parameters, never borrower data. |
| **Audit** | Every assessment is stored with its inputs, macro snapshot, model version, result and the banker who ran it. |
| **Sign-in** | Clerk. The frontend signs bankers in; the backend verifies every request's Clerk session token itself (`backend/app/auth.py`), so the API is protected on its own. Roles: credit officer (assess, view) and administrator (also updates economic data). |
| **API contract** | Every endpoint has a typed response model (`backend/app/schemas.py`). The frontend's TypeScript types are generated from the OpenAPI schema, so a mismatch fails the frontend build, and `tests/test_contract.py` fails if the schema file is stale. |

## Run locally

Backend (Python 3.10+):

```bash
cd backend
python -m venv .venv && .venv/Scripts/activate      # Windows; use .venv/bin/activate elsewhere
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000           # API docs at http://localhost:8000/docs
python -m pytest                                    # parity, feature, API, auth and contract tests
```

Frontend (Node 20+):

```bash
cd frontend
npm install
npm run dev                                         # http://localhost:3000
```

Copy `.env.example` to `frontend/.env.local` and set `NEXT_PUBLIC_API_URL` if the API is not at `http://localhost:8000`.

Without Clerk keys both sides run as a **local demo**: no sign-in, every request acts as an administrator, and a banner says so.

### Sign-in with Clerk

1. Create a Clerk application (email or your bank's SSO). Under **Sessions → Customize session token**, add:
   ```json
   {"metadata": "{{user.public_metadata}}", "email": "{{user.primary_email_address}}", "name": "{{user.full_name}}"}
   ```
2. Give administrators the public metadata `{"role": "admin"}`. Everyone else is a credit officer.
3. Frontend (`frontend/.env.local`): `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY`, `CLERK_SECRET_KEY`, `NEXT_PUBLIC_CLERK_SIGN_IN_URL=/sign-in`.
4. Backend (environment): `CLERK_PUBLISHABLE_KEY` (the same publishable key; the issuer is derived from it), `CLERK_AUTHORIZED_PARTIES=http://localhost:3000` (your frontend origins) and, in production, `APP_ENV=production`, which refuses to start without Clerk.

Clerk holds only banker logins. No borrower data is sent to Clerk.

### When the API changes

```bash
cd backend && python scripts/export_openapi.py      # writes frontend/openapi.json
cd ../frontend && npm run gen:api                   # regenerates src/lib/api-schema.ts
npm run build                                       # type errors show every place the frontend must follow
```

## Updating the models

Retrain in the research repo (notebooks 07–13), then run:

```bash
python scripts/convert_bundle.py --research-repo ../SME-credit-risk-predictor
```

This writes a new versioned folder under `backend/bundles/`. The parity test must pass before the new bundle is deployed.

## Not yet built

These are required before any real-bank pilot:
- a PostgreSQL audit store;
- a PDF export (the report page prints to PDF from the browser);
- deployment;
- a data protection impact assessment under the Personal Data Protection Act No. 9 of 2022;
- revalidation on the bank's own data.
