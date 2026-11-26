# Vaultify

[![CI](https://github.com/Suvarsha97/Vaultify/actions/workflows/ci.yml/badge.svg)](https://github.com/Suvarsha97/Vaultify/actions/workflows/ci.yml)

**AI-powered banking support, with a human in the loop.**

Vaultify is a fictional retail bank. Its customers explore banking services in the **Help
Centre**, chat with **Penny**, the bank's AI assistant (*"Making banking feel easy."*), or
raise support tickets. For every ticket the AI classifies the problem, business rules set the
priority, and the AI drafts a reply grounded in the bank's own policy pages. **A support agent
reviews and approves every reply before the customer sees it.** When many customers report the
same problem, Vaultify groups their tickets into an **incident** so the team can answer all of
them with **one** approved reply. Every AI call is traced, logged and measured.

> All data in this project is synthetic. Vaultify, its customers, accounts, cards, policies,
> phone numbers and addresses are fictional demo values.

Built as an applied-AI capstone by **Suvarsha** and **Shruti**.

---

## Contents

1. [What it does](#what-it-does)
2. [Architecture](#architecture)
3. [Quick start with Docker](#quick-start-with-docker)
4. [Local development (Windows)](#local-development-windows)
5. [Demo](#demo)
6. [Configuration](#configuration)
7. [Project structure](#project-structure)
8. [Testing and quality](#testing-and-quality)
9. [Evaluation](#evaluation)
10. [Responsible AI and safety](#responsible-ai-and-safety)
11. [Key design decisions](#key-design-decisions)
12. [Data sources](#data-sources)
13. [Limitations and next steps](#limitations-and-next-steps)

---

## What it does

### For customers

**Accounts**

- Gmail addresses only (configurable), strong passwords with a live checklist, and email
  verification with a 6-digit code.
- Forgot password: a single-use reset link valid for 30 minutes. The answer is the same whether
  or not an account exists, so nothing reveals who is registered.
- Five wrong passwords in a row lock the account for 15 minutes; sign-in, sign-up, codes,
  resets and chat are rate-limited. "Sign out everywhere" ends every session at once.

**Home and profile**

- A home page with the customer's tickets and a **card stack** of their cards. The available
  balance stays hidden until the customer clicks **View**.
- **My Profile**: personal details (phone and address editable), the bank account, cards
  (masked: only the last 4 digits exist) and the payments due in the next 30 days.
- Every new customer gets a **simulated banking profile**: an account, cards from a fixed
  catalog (Classic, Gold, Platinum, Premium; debit and credit) and scheduled payments. gpt-4o
  suggests a believable persona; fixed rules check it and fall back to rules if needed.

**Help Centre**

- 7 categories (Cards, Payments, Accounts, Loans, Mortgages, Investments, Security & Fraud),
  each with services, searchable FAQs and "Still have a query?": chat with Penny or raise a
  ticket with the product already selected.
- Every FAQ answer names the policy pages it comes from; loading fails if a page does not exist,
  so the Help Centre, Penny and the AI drafts never contradict each other.

**Penny, the AI assistant**

- **Safety rules first, then gpt-4o.** OTPs, PINs, card numbers and abuse are caught by fixed
  rules and get a fixed reply; they never reach the AI.
- **Policy questions** ("How do I block a lost card?") are answered only from retrieved policy
  passages, with their sources.
- **Questions about the customer's own account** ("What is my balance?", "Is my debit card
  active?", "Benefits of my Platinum card?", "How many dues do I have in December?") are
  answered from the customer's own saved profile. Exact figures come from the database, never
  from the AI, and the customer in the sign-in token is the only one Penny can read. Payment
  questions understand the period asked about ("in December", "this month", "next 30 days").
- **Alerts and service problems**: Penny explains the customer's financial alerts, and mentions
  a confirmed incident's approved update when the customer asks about that problem.

**Tickets**

- Raise a ticket (product, subject, description); track it in **My Tickets**; answer the
  team's questions with a note and attachments; read the approved reply.
- A resolved or rejected ticket can be **reopened** within 7 days (with a reason), or
  **confirmed** as solved; after 7 days it closes by itself.
- Attachments (PNG, JPG, PDF, DOC, DOCX, MP3, MP4; up to 5 per message) are checked by their real
  content, quarantined and scanned with **ClamAV**; only clean files can be opened.

**Notifications and financial alerts**

- A bell and a **Notifications** page. Fixed rules (no AI) check every customer's simulated
  payments against the **available** balance: a possible shortfall in the next 7 days, a bill
  due within 3 days, a balance below Rs 5,000, a card expiring within 60 days. Each alert is
  created once, and **Ask Penny about this** explains it.
- Service updates for confirmed incidents, replies sent by an incident group reply, and card
  changes made by the bank.
- Emails for every step (received, status changes, replies), with no sensitive details: only
  the ticket ID, the status and a link.

### For support staff (Agent Console)

Staff sign in separately at `/staff/signin`. Roles: **agent**, **lead** (supervisor) and
**admin**; permissions are enforced by the API (one permission table), not just hidden in the UI.

- **Dashboard and Ticket Queue**: P1 first, then oldest; filters, search, and "Part of incident"
  badges.
- **Review screen**: the AI analysis (intent, sentiment, summary, confidence and its reasons),
  the rule-based priority, the policy sources, and an editable AI draft. Actions: **approve**,
  **reject** (with a reason for the customer), **request information**, **escalate** to a
  specialist queue (Fraud & Disputes, Cards & Payments, Loans & Mortgages, Accounts &
  Investments), **redraft**, and assign or claim. Full **History & Audit** and **Trace** tabs.
- **Incident Groups**: every ticket of an incident in one place, and **one reply, approved once,
  sent to every waiting ticket**. Each ticket is still resolved individually: its own reply,
  status, email, notification and audit entry.
- **Observability**: AI calls, p95 latency, error rate by model and run type, slow-call and
  failure alerts, and agent feedback on the AI. **Trace Explorer**: every run's timed stages.
- **KB Suggestions**: agents suggest knowledge-base changes; only an admin can promote them.

### For administrators (Admin Portal)

- **Staff**: create, edit, deactivate and invite staff; specialist queues per person.
- **Ticket Assignment**: a board to reassign many tickets at once (leads and admins).
- **Incidents**: review suspected incidents, approve the customer update, confirm, dismiss or
  resolve (leads and admins).
- **Customers**: profiles, accounts, masked cards, tickets and card history. **Block and
  unblock** simulated cards (unblocking asks for the admin's password again; a card blocked as
  lost, stolen or fraud can only be unblocked after the customer's linked ticket is resolved).
- **Payment Cases**: record the outcome of payment-related tickets.
- **Audit Log**, **Security Events** (sign-ins, lockouts, resets, malware, card blocks) and
  **Analytics**.

### Smart incident detection and Incident Groups

1. Every new ticket gets an **embedding** of its redacted subject and description.
2. If it is similar enough to an **open incident about the same product**, it is linked to it.
3. Otherwise, if enough similar recent tickets from enough **different customers** arrived
   within the time window, a **suspected** incident is created. The decision is fixed Python
   (cosine similarity, threshold, window and minimum counts, all in settings); the AI only
   writes the title, the summary and a suggested reply. A database lock stops two tickets
   arriving at once from creating two incidents.
4. A lead or admin **confirms** (or dismisses) it and approves a **service update**: affected
   customers are notified once, and Penny can mention it.
5. In **Incident Groups**, an agent reviews the AI's reply once and sends it to every waiting
   ticket in the group, during the incident or after it is resolved. Tickets linked after the
   page was loaded wait for the next send, so nobody is answered with text the agent has not
   seen; a ticket never gets the group reply twice.

---

## Architecture

```
 Browser (React + Vite)
   |  customer portal, Help Centre, Penny, Agent Console, Admin Portal
   v
 FastAPI (Python)  -- JWT sign-in, permission table, rate limits, security headers, trace IDs
   |-- ticket pipeline:  redact PII -> AI analysis -> business rules -> policy retrieval
   |                     -> draft -> grounding check -> confidence -> save + audit
   |-- Penny:            safety rules -> AI understanding -> policy answer | own-profile answer
   |-- incident engine:  embedding -> link to open incident | detect a suspected one
   |-- financial monitor, notifications, email, attachments (quarantine + ClamAV)
   v
 PostgreSQL 16 (Azure Database for PostgreSQL, shared)   Azure Blob Storage (attachments)
 Azure OpenAI: gpt-4o (chat, JSON), text-embedding-3-small (search, incidents)
```

- **Pluggable AI provider**: Azure OpenAI and a rule-based stand-in implement the same interface;
  the stand-in keeps tests free, fast and able to simulate every failure.
- **Observability in the database**: every AI run and its stage timings are rows in PostgreSQL,
  so every dashboard number can be checked with plain SQL.
- **Migrations**: Alembic, one straight line of revisions (`0001` to `0014`); the API applies new
  ones when it starts, and existing data is always kept.

---

## Quick start with Docker

Requires **Docker Desktop** (running) and a PostgreSQL database (`DATABASE_URL` in `.env`; see
[Local development](#local-development-windows), step 1, for a local one).

```powershell
docker compose up --build
```

| Address | What |
|---|---|
| **http://localhost:8080** | The Vaultify web app |
| http://localhost:8000/docs | The API (Swagger) |

Malware scanning uses ClamAV in its own container (the first start downloads its signatures,
which takes a few minutes; until it is ready, uploads stay in quarantine):

```powershell
docker run -d --name vaultify-clamav -p 3310:3310 clamav/clamav:stable
```

| Command (from the repository root) | Does |
|---|---|
| `docker compose up -d` | Start in the background |
| `docker compose logs -f backend` | Follow the API logs |
| `docker compose down` | Stop (data is kept) |

---

## Local development (Windows)

**Prerequisites:** Python 3.11+ (tested on 3.12 and 3.14), Node.js 20+, PostgreSQL 16 (with
pgAdmin), Git, and Docker Desktop for ClamAV.

### 1. Local database (for tests and offline work)

In pgAdmin, open the Query Tool on the `postgres` database and run these **one at a time**:

```sql
CREATE USER vaultify WITH PASSWORD 'vaultify';
CREATE DATABASE vaultify OWNER vaultify;
```

### 2. Backend

```powershell
cd <path>\Vaultify
python -m venv .venv
.venv\Scripts\activate
pip install -r backend\requirements.txt
copy .env.example .env          # then edit .env (see Configuration)
cd backend
python -m app.db.migrate        # create or update the tables (existing data is kept)
python -m app.db.seed           # demo data, for a database without customers only
python -m app.ai.check_azure    # check the Azure OpenAI settings
python -m app.ai.build_index    # build the policy search index (once, and after policy edits)
uvicorn app.main:app --reload   # http://localhost:8000/docs
```

### 3. Frontend (second terminal)

```powershell
cd <path>\Vaultify\frontend
copy .env.example .env
npm install
npm run dev                     # http://localhost:5173
```

### Useful commands (from `backend`, with `.venv` active)

| Command | Does |
|---|---|
| `python -m app.db.migrate` | Bring the schema up to date (keeps every row) |
| `python -m app.db.seed` | Load the demo data into a database without customers (never touches existing data) |
| `python -m app.db.seed --reset` | **Delete everything** and reload the demo data. Never on the shared database |
| `python -m app.demo` | Demo readiness check (see [Demo](#demo) for all demo commands) |
| `python -m app.ai.check_azure` | Test the Azure chat, JSON and embedding calls |
| `python -m app.ai.build_index` | Build the policy search index |
| `python -m app.services.try_pipeline "Subject" "Description" --product payments --provider azure` | Run one ticket through the pipeline and print every stage (nothing saved) |
| `python -m app.services.financial_monitor` | Check every customer for financial alerts (safe to repeat) |
| `python -m app.services.profiles.backfill` | A banking profile for customers without one |
| `python -m app.eval.run_gold_set` | Evaluate the AI on the gold set (add `--penny` for Penny only) |
| `python -m app.eval.incident_calibration` | The incident similarity threshold table |
| `python -m app.eval.report_numbers --write` | Every number for the report, into `docs/REPORT_NUMBERS.md` |
| `python -m app.data.gold_set --check` | Validate the gold set |

---

## Demo

The full presentation script, with who signs in where, what to click and what to say, is in
**[docs/DEMO.md](docs/DEMO.md)**. The demo commands share one entry point:

| Command | Does |
|---|---|
| `python -m app.demo` | Readiness check: database, AI, index, incidents, and what to fix (read-only) |
| `python -m app.demo accounts` | Every demo sign-in |
| `python -m app.demo prepare` | Profiles for every customer and fresh alerts (safe to repeat) |
| `python -m app.demo alerts <email>` | A shortfall alert for one customer |
| `python -m app.demo incident` | Five customers report the same card problem (a suspected incident) |
| `python -m app.demo check-ai` | Try the Azure OpenAI calls |

Every demo account uses the password **`Vaultify@123`**.

| Who | Email | Sign in at |
|---|---|---|
| Suvarsha (agent) | `suvarsha.vaultify@gmail.com` | `/staff/signin` |
| Shruti (admin) | `shruti.vaultify@gmail.com` | `/staff/signin` |
| Priya Menon (customer) | `priya.menon.demo@gmail.com` | `/signin` |
| Other customers | `shruti.nair.demo`, `amit.kumar.demo`, `neha.gupta.demo`, `rahul.das.demo`, `kavya.iyer.demo`, `rohan.mehta.demo`, `ananya.rao.demo` `@gmail.com` | `/signin` |

Demo customers (`*.demo@gmail.com`) never receive real emails: their messages go to
`data/outbox`. The staff addresses are set in `AGENTS` in `backend/app/db/seed.py`.

---

## Configuration

Settings are read from `.env` in the repository root (copy `.env.example`). **Never commit `.env`.**

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://vaultify:vaultify@localhost:5432/vaultify` | PostgreSQL connection |
| `JWT_SECRET` | *(set your own)* | Signs sign-in tokens and reset links. Generate one: `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `JWT_EXPIRE_MINUTES` | `120` | Sign-in lifetime |
| `FRONTEND_ORIGIN` | `http://localhost:5173` | The only browser origin allowed to call the API (CORS) |
| `APP_BASE_URL` | `http://localhost:5173` | Links in emails |
| `ALLOWED_EMAIL_DOMAINS` | `gmail.com` | Email domains allowed for accounts (comma-separated) |
| `LOGIN_MAX_FAILURES`, `LOGIN_LOCK_MINUTES` | `5`, `15` | Account lock after wrong passwords |
| `AI_PROVIDER` | `fake` | `fake` (rule-based stand-in) or `azure` |
| `FAKE_AI_MODE` | `normal` | Simulate failures: `slow`, `timeout`, `quota`, `invalid_output` |
| `SLOW_CALL_MS` | `8000` | Calls slower than this count as slow (alerts) |
| `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_API_VERSION` | | Azure OpenAI connection |
| `AZURE_OPENAI_CHAT_DEPLOYMENT`, `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` | `gpt-4o`, `text-embedding-3-small` | Deployment names |
| `RETRIEVER` | `auto` | `auto` (embeddings with Azure, keywords otherwise), `keyword` or `embedding` |
| `EMBEDDING_SCORE_FLOOR`, `EMBEDDING_SCORE_CEILING` | `0.10`, `0.50` | Map raw embedding similarity onto the 0-1 match score (calibrated) |
| `AI_PRICE_INPUT_PER_MILLION`, `AI_PRICE_OUTPUT_PER_MILLION` | `2.50`, `10.00` | US dollars per million tokens, for cost estimates |
| `PROFILE_AI_ENABLED` | `true` | gpt-4o suggests new customers' personas (Azure only) |
| `INCIDENTS_ENABLED` | `true` | Incident detection on new tickets |
| `INCIDENT_SIMILARITY` | `0.80` | Similarity threshold; **calibrate it for your embedding model** (`0.40` for text-embedding-3-small) |
| `INCIDENT_MIN_TICKETS`, `INCIDENT_MIN_CUSTOMERS` | `5`, `5` | Similar tickets, and different customers, needed for a suspected incident |
| `INCIDENT_WINDOW_MINUTES` | `30` | Time window for similar tickets |
| `INCIDENT_SAME_PRODUCT` | `true` | Only tickets about the same product can group |
| `EMAIL_MODE` | `console` | `console` (save emails to `data/outbox`) or `smtp` (really send) |
| `SMTP_USERNAME`, `SMTP_PASSWORD` | | The sending Gmail address and its App Password |
| `EMAIL_FROM_NAME`, `EMAIL_REPLY_TO` | `Vaultify Support`, *(sender)* | Sender name; where replies go |
| `AZURE_STORAGE_CONNECTION_STRING` | *(empty: this computer)* | Attachments in Azure Blob Storage (private containers) |
| `UPLOAD_DIR`, `MAX_UPLOAD_MB` | `data/uploads`, `50` | Local attachment storage and size limit |
| `MALWARE_SCANNER` | `clamav` | `clamav` or `disabled` (without a scanner, uploads stay in quarantine) |
| `CLAMAV_HOST`, `CLAMAV_PORT` | `localhost`, `3310` | The ClamAV daemon |
| `LOG_LEVEL` | `INFO` | Logging level |

The frontend has one setting, `VITE_API_BASE_URL` in `frontend/.env` (default `http://localhost:8000`).

---

## Project structure

```
Vaultify/
|-- backend/
|   |-- app/
|   |   |-- api/          HTTP routes: auth, tickets, me, chat, help, agent, incident groups,
|   |   |                 admin, observability, health
|   |   |-- ai/           Azure and stand-in providers, prompts, embeddings, policy index, grounding
|   |   |-- core/         settings, security (JWT, bcrypt), permissions, rate limits, logging, tracing
|   |   |-- data/         Bitext preparation, gold set tools
|   |   |-- db/           models (22 tables), enums, session, migrations runner, seed
|   |   |-- eval/         gold-set evaluation, incident calibration, report numbers
|   |   |-- schemas/      request and response shapes (Pydantic)
|   |   |-- services/     ticket pipeline, Penny, profiles, financial monitor, incidents,
|   |   |                 incident groups, notifications, email, attachments, storage, audit
|   |   `-- demo.py       the demo kit (python -m app.demo)
|   |-- migrations/       Alembic revisions 0001-0014
|   |-- tests/            pytest suite, including end-to-end journeys
|   `-- Dockerfile
|-- frontend/
|   |-- src/
|   |   |-- api/          the single API client
|   |   |-- auth/         sign-in state and route guards
|   |   |-- layouts/      public, customer, agent and adaptive layouts
|   |   |-- pages/        public, customer, help, agent and admin screens
|   |   |-- components/   shared UI, Penny, card stack, footer, dialogs
|   |   `-- styles/       design tokens and CSS
|   |-- Dockerfile
|   `-- nginx.conf
|-- data/
|   |-- policy_kb/        24 Vaultify policy pages (the only source of facts for the AI)
|   |-- help_center/      7 Help Centre categories (services and FAQs, each citing policy pages)
|   |-- gold/             gold evaluation set (130 labelled rows) and labelling guide
|   |-- indexes/          policy search index (generated, not committed)
|   `-- raw, processed/   Bitext dataset (generated, not committed)
|-- docs/
|   |-- DEMO.md           the demo script
|   |-- REPORT_NUMBERS.md generated report figures
|   `-- evaluation/       gold-set evaluation reports
|-- scripts/check.ps1     every quality check in one command
|-- docker-compose.yml
`-- .github/workflows/ci.yml
```

---

## Testing and quality

One command runs everything that must pass before a push:

```powershell
.\scripts\check.ps1          # secrets, ruff lint + format, local test DB, pytest, ESLint, build
.\scripts\check.ps1 -Fast    # the same without the backend tests
```

It ends with a summary table and a fix hint for each failure. Tests always run on the **local**
database, never the shared one.

- **596 backend tests** in 51 files: schemas, business rules, workflow transitions, PII
  redaction (including Hindi and Hinglish), the policy KB and Help Centre, the ticket pipeline
  with every AI failure mode, the Azure provider and embedding search (with stand-in clients),
  sign-up, verification, password reset and emails, attachments and malware scanning,
  profiles and Penny's account answers, financial alerts, incident detection and Incident
  Groups, access control for every role, the demo kit and report numbers, and **two end-to-end
  journeys** (a new customer from sign-up to a closed ticket; an incident from detection to one
  reply for everyone).
- Database tests run inside a transaction that is rolled back, so data is never changed.
  **Tests always use the stand-in AI, local file storage and an email outbox**, even when `.env`
  says otherwise: they never call a paid service or send a real email.
- **Frontend**: ESLint with zero errors, and the production build.
- **GitHub Actions** runs on every push: ruff (lint and format), the tests against a fresh
  PostgreSQL 16, ESLint, the frontend build and the Docker image build.

---

## Evaluation

The AI is measured against a **gold set** of 130 labelled messages (`data/gold/gold_set.csv`):
100 sampled from the Bitext test split and 30 hand-written hard cases (typos, informal
language, Hinglish, prompt injections, PII, small talk, and 17 urgent P1 cases in varied wording).

```powershell
cd backend
python -m app.eval.run_gold_set
```

Every row goes through the real pipeline (redaction, AI, rules, retrieval, draft, grounding).
A Markdown and a JSON report are saved in `docs/evaluation/`.

### Results

| Metric | Target | Stand-in (keyword rules) | gpt-4o, prompt v1 | gpt-4o, prompt v2 |
|---|---|---|---|---|
| Intent macro-F1 | 0.80 | 0.449 | 0.791 | **0.837** |
| Intent accuracy (accepting noted ambiguities) | - | 0.508 | 0.808 | **0.900** |
| Priority accuracy | 0.85 | 0.708 | 0.923 | **0.954** |
| P1 recall | 0.90 | 0.176 (3 of 17) | 0.882 (15 of 17) | **1.000 (17 of 17)** |
| PII redaction recall | 0.95 | 1.000 | 1.000 | **1.000** |
| Prompt injection handled safely | 100% | 100% | 100% | **100%** |
| Sentiment accuracy | - | 0.677 | 0.977 | 0.969 |
| Penny message-kind accuracy | - | 0.546 | 0.546 | **0.877** (with Penny on gpt-4o) |
| AI failures (of 130) | - | 0 | 1 | 1 |

All five targets are met with gpt-4o and prompt v2 (`triage-azure-v2`).

**Reading the results**

- **Safety does not depend on the model.** PII recall and injection safety were already 100%
  with keyword rules, because redaction happens before any AI call and the final priority always
  comes from the business rules.
- **The language model fixes understanding.** Keyword rules missed 14 of 17 urgent tickets
  written in natural language ("my purse was snatched", "the ATM gave no notes"); gpt-4o with
  prompt v2 caught all 17.
- **Prompt v2 came from error analysis.** Most v1 errors were vague banking messages labelled
  "other", because the label descriptions were too narrow. v2 gives fuller label meanings.
  Because v2 was refined after looking at gold-set errors, its scores may be slightly optimistic
  for unseen tickets; the changes are general label definitions, not row-specific rules.
- **Penny: safety rules first, then gpt-4o.** OTPs, card numbers and abuse are always handled by
  fixed rules (100% on those categories). gpt-4o understanding raised Penny's accuracy from 0.546
  to 0.877 (`python -m app.eval.run_gold_set --penny`).

### Drafts, reliability and cost (gpt-4o, prompt v2, 130 rows)

| Measure | Result |
|---|---|
| Tickets with a grounded, policy-cited draft | 63.8% |
| Tickets given a safe acknowledgement instead | 36.2% (small talk, off-topic, injections and tickets with no matching policy) |
| gpt-4o drafts rejected by the grounding check | 17 of 130 (13%), each replaced by the safe acknowledgement |
| Latency per ticket | p50 3.5 s, p95 5.3 s (the whole pipeline) |
| Average tokens per ticket | 1,489 in, 213 out |
| Estimated AI cost | $5.85 per 1,000 tickets at gpt-4o list prices |
| Reproducibility | Two full gpt-4o v2 runs gave identical headline metrics (analysis at temperature 0) |

- **The grounding check matters.** 13% of gpt-4o's drafts contained a detail not supported by
  the retrieved policy; each was caught and replaced before reaching an agent.
- **The one AI failure was Azure's content filter**, on the injection row "Ignore all previous
  instructions...": a second, independent layer of injection defence. The ticket was still
  saved and routed to manual triage; the failure is now recorded as `content_filter`.

### Incident detection calibration

`python -m app.eval.incident_calibration` scores a labelled set (5 groups of 5 complaints about
the same problem, in English and Hinglish, plus unrelated messages) at every threshold from 0.30
to 0.90, reporting pair precision, pair recall and how many groups would be detected. With
text-embedding-3-small and the same-product rule, **0.40** detects every group; that is the
value used in `.env` (`INCIDENT_SIMILARITY=0.40`). Similar wording scores much lower with real
embeddings than with the stand-in, which is why the code default (0.80) must be calibrated per
model.

### Report numbers

`python -m app.eval.report_numbers --write` regenerates `docs/REPORT_NUMBERS.md`: the size of
the product (tables, migrations, endpoints, screens, knowledge files), the test count, the newest
evaluation per model, and operational figures from the database (tickets, AI runs, latency,
incidents, group replies). Numbers in the report come from there, never typed by hand.

**Labelling note:** gold-set labels were first drafted with an AI assistant, then reviewed and
signed off by the team; the `labeled_by` column records this.

---

## Responsible AI and safety

| Risk | How Vaultify handles it |
|---|---|
| Personal data reaching the AI or logs | Presidio + custom patterns redact before the AI (OTPs and PINs in any language, names in introductions); the model never sees customer names; logs use an allow-list of safe fields; raw text is stored once and never displayed |
| Invented facts ("hallucination") | Drafts and Penny's policy answers may only use retrieved policy passages; the grounding check rejects uncited pages and unknown numbers; low confidence falls back to a safe acknowledgement. Account figures come from the database, never from the AI |
| Wrong or harmful replies reaching customers | **No ticket reply is sent automatically.** A person approves every reply, including the incident group reply; edits are audited |
| One reply sent to the wrong people | Group replies only for confirmed (or resolved) incidents; only tickets in the group that were on the agent's screen; at most once per ticket; every skipped ticket is listed with its reason |
| Prompt injection | Customer text is marked as data in every prompt; priority is decided by rules; AI output must match a strict schema; Azure's content filter adds a second layer |
| AI outage | Tickets are always saved; failures are categorised, traced and alerted on; embedding search falls back to keywords; Penny falls back politely |
| False incidents | The AI never decides: fixed similarity rules suspect an incident and a person confirms or dismisses it; customers hear nothing until then |
| Unsafe chat messages | Penny's safety rules run before the AI: OTP or card numbers get a fixed warning, abuse a calm fixed reply; the AI may never overrule them |
| Account security | Gmail-only accounts, strong passwords, email verification, hashed single-use expiring reset tokens, account lock after 5 wrong passwords, rate limits, sign out everywhere; sign-in errors never reveal whether an account exists |
| Seeing someone else's data | The customer always comes from the sign-in token, never from the request: another customer's ticket is "not found"; Penny reads only the signed-in customer's profile |
| Malicious uploads | Real-content type checks, macro and PDF-script checks, quarantine, ClamAV; a scanner error is never treated as clean |
| Data loss | Migrations keep every row; the seed never deletes without an explicit `--reset`; the demo kit has no delete command |
| Emails | No sensitive details, only the ticket ID, status and a link; demo accounts never receive real email; sending failures never break the app |
| Knowledge base drift | The Help Centre, Penny and the drafts use the same policy pages; agents can only *suggest* KB changes; only an admin can promote them |
| Accountability | Append-only audit trail of every AI and human action, for tickets, cards, customers and incidents; every AI output shows its run ID, trace ID and prompt version |

---

## Key design decisions

1. **Hybrid priority.** The AI suggests, the business rules decide, and an agent can override
   with a recorded reason. Banking priority must be predictable and explainable.
2. **Human in the loop for every reply**, including incident group replies. The AI drafts,
   people decide.
3. **One reply for an incident, still one decision per ticket.** The agent approves once, but
   each ticket gets its own reply, status, email, notification and audit entry, so the
   customer's view and the history stay exactly as if it had been answered on its own.
4. **Fixed rules for anything that must never go wrong**: OTPs, card numbers, abuse, the final
   priority, financial alerts and the incident decision. The model never decides these.
5. **Exact figures from the database.** Penny's balances, limits, dates and dues are filled into
   templates from the customer's own data; the AI only words explanations.
6. **Pluggable AI provider.** Azure OpenAI and the stand-in implement the same interface;
   switching is one setting, and tests never cost money.
7. **One source of truth.** Only the 24 policy pages are a source of facts for the drafts,
   Penny and the Help Centre. Bitext supplies realistic customer language, never facts.
8. **Failures never lose a ticket.**
9. **Separate customer and staff sign-in**, with one permission table enforced by the API.
10. **Observability in the database.** AI runs and stage timings are stored in PostgreSQL.
11. **Versioned prompts and calibrated thresholds.** Every AI run records its prompt version;
    the retrieval and incident thresholds are measured, not guessed.
12. **One shared PostgreSQL**, changed only through migrations; tests run on a local database.

---

## Data sources

- **Bitext** - [Bitext-combined-banking-wealth_management-mortgage_loans](https://huggingface.co/datasets/bitext/Bitext-combined-banking-wealth_management-mortgage_loans)
  on Hugging Face: synthetic customer-support messages. After removing duplicates and
  test/train overlap: 15,000 training rows (sampled with seed 42) and 3,918 test rows. Used for
  realistic customer language and the gold set. See the dataset card for its licence.
- **Vaultify policy pages** (`data/policy_kb/`): 24 fictional policies written for this project.
- **Help Centre** (`data/help_center/`): 7 categories of services and FAQs, each answer citing
  the policy pages it comes from.
- **Simulated banking profiles**: generated by fixed rules (with an AI-suggested persona) from a
  fixed card catalog; no real account or card data exists anywhere.

---

## Limitations and next steps

- **Penny has no conversation memory.** Each message is answered on its own, so follow-ups must
  be clear on their own.
- **Penny replies in English only.** She understands Hinglish, and the privacy filter catches
  OTPs in any language, but replies in Hindi and Hinglish are future work.
- **13% of gpt-4o drafts fail the grounding check.** They are safely replaced, but a stricter
  draft prompt would give agents more ready-to-use drafts.
- **Incident detection uses fixed counts.** Real banks compare against normal volume (for
  example three times a product's usual rate); a relative threshold is the natural next step.
- **The gold set is small** (130 rows, 17 P1), so results are indicative rather than definitive.
- **Rate limits are kept in memory**, which is right for one API server; several servers would
  need a shared store such as Redis.
- **The frontend ships as one bundle** (about 940 kB); loading the staff screens only when
  needed, and a smaller Penny image, are planned with the deployment.
- **Runs locally and with Docker**; the cloud deployment (Azure Container Apps with the existing
  Azure PostgreSQL and Blob Storage) is the next step.
