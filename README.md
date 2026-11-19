# Vaultify

**AI-powered banking support ticket triage** for Vaultify, a fictional retail bank.

Customers raise support tickets or chat with **Penny** (*Making banking feel easy.*).
AI classifies each ticket, sets a priority using business rules, summarises the issue and drafts a
policy-grounded reply. A support agent reviews, edits and approves every AI decision before the
customer sees anything. Every AI call is traced, logged and measured.

> All data is synthetic. Contact details shown in the app are fictional demo values.

## Stack

| Layer | Technology |
|---|---|
| Frontend | React (Vite) |
| Backend | FastAPI, Pydantic, SQLAlchemy |
| Database | PostgreSQL |
| AI | Azure OpenAI (gpt-4o, text-embedding-3-small), FAISS, Presidio |
| Observability | OpenTelemetry, structured JSON logs, metrics endpoint |
| DevOps | Docker Compose, GitHub Actions |

## Project structure

```
Vaultify/
├── backend/      FastAPI app, tests, requirements.txt
├── frontend/     React app (customer portal, agent portal, Penny)
├── data/         Bitext data, policy knowledge base, FAISS indexes
├── scripts/      Data preparation and seeding
└── docs/         Architecture, change log, evaluation report
```