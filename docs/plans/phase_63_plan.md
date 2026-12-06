# Phase 63 — Review the same PR again, as a new review

Plan for the change that adds a **Review again** button to a review, so the operator can re-run the
analysis on the same pull request without retyping the URL.

## Objective & Scope

Today a review is one shot per URL-paste: `New code review` takes a PR URL and creates a row. Once
it is finished, re-running the same PR means going back to the dashboard and pasting the URL again,
and the two reviews look unrelated. That is the wrong shape for two common cases: reviewing a PR
after the skill library changed (phase 62), and reviewing it again after a push that the watch
machinery did not cover.

**In scope**

- `POST /api/reviews/{review_id}/rerun` → `202` with the **new** review's id, created from the
  source review's `pr_url`, `model_used` and `skill_foundation`, with `parent_review_id` set to the
  source and `trigger` left `NULL` (the operator started it by hand).
- A **Review again** button in the review header, next to **Watch**, which navigates to the new
  review and lets its progress stream as usual.
- Guards: another account's review is `404`; a review that is still `running` is `409`; a
  comparison review is `409` (comparisons are read-only — re-run the primary); a review already
  running for the same PR is `409` so a double click cannot pile up two jobs.
- Tests for all of the above.

**Out of scope**

- No in-place re-run. The first review's threads, discussions and applied state are a record; a
  re-run that overwrote them would destroy evidence. A re-review is a new row that points back.
- No schema change: `parent_review_id`, `model_used`, `skill_foundation` and `trigger` already
  exist, so there is nothing to migrate.
- No new `ReviewTrigger` value. `trigger = NULL` already means "the operator started this by hand",
  and every branch that switches on `trigger` (comparison read-only, watch delta, policy) keeps its
  current meaning; `parent_review_id` is what marks a re-run.
- No automatic re-run on push — that is the watch, and it stays the watch.

## High-Level Design

```mermaid
flowchart LR
    btn["Review detail → Review again"] --> api["POST /api/reviews/{id}/rerun"]
    api --> own{"owned by this account?"}
    own -->|no| nf["404"]
    own -->|yes| st{"status running?"}
    st -->|yes| busy["409 — that review is still running"]
    st -->|no| cmp{"comparison review?"}
    cmp -->|yes| ro["409 — comparisons are read-only"]
    cmp -->|no| dup{"another review for this PR running?"}
    dup -->|yes| busy2["409 — one run at a time"]
    dup -->|no| make["create_running_review(<br/>same pr_url, model, foundation,<br/>parent_review_id = source, trigger = NULL)"]
    make --> ingest["schedule_ingest(new.id) → fetches the head"]
    ingest --> stream["UI navigates to the new review"]
```

The new review is an ordinary manual review in every existing path: the pipeline fetches the pull
request, so it analyses whatever the head is **now** (a push since the first review is included), and
it uses the skill library that is installed **now** — which is what makes "update the library, then
review again" work.

```mermaid
stateDiagram-v2
    [*] --> draft: review #41 (finished)
    draft --> running: Review again
    running --> draft: review #57 · parent_review_id = 41
    draft --> running: Review again (again)
    running --> draft: review #63 · parent_review_id = 41
```

Re-running a re-run is allowed once the previous one finished; the chain is expressed by
`parent_review_id`, and no cycle is possible because a new row is always created.

## API Contracts & Schema

**No Alembic revision** — the columns exist; `alembic_version` stays `0025`.

```json
POST /api/reviews/41/rerun
```

```json
202 Accepted
{ "id": 57, "status": "running", "skill_foundation": "code-review" }
```

`CreateReviewAccepted` is reused verbatim, so the client already knows how to follow it (the review
page streams `/api/reviews/57/events`).

Failure shapes, all as `{"detail": "…"}`:

| case | status | detail |
| --- | --- | --- |
| another account's review | `404` | "Review not found." |
| source is still running | `409` | "That review is still running; wait for it to finish." |
| source is a comparison | `409` | "A comparison review is read-only: re-run the primary review instead." |
| same PR already running | `409` | "A review for this PR is already running." |

## Target File Map

**New**

- `docs/plans/phase_63_plan.md` — this document.

**Changed**

- `backend/app/services/review_pipeline.py` — `rerun_review()` (validation + `create_running_review`
  call, one place so the route stays thin).
- `backend/app/api/routes/reviews.py` — `POST /{review_id}/rerun`.
- `backend/tests/test_review_rerun.py` — happy path, chain, guards, ownership.
- `frontend/src/components/ReviewHeader.tsx` — **Review again** button (optional `onRerun` prop, so
  the component stays presentational).
- `frontend/src/pages/ReviewDetailPage.tsx` — the handler and the navigation.
- `frontend/src/services/api.ts` — `rerunReview`.
- `backend/rules/review-flow.md`, `README.md`, `CHANGELOG.md`.

**Left alone**

- `backend/alembic/`, the watch flow (a watch already re-reviews on push and must not be
  duplicated), `create_running_review`'s existing keyword arguments.

## Ordered Steps

1. **Plan doc** — this file.
2. **`rerun_review()`** — ownership comes from the caller (the route resolves the row through
   `_owned_review`), the rest of the guards live here. Verifiable: the new pytest module drives it
   through the HTTP route with the existing review fixtures.
3. **Route** — `POST /{review_id}/rerun`, `202`, `schedule_ingest` on the new row. Verifiable:
   `pytest -q`, including the 404/409 matrix and a second re-run after the first finished.
4. **Frontend** — button + handler + `rerunReview`. Verifiable: `npm run build`, and the button is
   disabled while a re-run request is in flight.
5. **Docs** — rule paragraph, README line, CHANGELOG entry.
6. **Full gate** — `cd backend && pytest -q`; `cd frontend && npm run build`.

## Verification

- `cd backend && pytest -q` — whole suite green, including: re-run creates a second review whose
  `parent_review_id` is the first, with the same model and foundation; a second re-run still leaves
  the first two untouched; `404` for another account; `409` while running; `409` for a comparison.
- `cd frontend && npm run build` — green.
- Live: open a finished review, click **Review again**, land on the new review and watch its
  progress stream; the dashboard then shows both, the older one unchanged.
- `alembic current` == `alembic heads` == `0025`.
