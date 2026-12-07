# Phase 71 — Prior-review threads are their own kind, and their declines get audited

Two reports from using the re-run on a real PR:

1. Findings this tool published on an earlier turn come back inside **AI Findings** on the new review,
   indistinguishable from what the new pass just produced.
2. The decline audit re-evaluated nothing.

Both have one root: an imported comment carries **no provenance**. `thread_sync` imports every PR
comment as `GITHUB_EXISTING`, so a comment this tool wrote three turns ago is filed under "someone
else's thread", and the marker that says which turn wrote it is ignored. And the audit only looks at
the *parent review's* records — where a reply the author left on GitHub was never synced — so a
decline that exists on the PR is invisible to it.

## Objective & Scope

**In scope**

- Import reads the `<!-- cr-turn:N review:ID -->` marker. A comment carrying it becomes
  `origin = PRIOR_REVIEW` with `source_review_id` and `source_turn`, and the marker is stripped from the
  body we store. Everything else stays `GITHUB_EXISTING`.
- The workspace gets a **Previous review** tab, and **AI Findings** no longer includes those threads.
  A prior-review thread shows `turn N · review #id` so the previous pass is identifiable.
- The audit uses **both** records of a decline:
  - the parent review's own state (dropped, closed with no reply, resolved after an inbound reply), and
  - the replies this review just imported, matched to the parent's published comments by
    `github_root_comment_id`. A published finding the author answered, and we never answered back, is a
    decline even if the parent never synced that reply.
- `declined_threads` also considers `PRIOR_REVIEW` threads, so a prior turn's finding that the author
  pushed back on is auditable.

**Out of scope**

- No automatic GitHub sync inside the re-run; the replies come from the import the review already does.
- No change to how the marker is written on publish (phase 69 keeps it hidden).
- No back-fill of existing rows: an already-imported comment stays `GITHUB_EXISTING` until a review
  imports it again (the next re-run does).

## High-Level Design

```mermaid
flowchart TD
    pr["PR comments + replies"] --> imp["thread_sync import"]
    imp -->|has cr-turn marker| prior["origin=PRIOR_REVIEW<br/>source_review_id, source_turn"]
    imp -->|no marker| gh["origin=GITHUB_EXISTING"]
    prior --> tabs["All · AI Findings · Previous review · GitHub Threads · Needs response"]
    imp --> evidence["evidence by github_root_comment_id"]
    evidence --> audit["decline audit"]
    parent["parent review: dropped / closed / resolved"] --> audit
    audit --> card["Decline audit card"]
```

## API Contracts & Schema

**Migration `0031_thread_provenance`** — `review_threads.source_review_id` `INTEGER NULL`,
`review_threads.source_turn` `INTEGER NULL`. `origin` gains the value `PRIOR_REVIEW` (it is a
`String(16)`; no enum in the database).

```json
GET /api/reviews/161
{ "threads": [ { "origin": "PRIOR_REVIEW", "source_review_id": 159, "source_turn": 1,
                 "github_root_comment_id": 4820238614 } ] }
```

| comment | origin |
| --- | --- |
| carries `cr-turn` marker | `PRIOR_REVIEW` |
| any other PR comment / reply | `GITHUB_EXISTING` |

## Target File Map

**New** — `docs/plans/phase_71_plan.md`,
`backend/alembic/versions/0031_thread_provenance.py`,
`backend/tests/test_prior_threads.py`.

**Changed** — `backend/app/models/review.py` (`ThreadOrigin`, columns),
`backend/app/services/thread_sync.py` (marker parse, strip, stamp),
`backend/app/services/decline_audit_service.py` (evidence matching, prior threads),
`backend/app/schemas/review.py` (thread fields),
`frontend/src/types/index.ts`, `frontend/src/components/ThreadFilterBar.tsx`,
`frontend/src/pages/ReviewDetailPage.tsx`, `frontend/src/components/CommentBox.tsx` (provenance line),
`backend/rules/review-flow.md`, `README.md`, `CHANGELOG.md`.

## Ordered Steps

1. Plan — this file.
2. Schema + origin — migration, columns, constant.
3. Import — parse, classify, strip, stamp; keep the body text clean.
4. Audit — build evidence from the new review's imports, merge with the parent's own state, include
   prior threads.
5. UI — the tab, the counts, the provenance line.
6. Tests — import classification, strip, audit evidence, and prior-thread inclusion.
7. Gate — `pytest -q`, `npm run build`, migration up/down/live.

## Verification

- `pytest -q` green, including: a marker comment imports as `PRIOR_REVIEW` with the right review and
  turn and a body without the marker; a plain comment stays `GITHUB_EXISTING`; a parent finding with an
  unanswered imported reply is audited even though the parent never recorded it; a prior-review thread
  with a pushback is audited.
- `alembic upgrade head` / `downgrade -1` / `upgrade head` on a scratch DB, then live.
- `npm run build` green; the tab counts add up (All = AI + Previous + GitHub + needs-response overlap
  unchanged in behaviour).
