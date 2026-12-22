# InfraSetu Backend — FastAPI + PostgreSQL/PostGIS

For department data imports, field validation, finance handoffs and pilot
measurements, see [Department data and pilot](docs/department-data-pilot.md).

This backend implements the API contract recovered from the InfraSetu frontend analysis.

## Scope

Implemented modules:
- Authentication: login, me, logout
- Assets + maintenance
- Complaints
- AI detections
- Risk + critical alerts
- Work orders and contractor transitions
- Contractors
- Dashboard analytics
- Audit trail
- File/image uploads
- Satellite records/history
- Notifications
- Read-only NIC Maharashtra road-network reference query for the map

The frontend report says the current UI uses `VITE_API_BASE_URL` (default `/api`) and sends `Authorization: Bearer <token>`. The API below therefore exposes the routes under `/api`.

## Important contract decisions

1. The frontend currently uses `PUT /work-orders/{id}` for three semantically different transitions:
   - `{ "status": "In Progress" }`
   - evidence fields (`beforeImage`, `afterImage`, `notes`)
   - verification fields (`verificationStatus`, `verificationConfidence`)
   This backend preserves that exact contract.

2. The report says upload storage/type/size details are "Needs clarification". This implementation uses configurable local storage for development:
   - `POST /api/uploads`
   - returned URL is `/media/<filename>`
   Production should replace local storage with object storage.

3. Refresh-token behavior is "Needs clarification" in the source report. This implementation uses short-lived access JWTs only. A refresh-token system can be added later without changing the main resource APIs.

4. **Computer vision:** `app/services/ai_service.py` loads the local `models/NILSMS_best.pt` Ultralytics YOLO model. It detects configured road-defect classes from submitted photos. `app/services/verification_service.py` compares defect counts in before/after evidence; it is not a dedicated repair classifier. Officers still make the final repair decision.

5. **Risk:** the backend calculates an explainable score from YOLO evidence, detected defect count, complaint volume, and asset age with fixed weights. It is not statistically calibrated against an official inspection dataset and must not be used as an automatic funding or safety decision.

6. **Satellite history:** rows created by `scripts/seed.py` are generated demo values, not measurements from satellite imagery. The UI labels them as development data. A real imagery provider and authorized endpoint are still needed.

7. **Citizen photo checks:** the report form uses the local YOLO model to check potholes and road cracks before upload. Unsupported issue types remain available for officer review. The model does not prove the exact asset or location. A SHA-256 fingerprint deduplicates identical evidence in the risk score, so a byte-identical re-upload does not increase report-volume points.

8. **Road map layer:** `/api/gis/roads` queries the public NIC `Maharashtra_road` ArcGIS layer as read-only geometry context. It does not establish ownership, road condition, or maintenance responsibility. The upstream service may be unavailable or limit results.

9. **Seed data:** `scripts/seed.py` creates demo accounts and records. Do not import this data into a production database.

## Run locally

### Option A — Docker

```bash
cp .env.example .env
docker compose up --build
```

The database is exposed on host port `5434`; the API container connects to the Compose service at `db:5432`.

API docs:
- http://localhost:8000/docs
- http://localhost:8000/redoc

### Option B — Local Python

Requirements:
- Python 3.12+
- PostgreSQL 16+
- PostGIS installed

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
alembic upgrade head
python scripts/seed.py
uvicorn app.main:app --reload
```

## Environment

See `.env.example`.

## Jupyter notebook

Open `notebooks/InfraSetu_YOLO_Evaluation.ipynb` in VS Code and select the backend `.venv` as its Python kernel. If that environment is not listed, install `ipykernel` into it with `python -m pip install ipykernel`. The notebook inspects local photo detections and runs the same before/after review heuristic as the API. It does not need a database or download sample images.

## Frontend switch-over

The frontend API client supports live assets, work orders, notifications, and the read-only road map query. Switch from mock mode with configuration:

```env
VITE_USE_MOCK_DATA=false
VITE_API_BASE_URL=http://localhost:8000/api
```

Keep the existing frontend API layer unchanged.

## API contract

The main resource routes are:

```text
POST   /api/auth/login
GET    /api/auth/me
POST   /api/auth/logout

GET    /api/assets
GET    /api/assets/{id}
POST   /api/assets
PUT    /api/assets/{id}
GET    /api/assets/{id}/maintenance

GET    /api/complaints
GET    /api/complaints/{id}
POST   /api/complaints
POST   /api/ai/validate-report-image

POST   /api/ai/analyze
GET    /api/ai/detections/{asset_id}

GET    /api/risk/{asset_id}
GET    /api/risk/critical

GET    /api/work-orders
GET    /api/work-orders/{id}
POST   /api/work-orders
PUT    /api/work-orders/{id}

GET    /api/contractors
GET    /api/contractors/{id}

GET    /api/satellite/{asset_id}
GET    /api/satellite/{asset_id}/history

GET    /api/analytics/overview
GET    /api/analytics/health
GET    /api/analytics/risk
GET    /api/analytics/work-orders

GET    /api/audit
GET    /api/audit/{id}

POST   /api/uploads

GET    /api/notifications
PUT    /api/notifications/{id}

GET    /api/gis/roads?west=...&south=...&east=...&north=...
```

## Validation status

Local database migrations and seed completed. The citizen report, contractor evidence, and admin verification journey has been exercised against PostgreSQL, including audit events and complaint/asset updates. The NIC road proxy is implemented, but the upstream service returned HTTP 502 in the current runtime; the map reports this instead of showing fabricated road geometry. Live satellite measurements still require an authorized provider endpoint.
