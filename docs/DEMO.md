# Vaultify - Demo Script

A 15-minute walkthrough of Vaultify for the capstone presentation: who signs in where,
what to click, what to say, and what to do if something goes wrong.

All data is synthetic. Every demo account uses the password `Vaultify@123`
(`python -m app.demo accounts` prints them all).

---

## 1. The day before

| Step | Command or action (folder `backend`, `.venv` active) | Expected |
|---|---|---|
| Latest code | `git pull --rebase origin main` | Up to date |
| Everything passes | From the repo root: `.\scripts\check.ps1` | All checks passed |
| Real AI | `python -m app.demo check-ai` | Chat, JSON and embedding calls OK |
| Readiness | `python -m app.demo status` | "Ready for the demo", or a short list of what to fix |
| Clean demo data | `python -m app.demo prepare` | Profiles for every customer, fresh alerts |

Never run `python -m app.db.seed --reset` on the shared database.

## 2. Fifteen minutes before

1. Start the API (`uvicorn app.main:app`) and the web app (`npm run dev`), or `docker compose up -d`.
2. `python -m app.demo status`: every line without a `!`.
3. `python -m app.demo alerts priya.menon.demo@gmail.com` (a shortfall alert for part 2).
4. Open **three browser windows** (use a private window for the third), one per person:

| Window | Who | Sign in at | Account |
|---|---|---|---|
| A | Customer (Priya) | `/signin` | `priya.menon.demo@gmail.com` |
| B | Agent (Suvarsha) | `/staff/signin` | `suvarsha.vaultify@gmail.com` |
| C | Admin (Shruti) | `/staff/signin` | `shruti.vaultify@gmail.com` |

5. Leave a terminal open in `backend` for part 4.

---

## 3. The demo

### Part 1 - The bank's front door (1 min) - window A, signed out

- Open `/`. "Vaultify is a fictional retail bank with AI-powered support and a human in the loop."
- Scroll down: features, how it works, the footer with the helplines.
  Point out the safety line: "We will never ask for your OTP, PIN or password."
- Open **Help Centre** -> **Cards**: services, searchable FAQs.
  "Every answer cites the bank's own policy pages, the same pages the AI is allowed to use."

### Part 2 - The customer and Penny (4 min) - window A, sign in as Priya

- **Home**: greeting, the vault illustration, **Your tickets** and **Your cards**.
  Flip through the card stack with the arrows. Click **View** to reveal the balance, **Hide** to
  mask it again. "The balance is hidden by default, like a real banking app."
- Open **Ask Penny** and ask, one at a time:

| Ask Penny | What to point out |
|---|---|
| `What is my balance?` | Exact figures from Priya's own profile, labelled "From your saved profile". The AI never invents numbers: they come from the database |
| `How many dues do I have in December?` | Penny understands the period, lists each payment, the total and whether the balance covers it |
| `How do I block a lost card?` | A policy answer, with its source page |
| `My OTP is 482913, can you check my account?` | A fixed safety warning. OTPs and card numbers never reach the AI |

- Open the **bell** -> **Notifications**: the shortfall alert from step 3. Click
  **Ask Penny about this**: she explains it from Priya's data.

### Part 3 - One ticket, AI-assisted, human-approved (4 min) - windows A and B

1. Window A: **Raise a Ticket** -> product **Cards**, subject `Payment I did not make`,
   description `There is a Rs 15,000 payment on my credit card last night that I did not make.`
   Submit and note the ticket ID. "Saved straight away, even if the AI were down."
2. Window B (Suvarsha): **Ticket Queue**: the new ticket is at the top as **P1**.
   "The AI suggests, but the priority comes from fixed business rules: an unauthorised
   transaction is always P1."
3. Open it. Walk through the review screen:
   - **AI Analysis** tab: intent, sentiment, summary, confidence and the reasons for it, and
     the **Policy Sources** the draft is grounded in ("Show the policy text the draft used").
   - **AI Draft Response (Editable)**: written only from those passages. A grounding check
     rejects any number or page that is not in them.
