# Phase 65 — Skill sets: small rule folders layered over a base foundation

Plan for the change that lets a review combine several skill folders at load time, so new rules live
in a small set of their own instead of a copy of the whole library.

## Objective & Scope

A foundation is a whole folder: picking one replaces the rule set. That makes every addition a fork of
the library — after a hub update you re-copy 43 files to keep one new reference, and the copy drifts.
The alternative we want is composition: the base foundation stays the built-in (or a pulled copy), and
small sets — a few files each — are layered over it when the prompt is built.

**In scope**

- `code_reviews.skill_overlays` (nullable text, a JSON list of foundation ids) holds the sets a review
  combines; the base stays `skill_foundation`.
- `skill_loader.load_bundle(..., overlays=[Path, …])` merges the sets over the base **at load time**:
  a file with the same relative path is replaced by the overlay's version, everything else is added.
  Nothing is copied to disk.
- The four prompt sites honour it: ingest, thread summarisation, the round summariser and the verdict
  pass.
- `POST /api/reviews` accepts `skill_overlays: ["frontend-declines"]`; `GET /api/reviews/{id}` echoes
  the list. An unknown id is a `422` at creation, not a silent omission.
- New code review shows the available sets as a checkbox list next to the foundation selector.
- Tests: merge semantics (add + replace), validation, persistence, and the ingest prompt receiving
  the merged bundle.

**Out of scope**

- No chaining (`set A extends B`). A review names a base plus a flat list of sets; nesting would need
  cycle detection for no gain at this size.
- No change to watches/policies beyond carrying the same list they already inherit from a review —
  a policy that names a foundation does not name sets in this phase.
- No editing of sets through the API; they are foundations, created the way foundations already are.
- No migration of existing reviews: `NULL` means "base only", which is today's behaviour.

## High-Level Design

```mermaid
flowchart LR
    base["base foundation<br/>code-review (built-in or pulled)"] --> merge
    set1["set: frontend-declines<br/>1 file"] --> merge
    set2["set: rails-traps<br/>3 files"] --> merge
    merge["load_bundle(overlays=[…])<br/>relative path → file, overlay wins"] --> prompt["one skill block"]
    review[("code_reviews<br/>skill_foundation + skill_overlays")] --> merge
    prompt --> ingest["ingest prompt"]
    prompt --> summary["round summariser"]
    prompt --> verdict["verdict pass"]
    prompt --> discuss["discussion"]
```

The merge is by **relative path**, which is what makes a set able to do both jobs: `references/foo.md`
that exists in the base is replaced (an correction), and a new path is appended (an addition). The
base's own `SKILL.md` stays the entry file because entries are detected at the merge root.

```mermaid
sequenceDiagram
    participant U as New code review
    participant S as skills_service
    participant L as skill_loader
    participant P as review_pipeline
    U->>S: skill_foundation=code-review, skill_overlays=[frontend-declines]
    S->>S: overlay_paths() resolves each id (unknown → 422)
    P->>L: load_bundle(hints, root=base.path, overlays=[set.path])
    L-->>P: merged block (base files + set files, same-path set wins)
    P->>P: prompt built from the merged block
```

## API Contracts & Schema

**Migration `0027_review_skill_overlays`** — `code_reviews.skill_overlays` `TEXT NULL`, holding a JSON
array of foundation ids. `NULL` = base only.

```json
POST /api/reviews
{ "pr_url": "https://github.com/octo/example/pull/123",
  "model": "opencode:deepseek-v4.1-flash",
  "skill_foundation": "code-review",
  "skill_overlays": ["frontend-declines"] }
```

```json
GET /api/reviews/152
{ "id": 152, "skill_foundation": "code-review",
  "skill_overlays": ["frontend-declines"], … }
```

| case | status |
| --- | --- |
| unknown overlay id | `422` `"Skill set 'x' does not exist."` |
| the base named as its own overlay | ignored (a set is not layered over itself) |
| duplicate ids | de-duplicated, order kept |

## Target File Map

**New**

- `docs/plans/phase_65_plan.md` — this document.
- `backend/alembic/versions/0027_review_skill_overlays.py`.
- `backend/tests/test_skill_overlays.py`.

**Changed**

- `backend/app/models/review.py` — `skill_overlays`.
- `backend/app/schemas/review.py` — request field + detail field.
- `backend/app/services/skills_service.py` — `parse_overlays`, `dump_overlays`, `overlay_paths`.
- `backend/app/services/skill_loader.py` — the merge in `load_bundle`.
- `backend/app/services/review_pipeline.py` — persist, validate, pass to ingest; re-runs inherit.
- `backend/app/services/summarise.py`, `discussion.py`, `verdict.py` — pass the review's sets.
- `backend/app/api/routes/reviews.py` — forward the request field.
- `frontend/src/pages/../NewReviewModal.tsx`, `services/api.ts`, `types/index.ts` — checkbox list.
- `backend/rules/review-flow.md`, `README.md`, `CHANGELOG.md`.

**Left alone**

- `apply_service` (posts stored text), the foundation upload API (sets are created with it unchanged),
  `docker-entrypoint.sh`.

## Ordered Steps

1. **Plan doc** — this file.
2. **Merge in the loader** — `overlays=` parameter, path-keyed. Verifiable: unit tests for added file,
   replaced file, and the no-overlay path being byte-identical to today.
3. **Storage + validation** — migration, model, parse/dump/overlay_paths. Verifiable: `pytest` and an
   `upgrade`/`downgrade` round-trip on a scratch database.
4. **Wire the five call sites** — create, re-run, ingest, summarise, discussion, verdict. Verifiable:
   a review created with a set stores it, and the ingest prompt receives the merged block.
5. **Frontend** — checkbox list of sets, payload field. Verifiable: `npm run build`.
6. **Docs** — rules, README, CHANGELOG.
7. **Full gate** — `cd backend && pytest -q`; `cd frontend && npm run build`; migrate the local DB.

## Verification

- `cd backend && pytest -q` — green at **537 passed** (528 before, +9 in `test_skill_overlays.py`).
- `alembic upgrade head` / `downgrade -1` / `upgrade head` on `cr_phase65_scratch` — clean,
  `0027 → 0026 → 0027`; the live Postgres was then upgraded to `0027` and the column is `text, null`.
- `cd frontend && npm run build` — green.
- Live merge, with the real hint set for a `tsx` change
  (`language_hints(["…/ReportCanvas/index.tsx"])`): base `code-review` + set `frontend-declines`
  yields `['SKILL.md', 'references/reports-domain/frontend-reports.md', 'frontend-review-declines.md',
  'references/output-and-drafting.md', 'references/frontend-review.md']` — 79,140 chars of 80,000, the
  set's rule text present and the base frontend reference still in.
- Two sets combined (`frontend-declines` + `hr-reports-canvas`) — both files in the bundle, but
  `references/frontend-review.md` is evicted at 79,853 chars: sets share the budget with the base.
- Replacement semantics: a set materialised as `references/frontend-review.md` replaces the base file;
  the same upload without a wrapper directory lands at the root and only adds, because the upload
  strips a directory every file shares.

