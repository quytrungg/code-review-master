# Phase 68 — Read the skill library inside the app

The rules that decide a review live in markdown on disk. To see what a foundation actually contains —
or what a given diff would load out of it — you leave the app: `cat`, `grep`, and a hand-run of
`skill_loader.load_bundle`. That is the last piece of the review loop that only exists in a terminal.

## Objective & Scope

**In scope — read-only browsing**

- `GET /api/skills/{foundation}/files` — every readable rule file with its character count, so the
  browser can show the tree without pulling megabytes.
- `GET /api/skills/{foundation}/file?path=…` — one file's text. `path` is a query parameter, not a
  catch-all route segment, so a nested path is unambiguous. Traversal outside the foundation is a
  `400`; a missing file is a `404`; anything that is not `.md`/`.txt`/`.yml` is refused the same way
  uploads are.
- `POST /api/skills/{foundation}/preview` — the question the shell was answering by hand: given changed
  file paths (and optional sets), which files does the prompt actually get, in what order, and what
  falls outside the character budget? Returns `included`, `skipped`, `chars`, `budget` and the merged
  text.
- A **Browse** action per foundation in Skills → a dialog with the file list (filterable), rendered
  markdown, a raw toggle, and a *Prompt preview* tab.

**Out of scope**

- No editing or saving in the app. The library is a git-tracked folder; an in-app editor would create
  a second, unsynced copy of the truth. Uploads (which exist) and Evolve (which proposes diffs) stay
  the ways to change it.
- No syntax highlighting for the raw view — these are markdown rules, and a `<pre>` reads fine.
- No writes on a serverless deployment: every new endpoint is a read, so `SERVERLESS=true` needs no
  new guard.

## High-Level Design

```mermaid
flowchart LR
    page["Skills page"] --> browse["SkillBrowser dialog"]
    browse --> list["GET /skills/{id}/files<br/>path + chars"]
    browse --> file["GET /skills/{id}/file?path=…<br/>text"]
    browse --> preview["POST /skills/{id}/preview<br/>{paths, overlays}"]
    preview --> loader["skill_loader.load_bundle"]
    loader --> merged["included / skipped / chars / text"]
    file --> render["ReactMarkdown + raw toggle"]
```

Reads are separated on purpose: the list is cheap and cacheable, a file is fetched when selected, and
the preview is the only one that runs the loader (which reads every file).

## API Contracts & Schema

No migration — nothing is stored.

```json
GET /api/skills/code-review/files
{ "foundation": "code-review", "total_chars": 568217,
  "files": [ { "path": "SKILL.md", "chars": 22908 },
             { "path": "references/frontend-review.md", "chars": 39184 } ] }
```

```json
GET /api/skills/code-review/file?path=references/frontend-review.md
{ "path": "references/frontend-review.md", "chars": 39184, "content": "# Frontend review …" }
```

```json
POST /api/skills/code-review/preview
{ "paths": ["apps/hr-web-app/src/modules/reports/ReportCanvas/index.tsx"],
  "overlays": ["frontend-declines"] }
```

```json
{ "included": ["SKILL.md", "references/frontend-review.md", "frontend-review-declines.md"],
  "skipped": ["references/leave-domain-review.md"],
  "chars": 79140, "budget": 80000, "text": "…merged block…" }
```

| case | status |
| --- | --- |
| unknown foundation | `404` |
| path escaping the foundation / bad suffix | `400` |
| file named but absent | `404` |
| unknown overlay id | `422` |

## Target File Map

**New** — `docs/plans/phase_68_plan.md`, `frontend/src/components/SkillBrowser.tsx`,
`backend/tests/test_skill_browser.py`.

**Changed** — `backend/app/schemas/skills.py`, `backend/app/services/skills_service.py`,
`backend/app/api/routes/skills.py`, `frontend/src/services/api.ts`, `frontend/src/types/index.ts`,
`frontend/src/pages/SkillsPage.tsx`, `README.md`, `CHANGELOG.md`, `backend/rules/conventions.md`.

**Left alone** — uploads, Evolve, the library source card, `skill_loader` itself (the preview only
calls it).

## Ordered Steps

1. Plan — this file.
2. Service + schemas — list, read one, preview. Verifiable: unit tests for traversal, suffix, missing
   file, unknown foundation, and a preview that includes an overlay.
3. Routes — three endpoints, errors mapped to `400/404/422`.
4. Frontend — `api` functions, types, `SkillBrowser`, and the Browse button per foundation.
5. Docs, then gate: `pytest -q`, `npm run build`, and a live read of the installed library.

## Verification

- `pytest -q` green, including: a nested path reads, `../` is refused, a missing file is `404`, the
  list totals match the files, and the preview's `included` contains a selected set.
- `npm run build` green.
- Live: `GET /api/skills/code-review/files` on the installed 1.35.0 library lists 43 files, a file
  reads back with its real text, and the preview for a `tsx` path matches what the pipeline loads
  (7–8 files, < 80,000 chars).