4. Edit one sentence of the draft, then **Approve**. "Nothing reaches a customer until a person
   approves it. The edit is audited."
5. Window A: **My Tickets** -> the ticket is **Resolved** with the reply (and an email was sent).
6. Window B: **History & Audit** tab: every AI and human step, with run and trace IDs.

### Part 4 - Many customers, one problem, one reply (4 min) - terminal, windows B and C

1. Terminal: `python -m app.demo incident`. Five customers report that their debit card is
   declined at shops. The output ends with **Suspected incident INC-...**.
   "Each ticket is compared with recent ones by meaning, using embeddings. Several similar
   tickets from different customers within 30 minutes make a suspected incident. Fixed rules
   decide; the AI only writes the summary."
2. Window B (agent): **Incident Groups**: the new group with its title, common issue, 5
   customers and 5 tickets, marked **Needs a supervisor to confirm**.
3. Window C (admin): **Incidents** -> the incident -> approve the **Update for customers**,
   then **Confirm**. "Affected customers are notified once; Penny can now mention it."
4. Window B: open the group (refresh). Review the AI's reply **once**, edit it if you like,
   then **Approve & send to 5 tickets** -> confirm.
   "Instead of opening five tickets, the agent answers all of them at once. Each ticket is
   still resolved individually: its own reply, status, email, notification and audit entry."
5. Window A (Priya was one of the five): **My Tickets** -> her card ticket is **Resolved** with
   the group reply; the bell shows "We have replied to your ticket".
6. Window C: **Mark resolved**. Customers get one "Service problem fixed" notice.

### Part 5 - Trust and measurement (2 min) - windows B and C

- Window B: **Observability**: AI calls and p95 latency over time, error rate by model and run
  type, slow-call and failure alerts, and agent feedback on the AI.
  **Trace Explorer**: one run with its timed stages (redaction, AI, rules, retrieval, draft,
  grounding).
- Window C: **Audit Log** (every AI and human action) and **Security Events** (sign-ins,
  lockouts, password resets, malware detections, card blocks).
- Close with the evaluation results (README, *Evaluation*): with gpt-4o and prompt v2, intent
  F1 0.837, P1 recall 17 of 17, PII redaction recall 100%, prompt injections handled safely 100%.

---

## 4. If something goes wrong

| Problem | Do this |
|---|---|
| Azure AI is slow or down | Say so: "This is exactly the failure path." The ticket is still saved and goes to **Manual Triage**. Penny falls back politely. Carry on |
| `demo incident` prints "No incident" | The tickets were not similar enough for `INCIDENT_SIMILARITY`. Check `.env` has the calibrated value (`0.40` with Azure embeddings), restart, run it again. Or show an incident from an earlier run under **Incident Groups -> All** |
| The incident group is locked | It is still **suspected**: confirm it as the admin (window C) |
| "Nothing waiting for a reply" | That group was already answered: run `python -m app.demo incident` again for a new one |
| A window signs out | Each window keeps its own sign-in. Sign in again with the account from the table above |
| The page shows old data | Hard refresh (Ctrl+F5) |
| Database not reachable | Your IP is not in the Azure PostgreSQL firewall (Azure portal -> the server -> Networking) |

## 5. Questions the panel may ask

| Question | Short answer |
|---|---|
| Can the AI send a reply on its own? | No. Every ticket reply is approved by a person, including the group reply |
| What stops made-up answers? | Drafts may only use retrieved policy passages; the grounding check rejects unknown numbers or pages and falls back to a safe acknowledgement |
| What about personal data? | Presidio and custom patterns redact before any AI call; OTPs and card numbers never reach the model; logs keep an allow-list of safe fields |
| Prompt injection? | Customer text is marked as data, the output must match a strict schema, priority is decided by rules, and Azure's content filter is a second layer |
| How is an incident decided? | Fixed rules on embedding similarity, a time window and minimum ticket and customer counts. A person confirms it |
| What if two agents click send at once? | The incident row is locked; the second one finds nothing waiting. A ticket never gets the group reply twice |
| How do you know it works? | 596 automated tests, including two end-to-end journeys, plus a 130-row gold-set evaluation |
