# Phase 77 — Teach the library what a week of declines says

## Objective & Scope

**In**

- Read every answer on our published findings from the last seven days (623 answered, 239 declined) and
  turn the decline reasons into rules in the local `code-review` foundation.
- Rules live where the review will read them: the entry file's verify step, and the reference file that
  governs the mechanism each one names.
- Each rule names the mechanism and the file to read, so it is checkable and not a mood.

**Delivery (found while verifying the rules ship)**

The rules only matter if the prompt loads them, and it did not: the loader ranked every file by relevance
and let the budget fall where it may, so `review-rubric.md` and `rule-verification.md` were dropped for a
React change while `leave-domain-review.md` — relevance zero, twenty kilobytes — shipped on an alphabetical
tie. Two changes in `skill_loader.py`: a relevance tie is broken by file size (a smaller file ships whole
where a larger one eats the remaining room), and the contract files ship first under a 70% share of the
budget, in the order rubric → verification → posting → output → style, leaving the rest for the domain.

**Out**

- Editing `EH-POC/eh-skill-hub`. The hub stays read-only; anything it should learn is a suggestion file
  under `docs/suggestions/`.
- Committing the `code-review/` worktree. It carries the operator's uncommitted 1.35.0 library, and the
  standing instruction is that this folder is not mine to commit.
- Sentiment scoring, per-author rules, or "be more careful" advice with no mechanism behind it.
- Any application code, migration, or API change.

## What the week said

239 declines, read in full. They collapse into five shapes, in this order of frequency:

| Shape | Share | What the reviewer answered |
| --- | --- | --- |
| The change's own contract requires it | largest | `AC 1.27 specifies "Column options for Employee name" verbatim`; `plan appendix T2-A14 records an explicit reviewer request`; `the plan says Clear resets the draft` |
| The mechanism already exists | second | `enabled is already in the dependency array`; `PayloadEncryptor#encrypt skips values carrying the _encrypted marker`; `the base service's hide_member_link also uses update_all`; `mockReset runs in beforeEach` |
| Framework or library semantics differ | third | `Hero Design Box forwards only onClick plus aria-*/data-*`; `Enumerable#to_set passes its block to Set.new (Ruby 3.2.3)`; `ActiveSupport::TimeZone[nil] raises`; `conditional hook calls would break the Rules of Hooks`; `React 19 batches them into one render` |
| Deliberate convention | fourth | `header source_id is ungated by convention`; `the fact history is append-only by design`; `one guard per line matches the existing guard style` |
| Out of scope, or the fix is cross-repo | fifth | `belongs to the T3 PR`; `the risk is real … that is T1 / cross-repo work` |

```mermaid
flowchart LR
  A[239 declined answers] --> B{What decided it?}
  B -->|AC / plan / ticket| C[Read the contract before writing]
  B -->|already handled| D[Read the mechanism, name the line]
  B -->|library semantics| E[Quote the version's source or run it]
  B -->|convention| F[Compare with the neighbouring call sites]
  B -->|scope| G[Ask, do not grade]
  C --> H[rules in rule-verification.md]
  D --> H
  E --> I[rules in frontend-review.md and essential-checks.md]
  F --> I
  G --> H
  H --> J[SKILL.md step 4 points at them]
  I --> J
```

## API Contracts & Schema

None. This phase changes markdown in `code-review/`; there is no endpoint, no column, no migration.

## Target File Map

**New** — `docs/plans/phase_77_plan.md`.

**Changed** — `backend/app/services/skill_loader.py` and `backend/tests/test_skill_loader.py` (delivery),
`code-review/SKILL.md` (Step 4 gains the three checks, stated once), 
`code-review/references/rule-verification.md` (the change's own contract; the mechanism you call missing;
semantics at the pinned version; a comment that asks is not a finding),
`code-review/references/test-and-lint-evidence.md` (read the spec's scaffolding),
`code-review/references/frontend-review.md` (Hero Design prop forwarding, React batching and hook
identity), `code-review/references/ruby-and-rails/essential-checks.md` (create path, last expression,
early return, nullable contract), `CHANGELOG.md`.

**Left alone** — every application file, the hub, and the operator's other uncommitted work.

## Ordered Steps

1. Harvest the week's verdicts and read all 239 declines (done; `week_verdicts.json` in scratch).
2. Write the four verification sections, each opening with the mechanism and a line to read.
3. Add the three frontend mechanics and the four Ruby mechanics beside the rules they refine.
4. Point Step 4 at the new sections so the entry file states the check once.
5. Re-run the loader preview and confirm the bundle still fits the budget and the new text ships.

## Verification

- `skill_loader.load_bundle` over the real foundation, hints from `language_hints`: a React change and a
  Ruby change both ship `review-rubric.md` and `rule-verification.md` (neither shipped before), with a
  domain file still inside 80,000 characters.
- The five checks appear in the bundle for every hint set, because they live in the always-shipped entry
  file: 78,931 characters for a React change, 78,746 for a Ruby one.
- `pytest -q` → 595 passed, including three new loader tests: a tie prefers the smaller file, the contract
  ships before a larger domain file, and the shipped library still carries the new sections.
- Known limit, unchanged by this phase: `references/frontend-review.md` is 39 kB and cannot fit an 80 kB
  budget beside the contract. Raising `SKILLS_MAX_CHARS` or splitting that file is the operator's call.
