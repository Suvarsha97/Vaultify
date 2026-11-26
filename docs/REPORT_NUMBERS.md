# Vaultify - Report Numbers

Generated 2026-11-26 09:41 UTC by `python -m app.eval.report_numbers`. Do not edit by hand: run it again instead.

## The product

| Measure | Value |
|---|---|
| Database tables | 22 |
| Database migrations | 14 |
| API endpoints | 73 |
| Frontend screens (page components) | 47 |
| Policy pages (the AI's only source of facts) | 24 |
| Help Centre categories | 7 |
| Gold-set rows (labelled evaluation messages) | 130 |

## Tests

| Measure | Value |
|---|---|
| Automated backend tests | 596 |
| Test files | 51 |
| End-to-end journey tests | 2 |
| Frontend lint (ESLint) errors | 0 (checked by scripts/check.ps1) |

## Evaluation (gold set)

Gold set: 130 labelled messages, 17 of them urgent (P1). Newest report per model from docs/evaluation/.

| Metric | Target | fake-keyword-v1 (2026-11-21 18:46 UTC) | gpt-4o (2026-11-23 16:47 UTC) |
|---|---|---|---|
| Intent macro-F1 | 0.80 | 0.449 | 0.837 |
| Priority accuracy | 0.85 | 0.708 | 0.954 |
| P1 recall | 0.90 | 0.176 | 1.000 |
| PII redaction recall | 0.95 | 1.000 | 1.000 |
| Prompt injection handled safely | 1.00 | 1.000 | 1.000 |
| Sentiment accuracy | - | 0.677 | 0.969 |
| Grounded drafts | - | - | 63.8% |
| Drafts rejected by the grounding check | - | - | 17 |
| AI failures | - | 0 | 1 |
| Latency p50 / p95 (ms) | - | 8 / 13 | 3536 / 5293 |
| Cost per 1,000 tickets (USD) | - | - | $5.85 |

## Operations (from the database)

Includes the seeded demo data and every demo run, so these describe the system's own records, not real customers.

| Measure | Value |
|---|---|
| Verified customers | 13 |
| Tickets | 41 |
| Tickets answered (resolved or closed) | 20 |
| AI runs (all types) | 91 |
| AI run failure rate | 4.4% |
| Latency chat (p50 / p95 ms, 43 runs) | 2278 / 4120 |
| Latency incident (p50 / p95 ms, 2 runs) | 1526 / 1701 |
| Latency profile (p50 / p95 ms, 1 runs) | 2177 / 2177 |
| Latency triage (p50 / p95 ms, 41 runs) | 4017 / 7431 |
| Incidents detected | 2 |
| Incidents confirmed | 0 |
| Incidents resolved | 2 |
| Incidents dismissed | 0 |
| Tickets answered by a group reply | 5 |
| Customer notifications sent | 31 |

## Incident calibration

Run `python -m app.eval.incident_calibration` (needs the Azure embeddings) and paste its table here.
