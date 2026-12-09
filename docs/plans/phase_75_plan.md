# Phase 75 — Adopt a comparison run's findings into the primary review

## Objective & Scope

**In**

- A way to take a finding the **second model** raised in a comparison and get it into the pull request.
- Ticked per finding, bulk button in the comparison view, no file copying, no retyping.
- A finding the primary review already has is skipped with a reason, never doubled.

**Out**

- Publishing from the comparison review. It has no token path and its `apply` still returns 409; the
  invariant "one review publishes" stays.
- Editing the adopted text. It arrives exactly as the other model wrote it — a round can refine it after.
- Auto-adopting everything the comparison found. Choosing is the whole point.
- New columns or a migration.

## High-Level Design

```mermaid
flowchart LR
  A[Primary review<br/>model A] -->|compare| B[Comparison review<br/>model B, read-only]
  B --> C[ComparisonPanel<br/>Only review B]
  C -->|tick + Copy| D[POST /reviews/:id/comparison/adopt]
  D --> E{primary already has<br/>file + norm_key?}
  E -->|yes| F[skipped: already has this finding]
  E -->|no| G[New thread in primary<br/>round 1 = PENDING_APPLY]
  G --> H[Apply on primary<br/>publishes both models' findings]
```

Why pre-accepted: the operator chose the finding by ticking it, so asking for a second acceptance would be
ceremony. `PENDING_APPLY` with `final_summary` set is exactly the state `decide_round(accept)` produces, so
`apply_review` publishes it through the normal path — same anchoring, same turn stamping, same footer.

Provenance: `source_review_id` is set to the comparison review, so the thread can say where it came from
and an adopted finding is distinguishable from one the primary model wrote.

## API Contracts & Schema

`POST /api/reviews/{review_id}/comparison/adopt` — `review_id` is either side of the pair; the copy always
lands in the primary. No migration.

```json
{ "thread_ids": [412, 418] }
```

```json
{
  "primary_review_id": 161,
  "created": [907],
  "skipped": [{ "thread_id": 412, "reason": "The primary review already has this finding." }]
}
```

| Case | Status |
| --- | --- |
| review has no comparison | `404` |
| primary review is `running` | `409` |
| thread id not from the comparison run | `200`, listed in `skipped` |
| comparison finding already in the primary (`file_path` + `norm_key`) | `200`, listed in `skipped` |
| empty `thread_ids` | `422` (schema) |

## Target File Map

**New** — `backend/tests/test_comparison_adopt.py`, `docs/plans/phase_75_plan.md`.

**Changed** — `backend/app/services/comparison.py` (`adopt`), `backend/app/schemas/comparison.py`
(`AdoptRequest`/`AdoptSkipped`/`AdoptResult`), `backend/app/api/routes/reviews.py` (route),
`frontend/src/components/ComparisonPanel.tsx` (checkboxes, button, notice), `frontend/src/services/api.ts`,
`frontend/src/types/index.ts`, `CHANGELOG.md`, `README.md`, `backend/rules/review-flow.md`.

**Left alone** — `apply_service.py` (the accepted-path shape is reused, not changed), the comparison
pipeline, and every migration.

## Ordered Steps

1. `comparison.adopt(db, pair, thread_ids)` — text from the source thread's first assistant message,
   dedupe on `(file_path, norm_key)`, create thread + message + `PENDING_APPLY` round, mark the primary
   `in_discussion`, return `(created, skipped)`.
2. Schemas, then the route with the `running` guard and the pair lookup.
3. Tests: copy shape (source id, line, round status, summary), duplicate skipped, either side resolves,
   no comparison → 404, running → 409.
4. `ComparisonPanel`: tick state, bulk button, refresh so adopted items move into "Both models", notice
   linking to the primary.
5. Docs and gates.

## Verification

- `pytest -q tests/test_comparison_adopt.py` → 5 passed; full suite green.
- `npm run build` green.
- Live: adopt one finding on a real pair, then `GET /api/reviews/<primary>` shows it `PENDING_APPLY`,
  and the comparison view re-buckets it under **Both models**.
