# SME Credit Risk App (pilot)

A decision-support web app for Sri Lankan bank credit officers. It scores:

- **New loan applications**, with the application model.
- **Existing SME borrowers**, with the behavioural model.

It returns a 12-month probability of default (90+ days past due), a risk tier, a suggested action and the reasons behind the score.

Live macro data feeds into the models alongside the borrower's data. Inflation, GDP growth, USD/LKR, exports, fuel prices and district rainfall update automatically from public APIs; the other series (lending rate, tourist arrivals, remittances and so on) are entered by an analyst with the source cited, and estimated and flagged until they are.

> **Status: pilot / demonstration.** The models were trained on a simulated Sri Lankan SME loan book driven by real macro data (research repo `SME-credit-risk-predictor`, tag `results-v2`, Study 2). They have **not** been validated on real bank data and must not be used for real lending decisions until they are. See each model card in `backend/bundles/*/*/MODEL_CARD.md`.

## How it works

```
Banker form (Next.js) ──► FastAPI backend ──► feature pipeline ──► model bundle ──► PD, tier, reasons
                               │                    ▲
                               ▼                    │
                       audit log (PostgreSQL)  macro store (SQLite) ◄── IMF SDMX API (CCPI, real GDP, exports)
                                                                   ◄── Ceylon Petroleum Corp. feed (diesel, petrol 92)
                                                                   ◄── FRED, Federal Reserve H.10 (USD/LKR)
                                                                   ◄── Open-Meteo ERA5 (district rainfall)
                                                                   ◄── analyst entry (CBSL / SLTDA / CEB)
```

| Part | Role |
|---|---|
| **Models** | `backend/bundles/s2-2026.04/`, converted from the research bundles by `scripts/convert_bundle.py` into plain scikit-learn / XGBoost / LightGBM objects. No research code is needed at runtime. |
| **Feature pipeline** | `backend/app/features.py` is a port of the research transforms. `tests/test_parity.py` proves the app reproduces the research models' predictions exactly, from raw inputs and stored macro data. |
| **Explanations** | Exact TreeSHAP contributions from XGBoost and LightGBM, scaled through the calibrator, so the contributions plus the base value equal the calibrated log-odds (also tested). Reason text comes from fixed templates, never from a language model. |
| **Macro data** | Every value carries its source, origin (seed / analyst / API) and timestamp. The backend refreshes the public sources on start-up and every `MACRO_REFRESH_HOURS` (default 12; `0` turns it off). Each IMF and CPC fetch is checked against the official figures it overlaps and rejected if they disagree; API values never overwrite analyst entries. Assessments use the last full month; any series not yet published for it is estimated (seasonal series: same month last year × recent growth; others: interpolated or carried forward) and marked on the report. Fetchers send only fixed query parameters, never borrower data. |
| **Audit** | Every assessment is stored with the bank's loan reference, its inputs, macro snapshot, model version, result and the banker who ran it. PostgreSQL when `DATABASE_URL` is set (required in production), otherwise a local SQLite file (`backend/app/audit.py`). |
| **Decisions and outcomes** | The officer records a decision; one that differs from the tier's suggested action is an override and needs a reason. A manager later records whether the loan performed. Corrections are added, never overwritten. The Models page compares predicted with actual defaults over 12 months. The override table and the outcome rules are in `backend/app/performance.py`; the table is a working assumption, to be replaced by a bank's credit policy. |
| **Sign-in** | Clerk. The frontend signs bankers in; the backend verifies every request's Clerk session token itself (`backend/app/auth.py`), so the API is protected on its own. Credit officers see only the assessments they ran; managers also see their branch's and record outcomes; administrators see everything and update economic data. |
| **API contract** | Every endpoint has a typed response model (`backend/app/schemas.py`). The frontend's TypeScript types are generated from the OpenAPI schema, so a mismatch fails the frontend build, and `tests/test_contract.py` fails if the schema file is stale. |

## Run locally

Backend (Python 3.10+):

```bash
cd backend
python -m venv .venv && .venv/Scripts/activate      # Windows; use .venv/bin/activate elsewhere
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000           # API docs at http://localhost:8000/docs
python -m pytest                                    # all backend tests
```

The audit tests also run on PostgreSQL when `TEST_DATABASE_URL` points to one; they use a temporary schema and drop it afterwards.

Frontend (Node 22+):

