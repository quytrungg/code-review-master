# Phase 64 — A review can decline to propose fixes

Plan for the toggle that lets an operator ask for findings that name the problem but stop short of
prescribing a fix.

## Objective & Scope

Every finding this tool writes ends with a concrete fix: the ingest contract asks for
"what is wrong, why it matters, and the concrete fix", and the round summariser asks for "the problem,
where it is, and the agreed fix". On some pull requests that is exactly right; on others the reviewer
wants the observation without a prescription — the fix is their call, or it would anchor the author to
one approach.

**In scope**

- A per-review flag, `code_reviews.include_fix` (default **true**, so nothing changes for existing
  reviews), set from a checkbox in **New code review**.
- The flag reaches both places a comment body is written: the ingest contract (`OUTPUT_CONTRACT`,
  through `build_system_prompt`) and the round summariser (`ROUND_SUMMARY_CONTRACT`, through
  `summarise_round`). When it is off both say, in the model's own instructions: state what is wrong
  and why it matters, and do **not** propose a fix, paste code or suggest a change.
- The value is returned on the review detail so the UI can show which mode a review ran in.
- Tests: the migration round-trips, the create endpoint persists the flag, the two contracts differ,
  and a review created with the flag off passes it into the pipeline.

**Out of scope**

- No per-finding toggle. The point is a review's editorial stance; a per-comment switch would mean
  re-summarising each comment with different instructions, which is the bulk-accept cost problem
  again.
- No rewrite of an already-stored finding. Turning the flag off later cannot un-write text that was
  generated with it on; the honest fix is to start a review with the flag off (phase 63's
  **Review again** is the natural way to do that).
- No change to `ReviewPolicy`/watch defaults in this phase; they keep today's behaviour (fix on).
- No frontend for the flag outside the New review dialog — Settings does not need a global default.

## High-Level Design

```mermaid
flowchart LR
    form["New code review<br/>☑ Include fix suggestions"] -->|include_fix| row[("code_reviews.include_fix")]
    row --> ingest["review_pipeline.run_ingest<br/>prompts.build_system_prompt(skills, include_fix)"]
    row --> summary["apply_service.decide_round<br/>summarise.summarise_round(..., include_fix)"]
    ingest --> finding["initialComment: problem + why"]
    summary --> comment["published comment: problem + why"]
    off["include_fix = false"] -.->|"drops the 'and the concrete fix' clause,<br/>adds 'do not propose a fix'"| ingest
    off -.-> summary
```

One flag, two prompt sites, because a comment can be written twice: once by ingest (the AI finding)
and once when the round is accepted (the summariser rewrites it). A toggle that only changed one of
them would produce reviews whose published text contradicts the checkbox.

## API Contracts & Schema

**Migration `0026_review_include_fix`** — `code_reviews.include_fix` `BOOLEAN NOT NULL DEFAULT true`.
Existing rows backfill to `true`, which is today's behaviour, so the upgrade changes no output.

```json
POST /api/reviews
{ "pr_url": "https://github.com/octo/example/pull/123",
  "model": "opencode:deepseek-v4.1-flash",
  "skill_foundation": "code-review",
  "include_fix": false }
```

`include_fix` is optional and defaults to `true`; `GET /api/reviews/{id}` echoes it as
`"include_fix": false` so the review header can show "no fixes proposed".

## Target File Map

**New**

- `docs/plans/phase_64_plan.md` — this document.
- `backend/alembic/versions/0026_review_include_fix.py` — the column.

**Changed**

- `backend/app/models/review.py` — the field.
- `backend/app/schemas/review.py` — `CreateReviewRequest.include_fix`, `CodeReviewDetail.include_fix`.
- `backend/app/services/review_pipeline.py` — stores the flag, passes it to `build_system_prompt`.
- `backend/app/services/prompts.py` — `build_output_contract(include_fix)`.
- `backend/app/services/summarise.py` — `build_round_contract(include_fix)`, threaded through
  `summarise_round`.
- `backend/app/services/apply_service.py` — `decide_round` passes `review.include_fix`.
- `backend/app/api/routes/reviews.py` — create route forwards the flag.
- `frontend/src/components/NewReviewModal.tsx`, `frontend/src/services/api.ts`,
  `frontend/src/types/index.ts` — the checkbox and the payload field.
- `backend/tests/test_review_include_fix.py` — the new cases.
- `backend/rules/review-flow.md`, `README.md`, `CHANGELOG.md`.

**Left alone**

- `apply_service.apply_review` (it posts the stored text), the bulk-decision path (it copies the draft
  it already has, which was written under the review's flag), watches and policies.

## Ordered Steps

1. **Plan doc** — this file.
2. **Migration + model** — verified with `alembic upgrade head` then `downgrade -1` on a scratch
   database, and by the suite's own migration run.
3. **Contracts** — `build_output_contract` / `build_round_contract`, no call sites yet. Verifiable:
   unit tests assert the fix-on text is unchanged and the fix-off text contains the prohibition.
4. **Plumbing** — create route → row → ingest prompt → summariser. Verifiable: a review created with
   `include_fix: false` has the flag on its row and the pipeline receives the fix-off contract.
5. **Frontend** — checkbox, payload field, badge on the review. Verifiable: `npm run build`.
6. **Docs** — rules paragraph, README line, CHANGELOG entry.
7. **Full gate** — `cd backend && pytest -q`; `cd frontend && npm run build`.

## Verification

- `cd backend && pytest -q` — green, including: default true when omitted; `false` persisted and
  echoed by the detail endpoint; both contracts differ; a fix-off review's ingest prompt carries the
  prohibition.
- `alembic upgrade head` / `downgrade -1` / `upgrade head` clean on a scratch database.
- `cd frontend && npm run build` — green.
- Live: start a review with the box unchecked, accept one finding, and confirm the drafted comment
  states the problem without a prescribed fix.
