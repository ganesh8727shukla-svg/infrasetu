# InfraSetu

InfraSetu connects citizen reports, infrastructure records, contractor work
and government review. The platform tracks maintenance from a report through
evidence review and the finance handoff.

## Project folders

- `backend/` contains FastAPI, PostgreSQL and PostGIS migrations, data imports
  and the local defect detection model.
- `frontend/` contains the citizen, contractor and government portals.

## Run locally

Install Python 3.12+, Node.js with npm, and Docker Desktop. Run these commands
from the repository root in two terminals.

### Terminal 1

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
docker compose up -d db
alembic upgrade head
# Optional for a new demo database only
python -m scripts.seed
uvicorn app.main:app --reload
```

Use the database URL in `.env.example` for the local database on port 5434.
The API documentation is at http://127.0.0.1:8000/docs .

### Terminal 2

```bash
cd frontend
npm install
VITE_API_BASE_URL=http://127.0.0.1:8000/api VITE_USE_MOCK_DATA=false npm run dev -- --host 127.0.0.1
```

Open http://127.0.0.1:5173 . Keep both terminals running.

## Department data and pilot

The Department data page shows imported asset and observation records,
licence matches, field validation results, finance handoffs and pilot
measurements. See [the import guide](backend/docs/department-data-pilot.md)
for file formats and commands.

Official data and field inspections must be supplied by the relevant
departments. Satellite acquisition and payment processing require external
provider agreements and integrations. Demo records remain labelled in the
satellite view.