```bash
cd frontend
npm install
npm run dev                                         # http://localhost:3000
npm test                                            # unit and component tests
npm run build && npm run test:e2e                   # browser tests against the real backend and an empty database
```

The browser tests need ports 3000 and 8000 free, and a browser: run `npx playwright install chromium` once, or set `PLAYWRIGHT_CHANNEL=msedge` (or `chrome`) to use an installed one.

Copy `.env.example` to `frontend/.env.local` and set `NEXT_PUBLIC_API_URL` if the API is not at `http://localhost:8000`.

Without Clerk keys both sides run as a **local demo**: no sign-in, every request acts as an administrator, and a banner says so.

### Run with Docker

Create `.env` next to `docker-compose.yml` with `POSTGRES_PASSWORD=` (letters and digits), then:

```bash
docker compose up --build                           # http://localhost:3000
```

This starts PostgreSQL, the API and the web app, reachable from this computer only. To host it, put a reverse proxy with HTTPS in front and also set in `.env`: `APP_ENV=production`, both Clerk keys, `APP_URL` (the web app's public address) and `NEXT_PUBLIC_API_URL` (the API's). Rebuild after changing any `NEXT_PUBLIC_` value. Back up both volumes: `db` holds the audit log and `data` the economic data.

### Sign-in with Clerk

1. Create a Clerk application (email or your bank's SSO). Under **Sessions → Customize session token**, add:
   ```json
   {"metadata": "{{user.public_metadata}}", "email": "{{user.primary_email_address}}", "name": "{{user.full_name}}"}
   ```
2. Set each user's public metadata: administrators `{"role": "admin"}`, managers `{"role": "manager", "branch": "Galle"}`, credit officers `{"branch": "Galle"}`. An assessment belongs to the branch its officer had when it was run.
3. Frontend (`frontend/.env.local`): `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY`, `CLERK_SECRET_KEY`, `NEXT_PUBLIC_CLERK_SIGN_IN_URL=/sign-in`.
4. Backend (environment): `CLERK_PUBLISHABLE_KEY` (the same publishable key; the issuer is derived from it), `CLERK_AUTHORIZED_PARTIES=http://localhost:3000` (your frontend origins) and, in production, `APP_ENV=production`, which refuses to start without Clerk and `DATABASE_URL`.

Clerk holds only banker logins. No borrower data is sent to Clerk.

### Sample borrowers for a demo

`backend/demo/sample_borrowers.json` holds ten invented SMEs, from healthy to critical (five applications, five existing borrowers). To load them into a demo, from `backend/`:

```bash
python scripts/seed_demo.py                         # score and show them, save nothing
python scripts/seed_demo.py --apply                 # save them; administrators and managers of branch "Demo" see them
```

The script refuses a store that already holds other assessments. It adds no decisions or outcomes, because invented outcomes would look like evidence on the Models page.

**Lateness in the model.** Since bundle `s2-2026.02`, a worse payment record can never lower an existing borrower's PD, and paying in full a few days late barely changes it (research repo, notebook 14). The earlier `s2-2026.01` treated one day late almost like a missed instalment. The current bundle `s2-2026.04` is the same design, retrained with settings tuned on the data that includes short delays (research tag `results-v3`). PD levels lag the default rate after a regime change, for every delinquency group; borrowers who have just missed a first instalment are the most underestimated group (research repo, notebook 15). Recalibrate yearly and monitor mean PD against observed defaults.

### When the API changes

```bash
cd backend && python scripts/export_openapi.py      # writes frontend/openapi.json
cd ../frontend && npm run gen:api                   # regenerates src/lib/api-schema.ts
npm run build                                       # type errors show every place the frontend must follow
```

## Updating the models

Retrain in the research repo (notebooks 07–15), then run:

```bash
python scripts/convert_bundle.py --research-repo ../SME-credit-risk-predictor --bundles bundles_s2-2026.04
```

This writes a new versioned folder under `backend/bundles/`. The parity test must pass before the new bundle is deployed.

## Before a real-bank pilot

- **Revalidate and recalibrate on the bank's own loans.** The models have only seen simulated loans, and their predicted defaults ran below the actual rate even there.
- Complete and approve the data protection assessment: `docs/DATA_PROTECTION_ASSESSMENT.md` is a working draft.
- Set a retention period and build deletion, and record who views each assessment.
- Hosting, backups, encryption at rest and an independent security test.
