# Phase 78 — A workflow-engine domain rule set, and hints that select it

## Objective & Scope

**In**

- Review every merged PR in `Thinkei/workflow-engine` from the last 60 days (**155 PRs**), and every
  merged PR in `Thinkei/frontend-core` that touches `apps/hr-web-app/src/modules/heroFlow`, together with
  the review comments on them — the accepted ones describe invariants, the declined ones describe the traps.
- Write the missing **workflow-engine domain rule set**: `references/workflow-engine-review.md` plus subject
  files under `references/workflow-engine/`, in the shape the reports and leave domains already use (router,
  orientation map, selection table, one rule per bullet).
- Move the *business* rules out of the generic files: the ones this week's declines taught that name a
  workflow-engine mechanism (in-memory index registration, immediate-window predicate, append-only fact
  history, payload null-versus-missing) belong in the domain file, not in `essential-checks.md`.
- Make the file actually load, and confirm it: `language_hints` already emits path-segment tokens
  (`workflow`, `engine`, `heroflow`), so a change under `app/services/workflow_engine/` ranks a file named
  for the domain. Verify that with the real loader rather than assuming it, and record the bundle.

**Out**

- Editing `EH-POC/eh-skill-hub` in this phase. Anything the hub should carry is proposed after the content
  settles, as its own PR.
- Rules inferred from a PR title or a merged commit message alone. Every rule quotes a comment or a diff
  the review can point at.
- Naming, formatting, cop or style rules — CI owns those, and the week's declines confirmed it.
- Any change to what a prompt *says*. The loader's selection changed (below) because a domain file could
  not reach the prompt otherwise, and that is the only application code this phase touches.

## High-Level Design

```mermaid
flowchart LR
  A[60 days of merged PRs<br/>workflow-engine + heroFlow] --> B[review comments, reviews, bodies]
  B --> C{classify each comment}
  C -->|convention| D[generic files<br/>rule-verification, essential-checks]
  C -->|business| E[domain files<br/>workflow-engine/*.md]
  E --> F[router: workflow-engine-review.md]
  F --> G[SKILL.md step 2 names the domain]
  G --> H[path tokens select the domain files]
  H --> I[bundle ships them inside the domain share]
```

`language_hints` already derives tokens from path segments, so a file named `workflow-engine-review.md`
matches `app/services/workflow_engine/…` on `workflow` and `engine`. Two selection defects surfaced when the
file existed and still did not ship:

- a language hint (`ruby`, `rails`, `backend`) weighed the same as a module hint, and every Ruby subject file
  matches the language, so the Ruby files crowded out the domain's own. A module hint now weighs four
  language hints, and a `*-review.md` router whose name matches gets one more;
- the contract share was checked per file rather than cumulatively, so five contract files spent 90% of the
  budget and the domain was left with six kilobytes. The share is cumulative now: the contract may take
  70%, the domain keeps the rest, and a budget cut lands on the contract's last file rather than on the
  domain's only one.

## API Contracts & Schema

None: markdown plus a pure function. `language_hints` keeps its signature `(files) -> set[str]` and gains
module tokens; `skill_loader.load_bundle` is unchanged.

## Target File Map

**New** — `docs/plans/phase_78_plan.md`, `code-review/references/workflow-engine-review.md`,
`code-review/references/workflow-engine/<subject>.md` (one per surface the harvest justifies, three at
most), `code-review/references/workflow-engine/heroflow.md` when the frontend evidence stands alone.

**Changed** — `code-review/SKILL.md` (Step 2 names the workflow-engine domain and its router; Step 3's pass
table gains the domain), `code-review/references/ruby-and-rails/essential-checks.md` (the workflow-engine
mechanics moved out to the domain file), `backend/app/services/skill_loader.py` (module-hint weight, router
bonus, cumulative contract share), `backend/tests/test_skill_loader.py`, `CHANGELOG.md`.

**Left alone** — the hub, `apply_service`, every migration, and the reports domain files except where a
business rule was misfiled into a shared file.

## Ordered Steps

1. Harvest merged PRs and their comments into a corpus file (done once; the script lives in scratch).
2. Classify comments: business mechanism versus convention; accepted versus declined.
3. Draft the router and subject files from the strongest evidence, one rule per bullet, each naming the
   mechanism and the file that carries it.
4. Move the misfiled business bullets out of `essential-checks.md` into the domain file, leaving the
   generic rule behind only when it holds for any Rails service.
5. Verify the bundle for both path shapes with the real loader, then run the suite.

## Verification

- `load_bundle(language_hints([...workflow_engine path]))` includes `references/workflow-engine-review.md`,
  `events-and-runs.md` and `definitions-and-applications.md` inside 80,000 characters (measured: 80,055 with
  the header, four workflow files); a heroFlow path ships `heroflow.md` (77,465); a plain Ruby or plain
  frontend path ships none of them.
- A Ruby change outside the domain does **not** ship the workflow-engine file.
- `pytest -q` green (the library is loaded by tests).
- Every rule in the new files traces to a quoted comment in the harvested corpus: 155 merged
  `workflow-engine` PRs and 1,302 comments (358 accepted / 120 declined answers), 32 merged `frontend-core`
  PRs touching `heroFlow` and 762 comments (171 / 149).
