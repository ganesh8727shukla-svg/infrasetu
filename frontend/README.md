# InfraSetu frontend

InfraSetu connects citizen reports, infrastructure records, contractor work
and government review in one maintenance workflow. This frontend provides
the citizen, contractor and government portals.

## Run locally

Install Node.js with npm. Start the [backend](https://github.com/ganesh8727shukla-svg/infrasetu_backend)
and its PostgreSQL database first.

```bash
npm install
VITE_API_BASE_URL=http://127.0.0.1:8000/api VITE_USE_MOCK_DATA=false npm run dev -- --host 127.0.0.1
```

Open http://127.0.0.1:5173 .

## Department data

Government administrators can open Department data to review imported
records, field validation, licence matches, finance handoffs and pilot
measurements. The backend documentation explains how to import department
files. Satellite records remain simulated until supplied observations are
imported. Finance handoffs record decisions without transferring funds.
