# Vaultify

### AI-Powered Banking Support Ticket Triage

**Vaultify** is a full-stack banking support platform for a fictional retail bank. Customers raise support tickets, chat with **Penny**, the bank's AI assistant, and follow their requests from submission to resolution. Behind the scenes, AI reads every ticket, works out what it is about, and drafts a reply from the bank's own policies. Fixed business rules set the priority, and a support agent approves every reply before a customer sees it. When many customers report the same problem, Vaultify recognises it as a possible **incident**, groups the tickets together, and lets the team answer all of them with **one** approved reply.

> **All data in Vaultify is synthetic.** The bank, its customers, accounts, cards, balances, policies, phone numbers and addresses are fictional, created for demonstration only. No real banking system is connected.

Built as an applied-AI capstone project by **Suvarsha** and **Shruti**.

---

## Table of Contents

1. [Introduction](#1-introduction)
2. [Project Objectives](#2-project-objectives)
3. [Application Features](#3-application-features)
4. [User Roles](#4-user-roles)
5. [Technology Stack](#5-technology-stack)
6. [System Architecture](#6-system-architecture)
7. [Application Workflow](#7-application-workflow)
8. [AI Integration](#8-ai-integration)
9. [Database Overview](#9-database-overview)
10. [Quality and Evaluation](#10-quality-and-evaluation)
11. [Future Enhancements](#11-future-enhancements)
12. [Conclusion](#12-conclusion)

---

## 1. Introduction

### What Vaultify is

Vaultify is a web application with three portals that work together:

| Portal | Who uses it | What it is for |
|---|---|---|
| **Customer Portal** | Bank customers | Raise and track support tickets, chat with Penny, browse the Help Centre, see their (simulated) cards and payments, and read notifications |
| **Agent Console** | Support agents and supervisors | Work through a prioritised ticket queue, review AI analysis and drafts, approve or reject replies, handle incidents, and monitor the AI |
| **Admin Portal** | Administrators | Manage staff, customers and simulated cards, review incidents, reassign work, and read the audit log, security events and analytics |

### The problem it solves

Retail banks receive a constant stream of support requests: blocked cards, failed transfers, ATM cash not dispensed, loan questions, fee disputes, suspected fraud. Handling them manually causes recurring problems:

- **Urgent cases wait behind routine ones.** A stolen card or an unauthorised transaction can sit in the same queue as a question about branch hours.
- **Agents spend time on repetitive reading and writing.** Every ticket must be read, categorised, prioritised and answered, often with information that already exists in the bank's policies.
- **Replies can be inconsistent.** Different agents may give different answers to the same question.
- **Outages create floods of duplicate tickets.** When a card network or payment service fails, many customers report the same problem, and each ticket is handled separately.
- **Sensitive data appears in messages.** Customers often type card numbers, OTPs or account numbers into support requests.

### Why Vaultify is useful

Vaultify uses AI to do the reading, sorting and first drafting, while people stay in control of every decision that reaches a customer:

- Every ticket is **analysed in seconds**: its intent, category, sentiment and a short summary.
- **Business rules decide the priority**, so urgent money-at-risk cases (P1) always reach the top of the queue.
- Replies are **drafted from the bank's policy pages** and checked automatically, so agents start from an accurate, consistent draft.
- **Personal data is removed** before any text reaches the AI, a log or a screen.
- **Repeated reports of the same problem are grouped** into incidents that can be answered once.
- **Every AI call is traced and measured**, so the team can see how fast, how reliable and how useful the AI is.

---

## 2. Project Objectives

### Main objectives

1. **Faster triage:** classify and prioritise every incoming ticket automatically, so urgent cases are handled first.
2. **Better first drafts:** give agents a reply grounded in the bank's own policies instead of a blank page.
3. **Human oversight:** make sure no AI-written text ever reaches a customer without a person approving it.
4. **Privacy by design:** remove personal and secret data before text is displayed, logged or sent to the AI.
5. **Incident awareness:** detect when many customers report the same issue, and let staff respond to all of them at once.
6. **Self-service:** let customers find answers on their own through the Help Centre and Penny, and raise a ticket only when they need a person.
7. **Transparency and accountability:** record every action, by a person or by the AI, in an audit trail, and every AI call in a traceable run record.

### How AI improves banking customer support

| Without AI | With Vaultify |
|---|---|
| An agent reads each ticket to understand it | The AI identifies the intent, category and sentiment, and writes a short summary |
| Priority depends on who reads the ticket first | Fixed rules set the priority from the AI's classification; P1 cases go straight to the top |
| Each reply is written from scratch | The AI drafts a reply from retrieved policy passages, with the sources shown to the agent |
| Customers wait for office hours for simple questions | Penny answers policy questions and questions about the customer's own account at any time |
| Outage tickets are answered one by one | Similar tickets are grouped into an incident and answered with one approved reply |

### How Vaultify reduces manual work

- **Queue ordering is automatic:** P1 first, then oldest first, with filters and search.
- **Drafts are ready on arrival:** for most tickets, the agent reviews and approves rather than writes.
- **Low-confidence cases are flagged:** tickets the AI cannot handle reliably go to *Manual Triage* with a safe acknowledgement, and the reasons are listed.
- **One reply answers a whole incident group,** while each ticket is still resolved individually.
- **Routine checks run by themselves:** financial alerts, ticket closure after the reopen period, and malware scanning of uploads.

---

## 3. Application Features

### 3.1 Customer registration and login

- Customers create an account with their name, email and password.
- **Email domain rule:** only addresses on an allowed domain (Gmail by default) can register.
- **Strong passwords:** at least 8 characters, a mix of letters, numbers and symbols, not containing the person's name or email, and not a commonly used password. A live checklist on the sign-up page shows each rule as it is met.
- **Sign-in** uses email and password, with an optional *Remember me*.
- **Forgot password:** a single-use reset link, valid for 30 minutes, is emailed. The answer is identical whether or not the account exists, so nobody can find out who is registered.
- **Separate staff sign-in:** agents, supervisors and admins sign in on their own page.

### 3.2 Email verification and authentication

- A new account stays **inactive** until the customer enters a **6-digit code** sent by email.
- A code works for 10 minutes and for at most 5 attempts; a new code can be requested once a minute.
- After verification the customer is signed in automatically and receives a welcome email.
- **Account protection:** five wrong passwords in a row lock the account for 15 minutes. Sign-in, sign-up, codes, password resets and chat are rate-limited.
- **Sign out everywhere** ends every active session at once; a password reset does the same.

### 3.3 Ticket creation and tracking

- Customers raise a ticket by choosing a **product** (Cards, Accounts, Loans, Mortgages, Payments, Investments, Other) and writing a **subject** and **description**.
- Every ticket receives a reference such as **VLT-2026-4587** and a confirmation email.
- **My Tickets** lists every ticket with its customer-facing status, newest activity first.
- The **ticket detail** page shows the original request, any information the customer added, attachments, and the reply approved by an agent.

### 3.4 AI-powered ticket classification and prioritisation

For every new ticket, Vaultify automatically:

1. Removes personal and secret information (names, card numbers, OTPs, account numbers, phone numbers and more).
2. Asks the AI for the **intent** (from a fixed list of banking intents), **sentiment**, a **summary**, alternative intents and a suggested priority.
3. Applies **business rules** to set the final priority, from P1 (urgent: money at risk) to P4 (information requests). The AI's suggestion is compared and recorded, but the rules decide.
4. Retrieves the most relevant **policy passages** and drafts a reply from them.
5. Runs a **grounding check**: the draft must cite the retrieved policy pages, and every number in it must appear in those pages.
6. Calculates a **confidence level** (high, medium or low) from measurable signals, with the reasons.

Agents see all of this on the review screen. Customers never see priorities, AI analysis or drafts.

### 3.5 Incident detection and grouping of similar complaints

- Every new ticket gets an **embedding**, a numerical representation of its meaning, built from its redacted text.
- If a ticket is very similar to an open incident about the same product, it is **linked** to that incident.
- If several similar tickets arrive from **different customers** within a short time window, Vaultify raises a **suspected incident**. Fixed rules make the decision: a similarity threshold, a time window, a minimum number of tickets and a minimum number of customers.
- The AI writes the incident's title, a description of the common complaints, and a suggested customer reply. **It never confirms an incident.** Only a supervisor or admin can confirm, dismiss or resolve one.

### 3.6 Centralised incident handling and bulk agent responses

- **Incident Groups** in the Agent Console show every ticket of an incident in one place, with the status of each.
- An agent reviews and, if needed, edits the AI's suggested reply **once**, then chooses **Approve & send**.
- The reply goes to **every ticket in the group that is waiting for an answer**. Each ticket is resolved individually: its own final reply, status change, email, in-app notification and audit entry.
- Tickets that should not receive the reply (for example, ones already answered, or waiting for the customer) are skipped, with the reason shown.
- A ticket never receives the group reply twice. Tickets linked after the agent opened the page wait for the next send, so no customer receives text the agent has not seen.
- Supervisors approve a **service update** for a confirmed incident. Affected customers are notified once, and Penny mentions the update when a customer asks about that problem.

### 3.7 Agent and admin dashboards

**Agent Console**

- **Dashboard:** total tickets, tickets created today, tickets pending review, approved and rejected counts, the average review time, the most urgent tickets, and AI alerts. An Incident Groups banner shows groups waiting for a reply.
- **Ticket Queue:** P1 first, then oldest; filters by priority, view and scope; search by ticket ID, customer or subject; an incident badge on linked tickets.
- **Ticket Review:** the AI analysis, the rule-based priority and its reason, the confidence level and reasons, the policy sources, an editable draft, and the History & Audit and Trace tabs.
- **AI Observability:** AI calls, success and failure counts, error rate, p95 latency by model and run type, a time-series chart, the agent feedback trend, and alerts for failure bursts and slow calls.
- **Trace Explorer:** find any AI run by trace ID, ticket, status or type, and see each timed stage.
- **KB Suggestions:** agents propose knowledge-base improvements; only an admin can promote them.

**Admin Portal**

- **Staff:** create, edit, deactivate and invite staff; assign specialist queues.
- **Customers:** profile, accounts, masked cards, tickets and card history.
- **Cards:** block and unblock simulated cards. Unblocking requires the admin's password again and a linked ticket.
- **Payment Cases:** record the outcome of card and payment tickets.
- **Ticket Assignment:** a board to assign or reassign many tickets at once.
- **Incidents:** review suspected incidents, approve the customer update, confirm, dismiss or resolve, and link or unlink tickets.
- **Audit Log, Security Events and Analytics:** organisation-wide history, sign-in and security activity, and live workload and quality figures.

### 3.8 Penny, the AI chatbot

Penny appears on every page as a chat window, for visitors and signed-in customers.

| Message type | How Penny responds |
|---|---|
| A card number, OTP, PIN or account number is shared | A fixed safety warning; the message never reaches the AI |
| An insult | A calm, fixed reply |
| A banking question covered by the policy pages | An answer built only from the retrieved policy passages, with their sources |
| A question about the customer's own account ("What is my balance?", "Is my debit card active?", "What do I have to pay in December?") | An answer from the customer's own saved profile; exact figures always come from the database, never from the AI |
| A banking problem | Empathy, the relevant policy steps, and a **Raise a Ticket** button |
| Something Penny cannot answer reliably | A **Raise a Ticket** button instead of a guess |
| Small talk or off-topic messages | A friendly reply that steers back to banking |

Penny also explains the customer's financial alerts and mentions approved service updates for confirmed incidents. She never creates tickets herself.

### 3.9 Request More Information

- When a ticket needs more detail, the agent chooses **Request Info** and writes a question.
- The customer sees the ticket as **Action Required**, receives an email and a notification, and answers using the **Provide Additional Information** form: a note and optional files.
- The new information is redacted, and the AI analyses the ticket again with it. The ticket returns to the agent as **Info Received** with a refreshed draft.

### 3.10 File and document uploads

- Customers attach files when they provide additional information: **PNG, JPG, PDF, DOC, DOCX, MP3 and MP4**, up to 5 files at a time.
- Every file is checked by its **real content**, not just its name: the file extension, the declared type and the file's first bytes must agree. Word files with macros and PDFs with active content are refused, and DOCX files are checked against "zip bombs".
- Files are stored under random names in **quarantine** and scanned with **ClamAV**, an open-source antivirus engine. Only clean files can be opened, by the ticket's customer or by staff. Infected files are blocked and recorded as security events.
- In the cloud deployment, files are kept in private **Azure Blob Storage** containers.

### 3.11 Email and in-app notifications

- **Emails** are sent for verification, welcome, password resets, ticket received, status changes, agent replies, card changes and staff invitations. Emails never contain sensitive details, only the first name, the ticket ID, the status and a link to sign in.
- **In-app notifications** appear behind a bell icon and on a Notifications page:
  - **Financial alerts** from fixed rules (no AI): a possible shortfall when payments due in the next 7 days exceed the available balance, a bill due within 3 days, a balance below Rs 5,000, and a card expiring within 60 days.
  - **Ticket replies**, **card status changes** and **service updates** for confirmed incidents.
- Each alert is created only once per customer, and **Ask Penny about this** opens Penny with the alert explained.

### 3.12 Ticket status tracking

| What the customer sees | What it means |
|---|---|
| **In Progress** | The ticket is being analysed or reviewed |
| **Action Required** | The support team needs more information from the customer |
| **Escalated** | The ticket was passed to a specialist team |
| **Resolved** | An agent approved a reply |
| **Rejected** | The request was declined, with a reason |
| **Reopened** | The customer reopened a resolved or rejected ticket |
| **Closed** | The ticket is finished |

A resolved or rejected ticket can be **reopened within 7 days**, with a reason, or **confirmed as solved** by the customer. After 7 days it closes automatically. Staff see more detailed internal statuses, such as *Manual Triage*, *Under Review* and *Awaiting Customer*.

### 3.13 Audit logs and AI execution tracking

- **Audit trail:** an append-only history of everything that happens to tickets, cards, customers, incidents and staff, from ticket creation and PII redaction to approvals, escalations, card blocks and group replies. Each entry records who or what did it: customer, system, AI, rules, agent or admin.
- **AI run records:** every AI call (ticket triage, Penny chat, profile generation, incident summaries) is stored with its model, prompt version, status, latency, token usage and error category, including failures.
- **Trace events:** each run is split into timed stages, such as PII redaction, AI analysis, retrieval, drafting and the grounding check, all linked by one **trace ID**. The same trace ID is returned with every API response, so a problem a user reports can be traced end to end.
- **Feedback:** agents rate AI runs (helpful or not, how much the draft was edited, comments), and the dashboard shows the trend.
- **Security events:** sign-ins, failures, lockouts, password resets, sign-outs, malware detections and card blocks, with masked email addresses.

### 3.14 Help Centre

- Seven categories (Cards, Payments, Accounts, Loans, Mortgages, Investments, Security & Fraud), each with its services and searchable FAQs.
- Every FAQ answer names the policy pages it comes from, so the Help Centre, Penny and the AI drafts never contradict each other.
- **Still have a query?** leads to Penny or to a new ticket with the product already selected.

### 3.15 Simulated banking profile

Every verified customer receives a consistent, simulated banking profile: a customer number, contact details, a bank account with a balance, cards from a fixed catalog (Classic, Gold, Platinum and Premium; debit and credit) and scheduled payments such as card bills, EMIs, rent and utilities. The AI may suggest a believable persona, but fixed rules check it and generate every number. Only the last four digits of any account or card number exist anywhere in the system. Customers can view their profile and change their phone number and address.

---

## 4. User Roles

| Capability | Customer | Agent | Admin |
|---|:---:|:---:|:---:|:---:|
| Register, verify email, manage own profile | Yes | | | |
| Raise, track, reopen and confirm own tickets | Yes | | | |
| Provide additional information and files | Yes | | | |
| Chat with Penny and use the Help Centre | Yes | | | |
| Receive notifications and financial alerts | Yes | | | |
| View the ticket queue and review tickets | | Yes | Yes |
| Approve, reject, escalate, request info, redraft | | Yes | Yes |
| Claim unassigned tickets | | Yes | Yes |
| Assign tickets to anyone, bulk assignment | | | Yes |
| Rate AI output, suggest KB changes | | Yes | Yes |
| View Incident Groups and send group replies | | Yes | Yes |
| Confirm, dismiss and resolve incidents; approve service updates | | | Yes |
| AI Observability and Trace Explorer | | Yes | Yes |
| Manage staff, customers, cards and payment cases | | | | Yes |
| Promote KB suggestions | | | | Yes |
| Audit log, security events and analytics | | | | Yes |

**Customer:** a person who banks with Vaultify. Customers can only ever see their own data. Their identity always comes from their sign-in, never from anything they type.

**Agent:** a support team member who works through the queue, reviews AI drafts and decides what each customer receives. Agents act on tickets assigned to them, unassigned tickets, and tickets in their specialist queues.

**Admin:** manages the organisation, with full access to staff, customers, simulated cards, payment cases, the knowledge-base review and every log.

The server enforces permissions on every request, using one central permission table. Hiding a button in the browser is only a convenience; it is never the protection.

---

## 5. Technology Stack

| Technology | Purpose in Vaultify |
|---|---|
| **React 19** | The user interface for all three portals: a single-page application, with React Router for navigation and Recharts for dashboard charts |
| **Vite** | Builds the React application. Staff screens load only when a staff member opens them, keeping the customer download small |
| **Python 3** | The language of the backend, the AI pipeline, the evaluation tools and the tests |
| **FastAPI** | The REST API: request validation with Pydantic, sign-in and permission checks, and the routes behind every screen |
| **SQLAlchemy and Alembic** | The database models, and versioned schema migrations applied automatically when the API starts |
| **PostgreSQL 16** | The single source of truth: customers, staff, tickets, AI runs, trace events, feedback, incidents, notifications, audit and security events |
| **Azure OpenAI: gpt-4o** | Ticket analysis, reply drafting, Penny's message understanding, persona suggestions and incident summaries |
| **Azure OpenAI: text-embedding-3-small** | Meaning-based policy search, and ticket similarity for incident detection |
| **Vector search (NumPy)** | Exact cosine-similarity search over the pre-built policy index. FAISS is supported as an optional drop-in that gives identical results, but it is not required |
| **Microsoft Presidio and spaCy** | Detection and redaction of personal and secret data, extended with Indian banking patterns |
| **ClamAV** | Malware scanning of every uploaded file |
| **Azure Blob Storage** | Private storage for uploaded attachments, with a separate quarantine container |
| **Azure Database for PostgreSQL** | The managed, shared database used by the running application |
| **Gmail SMTP** | Outgoing email: verification codes, password resets and ticket updates |
| **bcrypt and JWT** | Password hashing and signed sign-in tokens |
| **Docker and nginx** | Container images for the API, the web application and ClamAV; nginx serves the built web application with security headers |
| **Azure Container Registry and Azure Kubernetes Service** | Image storage and hosting of the live application, with an NGINX ingress and automatic HTTPS certificates |
| **pytest, Ruff, ESLint and GitHub Actions** | Automated tests, code-quality checks and continuous integration |

---

## 6. System Architecture

```mermaid
flowchart LR
    subgraph Browser
        UI["React application<br/>Customer Portal, Agent Console,<br/>Admin Portal, Help Centre, Penny"]
    end

    subgraph Backend["FastAPI backend"]
        API["REST API<br/>sign-in, permissions,<br/>rate limits, trace IDs"]
        PIPE["Ticket pipeline<br/>redaction, AI analysis,<br/>rules, retrieval, drafting"]
        PENNY["Penny<br/>safety rules, AI understanding,<br/>policy and profile answers"]
        INC["Incident engine<br/>embeddings, similarity,<br/>group replies"]
        SVC["Supporting services<br/>notifications, email,<br/>uploads, audit, alerts"]
    end

    subgraph Data["Data and external services"]
        DB[("PostgreSQL")]
        AOAI["Azure OpenAI<br/>gpt-4o, embeddings"]
        BLOB["Azure Blob Storage"]
        AV["ClamAV scanner"]
        MAIL["Gmail SMTP"]
        KB["Policy knowledge base<br/>and search index"]
    end

    UI -- "HTTPS / JSON with sign-in token" --> API
    API --> PIPE & PENNY & INC & SVC
    PIPE --> AOAI
    PENNY --> AOAI
    INC --> AOAI
    PIPE --> KB
    PENNY --> KB
    API --> DB
    SVC --> BLOB & AV & MAIL
```

### How the parts communicate

- **Browser to backend:** the React application talks **only** to the FastAPI backend, over HTTPS with JSON. It never contacts the AI service or the database directly, and it never holds a secret. After sign-in, the browser sends a signed token with every request.
- **Backend to database:** the backend reads and writes PostgreSQL through SQLAlchemy. Every request is checked against the database: the user still exists, is active, and holds the required permission.
- **Backend to AI:** the backend calls Azure OpenAI for analysis, drafting, chat understanding and embeddings. Only **redacted** text is sent, and customer text is always marked as data, never as instructions.
- **Backend to supporting services:** uploads go to Blob Storage and through ClamAV, emails go through Gmail SMTP, and the policy knowledge base is read from Markdown pages and a pre-built embedding index.
- **Observability:** every request receives a **trace ID**. It appears in the structured logs, in every AI run record and trace event, and in the response headers.

### Deployment

The live application runs on **Azure Kubernetes Service**. One public HTTPS address serves both the web application and the API: an NGINX ingress routes `/api` requests to the backend and everything else to the web application, and a free Let's Encrypt certificate secures the connection. The backend runs in the same pod as its ClamAV scanner. Container images are stored in Azure Container Registry, and the database, Blob Storage and Azure OpenAI are managed Azure services.

---

## 7. Application Workflow

```mermaid
flowchart TD
    A["Customer registers"] --> B["Verifies email with a 6-digit code"]
    B --> C["Signs in"]
    C --> D{"Needs help?"}
    D -->|"Quick question"| P["Asks Penny or reads the Help Centre"]
    P -->|"Needs a person"| E
    D -->|"Problem to solve"| E["Raises a ticket"]
    E --> F["PII redaction, AI analysis,<br/>rule-based priority, grounded draft"]
    F --> G["Incident check:<br/>link to an incident or detect a new one"]
    F --> H["Ticket appears in the agent queue<br/>P1 first"]
    H --> I{"Agent reviews"}
    I -->|"Approve"| J["Customer sees Resolved<br/>email and notification"]
    I -->|"Request info"| K["Customer sees Action Required<br/>and provides information"]
    K --> F2["AI re-analyses with the new information"] --> H
    I -->|"Escalate"| L["Specialist queue"] --> I
    I -->|"Reject"| M["Customer sees Rejected, with a reason"]
    G -->|"Confirmed incident"| N["Incident Group:<br/>one approved reply to every waiting ticket"] --> J
    J --> O{"Customer"}
    M --> O
    O -->|"Confirms solved"| Q["Closed"]
    O -->|"Reopens within 7 days"| H
    O -->|"No action for 7 days"| Q
```

1. **Registration:** the customer signs up. The account stays inactive until the email is verified.
2. **Verification and sign-in:** the customer enters the 6-digit code, is signed in, and receives a simulated banking profile.
3. **Self-service:** the customer browses the Help Centre or asks Penny. If a person is needed, Penny offers the **Raise a Ticket** button.
4. **Ticket creation:** the customer submits a ticket. Within seconds it is redacted, analysed, prioritised, given a grounded draft and saved, and the customer receives a confirmation.
5. **Incident check:** in the background, the ticket's meaning is compared with recent tickets and open incidents.
6. **Agent review:** the ticket appears in the queue. The agent reviews the AI's work and decides: approve, reject, escalate or request information.
7. **More information (if needed):** the customer answers with a note and files, and the AI analyses the ticket again.
8. **Incident response (if part of an incident):** a supervisor confirms the incident, and an agent sends one approved reply to every waiting ticket in the group.
9. **Resolution:** the customer is notified by email and in the portal, and reads the approved reply.
10. **Closure:** the customer confirms the solution, reopens the ticket within 7 days, or it closes automatically.
11. **Monitoring:** throughout, administrators can follow the audit trail, security events, analytics and AI observability.

---

## 8. AI Integration

### Ticket classification and prioritisation

The AI receives the **redacted** subject and description and must return a structured answer: intent, alternative intents, sentiment, summary, recommended action and a suggested priority. If the answer does not match the expected structure, it is rejected. The ticket is still saved, but it goes to **Manual Triage** with a safe acknowledgement. The final priority always comes from **business rules** that map each intent to a priority:

| Priority | Examples |
|---|---|
| **P1:** money at risk | Unauthorised transaction, dispute, ATM cash not dispensed, lost or stolen card, transfer to a wrong account |
| **P2:** financial difficulty | Loan or mortgage payment difficulty, product cancellation, card retained by an ATM |
| **P3:** general enquiries | Card not working, statements, fees, failed transfers, loan and investment enquiries |
| **P4:** information requests | Finding an ATM or branch, contact requests |

### Response generation

1. The most relevant **policy passages** are retrieved by meaning using embeddings, with keyword search as an automatic fallback.
2. The AI drafts a reply using **only** those passages, citing them.
3. A **grounding check** verifies that the draft cites only retrieved pages, and that every number in it appears in them.
4. If the draft fails the check or confidence is low, it is replaced by a **safe acknowledgement**, and the ticket goes to Manual Triage.
5. The AI never sees the customer's name. It writes a placeholder, which the application fills in.

### Penny

Penny follows the same principle: **safety first, AI second, facts from data.** Fixed rules catch sensitive data and abuse before anything else. Then the AI interprets what the customer means, including typos and informal phrasing. Answers come either from retrieved policy passages or from the customer's own saved profile, using fixed templates, so balances, dates and limits are always exact.

### Incident summaries

When the rules detect a suspected incident, the AI describes it: a title, the common complaints and a suggested reply. People decide whether the incident is real and what customers are told.

### Safeguards

- Customer text is treated as **data, never instructions**, which defends against prompt injection.
- Prompts are **versioned**, and every run records the version it used.
- Every AI failure (timeout, quota, invalid output, content filter) is caught and categorised, and the application continues safely.
- A rule-based **stand-in AI provider** implements the same interface. It is used for automated tests, and can simulate failures and slow responses on purpose.

---

## 9. Database Overview

Vaultify's PostgreSQL database has **22 tables**, created and evolved through **14 versioned migrations**.

| Area | Tables | Purpose |
|---|---|---|
| **People and access** | `customers`, `agents`, `password_reset_tokens`, `security_events` | Customer and staff accounts, email verification, lockouts, session versions, password reset links and security activity |
| **Tickets** | `tickets`, `ticket_sources`, `ticket_attachments` | Each ticket with its redacted text, AI analysis, priority, draft, final reply and status; the policy passages used for its draft; and its uploaded files with their scan status |
| **AI observability** | `ai_runs`, `trace_events`, `ai_feedback` | Every AI execution, its timed stages, and agent ratings of the output |
| **Governance** | `audit_events`, `kb_suggestions` | The append-only audit trail, and knowledge-base suggestions awaiting admin review |
| **Notifications** | `notifications` | In-app alerts and updates for customers, each created only once |
| **Simulated banking profile** | `card_products`, `customer_profiles`, `bank_accounts`, `cards`, `card_actions`, `scheduled_payments` | The card catalog, each customer's simulated profile, account, cards, card history and upcoming payments |
| **Incidents** | `ticket_embeddings`, `incidents`, `incident_tickets` | Ticket meaning vectors, detected incidents, and which tickets belong to which incident |

Every controlled value, such as ticket status, priority or audit action, is protected by a database constraint. Timestamps are stored in UTC. Only the last four digits of any account or card number are stored.

---

## 10. Quality and Evaluation

- **603 automated backend tests** in 52 test files cover authentication, permissions, the ticket pipeline, Penny, incidents, group replies, uploads, migrations and two complete end-to-end journeys.
- The AI was evaluated against a hand-labelled **gold set of 130 messages**, including hard cases such as typos, informal language, prompt-injection attempts and personal data. With gpt-4o and the second prompt version:

| Measure | Target | Result |
|---|---|---|
| Intent classification (macro-F1) | 0.80 | **0.837** |
| Priority accuracy | 0.85 | **0.954** |
| Recall on urgent P1 tickets | 0.90 | **1.000** (17 of 17) |
| Personal data redaction recall | 0.95 | **1.000** |
| Prompt-injection attempts handled safely | 100% | **100%** |

The grounding check caught and replaced 17 of 130 gpt-4o drafts (13%) that contained a detail not supported by the policy pages.

---

## 11. Future Enhancements

- **Conversation memory for Penny,** so follow-up questions can refer to earlier messages.
- **More languages,** including full Hindi and Hinglish replies.
- **Relative incident thresholds** that adapt to normal ticket volume per product and time of day.
- **Shared rate-limit storage** (for example Redis), so the API can run as several instances.
- **Real-time updates** (WebSockets) for the agent queue and customer notifications.
- **SLA tracking** with response-time targets and breach alerts.
- **Self-service actions,** such as blocking a card directly from Penny after a strong confirmation step.
- **Mobile applications** for customers.
- **Managed identities and Azure Key Vault** for all cloud secrets, and private networking between services.
- **Learning from feedback:** using agent ratings and edits to refine prompts and the knowledge base systematically.

---

## 12. Conclusion

Vaultify shows how AI can make banking support **faster and more consistent without taking people out of the loop.** The AI reads, classifies, summarises, searches and drafts; business rules decide priorities; and people approve every word a customer receives. Privacy is built in from the first step, every AI decision is traceable and measurable, and repeated reports of the same problem become one coordinated response instead of many separate ones. The result is a complete, tested and deployed application that demonstrates responsible, practical use of generative AI in a regulated domain.
