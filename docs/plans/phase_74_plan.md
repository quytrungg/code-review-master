# Phase 74 — Learn from today's reviews, and leave a suggestion for the hub

The decline audit tells us whether one finding was right. Nothing turns a **day** of those verdicts into
rules: which findings the author accepted, which they declined and why, and what our local library should
say next time. That is the loop the tool is for, and it is still manual.

## Objective & Scope

**In scope**

- One action, `POST /api/skills/learn-today` (Skills → **Learn from today**), that:
  1. collects **today's** findings this account published, with the author's reply (accepted / declined)
     as the reason — the same evidence the decline audit uses, read from every review created today;
  2. makes one model call that returns `lessons`, exact-match `edits` for library files, and a
     `hub_suggestion` written for `EH-POC/eh-skill-hub`;
  3. optionally applies the edits to the chosen foundation (backup first, via
     `skills_service.apply_file_changes`), and always writes the hub suggestion to
     `docs/suggestions/eh-skill-hub-code-review-<YYYY-MM-DD>.md`.
- Every edit must match exactly once in its file — the same rule the Evolve apply uses, so a stale or
  ambiguous edit is dropped instead of applied to the wrong place.
- The response reports counts (reviewed / accepted / declined), the lessons, which edits applied, and the
  path of the suggestion file. A failed call changes nothing.

**Out of scope**

- No pull request to the hub, and no push: the suggestion is a file for a human to review (explicitly
  what was asked for).
- No scheduled run; it is a button, like Evolve.
- No change to the decline audit itself: this reads its evidence, it does not re-judge.
- Serverless: applying edits needs `require_writable`, so a read-only deployment still writes the
  suggestion file but returns `applied: []` with the reason.

## High-Level Design

```mermaid
flowchart TD
    button["Skills → Learn from today"] --> collect["collect: today's reviews<br/>findings + author reply"]
    collect --> classify{"accepted / declined"}
    classify --> prompt["one JSON call:<br/>lessons · edits · hub_suggestion"]
    prompt --> edits["exact-match edits → apply_file_changes<br/>(backup, writable only)"]
    prompt --> file["docs/suggestions/eh-skill-hub-code-review-DATE.md"]
    edits --> result["summary: counts, lessons, applied, path"]
    file --> result
```

## API Contracts & Schema

No migration — this stores a file, not a row.

```json
POST /api/skills/learn-today
{ "foundation": "code-review-local", "model": "opencode:deepseek-v4.1-flash", "apply": true }
```

```json
{ "foundation": "code-review-local", "day": "2026-12-07",
  "reviewed": 18, "accepted": 11, "declined": 7,
  "lessons": [ { "rule": "…", "evidence": "…" } ],
  "edits": [ { "file": "references/frontend-review.md", "status": "applied" } ],
  "suggestion_path": "docs/suggestions/eh-skill-hub-code-review-2026-12-07.md",
  "warnings": [] }
```

| case | status |
| --- | --- |
| no findings today | `409` `"Nothing published today to learn from."` |
| unknown foundation | `422` |
| read-only deployment, `apply: true` | `200` with `applied: []` and a warning |

## Target File Map

**New** — `docs/plans/phase_74_plan.md`, `backend/app/services/today_learning_service.py`,
`backend/tests/test_today_learning.py`, `frontend/src/components/LearnTodayModal.tsx`.

**Changed** — `backend/app/services/prompts.py` (contract + prompt),
`backend/app/schemas/skills.py`, `backend/app/api/routes/skills.py`,
`frontend/src/services/api.ts`, `frontend/src/types/index.ts`, `frontend/src/pages/SkillsPage.tsx`,
`backend/rules/conventions.md`, `README.md`, `CHANGELOG.md`.

## Ordered Steps

1. Plan — this file.
2. Collect — today's reviews, published findings, author replies, accepted/declined. Verifiable: unit
   tests over fixture threads.
3. Prompt + call — contract, tolerant parse, nothing written on failure.
4. Apply + suggestion file — exact-match edits, backup, `docs/suggestions/` file.
5. Endpoint + UI — button, dialog, summary.
6. Docs and gate: `pytest -q`, `npm run build`.

## Verification

- `pytest -q` green: collection classifies accepted vs declined from the reply, a stale edit is refused,
  the suggestion file contains the day and the counts, and a failed call writes nothing.
- `npm run build` green.
- Live: run it once against today's reviews; the response reports the counts, the suggestion file exists
  at the returned path, and the foundation's files are unchanged when `apply` is false.
