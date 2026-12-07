# Phase 66 — Re-review with a chosen model, and an audit of the declines

A re-run currently reuses the source review's model and says nothing about the findings that were
declined last time — which is exactly the evidence a reviewer needs before trusting a second pass.

## Objective & Scope

**In scope**

- `POST /api/reviews/{id}/rerun` takes `{"model": "…", "audit_declines": true}`. The model defaults to
  the source's when omitted; an unknown or unavailable one is a `422` from the same validation a new
  review uses.
- The new row stores both choices: `model_used` = the model asked for, `audit_declines` on the row.
- When `audit_declines` is on, the new review re-reads **only the findings the previous review
  declined** and asks the model, per finding, whether that decline was right:
  `correct` (the finding was wrong or out of scope) · `reopen` (still real at the new head) ·
  `unclear` (needs a human).
- Declined means: the finding was **conceded** — the author pushed back and it closed with no reply, or
  the operator dropped it, or it resolved after an inbound reply. A published finding the author never
  answered is *accepted*, and one we answered after their pushback is still contested: both are
  skipped. (A finding we posted and then conceded when the author pushed back **is** a decline — that
  is the case this exists for.)
- Skipped on purpose: **accepted** findings as above, and **outdated** ones (the file is not in the
  new diff at all).
- The result is stored as JSON on the new review (`decline_audit`) and shown as a card, with the
  original finding, the decline evidence, the verdict and the reason.

**Out of scope**

- No re-filing: an audit says "reopen", it does not create a thread. Accepting it is the reviewer's
  call, through the normal accept flow.
- No audit of threads that were never declined, and no audit on a first review (`parent_review_id`
  is required).
- No scheduled or watch-triggered audit; watches keep their current behaviour.
- No line-level outdatedness: a thread counts as outdated only when its file is absent from the new
  diff. A moved line in a changed file is still audited, with the reason stated in the prompt.

## High-Level Design

```mermaid
flowchart TD
    click["Review again"] --> dialog["dialog: model select + audit declines"]
    dialog --> api["POST /api/reviews/{id}/rerun<br/>{model, audit_declines}"]
    api --> row["new review row<br/>model_used = chosen<br/>audit_declines = flag"]
    row --> ingest["ingest: fetch PR, diff, findings"]
    ingest --> filter{"audit on and<br/>parent_review_id set?"}
    filter -- no --> done["draft review"]
    filter -- yes --> collect["collect parent's declined threads<br/>skip accepted, skip absent files"]
    collect --> call["one JSON call: correct / reopen / unclear"]
    call --> store["review.decline_audit = JSON"]
    store --> done
    done --> card["detail: "Decline audit" card"]
```

## API Contracts & Schema

**Migration `0028_review_decline_audit`** — `code_reviews.audit_declines` `BOOLEAN NOT NULL DEFAULT
false`, `code_reviews.decline_audit` `TEXT NULL`.

```json
POST /api/reviews/60/rerun
{ "model": "opencode:deepseek-v4.1-flash", "audit_declines": true }
```

```json
GET /api/reviews/61
{ "id": 61, "model_used": "opencode:deepseek-v4.1-flash", "audit_declines": true,
  "decline_audit": [
    { "thread_id": 12, "file_path": "src/a.tsx", "line_number": 1024, "severity": "Medium",
      "finding": "Save can hang while the flag lookup is in flight.",
      "decline_evidence": "Already handled: isRowChoiceRuleReady excludes a lookup that cannot matter.",
      "outcome": "correct", "reason": "The derived readiness flag already covers this case." } ] }
```

`outcome` is one of `correct`, `reopen`, `unclear`; `decline_audit` is `null` when no audit ran or
nothing was declined.

## Target File Map

**New**

- `docs/plans/phase_66_plan.md`, `backend/alembic/versions/0028_review_decline_audit.py`,
  `backend/app/services/decline_audit_service.py`, `backend/tests/test_decline_audit.py`.

**Changed**

- `backend/app/models/review.py`, `backend/app/schemas/review.py`,
  `backend/app/api/routes/reviews.py` (rerun body), `backend/app/services/review_pipeline.py`
  (rerun signature, `create_running_review`, the hook at the end of `execute`),
  `backend/app/services/prompts.py` (contract + prompt), `frontend/src/services/api.ts`,
  `frontend/src/types/index.ts`, `frontend/src/pages/ReviewDetailPage.tsx`,
  `frontend/src/components/ReviewHeader.tsx` (opens the dialog), `backend/rules/review-flow.md`,
  `README.md`, `CHANGELOG.md`.

**Left alone**

- `apply_service` (an audit never publishes), watch service (no audit on deltas), the foundation and
  overlay machinery.

## Ordered Steps

1. **Plan** — this file.
2. **Schema** — migration, model fields, detail schema. Verifiable: `upgrade`/`downgrade` round-trip.
3. **Rerun inputs** — route body, `rerun_review(model, audit_declines)`, `create_running_review`
   passing the chosen model through the existing validation. Verifiable: unknown model is `422`;
   the new row records both fields.
4. **Audit service** — collection rules (accepted / outdated skipped), one JSON call, tolerant parse,
   best-effort failure. Verifiable: unit tests over fixtures, including a failed call leaving
   `decline_audit` NULL and the review still `draft`.
5. **UI** — dialog with the model select and the audit checkbox; the audit card on the review page.
   Verifiable: `npm run build`.
6. **Docs** — rules, README, CHANGELOG.
7. **Gate** — `pytest -q`, `npm run build`, migration on the local database.

## Verification

- `pytest -q` green, including: accepted thread skipped, absent-file thread skipped, dropped thread
  audited, `reopen` parsed and stored, failure path leaves the review usable, and the rerun endpoint
  honours `model`.
- `alembic upgrade head` / `downgrade -1` / `upgrade head` on a scratch DB, then the local Postgres.
- `npm run build` green.
- Live: a rerun of a review with declined findings, with a chosen model, produces a `decline_audit`
  list whose entries name the outcome and the reason, and the page renders the card.
