# Phase 69 — Keep the turn private: a marker, not a footer

Phase 67 stamped a visible `_Review turn 2_` footer on every published comment. That told readers on
the pull request which pass wrote it, but it also put our internals in front of the PR author — and a
turn is bookkeeping for us, not information the reviewer asked the world to see.

## Objective & Scope

**In scope**

- `_with_turn` writes **only** the hidden marker (`<!-- cr-turn:2 review:61 -->`). No separator, no
  italic line, no round number: nothing a reader of the PR sees.
- The turn is tracked in **our** records instead of being read off the body:
  `thread_rounds.published_turn` (`INTEGER NULL`) is set when a round publishes — the inline findings
  of a review and every reply.
- The API exposes `published_turn` per round, and the thread shows it next to a published round, so
  the app still answers "which turn posted this".
- Already-published comments keep their old footer until edited; the marker is additive, so nothing
  breaks. (Back-filling GitHub comments is a manual decision, not an automatic rewrite.)

**Out of scope**

- No editing of existing comments on the forge. A visible footer already posted stays until someone
  edits that comment deliberately.
- No change to `code_reviews.turn_number` (phase 67) or to the badge in the review header: that is our
  UI, not published text.
- No stripping of the marker on publish: it is invisible on GitHub, survives edits, and is what makes
  a comment identifiable if our own database loses the link.

## High-Level Design

```mermaid
flowchart LR
    round["round publishes"] --> stamp["published_turn = review.turn_number"]
    round --> body["body + hidden marker only"]
    body --> github["GitHub comment<br/>(nothing visible added)"]
    stamp --> api["GET review → rounds[].published_turn"]
    api --> ui["thread shows 'turn 2'"]
```

The two records are independent on purpose: the column is authoritative for us (a query can answer it
for every round), and the marker is authoritative on the forge (a comment we did not store, or a
database restored from before this phase, can still be attributed).

## API Contracts & Schema

**Migration `0030_round_published_turn`** — `thread_rounds.published_turn` `INTEGER NULL`.

```json
GET /api/reviews/62
{ "turn_number": 2,
  "threads": [ { "rounds": [ { "round_number": 1, "status": "published",
                               "published_turn": 2 } ] } ] }
```

Published body (unchanged wording, marker only):

```
**Medium** — the gate reads the derived flag …

<!-- cr-turn:2 review:61 -->
```

## Target File Map

**New** — `docs/plans/phase_69_plan.md`,
`backend/alembic/versions/0030_round_published_turn.py`.

**Changed** — `backend/app/models/review.py`, `backend/app/schemas/review.py`,
`backend/app/services/apply_service.py`, `backend/tests/fixtures.py`,
`backend/tests/test_review_turns.py`, `frontend/src/types/index.ts`,
`frontend/src/components/CommentBox.tsx` (or the round panel it renders),
`README.md`, `CHANGELOG.md`, `backend/rules/review-flow.md`.

## Ordered Steps

1. Plan — this file.
2. Schema + model — migration, column, `published_turn` on `ThreadRoundRead`.
3. Publisher — marker-only body; stamp the column on the inline path and the reply path.
4. Tests — footer gone, marker present and unique, column set for both paths, existing assertions
   compare through `fixtures.published_body`, which now strips the marker instead of the footer.
5. UI — show the turn beside a published round.
6. Docs, then the gate: `pytest -q`, `npm run build`, migration up/down/live.

## Verification

- `pytest -q` green, including: no `_Review turn` text in any published body, the marker appears once,
  `published_turn` equals the review's `turn_number` for an inline finding and for a reply.
- `alembic upgrade head` / `downgrade -1` / `upgrade head` on a scratch DB, then live.
- `npm run build` green.
- Live: a re-run publishes a comment whose body ends with the marker and shows no visible footer, and
  the review detail reports `published_turn` for that round.
