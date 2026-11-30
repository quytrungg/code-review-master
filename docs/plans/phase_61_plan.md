# Phase 61 — Bulk accept: one click instead of one per finding

Plan for the change that lets an operator select all (or any subset) of a review's undecided
findings and accept or push them back in a single action.

## Objective & Scope

Today every comment that could be published has to be decided on its own: open the thread, click
**Accept** on the round, wait for the model to draft the wording, repeat for the next finding, then
**Apply**. A 25-finding review is 25 clicks plus 25 model round-trips before anything reaches the PR.

**In scope**

- Selection in the review workspace: a checkbox per finding in the left list, **Select all** in the
  bulk bar, and a count of what is selected.
- One action that decides every selected round: **Accept selected** or **Push back selected**.
  Partial success is normal and reported: a round already published, already decided, or with
  nothing to post is skipped with a reason instead of failing the batch.
- Bulk accept keeps the **wording that is already drafted** for that round (the AI finding text, or
  the copilot's reply) — it does not re-run the summariser. See the design note below.
- Tests for the batch service and the endpoint, and a `CHANGELOG`/`README` line.

**Out of scope**

- No new database column or migration: a round's decision already lives in `thread_rounds.status`
  and its text in `final_summary`.
- No change to the single-round accept path, which still re-summarises when you click **Accept** on
  one round — that is the "polish the wording" action, and it stays available per finding.
- No bulk **Apply** button: `POST /reviews/{id}/apply` already accepts `thread_ids` and publishes
  everything pending in one review. This phase is about the decision step, not the publish step.
- No selection across reviews, and no drag-range selection.

## High-Level Design

```mermaid
flowchart TD
    list["Left pane: one checkbox per finding<br/>(thread → its actionable rounds)"] --> sel["selected: Set<roundId>"]
    all["Bulk bar: Select all (N)"] --> sel
    sel -->|Accept selected| bulk["POST /reviews/{id}/rounds/bulk-decision<br/>{decision: accept, round_ids}"]
    sel -->|Push back selected| bulk
    bulk --> svc["apply_service.decide_rounds()"]
    svc -->|per round| one["decide_round(round_id, 'accept', summary=existing draft)"]
    svc -->|per round| skip["skipped[{round_id, reason}]"]
    one --> state[("thread_rounds.status = pending_apply")]
    skip --> ui["notice: Accepted 21 · skipped 3 (2 already on GitHub)"]
    state --> apply["existing Apply publishes them in one review"]
```

**Why bulk accept does not re-summarise.** `decide_round(accept)` without a summary runs one model
pass per round (`summarise_round`). Twenty-five of those in a single HTTP request is a minute of
wall-clock time, a proxy timeout risk, and 25 calls paid for by an action the operator asked to be
instant. The text `summarise_round` would fall back to is the asset's own draft
(`_last_assistant_text`), which is exactly what the round would publish if the model call failed.
So the batch passes that draft in as an explicit `summary` — `decide_round` stores it verbatim and
skips the model — and every accepted round stays editable in its own panel before **Apply**. One
round at a time, **Accept** still rewrites the wording.

```mermaid
stateDiagram-v2
    [*] --> drafting: finding ingested
    drafting --> pending_apply: Accept (single, re-summarised) | Accept selected (verbatim draft)
    drafting --> resolved_no_reply: Push back | Push back selected
    pending_apply --> pending_apply: Save changes (edit wording)
    pending_apply --> published: Apply
    pending_apply --> resolved_no_reply: Push back before applying
    published --> [*]
```

## API Contracts & Schema

**No Alembic revision** — `thread_rounds.status` (`drafting | pending_apply | published |
resolved_no_reply`) and `thread_rounds.final_summary` already carry everything. `alembic_version`
stays `0025`.

```json
POST /api/reviews/43/rounds/bulk-decision
{
  "decision": "accept",
  "round_ids": [101, 102, 103]
}
```

```json
200 OK
{
  "review": { "id": 43, "status": "draft", "threads": [ … ] },
  "accepted": [101, 102],
  "skipped": [
    { "round_id": 103, "reason": "This round is already on GitHub; a posted comment cannot be withdrawn." }
  ]
}
```

Rules, all enforced in the service so the single-round path and the batch cannot drift:

| situation | outcome |
| --- | --- |
| round belongs to another review / does not exist | skipped, `reason` says so; the request still returns 200 |
| round already `published` | skipped, `reason` = the 409 text the single endpoint uses |
| `accept` with no draft text anywhere | skipped, `reason` = "nothing to publish yet" |
| `push_back` on `drafting` or `pending_apply` | decided; a round never publishes afterwards |
| `round_ids` empty or > 200 | `422` from the schema |

## Target File Map

**New**

- `docs/plans/phase_61_plan.md` — this document.

**Changed**

- `backend/app/schemas/review.py` — `BulkRoundDecisionRequest`, `BulkRoundDecisionResponse`,
  `SkippedRound`.
- `backend/app/services/apply_service.py` — `decide_rounds()` (batch, reuses `decide_round`).
- `backend/app/api/routes/reviews.py` — `POST /{review_id}/rounds/bulk-decision`.
- `backend/tests/test_review_bulk_decision.py` — batch behaviour, skips, ownership, no model calls.
- `frontend/src/types/index.ts` — request/response types.
- `frontend/src/services/api.ts` — `decideRoundsBulk`.
- `frontend/src/pages/ReviewDetailPage.tsx` — selection state, bulk bar, accept/push-back handlers.
- `frontend/src/components/CodeSnippetBox.tsx` — optional checkbox in the finding header.
- `backend/rules/review-flow.md` — one paragraph: bulk decisions reuse the single-round rules.
- `README.md`, `CHANGELOG.md`.

**Left alone**

- `backend/alembic/`, `RoundPanel` (its per-round Accept/Push back stay exactly as they are),
  `StickyActionBar` (Apply already publishes everything pending).

## Ordered Steps

1. **Plan doc** — this file.
2. **Batch service** — `decide_rounds()` in `apply_service`, no route yet. Verifiable: the new
   pytest module drives the service directly; a monkeypatched `summarise_round` that raises proves no
   model call happens.
3. **Endpoint** — `POST /reviews/{id}/rounds/bulk-decision` with the ownership guard. Verifiable:
   `pytest -q` green, including a 404 for another account's review and a 422 for an empty list.
4. **Frontend API + types** — `decideRoundsBulk` wired to the endpoint. Verifiable: `npm run build`.
5. **Selection UI** — checkbox per finding, Select all, count, Accept/Push back selected, notice with
   the skip reasons. Verifiable: `npm run build`; manual pass in the running app.
6. **Docs** — rules paragraph, README, CHANGELOG. Verifiable: the rule names the reuse of
   `decide_round`.
7. **Full gate** — `cd backend && pytest -q`; `cd frontend && npm run build`.

## Verification

- `cd backend && pytest -q` — whole suite green, including the new batch cases.
- `cd frontend && npm run build` (`tsc -b` + Vite) green; the review page renders the bulk bar.
- Live: on a draft review with several undecided findings, **Select all → Accept selected** turns
  them all `pending_apply` in one request, and the notice reports how many were skipped and why;
  **Apply** then publishes them in the single review it always did.
- Regression: clicking a single **Accept** still runs the summariser and rewrites the wording.
- `alembic current` == `alembic heads` == `0025` — nothing to migrate.
