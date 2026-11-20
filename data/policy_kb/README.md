# Vaultify Policy Knowledge Base

These pages are the **only source of facts** the AI may use when drafting replies.
Every fact in a draft must be supported by a passage from one of these pages, and
the draft cites it by ID, e.g. `[KB-POL-ATM-01]`.

**All content is fictional**, written for the Vaultify capstone demo. Timelines and
amounts are loosely modelled on common banking practice but are not real regulations.
Phone numbers, emails and addresses are demo values.

## Rules for editing

- One topic per file. The file name is the page ID: `KB-POL-ATM-01.md`.
- Keep the front matter (`id`, `title`, `intents`, `version`, `effective_date`).
- `intents` must use labels from `backend/app/services/triage.py`.
- Put facts under `## Policy`. Keep each bullet to one fact.
- After changing a page, bump `version` and rebuild the FAISS index.
- New knowledge from agents arrives as KB suggestions and is added here only after
  an admin approves it (the human-validated knowledge loop).