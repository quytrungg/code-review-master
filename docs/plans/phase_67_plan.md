# Phase 67 — Review turns: one number per pass, on the review and on every published comment

A PR can receive an initial review, a delta review on a later push, and a re-run after the rules
changed — and a comment on GitHub looks identical in all three cases. There is no way to tell which
pass produced a given comment, in the app or on the pull request.

## Objective & Scope

**In scope**

- `code_reviews.turn_number` (`INTEGER NOT NULL DEFAULT 1`): the position of this review in its chain.
  A root review is turn 1, a review created from a parent (`parent_review_id` set — a watch delta or a
  re-run) is `parent.turn_number + 1`.
- Every body posted to the forge carries the turn: a visible footer line and a hidden marker, so the
  comment is identifiable on GitHub/GitLab and machine-readable later.
  ```
  ---
  _Review turn 2_

  <!-- cr-turn:2 review:61 -->
  ```
  Applied at publish time to inline findings **and** to thread replies, idempotently (a body that
  already carries a marker is never marked twice).
- The review detail exposes `turn_number`; the header shows a `Turn N` badge, so the app and the PR
  agree.

**Out of scope**

- No renumbering of existing reviews: rows predating the migration are turn 1, and the chain is only
  meaningful going forward. (Their `parent_review_id` still describes the chain.)
- No turn marker on the review summary body — only on inline comments and replies, which are the
  things that get confused.
- No change to `#N` (the finding ordinal within a review) or to `norm_key`.
- The decline audit does not re-file anything; it only records which turn each audited finding came
  from.

## High-Level Design

```mermaid
flowchart LR
    root["review #60<br/>turn 1"] --> delta["watch delta<br/>review #61 · turn 2"]
    delta --> rerun["re-run<br/>review #62 · turn 3"]
    root --> publish1["inline comment<br/>_Review turn 1_"]
    delta --> publish2["inline comment<br/>_Review turn 2_"]
    rerun --> publish3["reply<br/>_Review turn 2 · round 3_"]
```

Turn is derived once, at creation, from the parent row — never recomputed later, so a chain stays
stable even if a middle review is deleted. The marker is written by one helper (`apply_service._with_turn`)
so an inline comment and a reply cannot drift, and `cr-turn` is the token to grep for.

## API Contracts & Schema

**Migration `0029_review_turn`** — `code_reviews.turn_number` `INTEGER NOT NULL DEFAULT 1`.

```json
GET /api/reviews/62
{ "id": 62, "parent_review_id": 61, "turn_number": 3, "status": "draft", … }
```

| case | turn |
| --- | --- |
| new review (no parent) | 1 |
| re-run of review with turn 4 | 5 |
| watch delta continuing review with turn 2 | 3 |

## Target File Map

**New** — `docs/plans/phase_67_plan.md`, `backend/alembic/versions/0029_review_turn.py`.

**Changed** — `backend/app/models/review.py`, `backend/app/schemas/review.py`,
`backend/app/services/review_pipeline.py` (`create_running_review`),
`backend/app/services/apply_service.py` (publisher + replies), `backend/app/services/decline_audit_service.py`
(carry the source turn into the audit rows), `frontend/src/types/index.ts`,
`frontend/src/components/ReviewHeader.tsx`, `frontend/src/components/DeclineAuditCard.tsx`,
`backend/tests/test_review_turns.py`, `backend/rules/review-flow.md`, `README.md`, `CHANGELOG.md`.

**Left alone** — anchoring, `norm_key`, the round summariser's text (the footer is added at publish,
not to the draft the reviewer approves), watches' own bookkeeping.

## Ordered Steps

1. Plan — this file.
2. Schema + creation — migration, model, turn computed in `create_running_review`. Verifiable:
   `upgrade`/`downgrade`; a root review is 1; a re-run of it is 2; a re-run of that is 3.
3. Publisher — `_with_turn` on inline bodies and replies, idempotent. Verifiable: unit test on the
   helper and an apply test that the posted body ends with the footer.
4. Detail + UI — `turn_number` in the schema and the header badge; audit rows carry the source turn.
5. Docs, then the gate: `pytest -q`, `npm run build`, migrate the local DB.

## Verification

- `pytest -q` green, including: root = 1, each re-run +1, the footer appears once per body, a body
  that already has a marker is untouched, and the detail echoes the number.
- **Result: 555 passed** (549 → 555, +6 in `test_review_turns.py`); the seven apply/reply tests that
  asserted an exact published body now compare through `fixtures.published_body`, which strips the
  footer — the wording is still asserted, the footer is asserted separately.
- `alembic upgrade head` / `downgrade -1` / `upgrade head` on a scratch DB, then live.
- `npm run build` green; the header renders `Turn N` for a re-run and nothing misleading for a root.
- Live check on the existing review #152: it is turn 1, and any re-run of it records turn 2.
