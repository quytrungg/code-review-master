# Phase 76 — Learn from the answers, not from the silence

## Objective & Scope

**In**

- "Learn from today" counts what a reviewer actually said about each published finding.
- Declines are read from the pull request at learn time — the reply carries the verdict word and the
  reason, e.g. `Declined. Rows call preventDefault on mousedown…`.
- A reply that arrives **today** counts today even if the comment it answers is a week old.
- A finding nobody answered is counted as `unanswered`, never as accepted.
- The modal shows the reviewer's own words for the first twelve answered findings.

**Out**

- Sentiment guessing over free text. The verdict comes from the reply's first word (`Accepted.` /
  `Declined.` / `Partially accepted.`); anything else is `unclear`, not a guess.
- Re-posting, resolving or reacting on GitHub. This pass reads.
- Changing the decline audit (phase 66/73) — it answers a different question about one review.
- Any migration.

## High-Level Design

```mermaid
flowchart TD
  A[Reviews of the last 7 days] --> B[Distinct pull requests]
  B -->|one comment list each| C[Replies to our root comments]
  C --> D{first word of the reply}
  D -->|Accepted.| E[accepted + reason]
  D -->|Declined.| F[declined + reason]
  D -->|anything else| G[unclear + text]
  E --> H[rows, declines first]
  F --> H
  G --> H
  I[Findings published today with no reply] --> J[unanswered]
  J --> H
  H --> K[one model call: lessons + edits + hub suggestion]
```

Why the window is 7 days: an answer is not an event of the review that raised the comment. The pipeline's
agent replies within minutes, but a human correction can come days later — and the learning pass wants the
answers that arrived **today**, joined to the finding they belong to. Reading the pull request is the only
place that has both the reply text and its timestamp.

Cost: one comment list per distinct pull request in the window (`vcs.fetch_comments`), no tokens. A pull
request that cannot be read is a warning on the result, not a failure.

## API Contracts & Schema

`GET`-free: the same `POST /api/skills/learn-today` gains fields; no migration, no new route.

```json
{
  "day": "2026-12-08",
  "reviewed": 201,
  "accepted": 94,
  "declined": 78,
  "unanswered": 29,
  "verdicts": [
    {
      "file_path": "apps/hr-web-app/src/modules/reports/components/ReportCanvas/index.tsx",
      "line_number": 1024,
      "outcome": "declined",
      "answer": "Rows call preventDefault on mousedown (GroupedPickerContent.tsx:51-54)…"
    }
  ],
  "lessons": [],
  "edits": [],
  "suggestion_path": "docs/suggestions/eh-skill-hub-code-review-2026-12-08.md",
  "warnings": []
}
```

| Case | Result |
| --- | --- |
| no findings and no answers today | `409` |
| a pull request without credentials | `200` + warning, local evidence still counted |
| a reply from someone who is not the root's author | counted as the answer |
| our own follow-up on our own comment | ignored (same author as the root) |

`outcome` is one of `accepted`, `declined`, `unclear`, `unanswered`.

## Target File Map

**New** — `backend/app/services/outcome_service.py`, `docs/plans/phase_76_plan.md`.

**Changed** — `backend/app/services/today_learning_service.py` (`collect` is async and returns rows +
warnings; counts include `unanswered`; `MAX_FINDINGS` 80 with declines first), `prompts.py`
(`build_today_learning_prompt` groups four outcomes and states that silence teaches nothing),
`backend/app/schemas/skills.py` (`LearnedVerdict`, `unanswered`, `verdicts`), `backend/app/api/routes/skills.py`,
`backend/tests/test_today_learning.py`, `frontend/src/types/index.ts`,
`frontend/src/components/LearnTodayModal.tsx`, `CHANGELOG.md`, `README.md`,
`backend/rules/conventions.md`, `docs/suggestions/eh-skill-hub-code-review-2026-12-08.md` (regenerated).

**Left alone** — `decline_audit_service`, `thread_sync`, `apply_service`, every migration.

## Ordered Steps

1. `outcome_service.parse_verdict` + `responses` — verdict word, reason, our-own-reply skip, first answer
   wins.
2. `outcome_service.collect` — distinct PRs in the window, one comment list each, filter by `since`.
3. `today_learning_service.collect` — answers become rows, local drops join them, unanswered rows for the
   rest, declines sorted first.
4. Prompt, schema, route, dataclass.
5. Tests: verdict parsing, reply matching, today's rows with silence, a week-old comment answered today,
   prompt grouping, endpoint fields.
6. Modal: counts + "What they said" list.
7. Live run on the real database, then docs.

## Verification

- `pytest -q tests/test_today_learning.py` → 10 passed; full suite green.
- `npm run build` green.
- Live: `learn()` on the real DB reports the reviewer's own numbers instead of `declined: 1`, and the
  suggestion file quotes their reasons.
