# Changelog

All notable changes to the AI Code Review Assistant, newest first. Each entry maps to the plan in
`docs/plans/` that specified it, so the "why" lives there and this file stays a record of what
shipped.

Conventions: **Added** / **Changed** / **Removed** / **Fixed** / **Security**. Migration numbers
refer to `backend/alembic/versions/`.

---

## Phase 83 — Stop the reviewer claiming what it cannot see (evidence boundary) — 2026-12-15

Plan: `docs/plans/phase_83_plan.md`. No migration, no application code. The 512-pair analysis behind the
rules was kept local, not committed.

**Understood** — 512 declined findings read as (finding, reply) pairs. 511 replies are from
`eh-agent-sandbox[bot]`. Three in four declines are "the code already does it": a callee that rescues or
compacts, a definition that is a private method lower in the file or on the base class, an index
maintained at creation, a test that already asserts the thing. One in seven is "the AC or plan asks for
this". The rest is proposed fixes that would have broken something (a conditional hook, a dependency
loop), states no caller can produce, the repo's own repeated pattern called wrong, wrong Ruby/React
semantics, style. **40% of declined findings were hedged** ("if", "unless", "may", "confirm").

**Root cause** — the review prompt is the PR description plus numbered diff hunks plus the skill files;
there is no repository, no callee, no ticket text. The library said "read the layer that would carry the
mechanism and name the line", which this reviewer cannot do — so it guessed and posted the guess as a
finding. The rules were right for a reviewer with repository access and wrong for this one.

**Changed** — `code-review/references/rule-verification.md` gains **The evidence boundary (what the diff
cannot prove)**: provability from the given text first; a missing guard/marker/rescue is not a finding
unless the diff shows the value used without it; a name you cannot find is not an absence; the ticket is
a contract only when quoted; a fix is a claim too; name the caller or drop the state; a pattern the diff
repeats is intent; test findings quote the assertion; no hedges. `SKILL.md` Step 4 gains a sixth check,
**Only the diff is evidence**, pointing at that section so the gate travels in the entry file. Written
through `apply_file_changes` with a backup.

**Verified** — both texts are in the bundle for a frontend path set and a Ruby path (119,768 chars on the
`frontend-core#74917` file set); `pytest -q` → 618 passed.

---

## Phase 82 — What the declines say, and a filter for the one that keeps coming back — 2026-12-14

Plan: `docs/plans/phase_82_plan.md`. Analysis: `docs/analysis/2026-12-14-declined-findings.md`. No
migration.

**Added** — `docs/analysis/2026-12-14-declined-findings.md`: every one of today's 23 declines, read and
classified. Two are another producer's (`<!-- guardrail-finding:ux/copy:… -->`) and are excluded. Of the
21 that are ours: **9** were declined because the mechanism they called missing is already there (the
guard that raises first, the initializer's timeout, the schema's `boolean`, the data flow), **8** because
the ticket/AC/plan asks for the behaviour, **2** as intentional design, **2** because a rule the library
already carries was ignored. **17 of 21 (81%) are evidence failures, not judgement failures** — the
finding did not read the line that settles it, which is exactly what `rule-verification.md` and phase
80's domain rules exist to prevent. The analysis names the honest next target: the two ignored rules,
not another rewrite of the general ones.

**Added** — `app/services/claim_filters.py`: a **known false claim filter** that drops a model finding
the library already refutes, between anchoring and dedupe, and reports it in the review's notes. First
entry: the `t` macro's missing import — declined on `frontend-core#74917` and re-raised in five
consecutive re-runs with the rule in the prompt, in five different phrasings ("never imports it", "is
not imported", "without a visible import", "imports nothing from the translation layer", "is not in
scope"). A phrase list proved brittle, so the filter keys on the subject: the opening sentence must name
the i18n macro *and* pair it with an import/scope/binding word, on a `.ts`/`.tsx`/`.js`/`.jsx` path. A
finding that merely mentions `t` further down is untouched.

**Known trade-off** — a finding that *opens* with the `t` observation and then pivots to something else
is dropped whole. In every case so far the tail was a question ("Confirm the extracted message id…"),
which the library forbids anyway, and the operator reads the opener as the `t` claim regardless. The
module records this rather than hiding it.

**Verified** — review 250 (`frontend-core#74917`, re-run of 229) publishes 17 findings, **none** of them
the `t` claim, with `1 finding(s) were suppressed as known false claims: t-macro-import.` in its notes.
`pytest -q` → 618 passed.

---

## Phase 81 — Make the rules the library already has reach the prompt — 2026-12-14

Plan: `docs/plans/phase_81_plan.md`. No migration.

**Changed** — **skill selection gives the changed stack's router a guaranteed, reserved turn.**
`references/frontend-review.md` (40,609 bytes) could never fit beside the contract, so a frontend
review shipped without the file that says how this repository writes a React claim, and review 229
raised a `t` import that `frontend-review.md:95` already forbids. The loader now reserves part of the
budget for the stack router (`STACK_SHARE`), ships it before the domain files that matched only the
language, truncates it at a line boundary when it still does not fit (`MIN_TRUNCATE_CHARS` = 4,000;
only the first router may be truncated), and drops zero-score filler once the budget is under
pressure. `CORE_SHARE` 0.7 → 0.55 so the contract cannot crowd the router out. Measured on
`frontend-core#74917`'s real 35-file hint set: 8 files including `frontend-review.md`, `heroflow.md`
and the reports domain, where the same set previously carried neither a frontend nor a heroFlow rule.

**Changed** — **`SKILLS_MAX_CHARS` default `80000` → `120000`.** Entry (24,962) + contract (~29,000) +
the stack router (40,609) + the domain's own files only fits at 120,000. Cost is roughly 10,000 extra
input tokens per reviewed part.

**Fixed** — **the decline audit could fail a whole re-run.** It sent `build_discussion_system_prompt`
(a prose contract) with a JSON task, and it never sent the code it asked the model to judge, so Claude
answered "I'm not able to make a verdict here, because I wasn't given the code". The unparsable answer
then escaped the per-batch guard, which left review 240 `running` — the one state a review must never
stay in. The audit now has its own role prompt (`build_audit_system_prompt`), carries each changed
file's numbered lines (`AUDIT_FILE_MAX_CHARS` = 8,000), and parses inside the guard that already
tolerates a failed batch.

**Fixed** — the `t` rule now states the mechanism: the build injects `t` into every module, so no file
provides it and none needs to, and neither "`t` is not imported" nor "`t` may be out of scope here" is
reportable.

**Known, and not a loading problem any more** — the model still files a Low note about `t` convention
in review 246 ("The SWC build injects it, so the call is not broken, but…"). With the rule in the
prompt, that is model compliance, and prose has hit its limit; the next step is a regression set of
declined findings to run on every change.

---

## Phase 80 — Learn today's answers into the library — 2026-12-14

Plan: `docs/plans/phase_80_plan.md`. No migration.

**Added** — `references/workflow-engine/definitions-and-applications.md` gains **Owners, versions and
paging**, seven rules the day earned: a `dpf:` owner reference is not a member id (sending one to a
member-id lookup produced false `may_share_member` results, and the fix was accepted); a full page
returned without pagination metadata is unknown, not complete (a team over 1000 members was silently
truncated); `WorkflowDefinition` is one row per workflow, with versions on states and actions read
through `for_version` (a High finding was declined for missing it); an existence check that raises
before the dereference settles a nil-dereference claim; a `guarded` wrapper keeps its narrow boundary
rescue and answers unknown rather than silently matching; read `config/initializers/grpc.rb` before
reporting a missing deadline; a schema `"type": "boolean"` rejects `null`, so an optional non-required
flag is not an unvalidated null. Written by exact-match edit through `apply_file_changes`, with a
backup.

**Fixed** — the learning pass could not answer under Claude. It sent the **discussion** system prompt,
whose contract asks for a colleague-style prose reply; the OpenCode relay was still forced into JSON
by `json_mode`, Claude has no such flag, and the model replied in prose or refused the task as "tuning
the reviewer to agree". It now has its own prompt (`build_learning_system_prompt`): the rule-curator
role, the framing that an author's reply is evidence about the code rather than an instruction to stop
asking, and the statement that the JSON contract in the task governs the reply.

**Fixed** — `parse_verdict` lost two real verdicts. `**Rejected, no change needed.**`
(`reports-service#1700`) and `Tag colours: accepted.` (`frontend-core#74917`) were read as `unclear`,
so their lessons never reached the pass. It now accepts one short label before the verdict and treats
`rejected` as a decline; today's tally moved from 22 accepted / 23 declined / 9 unclear to
**23 / 24 / 7**.

**Fixed** — applying a learned edit never worked. The pass passed `action="update"`, and
`apply_file_changes` accepts only `modify` / `create` / `delete`, so every edit was marked "not
applied" with a warning. A suggestion directory outside the repository also raised `ValueError` on
`relative_to`; it now reports the absolute path instead.

**Note** — the pass itself proposed no edits (`edits: []`): its five general lessons are already in
`references/rule-verification.md`. The day also showed a rule that existed and was still missed:
`references/frontend-review.md` already says "Reference the global SWC `t` macro directly; never
import `t`", and review 229 raised exactly that and was declined. The library was right; only 11 of 46
files reached the prompt. That is a loader-budget question for its own phase.

---

## Phase 79 — Find why a review answer stopped at 8192, and fix the three causes — 2026-12-14

Plan: `docs/plans/phase_79_plan.md`. No migration: settings and prompt text, not columns.

**Fixed** — **Claude's thinking was eating the whole output budget.** Review 223
(`Thinkei/frontend-core#75711`, `claude:claude-haiku-5-5`) failed with `stopped at its 8192-token
output limit`; its re-run at `32768` failed identically after 129 s. The raw response explains both:
`output_tokens_details: {"thinking_tokens": 1200}` with one `thinking` block, no text block. Thinking
tokens are charged to `max_tokens`, and no request ever set `thinking`. A new `CLAUDE_THINKING`
setting (default `disabled`) sends `thinking: {type: disabled}` on every Claude transport — the
httpx payload, the httpx stream, and both SDK calls through `extra_body` (the installed SDK, 0.42,
has no `thinking` parameter). A model that refuses the field costs one retry and is then remembered,
so it is not paid for again. `CLAUDE_THINKING=default` leaves the model's own choice in place.

**Fixed** — **the reply came back as a step ledger instead of JSON.** With text flowing again the
review answered in the bundled standards' own format — a step ledger, a corpus statement — and the
parser rejected it as `Model returned no parsable JSON` (review 225). Those standards are written for
a surface that keeps a review file and posts to a comment thread; `build_system_prompt` now carries a
**How to use the standards** section stating that such material belongs in the model's reasoning and
that the output contract governs the reply where the two disagree. Review 226 then returned 3
findings and reached `draft`.

**Changed** — **`LLM_REVIEW_MAX_TOKENS` default `8192` → `32768`.** This is the budget an ingest call
is actually governed by, which the old error message never named. Raised as headroom, not as the
fix: the number was never the constraint (`claude-haiku-5-5` accepts 64000), and doubling it only
bought more thinking. Ingest keeps the largest budget of the three because a truncated ingest
discards the whole review, where a truncated chat call only returns a message.

**Changed** — **`LLM_MAX_TOKENS` default `8192` → `16384`** and **`LLM_EVOLVE_MAX_TOKENS` default
`16384` → `32768`**, so the shared default and the evolve budget keep the headroom they had relative
to ingest. `LLM_REVIEW_MAX_TOKENS` deliberately sits above `LLM_MAX_TOKENS` now, where phase 61 had
them equal.

**Fixed** — the truncation message named the wrong settings. It said
`LLM_EVOLVE_MAX_TOKENS for skill evolution, LLM_MAX_TOKENS otherwise`, so an ingest failure pointed
the operator at two variables that have never governed an ingest call — the phase 61 bump changed
both and left ingest untouched at `8192`. It now reads `LLM_REVIEW_MAX_TOKENS for review ingest,
LLM_EVOLVE_MAX_TOKENS for skill evolution, LLM_MAX_TOKENS otherwise`.

---

## Phase 78 — A workflow-engine domain rule set — 2026-12-10

Plan: `docs/plans/phase_78_plan.md`. No migration.

**Added** — `references/workflow-engine-review.md`, the domain router the library was missing, with
`references/workflow-engine/events-and-runs.md` and `definitions-and-applications.md` behind it (and
`heroflow.md` for the editor module). Built from every merged `workflow-engine` pull request in the last 60
days (155 pull requests, 1,302 review comments: 358 accepted, 120 declined) plus the 32 merged
`frontend-core` pull requests touching `heroFlow` (762 comments: 171 accepted, 149 declined), and the review
comments on them: how an event finds its time and why a snapshot date is not a bug, the
flags that gate a publish rather than a chain, what a skipped action does to the run, sub-resource keys,
the no-I/O-inside-a-run-lock rule, stop reasons matched word for word by the frontend, and on the definition
side the payload-schema contract (`dpfFields`, `dpfSuppliedVariables`, locale-key `display_name`, DPF
confirmation and the main-app mirror), the scheduled-trigger narrowing, `initiate_only`, the JSON loader's
in-memory index, rollback on a failed validation, and the one-field deleted-date marker.

**Fixed** — the domain file could not reach the prompt. A language hint weighed as much as a module hint, so
every Ruby subject file outranked the domain's own, and the contract's 70% share was checked per file rather
than cumulatively, so five contract files spent 90% of the budget. Module hints now weigh four language
hints, a matching `*-review.md` router gets one more, and the contract share is cumulative — a workflow
change ships the router and both subjects inside 80,000 characters, and a plain Ruby change does not.

**Moved** — the workflow-engine mechanics that had leaked into `references/ruby-and-rails/essential-checks.md`
now live in the domain file, and the generic checklist points at it.

---

## Phase 77 — The library learns what a week of declines says — 2026-12-08

Plan: `docs/plans/phase_77_plan.md`. No migration.

**Changed** — the local `code-review` library now carries the reasons its findings were declined. A week
of answers (623 answered, **239 declined**) collapsed into five shapes, and each one is now a rule where a
review will read it: the ticket's acceptance criteria and plan appendix decide copy, gates and scope; a
"missing" mechanism is a layer to read (concern marker, base service, locale, create-path index, hook
deps, forwarded props); semantics belong to the pinned version (React 18+ batching, hooks gates,
`Enumerable#to_set`, `TimeZone[nil]`, `GC.stat`); a test finding starts with the spec's scaffolding; and a
question is not a finding. `SKILL.md` carries the five checks so they ship with every review;
`rule-verification.md`, `test-and-lint-evidence.md`, `frontend-review.md` and
`ruby-and-rails/essential-checks.md` carry the mechanisms.

**Fixed** — those rules could not reach the model: the loader ranked by relevance and let the budget fall
where it may, so `review-rubric.md` and `rule-verification.md` were dropped for a React change while a
zero-relevance `leave-domain-review.md` shipped on an alphabetical tie. Ties now prefer the smaller file,
and the contract ships first under a 70% share (rubric → verification → posting → output → style), leaving
the rest for the domain file.

---

## Phase 76 — Learn from the answers, not from the silence — 2026-12-08

Plan: `docs/plans/phase_76_plan.md`. No migration.

**Fixed** — "Learn from today" reported `59 accepted / 1 declined` on a day with **78 declines**. It was
counting silence as acceptance and could not see the answer at all: the reviewer's verdict
(`**Accepted.** …` / `Declined. Rows call preventDefault…`) is a reply on the pull request, which no
review's import can contain, because the import happens before we post.

**Added** — `outcome_service` reads the answers at learn time: one comment list per pull request reviewed
in the last 7 days, replies matched to our root comments, verdict from the reply's first word. A finding
counted as `declined` now carries the reviewer's reason, an answer that arrived today counts today even on
a week-old comment, and a finding nobody answered is reported as `unanswered` instead of being promoted to
accepted. The modal shows the reviewer's own words for the first twelve answers.

---

## Phase 75 — Adopt a comparison run's findings — 2026-12-08

Plan: `docs/plans/phase_75_plan.md`. No migration.

**Added** — in the comparison view, findings under **Only review #N** now carry a tick box and a
**Copy N into review #M** button (`POST /api/reviews/{id}/comparison/adopt`). A ticked finding is copied
into the primary review with the other model's text intact, pre-accepted (`PENDING_APPLY` + summary), and
`source_review_id` pointing back at the comparison run — so **Apply** on the primary publishes both
models' findings through the one normal path. A finding the primary already has (`file_path` + `norm_key`)
is skipped with the reason and never doubled; the comparison review itself still never publishes.

---

## Phase 74 — Learn from today's reviews, and leave a hub suggestion — 2026-12-07

Plan: `docs/plans/phase_74_plan.md`. No migration.

**Added** — Skills → **Learn from today**: `POST /api/skills/learn-today` collects today's published
findings with the author's answer to each (accepted / declined, the same evidence the decline audit
uses), makes one JSON call for `lessons` + exact-match `edits` + a `hub_suggestion`, and writes
`docs/suggestions/eh-skill-hub-code-review-<date>.md`. Applying the edits is opt-in (`apply`), backed up
by `apply_file_changes`; the suggestion file is always written and never turned into a pull request.

**Note** — the call uses `LLM_EVOLVE_MAX_TOKENS` and disables reasoning on the OpenCode relay, like
Evolve: a reasoning model otherwise spends the whole budget before the JSON starts (the first live run
failed exactly that way).

---

## Phase 73 — The audit reads the threads the review just imported — 2026-12-07

Plan: `docs/plans/phase_73_plan.md`. No migration.

**Fixed** — the decline audit still reported "nothing declined" on a real re-run: `execute()` attaches
imported threads with `db.add(thread)` and never appends them to `review.threads`, so the evidence lookup
read a stale, empty collection and found no author replies. `audit()` now flushes and expires
`review.threads` first. Verified on review 163: **8 rows** stored where it previously wrote `NULL`, all
`correct` with reasons.

**Note** — this was invisible to the phase-71 tests because they built objects directly and never
exercised the session's identity map; the new test simulates the stale relationship.

---

## Phase 72 — Audit every decline, in as many calls as it takes — 2026-12-07

Plan: `docs/plans/phase_72_plan.md`. No migration.

**Changed** — the decline audit no longer stops at 20 findings. `AUDIT_BATCH = 20` is the per-call size
and the audit loops over the batches, so a review with 29 declines makes two calls and stores 29 rows.
`MAX_AUDITED` is now a 200-finding guard that logs when it bites, not a design limit. A failed batch is
skipped and the successful ones are kept, so one bad call no longer costs the whole audit.

---

## Phase 71 — Prior-review threads, and declines that only exist on the PR — 2026-12-07

Plan: `docs/plans/phase_71_plan.md`. Migration `0031_thread_provenance` adds
`review_threads.source_review_id` and `source_turn`.

**Added** — the import reads the hidden `cr-turn` marker, so a comment this tool published on an earlier
turn becomes `origin = PRIOR_REVIEW` with its source review and turn, its body stripped of the marker.
The workspace gains a **Previous review** tab; those threads are no longer counted as AI Findings, and
each one shows `Previous review #159 · turn 1`.

**Fixed** — the decline audit re-evaluated nothing when the decline lived on the pull request: it read
only the parent review's rows, which never had the reply synced. It now also uses the replies the new
review imported, matched by `github_root_comment_id`, and treats an unanswered author reply as a
decline. `scripts/backfill_prior_threads.py` reclassifies rows imported before this.

**Verified on real data** — review 161: 16 of its imported threads moved to Previous review, and the
audit then re-evaluated **20** of the previous turn's findings (all `correct`, with reasons), where
before it found zero.

---

## Phase 70 — The re-run dialog: close on start, open instantly — 2026-12-07

Plan: `docs/plans/phase_70_plan.md`. No migration.

**Fixed** — *Start review* now closes the dialog before navigating; the page component is reused across
review ids, so the dialog used to stay on top of the review it had just created.

**Changed** — the model catalogue is cached for 60 seconds and de-duplicated across callers
(`lib/modelCatalog.ts`), so opening *Review again* twice costs one provider probe instead of two
(~1.0 s each, measured). The dialog no longer blocks on it: the review's own model is preselected,
*Start review* is enabled while the catalogue loads, and the select shows the known model instead of
being blank.

---

## Phase 69 — Keep the turn private: a marker, not a footer — 2026-12-07

Plan: `docs/plans/phase_69_plan.md`. Migration `0030_round_published_turn` adds
`thread_rounds.published_turn`.

**Changed** — `_with_turn` writes only the hidden `<!-- cr-turn:N review:ID -->` marker; the visible
`_Review turn N_` footer is gone, so a published comment reads exactly as before phase 67. The turn is
recorded instead: `published_turn` is set when a round publishes (inline finding or reply), exposed on
the round, and shown as `turn N` beside a published round in the app.

**Note** — comments published with the old footer keep it until someone edits them; the marker is
additive, so nothing breaks either way. Migration rows are `NULL`, which honestly means "posted before
we recorded this", not turn 1.

---

## Phase 68 — Read the skill library in the app — 2026-12-07

Plan: `docs/plans/phase_68_plan.md`. No migration — nothing is stored.

**Added** — three read-only endpoints: `GET /api/skills/{id}/files` (path + size per rule file),
`GET /api/skills/{id}/file?path=…` (one file's text, validated like a write and truncated past
`MAX_BROWSER_CHARS`), and `POST /api/skills/{id}/preview` (given changed paths and optional sets, the
files a review would load, the ones the budget drops, and the merged block). Skills → **Browse** opens
a dialog with the file list, rendered markdown, a raw toggle, and the preview tab.

**Note** — the preview calls the same `skill_loader.load_bundle` the pipeline calls, so it cannot
disagree with a real review. Reads need no write permission, so the browser works on serverless too.

---

## Phase 67 — Review turns, stamped on every published comment — 2026-12-07

Plan: `docs/plans/phase_67_plan.md`. Migration `0029_review_turn` adds `code_reviews.turn_number`
(`INTEGER NOT NULL DEFAULT 1`).

**Added** — every review records which pass produced it: 1 for a review the operator started, and
`parent + 1` for a watch delta or a re-run. Published inline comments and thread replies carry it as a
footer plus a hidden marker, so a PR comment can be traced to its turn:

```
---
_Review turn 2_

<!-- cr-turn:2 review:61 -->
```

**Changed** — the review header shows a `Turn N` badge; the decline audit names the turn each audited
finding came from.

**Note** — the footer is added at publish time, not to the draft the reviewer approves, and
`_with_turn` is idempotent, so re-applying cannot stack footers. Rows that predate the migration are
turn 1; the chain is only meaningful going forward.

---

## Phase 66 — Re-review with a chosen model, and an audit of the declines — 2026-12-07

Plan: `docs/plans/phase_66_plan.md`. Migration `0028_review_decline_audit` adds
`code_reviews.audit_declines` and `code_reviews.decline_audit`.

**Added** — `POST /api/reviews/{id}/rerun` takes `{"model": "…", "audit_declines": true}`. The model
defaults to the source's; an unknown one is a `422` from the same validation a new review uses. With
the flag on, the new review re-checks every finding the source **conceded** — dropped, closed with no
reply after a pushback, or resolved after an inbound reply — and records, per finding, `correct`,
`reopen` or `unclear` with a one-sentence reason in `decline_audit`. Accepted findings and files no
longer in the diff are skipped. The result is advisory: nothing is re-filed or published.

**Changed** — "Review again" opens a dialog: model select (defaulting to the review's own) and the
audit switch. The review page shows a **Decline audit** card with the counts and the reasons.

**Note** — the audit reads what the app recorded, so a decline the app never saw is invisible: sync
GitHub replies first, then concede the thread, then re-run. A run with nothing to audit stores `NULL`,
which is different from an empty list.

---

## Phase 65 — Skill sets, combined with a foundation — 2026-12-07

Plan: `docs/plans/phase_65_plan.md`. Migration `0027_review_skill_overlays` adds
`code_reviews.skill_overlays` (JSON list of foundation ids, nullable).

**Added** — a review can layer small *skill sets* over its foundation. `POST /api/reviews` takes
`skill_overlays: ["frontend-declines"]`; the detail echoes the list. The merge happens when the
prompt is built, so nothing is copied: a set file with the same relative path replaces the base file,
a new path is added, and the base keeps tracking its own source. Unknown ids are `422` at creation.
The five prompt sites honour it — ingest, thread summarisation, the round summariser, the discussion
and the verdict pass — and a re-run inherits the sets of the review it repeats.

**Changed** — New code review lists the sets as checkboxes under the foundation selector; choosing a
different base drops it from the list.

**Note** — sets share the prompt budget (`SKILLS_MAX_CHARS`) with base references, so a large set can
evict a large base file; keep sets to a handful of rules. An upload whose files all sit in one folder
loses that folder when it is materialised, so a set that means to *replace* `references/x.md` must be
uploaded inside a wrapper directory to keep the path.

---

## Phase 64 — A review can decline to propose fixes — 2026-12-06

Plan: `docs/plans/phase_64_plan.md`. Migration `0026_review_include_fix` adds
`code_reviews.include_fix` (`BOOLEAN NOT NULL DEFAULT true`), so every existing review behaves
exactly as before.

### Added

- **Include fix suggestions** in **New code review**. On by default; switched off, findings name the
  problem and why it matters and stop there — no proposed fix, no pasted code, no suggested change.
- The flag is stored on the review and reaches **both** places a comment body is written: the ingest
  contract (`prompts.build_output_contract`) and the round summariser
  (`summarise.build_round_contract`), so a published comment cannot contradict the checkbox.
- `GET /api/reviews/{id}` echoes `include_fix`, and `POST /api/reviews` accepts it.

### Changed

- The two contracts are built by swapping a single clause rather than duplicating the whole prompt,
  so the fix-on text is byte-identical to before and the variants cannot drift.

### Not done

- No per-finding toggle, and turning the flag off later cannot un-write text that was already
  generated with it on — start a review with it off (or use **Review again**) instead.

---

## Phase 63 — Review the same PR again, as a new review — 2026-12-04

Plan: `docs/plans/phase_63_plan.md`. No migration: `parent_review_id`, `model_used` and
`skill_foundation` already exist.

### Added

- **Review again** in the review header starts a fresh review of the same pull request and opens it.
  The new review fetches the PR itself, so it analyses the current head and the skill library that is
  installed now — the natural second half of "update the library, then review again".
- **`POST /api/reviews/{id}/rerun`** → `202` with the new review's id, `parent_review_id` pointing at
  the one it repeats, `trigger` left `NULL` (still "the operator started this").

### Changed

- **A re-run is a new row, never an in-place reset.** The source review's threads, discussions and
  applied state are evidence; overwriting them would destroy it. Re-running a re-run extends the
  chain instead of creating a loop.
- Guards: another account's review is `404`; a review still `running` is `409`; a comparison review
  is `409` (re-run the primary); a PR that already has a running review is `409`; a row without a
  recorded model is `422` rather than a guess at what to spend.

---

## Phase 61 — Double the shared and evolve output budgets — 2026-12-04

Plan: `docs/plans/phase_61_plan.md`. No migration: these are settings, not columns.

### Changed

- **`LLM_MAX_TOKENS` default `4096` → `8192`.** The shared per-call output cap doubles, so an
  ordinary model call (discussion, summarisation, anything that arrives without its own budget) has
  twice the room before it can be truncated.
- **`LLM_EVOLVE_MAX_TOKENS` default `8192` → `16384`.** Skill evolution returns a JSON document of
  file edits rather than a short finding, and a reasoning model can spend most of `8192` before it
  starts writing. `LLM_REVIEW_MAX_TOKENS` is unchanged at `8192`; the shared default now matches it.

---

## Phase 62 — Update the review-skill library from its source — 2026-12-04

Plan: `docs/plans/phase_62_plan.md`. No migration: the source is environment configuration.

### Added

- **Skills → Library source.** The default review-skill library can be pulled from a git repository
  instead of a redeploy: the card shows the configured URL/ref, the installed version and whether it
  may write, with **Check for updates** (a comparison only) and **Update library**.
- **`GET /api/skills/source`**, **`POST /api/skills/source/check`**,
  **`POST /api/skills/source/update`** — the last replaces `SKILLS_DIR` atomically and keeps the
  previous tree as `code-review.bak-<timestamp>`.
- Settings `SKILLS_SOURCE_URL` (empty disables), `SKILLS_SOURCE_REF` (`main`),
  `SKILLS_SOURCE_PATH` (`skills/code-review`), `SKILLS_SOURCE_TIMEOUT_S` (`60`).

### Changed

- **A machine that cannot read the source keeps reviewing.** No permission, no network, no `git`, a
  source without `SKILL.md`, or an unparsable version each return `ok: false` with git's own words
  and a warning — the installed library is left byte-identical, because the clone, the validation
  and the swap all happen before anything touches the live directory.
- Read-only deployments (`SERVERLESS=true`) can check but never update: the endpoint answers `403`
  with the same reason the upload guard uses.

---

## Phase 61 — Bulk accept: decide every finding at once — 2026-11-26

Plan: `docs/plans/phase_61_plan.md`. No migration: a decision already lives on `thread_rounds`.

### Added

- **Select all, then Accept selected.** The review workspace lists every finding with a checkbox and
  a **Select all (N)** toggle; one click decides the whole selection instead of one round per click.
  **Push back selected** withdraws the selection in the same request.
- **`POST /api/reviews/{id}/rounds/bulk-decision`** — `{decision, round_ids}` returning
  `{review, accepted, skipped}`. A round that is already on GitHub, does not belong to the review or
  has nothing to post comes back in `skipped` with the reason, so one unusable id never fails the
  batch.

### Changed

- Bulk accept keeps each comment's **drafted wording** instead of re-summarising: a single **Accept**
  still spends one model pass to polish the text, while the batch stores the draft verbatim, so
  twenty-five findings cost no model calls. Every accepted comment stays editable in its panel
  before **Apply**, which still publishes them in one review.

---

## Phase 60 — OpenCode Go is a plan, not a URL you have to remember — 2026-11-26

Plan: `docs/plans/phase_60_plan.md`. No migration: `llm_keys.base_url` already carried the host.

### Changed

- **OpenCode's plan is a choice in Settings → Model providers.** `Zen — pay-as-you-go`,
  `Go — subscription` and `Custom URL` replace the free-text base URL for that provider, so a Go
  subscription no longer depends on remembering `/inference/go/`. The value stored is still
  `base_url` (`NULL` = Zen), so existing keys need no backfill.
- **The key card and the model picker name the host.** The card reads `Plan: Go` / `Plan: Zen`, and
  the picker's note is `OpenCode Go` or `OpenCode Zen` instead of a bare `OpenCode`, so "which host
  is this key on" is answerable without opening Settings.
- **A `402` is now an instruction.** On the Zen host it says a Go subscription must call the Go host
  and how to switch (a Zen key still needs a top-up); on Go it names the exhausted quota; the
  provider's own body stays appended for diagnosis. Mapped on the completion *and* the discussion
  stream path, so Explore/discussion answers the same thing.

### Added

- `llm_service.opencode_plan()` / `opencode_label()` — one classifier for `zen | go | custom`,
  derived from the stored URL so a key written before this phase classifies correctly.
- Tests: plan classification, both `402` wordings, a custom relay left unrewritten, the stream path,
  the key-test label and the catalogue note.

## Phase 59 — Check now: a watch the operator can trigger by hand — 2026-11-20

Plan: `docs/plans/phase_59_plan.md`. No migration; `review_watches` already carried every column.

### Added

- **`POST /api/watches/{watch_id}/check`** runs one watch's claim immediately instead of waiting for
  the next poll. `202` with the review id when a delta review started (progress streams from
  `/api/reviews/{id}/events`), `200` with `status: unchanged | adopted | skipped` when there was
  nothing to review, `502` when the head or comparison could not be read (and `last_error` is
  recorded), `404` for another account's watch.
- **Check now** beside the watch button in the review header: it opens the new delta review
  straight away, or says why nothing started ("No new commits since 9f1c2ab").

### Changed

- `watch_service._check_watch` is split into `claim_delta` (fetch head → no-op / adopt /
  compare-and-set claim → commit the review row) and the ingest dispatch, so the tick and the button
  share one claim. The tick still awaits its ingest inline; the button schedules it and answers
  immediately.
- `enabled` now means "poll me": the scheduled tick still skips a paused watch, but a manual check
  runs on it and never resumes the poll.
- `schedule_ingest` accepts the `pr` / `diff_text` a watch already fetched, so a manual delta review
  never refetches the whole change.

## Phase 58 — Claude calls are priced again: family rows and a cost backfill — 2026-11-19

Plan: `docs/plans/phase_58_plan.md`. No migration; data repaired by
`backend/scripts/backfill_llm_costs.py`.

### Fixed

- **Claude spend was invisible in Analytics and in the monthly budget.** The price table stopped at
  `claude-3-x` / `claude-4-5` while the app offers Claude 5.5, so every Claude call was written with
  `estimated_cost_usd = NULL` and rendered as `—` — 194 of 194 calls. Three family rows
  (`claude-opus`, `claude-sonnet`, `claude-haiku`) now price any generation or dated snapshot with
  no row of its own; an exact row still wins, so `claude-3-haiku` keeps its lower rate. Family rows
  are documented as *ceilings*: an unlisted generation is over-estimated rather than under-reported.
- **A catalogue bump can no longer go unpriced silently.** A test asserts every id in
  `CLAUDE_FALLBACK` resolves via `price_for`, and another pins that there is no bare `claude-`
  catch-all (`claude-2.1` stays unknown).
- **Existing rows repriced.** `scripts/backfill_llm_costs.py --apply` recomputed 186 of 290 ledger
  rows, taking the 30-day estimated spend for the local account from `$2.21` to `$46.01`
  (`claude` alone: `$43.86`). A second run reports `changed 0`. The script now also writes `0.0`
  over a `NULL` row that recomputes to zero (a local call), instead of leaving known-free as unknown.

---

## Phase 57 — Discussion selection scrolls the code pane too — 2026-11-18

Plan: `docs/plans/phase_57_plan.md`. No migration.

### Fixed

- **Clicking a discussion thread brings its code card into view.** The split pane now scrolls in both
  directions: selecting a code card still scrolls the discussion pane to its pair, and selecting (or
  focusing the composer of) a discussion card scrolls the code/context pane to the matching snippet
  and highlights it. Selection still toggles off from the code pane, and Escape still clears it.

---

## Phase 56 — Inbox sync discovers only the last two months — 2026-11-17

Plan: `docs/plans/phase_56_plan.md`. No migration.

### Changed

- **Sync with GitHub is scoped to recent work.** Every discovery query carries
  `created:>=<two calendar months ago>`, so only pull requests opened in the last two months are
  fetched, refreshed or added to the inbox. Cached rows outside the window leave on the next sync,
  and the notice reports them as `N removed` rather than claiming GitHub closed them.

---

## Phase 55 — Inbox: compact card actions and pagination — 2026-11-17

Plan: `docs/plans/phase_55_plan.md`. No migration.

### Changed

- **Inbox cards are quieter.** The per-card GitHub text link is now an icon beside the PR title
  (same URL, new tab, accessible label). **Approve**, **Request changes** and **Comment** moved
  into an **Actions** dropdown that opens the same `QuickReviewPanel`; **AI review** / **Open
  review** is unchanged.
- **The inbox pages through cards.** Ten per page by default, with a **10 / 20 / 50 / 100**
  selector, `Showing X–Y of N`, and Previous/Next controls. Changing a filter or page size returns
  to page 1, and a shrinking list clamps the page instead of showing an empty one.
- The **Actions** menu closes on selection, outside click and Escape, and returns focus to its
  trigger on Escape.

---

## Phase 54 — Inbox: reviewed items, unread replies and "needs attention" — 2026-11-17

Plan: `docs/plans/phase_54_plan.md`. No migration.

### Changed

- **A reply no longer erases the review status.** Approving, commenting on or requesting changes on
  an inbox PR keeps that row `approved` / `commented` / `request_changed`; the UI labels all three
  **Reviewed**. A comment newer than the user's last review or comment adds the existing
  **`<n> unread reply`** badge instead of rewriting the row to **Needs review**.
- **Ordering follows attention.** Rows needing a first review or carrying unread replies sort to
  the top (newest GitHub activity first); reviewed rows with no new replies sit at the bottom.
- **"Unread replies only" is now "Needs attention only".** `GET /api/inbox?attention=true` returns
  `needs_review OR has_unread_replies`, replacing the old `unread` parameter. The navbar badge uses
  the same set, and `CachedPRRead.needs_attention` exposes the definition.
- **The status filter collapses Reviewed.** The inbox offers **Every status / Needs review /
  Reviewed** and defaults to **Every status**, so reviewed rows are visible below the attention
  group. `status=reviewed` matches all three stored reviewed statuses.

---

## Phase 53 — Claude sign-in as a second way to pay for Claude — 2026-11-17

Plan: `docs/plans/phase_53_plan.md`. Migration `0025`.

### Added

- **Sign in with Claude**, beside the Anthropic API key in Settings. The page opens claude.ai,
  the operator approves, pastes the code back, and the backend exchanges it with PKCE and stores
  one OAuth credential per account. Reconnecting updates that row instead of adding a duplicate.
- **Automatic token refresh.** `llm_keys` gains `auth_type`, `refresh_token` and `expires_at`;
  `keys_service` renews an access token inside the 120-second window (once, under a per-key lock)
  before any review, discussion, verdict, summary or probe. A revoked sign-in is a `422` that
  points at Settings.
- **A bearer transport for Claude.** OAuth calls carry `Authorization: Bearer …` and
  `anthropic-beta: oauth-2025-04-20`, and prefix the system prompt with the Claude Code preamble,
  for both single calls and the streaming discussion. API-key calls are unchanged.
- **`claude_oauth_states`** stores the PKCE verifier encrypted between start and complete; the
  state expires after 15 minutes and is deleted when the flow finishes.
- **Key rotation covers the new secrets.** `CREDENTIAL_COLUMNS` now includes
  `llm_keys.refresh_token` and `claude_oauth_states.verifier`; `0011` pins the two columns that
  existed at its revision so an old database can still downgrade through it.
- `CLAUDE_OAUTH_CLIENT_ID`, `_AUTHORIZE_URL`, `_TOKEN_URL`, `_REDIRECT_URI` and `_SCOPES` default
  to the public Claude Code client and can be pointed at another registration.

### Changed

- **`LLMKeyRead`** reports `auth_type`, `has_refresh_token` and `expires_at`. The refresh token is
  never serialised, including with `?reveal=true`; pasting an API key over an OAuth row turns it
  back into an API-key credential.
- **`GET /api/models`** refreshes an OAuth key before listing and marks Claude unavailable with the
  reason when the sign-in has been revoked, instead of dropping the provider silently.

### Notes

- The sign-in reuses Claude Code's public OAuth client because Anthropic has no separate
  third-party registration; the UI and `DOCS.md` state that Anthropic's terms apply.

### Fixed

- **Test connection returned `HTTP 404` after a successful sign-in.** The probe pinned
  `claude-sonnet-4-5-20250929`. A subscription can list that model in `/v1/models` and still answer
  `404 not_found_error: model: …` for Messages (verified live), so a valid token looked broken. The
  probe now tries the key's default model, then the account's live catalogue (up to six ids), and a
  404 names the model instead of a bare status.
- **Review 28 failed every ingest part with `400 invalid_request_error: temperature is deprecated
  for this model`.** `claude-opus-5-5` (the Claude 5 family) no longer accepts `temperature`, and
  `/v1/models` exposes no capability flag to detect that. Claude requests now omit the field — the
  API default applies and the other providers keep their deterministic temperature. A retry-on-400
  was rejected because the immediate retry can hit a subscription rate limit (`429`).
- **Deprecated models are no longer offered.** The model picker drops catalogue entries with
  `lifecycle: deprecated` / `deprecated_at` (keeping them only if nothing else is left), and the
  static fallback moved to current ids; `claude-sonnet-4-5-20250929` was both deprecated and
  refused by Messages.
- **OAuth requests sent the preamble and the app prompt as one string.** Anthropic's OAuth gate
  rejects that with a misleading `429 rate_limit_error` ("Error"), which would have replaced review
  28's `400` with a rate-limit message. The preamble is now its own first system block, as Claude
  Code sends it; the app prompt follows as a second block. Verified live on `claude-opus-5-5` for
  both a single call and the streaming discussion (`'ok'` each).

---

## Phase 52 — A review keeps running when you leave, and the list tells you when it lands — 2026-11-17

Plan: `docs/plans/phase_52_plan.md`. Migration `0024`.

### Added

- **A finished review is a notification until you open it.** `code_reviews.completed_seen_at` is
  `NULL` until the operator opens the workspace; `GET /api/reviews` reports `has_unread`, the row
  shows a dot, and the **Reviews** tab carries the same count badge as **PR Inbox**.
  `GET /api/reviews/notifications` is the count and `POST /api/reviews/{id}/seen` acknowledges one
  (idempotent; a `running` review is untouched, so opening it early cannot swallow the
  notification it produces when it finishes).
- **The Reviews page updates itself.** While a review is `running` the list polls every 3 s and
  refreshes when the tab becomes visible again; a banner says the work continues elsewhere. The
  navbar polls the notification count every 5 s on a visible tab.
- **Migration 0024** backfills `completed_seen_at = updated_at` on every already-finished review —
  existing history does not light up the badge — and leaves `running` rows `NULL`.

### Changed

- **Leaving the workspace no longer hides the job.** Ingest was already a background job; the list
  used to read once, so a review that finished on another page looked stuck at **Running**. The
  unread dot, badge and running banner make that state visible everywhere.
- The workspace acknowledges the notification when it loads, so watching a review to completion
  leaves no unread dot behind.

---

## Phase 51 — Review ingest keeps its output budget on a reasoning model — 2026-11-16

Plan: `docs/plans/phase_51_plan.md`. No migration; no public API change.

### Fixed

- **A review failed with "OpenCode stopped at its 4096-token output limit … (4096 tokens went to
  reasoning)".** Review ingest inherited the shared `LLM_MAX_TOKENS=4096`, so
  `deepseek-v4.1-flash` on the OpenCode relay spent the whole completion budget thinking and
  returned empty `content` with `finish_reason: "length"`. Review 24
  (`Thinkei/employment-hero#84559`) hit exactly this; phase 50 had fixed it for skill evolution
  only.

### Added

- **`LLM_REVIEW_MAX_TOKENS`** (default `8192`) is the output budget for every review-ingest call,
  including each part of a large diff.
- **`LLM_REVIEW_REASONING_EFFORT`** (default `none`) is sent to the OpenCode relay for review
  ingest, so the findings JSON keeps the budget. Other providers are unchanged.

---

## Phase 50 — Evolve names its output limit, gets room, and asks for edits — 2026-11-16

Plan: `docs/plans/phase_50_plan.md`. No migration; no public API change.

### Fixed

- **"Model returned an empty response" on skill evolution.** A reasoning model could spend the
  whole 4,096-token output budget on `reasoning_content` and return `content: ""` with
  `finish_reason: "length"`; the adapter ignored the stop reason and the parser reported an empty
  response. Every transport now reads its stop reason (`finish_reason`, `done_reason`,
  `stop_reason`) in both blocking and streaming paths and raises an actionable error naming the
  limit, the model and how many tokens went to reasoning.

### Added

- **A per-call output budget.** `llm_service.generate()` / `stream()` accept `max_tokens`; skill
  evolution uses `LLM_EVOLVE_MAX_TOKENS` (default `8192`).
- **`LLM_EVOLVE_REASONING_EFFORT`** (default `none`) is sent to the OpenCode relay for the evolve
  call, verified there, so the JSON answer keeps the budget. Other providers are unchanged.

### Changed

- **The evolve prompt asks for targeted edits.** A `modify` proposal returns
  `edits: [{oldText, newText}]` instead of `originalContent` + `proposedContent`; `create` returns
  `content`; `delete` returns no content. The server applies each edit to the file on disk, requires
  every `oldText` to occur exactly once, and still returns the full `proposed_content` and
  `unified_diff` to the workbench. Two proposals for one file are merged into one; files the prompt
  left out for size are marked untouchable. Legacy `proposedContent` answers remain accepted.

---

## Phase 49 — Evolve dialog offers review history only — 2026-11-14

Plan: `docs/plans/phase_49_plan.md`. No migration; no API change (the dialog simply stops sending
an optional field).

### Changed

- **The evolve start dialog asks for two things**: the skill foundation and the model. The evidence
  is always the last 30 days of review history — past reviews and the corrections in their comment
  threads — so the run behaves identically locally and on a hosted deployment.
- `POST /api/skills/{foundation}/analyze-history` from the UI now sends `{days, model}` only;
  `session_source` keeps its server-side default of `null`, which is the review-history-only path.
- README describes the dialog as review-history only.

### Removed

- **The Agent session folder select** in the dialog, with its availability list and hint copy, and
  the session stage in the analysis progress list.

Backend session discovery (`GET /api/skills` → `session_sources`, the `session_source` body field,
`agent_sessions_service`, `tests/test_agent_sessions.py`) is intentionally left in place and stays
covered by the suite; deleting it is a separate decision.

---

## Phase 48 — Evolve from local agent sessions behind a dialog — 2026-11-14

Plan: `docs/plans/phase_48_plan.md`. No migration; `GET /api/skills` and `analyze-history` gain
additive fields.

### Added

- **An agent session source for skill evolution.** The start dialog can add the last 30 days of one
  local CLI-agent store to the evidence: `~/.claude/projects` (Claude Code JSONL),
  `~/.codex/sessions` (Codex JSONL) or `~/.hermes/state.db` (Hermes SQLite, opened read-only).
  Developer corrections are excerpted and scored; injected system turns, role prompts and a
  session's opening task are filtered out before anything reaches the prompt.
- **`GET /api/skills` reports `session_sources`** with each folder's display path and whether it
  exists, so the dialog disables a store this machine does not have.
- **`analyze-history` accepts `session_source`** and returns `history.session_source`, `sessions`
  and `exchanges`. A missing folder is a warning, never a failed analysis.
- Environment overrides: `CLAUDE_SESSIONS_DIR`, `CODEX_SESSIONS_DIR`, `HERMES_STATE_DB`, plus the
  scan caps `AGENT_SESSION_MAX_FILES`, `AGENT_SESSION_FILE_MAX_BYTES`, `AGENT_SESSION_MAX_MESSAGES`
  and `AGENT_SESSION_MAX_CHARS`.

### Changed

- **Evolve is a dialog, not a card.** **Evolve from review history** sits in the Skills page header;
  opening it mounts the foundation, model and session-folder selectors, and starting closes the
  dialog into the existing progress panel.
- The evolution workbench header reports the chosen session source and its counts.

---

## Phase 47 — OpenCode Go keys reach the Go relay — 2026-11-13

Plan: `docs/plans/phase_47_plan.md`. No migration; no API change.

### Fixed

- **`x-opencode-session` on every OpenCode call.** The relay rejects requests without it
  (`HTTP 400 MissingSessionID`) and the Go subscription relay is strict about it; Zen accepts and
  ignores it. The adapter sends one id per process, so a worker's calls keep a stable route.
- **A Go key now calls the Go base URL.** The key row carries
  `https://opencode.ai/inference/go/openai/v1`; without the override a Go key lands on the Zen host
  and fails `HTTP 402 Insufficient balance` — the error that named OpenCode but not the cause.

---

## Phase 46 — Reviews page: two dialogs and a paged history — 2026-11-12

Plan: `docs/plans/phase_46_plan.md`. No migration; no API change.

### Changed

- **The new-review form is a dialog.** The card that sat above the history is gone; **New code
  review** in the page header (left of **Refresh**) opens it. Same fields, same catalog load, and
  **Start review** still navigates straight to the workspace.
- **Finding search is a dialog.** The magnifier button beside **Refresh** opens it; closing unmounts
  the form, so reopening starts from an empty field instead of a stale result set. The dialog asks for
  `limit=50` instead of 20, and still says when the total exceeds what it shows.
- **Review history paginates in the browser.** 10 rows by default, 10/20/50/100 per page, with a
  "showing a–b of n" range and previous/next that disable at the ends. The page index is clamped to
  the row count, so a refresh that shrinks the list — or a smaller page size — never lands on an
  empty page. `GET /api/reviews` is unchanged: the whole list arrives in one call and is sliced
  client-side.

---

## Phase 45 — Approve after commenting — 2026-11-12

Plan: `docs/plans/phase_45_plan.md`. Migration `0023_approval_published`.

### Fixed

- **An applied review can approve the pull request.** Phase 23 treated `status = applied` as "nothing
  left to publish", so a review that had gone out as a `COMMENT` could never send an approval — even
  after the discussion moved the AI opinion to `APPROVE`. An approval is a state change on the PR, not
  pending content: it is now refused only when this review already approved.
- **`code_reviews.approval_published`** records that the publish call carried `event = APPROVE`.
  `verdict` could not answer it: it stores the last apply's event, and a replies-only apply sets it
  without publishing a review. The migration backfills the one shape the old code could approve in
  (review URL, `verdict = 'APPROVE'`, no published AI round 1).
- **The workspace button.** "Approve on GitHub" now appears on an applied review whose last published
  event was not an approval; when it has already approved, the button is disabled with "This review
  already approved the pull request." instead of the generic "Everything applied".

### Changed

- A second bare approval is `409` with its own message; `COMMENT`/`REQUEST_CHANGES` with nothing pending
  keep their old errors.

---

## Phase 44 — Push back on the AI verdict — 2026-11-12

Plan: `docs/plans/phase_44_plan.md`. Migration `0022_verdict_pushbacks`.

### Added

- **Push back on the AI opinion.** Next to the suggested verdict's confidence, "Push back on this
  opinion" opens a comment box. The argument goes to the model with the same review state it judged,
  and it answers whether that changes its verdict.
- **Adopt or hold.** An agreeing answer rewrites `suggested_verdict`, its confidence and its note,
  and the modal offers "Use Comment/Approve/…" to set the review event; a disagreeing answer leaves
  the opinion standing and records why. Publishing is untouched — the reviewer still applies.
- **`GET /api/reviews/{id}/verdict/pushbacks`** returns the exchange history, newest first, shown in
  the modal so the argument over an opinion is auditable.
- **Its own ledger purpose.** A push-back call records `purpose = "pushback"` in `llm_calls`
  (added to `LLMPurpose`), so contested opinions are visible in Analytics instead of hiding inside
  `verdict` spend.

### Changed

- `verdict._ask` and `_ask_document` split: the advisory discussion-time re-evaluation still swallows
  a missing key or a failed call, while the push-back route reports it (`422` for a missing key,
  `502` for a failed or unreadable answer) and writes nothing.

---

## Phase 43 — OpenCode as a model provider — 2026-11-12

Plan: `docs/plans/phase_43_plan.md`. No migration: `llm_keys.provider` is a `String(16)` and
`opencode` is just another value in it.

### Added

- **`opencode` provider.** Add an OpenCode Console API key in Settings (`opencode.ai/inference`),
  optionally overriding the base URL for an OpenCode Go subscription. Models appear in the review
  picker as `opencode:<model>`, next to Claude, OpenAI/Codex, Ollama Cloud and a local daemon.
- **OpenCode reuses the Chat Completions transport.** OpenCode serves OpenAI-, Anthropic- and
  Gemini-shaped routes and translates between them, so one adapter reaches its whole catalogue;
  errors and the `llm_calls` ledger name OpenCode, not OpenAI.
- **Model discovery.** `GET /api/models` lists the OpenCode catalogue through the key probe, so an
  invalid or unreachable key still shows its models — marked unavailable, with the reason the
  provider gave.

### Changed

- The OpenAI adapter takes `provider`/`label` parameters, so a second OpenAI-compatible host no
  longer reports itself as OpenAI.

---

## Phase 42 — Side-by-side model comparison — 2026-11-12

Plan: `docs/plans/phase_42_plan.md`. No migration; `ReviewTrigger.COMPARISON` reuses the phase 27
columns.

### Added

- **`POST /api/reviews/{id}/compare`** creates a sibling review of the same PR, pinned to the
  primary's commit, with the primary as its parent. Ingest skips the GitHub-comment import, so the
  second run is findings-only and does not duplicate threads.
- **`GET /api/reviews/{id}/comparison`** merges the two finding sets into `both`,
  `primary_only`, `comparison_only`: same file, at most two lines apart, and either the same
  normalised key or the identical line.
- **`GET /api/reviews/{id}/comparison/estimate?model=`** prices the second run from the primary's
  measured tokens and the phase 22 price table, labelled as an estimate.
- **Workspace UI.** "Compare with…" with a model picker and the estimate before starting; either
  side of a pair shows the merge view. A comparison review has no apply bar.

### Changed

- **Comparison reviews are read-only.** `POST /apply` on one is a `409`; accept and apply the
  primary review instead. The pipeline keeps the pinned commit and warns when the PR head moved.

---

## Phase 41 — Cross-review finding search and recurring issues — 2026-11-12

Plan: `docs/plans/phase_41_plan.md`. Migration `0021_thread_norm_key`.

### Added

- **`review_threads.norm_key`**, a severity-stripped, lower-cased 12-word key computed at ingest
  and backfilled for existing AI/CHECK threads by the migration.
- **`GET /api/findings/search?q=&repo=&path=&since=&limit=`** searches the key and assistant text
  across the account's reviews. `GET /api/findings/similar/{review_id}/{thread_id}` returns prior
  matches in the same repository with an `accepted` flag.
- **Dashboard search panel**, a "seen before" section in the workspace when a finding is selected,
  and a **Recurring findings** panel on Analytics (`GET /api/analytics` gains `recurring`).

### Changed

- **Search is portable on purpose.** A stored key plus `LIKE` instead of SQLite FTS5 / Postgres
  `tsvector`: the two engines tokenise differently, and one index that works on both is worth more
  here than stemming. Copy says "similar", never "duplicate".

---

## Phase 40 — Standing review policies — 2026-11-12

Plan: `docs/plans/phase_40_plan.md`. Migration `0020_review_policies`.

### Added

- **`review_policies`**: repo glob, involvement, model, foundation, `max_active`, enabled. CRUD at
  `/api/policies`.
- **Policy evaluation on the existing watch tick** (local loop and `POST /api/watches/tick`). A
  matching `needs_review` inbox row with no linked review gets a review created with
  `trigger='policy'` and `policy_id` stamped; `max_active` counts that policy's non-terminal
  reviews.
- **Settings panel** for policy CRUD, and a trigger badge on review cards.

### Changed

- **Per-PR claim.** `cached_prs.policy_claim_at` is a compare-and-set marker taken before the
  review row is created, so two ticks cannot start two reviews for one PR; a failed creation
  releases it, and a stale claim expires.
- **No auto-watch.** A policy starts the first review, not a watch: a watch would keep spending
  per push beyond `max_active`, which is the only spend control this phase adds.

---

## Phase 39 — Deterministic pre-pass checks — 2026-11-12

Plan: `docs/plans/phase_39_plan.md`. Migration `0019_check_packs`.

### Added

- **`checks_service`** with two data-driven packs, off by default: `secrets` (GitHub/AWS/OpenAI
  key shapes and private-key headers) and `hygiene` (conflict markers, debugger statements,
  `console.log`, focused/skipped tests). Fixture-shaped paths are skipped for key patterns.
- **A pre-model pipeline stage** that anchors hits through the normal anchoring path, stores them
  as `origin='CHECK'` threads, caps them per pack, and tells the model which lines are already
  reported so it does not repeat them.
- **`settings.check_packs`** plus a Settings card; a CHECK finding renders as a deterministic check
  and is discussable, acceptable and publishable like any other.

### Changed

- **Dedupe prefers a check.** When a model finding and a check land on the same line, the
  deterministic comment wins.

---

## Phase 38 — Tab title and site icon — 2026-11-11

Plan: `docs/plans/phase_38_plan.md`. Frontend only; no migration.

### Changed

- **Browser tab title.** Reads `Code Review Assistant` (was `AI Code Review Assistant`), matching
  the navbar wordmark.

### Added

- **Site icon.** A dedicated mark — accent-gradient plate, diff bars above a bold check — shipped
  as `favicon.svg` (canonical, `image/svg+xml`), `favicon.ico` (16/32/48 fallback for clients that
  request it by convention) and `apple-touch-icon.png` (180 px full-bleed for iOS). Assets live in
  `frontend/public/`, so Vite copies them to `dist/` and the single-container `FRONTEND_DIR` mount
  serves them unchanged.

---

## Phase 37 — Theme toggle and nav order — 2026-11-11

Plan: `docs/plans/phase_37_plan.md`. Frontend only; no migration.

### Added

- **Light/dark theme toggle.** A sun/moon button right of Settings flips the whole app; the
  choice persists in `localStorage` and applies before first paint, so there is no flash on
  reload. The palette moved from hard-coded hex in `tailwind.config.js` to CSS-variable channels
  (dark keeps its exact values, so dark mode is pixel-identical), which keeps every opacity
  modifier working under both themes.

### Changed

- **Navbar order.** Reviews now leads; PR Inbox sits to its right (was: inbox first).
- **Markdown bold in light mode.** `.md-body strong` stays white in dark and becomes ink on
  light cards, where pure white would vanish.

---

## Phase 36 — Push-back lessons: record a rejected finding as a skill rule — 2026-11-11

Plan: `docs/plans/phase_36_plan.md`. Migration `0018_skill_lessons` adds the `skill_lessons`
attribution table. Initiative 6 (INITIATIVES.md §6), beta-gated behind phase 35's
`push_back_lessons` flag.

### Added

- **Push back can teach the skill library.** With the flag on, pushing back an AI finding opens a
  two-step dialog: *record the lesson from this push back in a skill foundation?* — **No** pushes
  back exactly as before; **Yes** drafts a rule from the finding and its discussion with one model
  call (`purpose="lesson"` in the ledger), lets the reviewer pick the foundation and edit the
  wording, then writes it as `lessons/<filetype>-<slug>.md`. The filetype token is what makes
  `skill_loader` select the file for future reviews of the same file type.
- **`POST /api/reviews/{id}/threads/{id}/lesson/draft` and `.../lesson`.** Both are flag-checked
  (422 when the beta feature is off), ownership-checked (another account's thread is a 404, never a
  403), and the lesson lands *before* the push-back decision — a draft or write failure never
  blocks the push back. `skill_lessons` rows cite the review and thread; the file header does too.
- **Serverless fallback.** Where skill writes are disabled, the dialog offers copy-to-clipboard of
  the lesson markdown instead of a save, and writes nothing.

### Notes

- `lessons_service` raises its own `LessonError` rather than importing `PipelineError`: the
  routes' import order exposes a pre-existing cycle (`review_pipeline → thread_sync →
  apply_service → review_pipeline`) that a module-level import from the new service trips.
- `LLMPurpose` gains `LESSON`, so spend per model on Analytics splits the draft calls out.

---

## Phase 35 — Beta features section in Settings — 2026-11-11

Plan: `docs/plans/phase_35_plan.md`. Migration `0017_beta_features` adds `settings.beta_features`.

### Added

- **A Beta features card in Settings.** One toggle per known beta flag, rendered from the
  server's registry (`beta_registry` on `GET /api/settings`) rather than hardcoded ids, so the
  UI never needs a change to gain the next flag. Flags are stored per account in
  `settings.beta_features` (`{}`, i.e. all off, by default) — no localStorage, no URL params.
- **The first flag: `push_back_lessons`.** Off by default; phase 36 puts the push-back lesson
  offer behind it. This phase ships the toggle and the storage only.
- **`PUT /api/settings` accepts `beta_features`** as a full-dict replace: an id not in the
  registry is a `422` and persists nothing; an absent field leaves the flags untouched and an
  explicit `null` clears them (the soft-cap fields' semantics).
- **`settings_service.beta_enabled(db, user_id, flag)`** for services: `False` for an unknown
  flag, an account with no settings row, or an unset flag — the gate phase 36 reads.

---

## Phase 34 — Skill Evolution: guideline edits from your review history — 2026-11-11

Plan: `docs/plans/phase_34_plan.md`. No migration.

### Added

- **The Skills tab can now improve itself.** Pick a skill foundation and a model, press
  **Evolve from review history**, and the backend reads the last 30 days of that account's review
  sessions — the push-backs, the withdrawn findings, the findings the reviewer rewrote before
  publishing — and asks the model to propose concrete edits to the guideline files.
- **A GitHub-style diff workbench.** Every proposed file is listed with its rationale and the
  review ids that motivated it, rendered as a unified or side-by-side diff, individually
  acceptable or rejectable, and editable before saving.
- **Apply, or clone and apply.** *Apply changes* writes the accepted files into the foundation in
  place after copying the previous state to
  `code-review-foundations/.backups/<foundation>_<timestamp>/`. *Clone and apply* copies the
  foundation into a brand-new one and writes the accepted files there, leaving the original
  untouched; the clone is registered immediately, because the filesystem is the source of truth.
- **Three endpoints.** `POST /api/skills/{foundation_id}/analyze-history`,
  `POST /api/skills/{foundation_id}/apply` and `POST /api/skills/{foundation_id}/clone-and-apply`.

### Changed

- **Foundation files may be `.yml`** as well as `.md` and `.txt`, and the skill loader reads them
  too — a machine-readable rule file now reaches the prompt like any other.
- The `llm_calls` ledger has a new `evolve` purpose, so the meta-analysis is recorded like every
  other model call. It belongs to no single review, so it is not attributed to an account in the
  analytics page (the same treatment the inbox's polish call already had).

### Security

- Every path written by the engine is re-validated server-side: `..`, absolute paths, Windows
  drive paths, hidden directories and unsupported extensions are refused with `400` before
  anything is written, and the resolved path is proven to stay inside the foundation.

---

## Phase 33 — Streaming discussion replies, per-thread retry and cancel — 2026-11-11

Plan: `docs/plans/phase_33_plan.md`. No migration.

### Added

- **Streaming discussion endpoint.** `POST /api/reviews/{id}/discuss/stream` answers each drafted
  thread over Server-Sent Events — `thread_started`, `delta` chunks, `thread_done`/`thread_error`
  per thread, and a terminal `done` with counts and the opinion-refresh flag. Validation errors
  (404/400/422) still come back as JSON before the stream opens, and `POST /discuss` keeps its
  exact JSON contract.
- **Provider streaming.** One `stream_chat`-style path per adapter (`llm_service.stream`):
  Anthropic SDK streaming, OpenAI `stream=true` with `stream_options.include_usage`, Ollama NDJSON.
  Streamed calls land in the `llm_calls` ledger with the terminal frame's usage, so cost/latency
  analytics cover discussion calls exactly like blocking ones.
- **Live replies in the workspace.** Each card renders the answer as it streams with a caret,
  tail-scrolling unless you scroll up; the footer shows "N of M answered" and a **Stop** button
  that aborts the remaining threads within a moment. A failed card gets a **Retry** button that
  resubmits just that draft.

### Changed

- **Per-thread atomic persistence.** The streaming path writes a thread's user + assistant
  messages together in one short transaction when the answer completes, so a failed or stopped
  thread leaves nothing behind — no orphan user message — and the draft stays in the composer.
  The JSON endpoint keeps its eager user-message persistence for compatibility.
- **Discussion prompts now include the just-sent question even when it was never persisted** —
  shared preparation (`prepare_discussion`) appends it as a transient transcript tail.

---

## Phase 32 — Inbox: model and skill picker before starting a review — 2026-11-11

Plan: `docs/plans/phase_32_plan.md`. Frontend only; no migration.

### Changed

- **The inbox's AI review button asks before it starts.** Instead of immediately starting a review
  with the preferred model and default foundation, the button opens a modal with a model select
  (default = preferred model) and a skill-foundation select (default = the default foundation), then
  posts the chosen pair to `POST /reviews`. Rows with an existing review still navigate straight to
  it.

---

## Phase 31 — Inbox: authored and assigned PRs — 2026-11-11

Plan: `docs/plans/phase_31_plan.md`. Migration `0016_inbox_involvement` adds `cached_prs.involvement`.

### Added

- **Authored and assigned pull requests in the inbox.** Discovery gains
  `is:pr is:open author:{login}` and `is:pr is:open assignee:{login}`, deduped with the review
  request and commenter queries.
- **Involvement badge.** Each row carries `reviewer` / `assignee` / `author` (author wins over
  assignee over reviewer); own PRs show **Your PR**, assignments **Assigned to you**, and the same
  turn-taking state machine applies — a reply after your last action re-arms the row to
  `needs_review` with an unread count, on your own PR meaning "your PR needs attention".

### Changed

- **Inbox rows link at review creation.** `create_running_review` stamps `linked_review_id` on the
  cached row as soon as a review starts (manual or watch-triggered), so the card shows
  **Open review** immediately instead of waiting for the next GitHub sync.

---

## Phase 29 — Inbox filter fixes — 2026-11-11

Plan: `docs/plans/phase_29_plan.md`. No migration, no API change.

### Changed

- The inbox status filter defaults to **Needs review**.
- The repository dropdown lists every repo in the cache (unfiltered read) instead of shrinking to
  whatever the active filters leave visible.

---

## Phase 28 — PR Inbox & Review Queue — 2026-11-11

Plan: `docs/plans/phase_28_plan.md` (the request arrived named "Phase 11"; that number was already
shipped, so the work took the next free phase). Migration `0015_cached_prs` adds the per-account
`cached_prs` table.

### Added

- **PR Inbox** (`/inbox`, navbar entry with an unread-replies badge). Aggregates every open GitHub
  pull request where the user — or one of the user's teams — is requested for review, plus PRs the
  user already commented on, through three targeted search queries (`review-requested`,
  `team-review-requested`, `commenter`), deduped on the PR URL.
- **Turn-taking detection.** Status comes from the user's latest submitted review (`approved`,
  `request_changed`, `commented`) and reverts to `needs_review` — with `has_unread_replies` and a
  count — when anyone else comments after the user's last action. `last_user_action_at` is GitHub
  truth, so an approval posted from the GitHub UI moves the clock too.
- **Local cache.** `POST /api/inbox/sync` rebuilds `cached_prs` and drops rows for PRs that closed
  or no longer match; `GET /api/inbox` (filters: `status`, `repo`, `unread`) renders from the
  cache with no API calls. Status refresh is best-effort per PR — one failure becomes a warning,
  not a failed sync.
- **Quick reviews from the inbox.** A right-hand slide-over posts Approve / Request changes /
  Comment to GitHub (`POST /api/inbox/quick-review`), with a body required for the two non-approve
  events, and an optional **Polish** button (`POST /api/inbox/polish`) that rewrites the draft
  with the account's active model (ledger purpose `polish`).
- **One-click AI review.** An inbox item either opens its linked in-app review or starts one with
  the preferred (or first available) model; sync stamps `linked_review_id` from
  `code_reviews.pr_url`.

---

## Phase 27 — Watch a pull request and review new commits — 2026-11-11

Plan: `docs/plans/phase_27_plan.md`. Migration `0014_linked_review_watches` adds `review_watches`
and three `code_reviews` columns; no API payload changed shape and no route moved.

### Added

- **Watched pull requests.** "Watch for new commits" in the review header (or
  `POST /api/watches {review_id}`) reuses that review's model and foundation and stores the commit
  it already covered as the delta base. One watch per PR per account; pressing it again resumes a
  paused watch.
- **Delta reviews.** A tick reads the PR head; when it moved, `vcs.compare(old…new)` is reviewed and
  the result is a new review row with `parent_review_id`, `watch_id` and `trigger='watch'`. The
  workspace shows "Continues review #N" and a **Delta review** badge, and the ingestion notes say
  that only those commits were reviewed and the earlier threads were not re-validated.
- **Two schedulers, one service.** Locally an asyncio loop ticks every `WATCH_INTERVAL_MINUTES`
  (default 10, `0` disables); serverless starts no loop and `vercel.json` calls
  `POST /api/watches/tick` on the same period, authenticated by `WATCH_TICK_SECRET`
  (`503` when unset, `401` on a mismatch — it fails closed).
- **Idempotency twice over.** A compare-and-set claim on `last_seen_commit_id` in the same
  transaction as the review insert, plus `UNIQUE(watch_id, commit_id)`, so two racing ticks produce
  one review.
- **Watches panel** on the dashboard: head, last check, last error, a link to the latest review, and
  Pause / Resume / Delete.

### Changed

- **The pipeline accepts a pre-fetched PR and diff.** `execute`/`run_ingest` take an optional
  snapshot, so a watch reviews the delta it already fetched instead of re-reading the whole change
  (proved by a live run: zero full-diff fetches during a delta review).
- `code_reviews` rows carry `parent_review_id` and `trigger` in `GET /api/reviews`, and the detail
  response carries `watch`.

### Fixed

- **Serverless never hid local Ollama from the model catalogue.** `app/api/routes/models.py`
  compared the stored key's provider (`ollama_local`, database form) with the model-id prefix
  (`ollama-local`), so the guard could not match and a deployed app offered a model it then refused
  with `422`. It now compares through `llm_service.DB_PROVIDER`. This is the failure
  `test_serverless_mode.py::test_local_ollama_is_hidden_and_rejected` had reported since phase 22,
  and the suite was green again (276 passed, 0 failed) when this change landed.

## Phase 26 — Large diffs are reviewed in parts instead of being truncated — 2026-11-11

Plan: `docs/plans/phase_26_plan.md`. No schema change, no API change, no frontend change;
`alembic_version` stays at head.

### Added

- **Multi-pass review past `DIFF_MAX_CHARS`.** `services/review_units.py` packs the reviewable files
  into parts of at most `REVIEW_UNIT_CHARS`, one model call per part at most
  `LLM_REVIEW_CONCURRENCY` in flight, each told `part i of n` and the only files it may report on.
  A diff that already fits is still exactly one call.
- **A merged opinion for multi-part reviews.** No part sees the whole change, so one extra
  `verdict` call (`prompts.build_findings_verdict_prompt`, `verdict.evaluate_findings`) decides
  `suggested_verdict` over the merged findings, reusing the phase 11 contract.
- **`REVIEW_MAX_FINDINGS`** (default 60): several parts can each return a full set, so the merged
  list is capped, highest severity first.
- One progress row per finished part ("Reviewed 2 file(s) (part 3 of 8)"), on the existing bus.

### Changed

- **Prompt truncation happens on hunk boundaries.** A file that does not fit loses whole hunks and
  says how many, instead of being sliced mid-line. The one exception is a first hunk larger than the
  whole budget, which is cut and reported.
- **Partial failure degrades instead of failing.** A part that errors leaves the review `draft` with
  the findings that landed plus a note naming the part and its uncovered files; only every-part
  failure fails the review.
- Duplicate findings (same file and line) are merged before storage, keeping the longest body.

## Phase 25 — The `#` thread picker stays inside the discussion pane — 2026-11-11

Plan: `docs/plans/phase_25_plan.md`. No schema change, no API change; `alembic_version` stays at head.

### Fixed

- **The `#` thread picker was effectively invisible in the review workspace.** It was anchored to
  the composer's whole block, so it opened below the card, past the bottom of the scrollable
  discussion pane, and the next card painted over it — only the first row could be seen. It is now
  anchored to the textarea, opens above the composer when that side has more room, caps its height
  to the room the pane has, and nudges the pane so the whole list is visible.
- **The picker kept a stale anchor.** Moving the caret out of the `#N` token left the menu open
  against the original `#`, and a later pick inserted at that old position (`#3 #`). Caret moves now
  re-read the token and close the menu, `Esc` stays closed while the caret sits in the same token,
  and the highlighted row survives the key-up that follows ↑/↓.

## Phase 24 — Ollama Cloud is metered, so its calls are no longer estimated at zero — 2026-11-10

Plan: `docs/plans/phase_24_plan.md`. No schema change; `alembic_version` stays at head. The stored
costs were repaired by `scripts/backfill_llm_costs.py --apply` (38 rows, see the plan).

### Fixed

- **Every Ollama Cloud call was estimated at `$0.00`.** `FREE_PROVIDERS` listed `ollama-cloud`, a
  policy written when the cloud had no per-token price; Ollama moved to per-token billing on
  2026-08-31. `ollama-cloud` is now priced like any other hosted provider and only `ollama-local`
  (your own hardware) reports a genuine zero.
- **Costs on the analytics page and the review header** for this account move from `~$0.00` to
  `~$0.33` for the 800,844 tokens in the ledger, and the monthly dollar budget now uses that figure.

### Added

- **The published Ollama Cloud catalogue in `app/core/pricing.py`** — 21 models, USD per 1M tokens,
  input/output, standard rates, checked against `https://ollama.com/pricing` on 2026-11-10.
  `clef` is omitted: it publishes no output rate, which this table cannot express.
- **`scripts/backfill_llm_costs.py`** — recomputes `estimated_cost_usd` from each row's own tokens.
  Dry run by default; `--apply` writes; idempotent; rows whose model has no published price, and
  failed calls with no tokens, are left untouched.

### Changed

- **`tests/test_llm_usage.py`**: the old test asserted that `ollama-cloud` costs nothing; it now
  asserts the local daemon is free, a cloud model is priced by prefix, and an unpriced cloud model is
  `None` rather than zero.
- **README / `backend/rules/conventions.md`** describe the price source, the standard-tier caveat
  and the repair script.

---

## Phase 23 — Approve a pull request with nothing to publish — 2026-11-10

Plan: `docs/plans/phase_23_plan.md`. No schema change.

### Changed

- **`POST /api/reviews/{id}/apply`** accepts `{"event": "APPROVE"}` on a review where nothing is
  accepted. Instead of the `400` "nothing is accepted yet", it publishes an approval with
  `comments: []` — the review the GitHub UI's approve button creates — and records the verdict and
  review URL as usual. `COMMENT` and `REQUEST_CHANGES` still need at least one accepted finding, and
  accepted findings that pruning removes entirely are still a `422`.
- **Action bar**: with nothing pending and `APPROVE` selected, the apply button reads **Approve on
  GitHub** instead of sitting disabled at "Everything applied". A second apply with nothing pending
  is the existing `409`.
- **GitLab**: an approval with no comments posts no discussions and calls the approval endpoint;
  a refusal is the usual warning, not a failure.

---

## Phase 22 — LLM call ledger, cost estimation and review-quality analytics — 2026-11-09

Plan: `docs/plans/phase_22_plan.md` (requested as "phase 10", which was already the provider
credentials plan; numbered 22 per `AGENTS.md` §1).

### Added

- **`llm_calls` (Alembic `0013`).** One row per provider call: purpose, provider, model, prompt and
  completion tokens, `total_tokens`, estimated cost, latency, `ok` and `error_class`. Counts only —
  no prompt, system prompt, diff, completion or reviewer message is stored. Indexes
  `(review_id, created_at)` and `(created_at, provider, model, purpose)`.
- **`LLMResult`.** `llm_service.generate` returns the dataclass (text, tokens, latency) instead of a
  bare string, and records the call whether it succeeded or failed. Token extraction is a pure
  function per provider: `claude_usage` (response body or `message_start`/`message_delta` events),
  `openai_usage` (the terminal `usage` object), `ollama_usage` (`prompt_eval_count`/`eval_count`,
  with missing or `0` counters stored as `NULL`).
- **`app/core/pricing.py`.** USD per 1M tokens by model prefix, longest prefix first so
  `gpt-4o-mini` beats `gpt-4o`. An unlisted model costs `NULL`; Ollama costs `0.0`.
- **`services/ledger.py`.** The insert runs in its own `SessionLocal` and every failure is a logged
  warning, so telemetry can never fail or roll back a review.
- **`GET /api/analytics?days=30`.** Totals, per-provider/per-model/per-purpose breakdowns, median
  and p95 latency, acceptance and push-back rates per model, and current-month budget utilisation.
- **`settings.monthly_token_budget` / `monthly_dollar_budget`.** Soft caps: amber from 80%, red from
  100%, nothing blocked.
- **`/analytics`** (nav tab): KPI cards, model comparison table, purpose breakdown, budget manager.
  **Dashboard**: 30-day activity bar and budget banner. **Review header**: `4 calls · 61.1k tokens ·
  ~$0.06 · 2m 14s total`, refreshed after each action.

### Changed

- `review_pipeline`, `discussion`, `verdict` and `summarise` pass `purpose`, `review_id` (and
  `thread_id` where one exists) into `generate`, so spend is attributable per activity.
- `CodeReviewSummary.usage` (`calls`, tokens, estimated cost, total latency) is filled on every
  detail response; the list endpoint stays a single query.
- `PUT /api/settings` accepts the two caps: absent keeps the value, explicit `null` clears it.

### Verified

- `pytest -q` → 221 passed (191 before, 30 new across `test_llm_usage.py` and
  `test_analytics_api.py`); `npm run build` green.
- `0013` round-trips `upgrade` → `downgrade -1` → `upgrade` on a scratch SQLite file; both indexes
  and both foreign keys (`CASCADE`, `SET NULL`) are present afterwards.
- Live run on a scratch database with a stubbed provider (two findings, one discussion, one accept,
  one apply): `POST /api/reviews` `202` → `draft` with `usage = {calls: 1, total_tokens: 9880,
  estimated_cost_usd: 0.039}`; `POST /discuss` `200`, `POST /apply` `200`;
  `GET /api/analytics?days=30` `200` reporting 3 calls, 16 260 tokens, `$0.0627` total
  (ingest `$0.0390`, discuss `$0.0147`, verdict `$0.0090`), median 2 000 ms / p95 2 250 ms,
  acceptance 50.0% (1 of 2 findings) and push-back 50.0%; the header line read
  `3 calls · 16.3k tokens · ~$0.06 · 6s total`.
- With `ledger.SessionLocal` forced to raise, a full ingest still finished `draft` with both
  threads and logged one warning.

---

## Phase 15 — Vercel + Supabase deployment, Python 3.12 and a database-backed progress bus — 2026-11-08

Plan: `docs/plans/phase_15_plan.md`.

### Added

- **`review_events` (Alembic `0012`).** Progress stages are rows now, not process memory, so the
  ingest job and the browser's SSE stream can be served by different instances and a late tab
  replays every stage. Numbered `0012` rather than the `0010` slot 0011 had reserved: every database
  was already stamped `0011`, so a revision inserted behind head would never run.
- **Vercel deployment.** `vercel.json` (Services: `web` + `api`, top-level `/api/*` routing,
  `maxDuration=300`, `includeFiles: code-review/**`), `.vercelignore`, and
  `backend/.python-version` pinned to 3.12.
- **Serverless mode** (`SERVERLESS=true`): `NullPool` with `prepare_threshold=None` for Supabase's
  transaction pooler, no migrations or orphan sweep at startup, and stale `running` reviews failed
  on read after ten minutes.
- **Feature guards**: `GET /api/skills` reports `uploads_enabled`, `SIGNUP_ENABLED=false` refuses
  sign-up, `ollama-local:` is rejected (`422`) and hidden from `/api/models`.

### Changed

- **Python 3.12 is the tested runtime** (CPython 3.12.12): the Docker base image moved from
  `python:3.11-slim` to `python:3.12-slim`; Vercel offers 3.12/3.13/3.14 only.
- **Skill files are read-only on a deployment.** Upload, create and delete return `403` with a
  sentence naming the alternative (add markdown to `code-review/` and redeploy), and the Skills page
  hides the write controls. Runtime uploads return with object storage
  (`docs/plans/phase_21_plan.md`).
- **Ingest is scheduled as a background task in serverless mode**, so the function keeps running
  after the `202` and the review finishes with no SSE client attached.
- `fail_orphaned_reviews()` stays the startup sweep for local and container runs; serverless reads
  use `mark_stale_running_reviews()` instead, because another instance may own the row.
- **The container keeps its skill library in the volume.** The image's `code-review/` is a seed at
  `/opt/code-review`; `docker-entrypoint.sh` copies it to `/data/code-review` when the volume is
  empty, and `SKILLS_DIR` points there. Before this, a single-file upload inside the container
  failed with `500 PermissionError` (the bundled directory was root-owned and outside `/data`), and
  any write would have disappeared with the container.

### Verified

- `pytest -q`: **191 passed** on CPython 3.11.14 and on **3.12.12** · `npm run build` green.
- Alembic on scratch SQLite and scratch PostgreSQL: a database stamped `0011` gains
  `review_events` on `upgrade head`, `downgrade -1` removes it, `upgrade` restores it.
- Serverless engine selects `NullPool` (local still `QueuePool`); with `SERVERLESS=true` an empty
  database stays empty at startup (`alembic_version` never created) and `/api/health` returns 200.
- `docker build` on `python:3.12-slim` runs `python 3.12.16`, migrates to `0012`, seeds
  `/data/code-review` (26 files), accepts a sign-up and a skill upload (`201`), keeps that upload
  after `docker restart`, and stores a duplicate as `container-rule-2.md`.

---

## Phase 20 — Inline comments only, and a round that starts undecided — 2026-11-08

Plan: `docs/plans/phase_20_plan.md`.

### Removed

- **The fixed review body.** Every apply used to create its GitHub review with
  `Code review completed with {n} inline findings, discussed and verified by human - By Code Review
  Master`, and a 422 fell back to posting that body alone. `POST /pulls/{n}/reviews` now carries
  `commit_id`, `event` and `comments` — nothing else. `MANDATED_BODY`/`mandated_body()` are gone from
  `vcs.py`, `apply_service.py` and the frontend, and GitLab no longer posts a summary note.
- **The summary-only fallback.** A rejected review is now a `502` and a fully pruned one a `422`;
  neither posts anything. An empty review was noise, and the warnings it carried were easy to miss.

### Changed

- **A new AI finding is undecided (`drafting`), not accepted.** `apply` selects findings whose round
  is `pending_apply`, so nothing reaches GitHub until the reviewer clicks **Accept** — which is what
  makes the first round show its decision, instead of being published as a side effect of applying
  somebody else's thread.
- The action bar's "pending" count no longer counts undecided findings: it counts accepted, unposted
  rounds only, so **Apply** stays disabled until there is something accepted.
- An apply with nothing accepted is a `400` ("Nothing is accepted yet…") rather than posting.

### Verified

- `pytest -q`: **185 passed** · `npm run build` green.
- `POST /pulls/{n}/reviews` captured in `tests/test_apply.py` has no `body` key; a rejected review
  makes exactly one call and leaves the review `draft`.

---

## Phase 19 — Accept writes the GitHub comment, and you can edit it — 2026-11-08

Plan: `docs/plans/phase_19_plan.md`.

### Fixed

- **A reply is no longer the chat message pasted into GitHub.** `decide_round(accept)` used to store
  `_last_assistant_text(...)`, so the reply for thread 42 was message 70 verbatim (727 characters of
  conversation), and the summariser never saw reply rounds at all. Accept now runs one round-scoped
  model pass and stores a self-contained GitHub comment.

### Changed

- **`summarise.summarise_round`** with `ROUND_SUMMARY_CONTRACT`: input is the thread anchor, the diff
  hunk, the transcript up to that round and the round's inbound comment; output is one comment —
  severity prefix and agreed fix for a first-round finding, a direct answer for a reply.
- `POST …/rounds/{id}/decision`: `accept` without `summary` generates the text; `accept` with
  `summary` stores the reviewer's wording verbatim and makes no model call; a failed or malformed
  pass keeps the copilot's message and returns a warning. The response gained `warnings[]` and the
  route is now `async`.
- **Apply posts the accepted text unchanged.** Initial findings are split: threads with an accepted
  `final_summary` are published as-is, only the rest still go through the pre-publish summariser and
  collation fallback — so an approved (or edited) comment can never be rewritten at apply time.
- UI: an accepted round shows an editable "This is what will be posted" box with **Save changes**;
  decision warnings surface in the notice line.

### Verified

- `pytest -q`: **184 passed** (180 + 4) · `npm run build` green.
- Live check on review 12's real threads (summaries generated, nothing written): thread 41 round 2 →
  "Closing this thread as deferred, not fixed, at this head. …"; thread 42 round 2 → a self-contained
  `**Low** — …` comment with the agreed fix; both `warnings=[]`.
- Tests cover: accept summarises a reply and apply posts exactly that body; accept stores a supplied
  text with zero model calls; a failing summariser falls back with a warning and still returns `200`;
  apply never re-summarises an accepted finding.

## Phase 18 — Sync by review id, Accept / Push back per round — 2026-11-08

Plan: `docs/plans/phase_18_plan.md`.

### Fixed

- **Sync no longer ignores comments by author.** `thread_sync` skipped anything written by the token's
  login, which in a single-account setup is the operator themselves: on review 12 four comments
  (`4506050804`, `4506051469`, `4506051796`, `4506052217`) were invisible and `/sync` reported "no new
  comments". Identity is now the GitHub id — a comment is ours only when its
  `pull_request_review_id` equals the id in `code_reviews.github_review_url`.
- **Root ids are recorded, and healed when they were missed.** `fetch_review_id_comments` reads
  `/pulls/{n}/comments` and filters on `pull_request_review_id` (the review-scoped endpoint returns
  `line: null`, which starved the matcher); matching tries anchor + body, then body, then anchor; the
  backfill also stores round 1's `published_github_comment_id`. Sync repairs AI threads that still have
  no root, by matching the text the tool posted.
- **A push-back now stops a finding.** Thread 4 of review 12 was published as `4506049104` even though
  the reviewer asked to push it back: the only lever was a round decision and the UI hid it for initial
  findings. Chat no longer promises removal (the discussion contract says so), and the decision exists
  on every round.

### Changed

- **Two decisions on every round**: `accept` (`pending_apply`, published by the next apply) and
  `push_back` (`resolved_no_reply`, nothing posted, `dropped` on an AI round 1 so the verdict prompt
  knows). `publish`/`resolve` remain aliases; a published round now returns `409` instead of being
  "resolved".
- AI round 1 starts as `pending_apply` ("Ready to apply") instead of `drafting`: apply already posted
  it, and the status now says so. `RoundPanel` shows Accept / Push back on every undecided round,
  initial findings included, and drops "Back to draft".
- `vcs.fetch_login` / `github_service.fetch_login` removed — nothing decides by author any more.

### Verified

- `pytest -q`: **180 passed** (177 + 3 new); `npm run build` green.
- Review 12 re-synced against the live PR: **1 new thread** (`4506052217`), **3 new rounds**
  (`4506050804`, `4506051469`, `4506051796`), and the four posted findings healed to roots
  `4506049093`, `4506049098`, `4506049104`, `4506049108` (round 1's published ids stored too). A second
  sync returns `0 / 0`; the review now holds 6 threads and 11 rounds.
- Tests cover: own-review comments skipped while same-author replies/openers arrive, healing a missing
  root and attaching the reply, push-back removing a finding from `comments_posted` (2 → 1), accept
  restoring it, and a new review's findings starting `pending_apply`.

## Phase 17 — Ad-hoc schema repair and fail-fast ingest — 2026-11-08

Plan: `docs/plans/phase_17_plan.md`.

### Fixed

- **`thread_messages.author` was missing from the operator database** (stamped `0011`, migrated with
  an earlier draft of 0009), so importing a PR's existing review comments failed with
  `psycopg.errors.UndefinedColumn: column "author" … does not exist` and killed the ingest task.
  Reviews 9, 10 and 11 sat at `running` / 36%. Repaired **ad-hoc, not by a migration**:
  `ALTER TABLE thread_messages ADD COLUMN author text` after the `information_schema` guard query;
  `alembic_version` stays `0011` and the procedure is written in the phase plan so another drifted
  database can be fixed the same way.
- **A crashed ingest can no longer hang a review.** `run_ingest` catches any exception, rolls back,
  logs the traceback, stores `failed` with `_short_error(exc)` (first line only, ≤200 chars — SQL
  parameters such as comment bodies never reach `code_reviews.error`) and publishes a terminal
  `error` event, so the workspace stops waiting instead of showing a spinner forever.

### Changed

- **No new Alembic revision.** An interim `0012_repair_thread_messages_author` was written and applied
  while diagnosing; at the operator's request it was removed and the database stamped back to `0011`
  *before* deleting the file. `alembic heads`, `alembic current` and `alembic upgrade head` all agree
  on `0011` again.
- Reviews 9, 10 and 11 were marked `failed` with an explicit cause naming the missing column; the
  operator chose not to recover them. `SELECT count(*) FROM code_reviews WHERE status='running'` is
  `0`.
- `README.md` (design-note bullet), `AGENTS.md` (§5 ingest boundary, §6 ad-hoc repair note),
  `CHANGELOG.md`.

### Verified

- `pytest -q`: **178 passed** (177 + the new `test_unexpected_ingest_error_fails_the_review`),
  CPython 3.11.14.
- Operator database (`code_review`): `thread_messages` has exactly one `author text NULL` column,
  `alembic_version = 0011` (head), `alembic upgrade head` is a no-op, and `alembic check` no longer
  reports `add_column thread_messages.author` (the pre-existing 0008-era index drift remains).
- Repaired path with real data: review 10's PR (#68978) fetched 5 comments → 5 threads and **flushed
  without error**, then rolled back — `review_threads` for 9/10/11 is still empty, nothing written.

## Phase 16 — Encrypt provider credentials at rest — 2026-11-08

Plan: `docs/plans/phase_16_plan.md`.

### Security

- **`version_control_keys.token` and `llm_keys.api_key` are encrypted at rest** with authenticated
  symmetric encryption (Fernet: AES-128-CBC + HMAC-SHA256), stored as `enc:v1:<token>` with a fresh
  nonce per write. The key comes from `CREDENTIALS_ENCRYPTION_KEY` and is never written to the
  database, so a stolen `pg_dump`, `app.db` or volume snapshot is inert without it. Threat model and
  limits (a compromised host or leaked `.env` is not covered) are in the plan and README.
- **`0011_encrypt_credentials`** — data-only revision (no DDL, so SQLite and PostgreSQL behave the
  same). Upgrade encrypts every plaintext row; downgrade decrypts them again. Upgrade **fails** when
  plaintext rows exist and no key is configured, leaving `alembic_version` at `0009` untouched.
- **`backend/app/core/crypto.py`** — envelope, key set (`MultiFernet`, first key encrypts, all
  decrypt), `CredentialKeyError` / `CredentialDecryptionError`; reads of pre-encryption plaintext are
  tolerated with a warning so a restored older backup still opens.
- **`backend/app/db/types.py::EncryptedText`** — column type that encrypts on bind and decrypts on
  load, so `vcs.py`, `apply_service.py`, `routes/models.py` and the schemas keep using `.token` /
  `.api_key` as plain strings instead of every call site encrypting by hand.
- **`backend/app/db/encryption.py`** — Core-SQL passes shared by the revision, the copy script, the
  rotation script and startup: `encrypt_plaintext`, `decrypt_all`, `reencrypt_all`, `plaintext_count`,
  `log_startup_report` (counts only, never values).
- **`scripts/generate_encryption_key.py`**, **`scripts/rotate_credentials_key.py`** — key generation and
  a repeatable rotation (`"<new>,<old>"`, re-encrypt, drop the old key).

### Changed

- `POST`/`PATCH` on `/api/keys/*` return **`503`** with an actionable detail when no key is configured;
  undecryptable rows return `503` on the key and settings reads. Registered as an app-level handler, so
  no route carries credential plumbing and the API still serves `/api/health`.
- `scripts/migrate_sqlite_to_postgres.py` encrypts copied rows inside its copy transaction (a source
  database written before 0011 would otherwise land as plaintext) and reports the count in `--dry-run`.
- **`alembic/env.py`** — `fileConfig(..., disable_existing_loggers=False)`: in-process migrations no
  longer disable the server's loggers at startup; `app` keeps INFO so the credential report is
  visible. This also restores uvicorn's own startup/access lines, which were being dropped.
- `README.md` (configuration row, "Credential encryption" section, Docker env, the two "plaintext by
  design" notes), `AGENTS.md` (§4 layout, §5 credentials, §10 rule), `backend/rules/privacy.md`
  (classification row), `backend/.env.example`.

### Verified

- `pytest -q`: **177 passed** (168 baseline + 9 new in `tests/test_credentials_encryption.py`),
  CPython 3.11.14.
- Scratch SQLite and scratch PostgreSQL (`code_review_check_p16`): `upgrade` encrypts, a second
  upgrade changes nothing, `downgrade -1` restores the exact plaintext, `upgrade` re-encrypts; a NULL
  `api_key` stays NULL.
- No-key upgrade on a seeded database: exit `1`, error names `CREDENTIALS_ENCRYPTION_KEY`,
  `alembic_version` stays `0009`, the row is unchanged.
- `pg_dump` of the scratch database (22,621 bytes): `0` hits for the plaintext token or API key, `2`
  rows carrying `enc:v1:`.
- Live uvicorn against the scratch PostgreSQL: signup `201`, credential create `201` with
  `token_masked: ghp_••••••••stuv`, `?reveal=true` returns the exact token, raw row
  `enc:v1:gAAAAABq8F…` (147 chars for a 40-char token), startup log
  `Credential encryption: keys=1 rows=4 plaintext=0`.
- Rotation: `--dry-run` reported 1 + 1 rows, the real run re-encrypted them, and dropping the old key
  still decrypted every row. Copy script dry-run reported "2 plaintext credential value(s) in the
  source"; the real copy landed them as `enc:v1:`.

## Phase 14 — Container image — 2026-11-08

Plan: `docs/plans/phase_14_plan.md`.

### Added

- **`Dockerfile`**: multi-stage build (Node 20 compiles the SPA, Python 3.11 slim runs the API),
  producing one non-root image on `:8000` with the backend, the built frontend and `code-review/`.
  Starts one uvicorn worker (SSE is in-process), runs `alembic upgrade head` on boot, stores SQLite
  and uploaded foundations in the `/data` volume, and ships a `/api/health` healthcheck.
- **`.dockerignore`**: keeps `.env`, local databases, `node_modules`, `dist/`, tests and uploaded
  foundations out of the build context.
- **`FRONTEND_DIR`**: optional setting that mounts a built SPA at `/` (history fallback for
  client-side routes, real assets still 404 when missing). Unset in development, so Vite keeps
  serving the UI; the image sets it to `/app/frontend/dist`.

### Changed

- `/` and other non-`/api` paths serve the compiled frontend when `FRONTEND_DIR` is set; `/api/*`,
  `/docs`, `/redoc` and `/openapi.json` keep priority because the mount is registered last.

### Verified

- `pytest -q`: 167 passed, including the new mount/deep-link/asset test.
- `npm run build` green.
- Image built and run on a scratch volume: `/api/health` 200, `/` and `/reviews/1` return the SPA,
  hashed assets load, missing assets 404, and the Alembic schema is created in `/data/app.db`.

## Phase 13 — Existing GitHub comments and multi-round discussions — 2026-11-08

Plan: `docs/plans/phase_13_plan.md`.

### Added

- **Existing PR comments at ingest**: every review comment on the pull request is fetched, grouped
  by root comment and stored as a `GITHUB_EXISTING` thread with its full history, author, line and
  hunk — next to the AI findings, in the same workspace.
- **`thread_rounds`**: one row per inbound comment or queued reply (`drafting`, `pending_apply`,
  `published`, `resolved_no_reply`), so a thread can be discussed repeatedly without losing which
  message each reply answers.
- **`POST /api/reviews/{id}/sync`**: appends unseen replies as new rounds, creates threads for new
  top-level comments, ignores the authenticated account's own comments, and is idempotent by GitHub
  comment id.
- **`POST /api/reviews/{id}/rounds/{round_id}/decision`**: queue a round for publishing, close it
  without a reply, or reopen it.
- **Delta apply**: one formal review for unposted AI findings (with comment ids backfilled so replies
  thread correctly), then one `…/comments/{id}/replies` call per queued round. `replies_posted` is
  reported; a second apply with something pending publishes only the new work.
- **Workspace filter bar** with counts (`All`, `AI Findings`, `GitHub Threads`, `Needs Response`),
  origin-specific rails/badges, collapsible historical rounds, and a dynamic apply label.

### Changed

- **Discussing a closed round opens a new draft round** instead of silently appending to a published
  one, so an existing discussion can be answered with the copilot.
- An apply with nothing pending is a `409`; previously any second apply was refused, which made
  answering a new GitHub reply impossible.
- Prompts label external messages with their GitHub author and their round.

### Database

- `0009_thread_rounds`: `origin`, `github_root_comment_id`, `original_author`, `current_round` and
  `thread_status` on `review_threads`; the `thread_rounds` table; `round_number`, `is_external`,
  `author` and `github_comment_id` on `thread_messages`. Existing threads are backfilled with one
  round holding their last conclusion — nothing is dropped.

### Verified

- `pytest -q`: 168 passed, 12 of them added here — grouping, ingest, sync (reply, new root,
  self-author, idempotency), round decisions, delta apply, resolution and the GitLab notice.
- `npm run build` (tsc + vite) green.
- `0009` upgraded, downgraded and re-upgraded on `sqlite:////tmp/p13-verify.db`.
- Live run against a local GitHub/Ollama mock on a scratch database: ingest stored 1 imported thread
  (2 external messages) and 2 findings; a mock reply synced to round 2 (`0 new threads / 1 new
  round`); discussion + queue + apply posted 1 review with 2 inline comments and 1 threaded reply,
  backfilled root ids `9001`/`9002`; a new top-level comment synced as a new thread; the second sync
  reported `0 / 0`; an empty apply returned `409`. The UI showed `All (4) / AI (2) / GitHub (2)` and
  `Apply 1 pending reply`, which posted exactly one reply and then read `Everything applied`.

## Phase 12 — Accounts with private credentials — 2026-11-08

Plan: `docs/plans/phase_12_plan.md`.

### Added

- **Accounts**: `users` (email + salted PBKDF2-SHA256 password hash) and `sessions` (SHA-256 of a
  random cookie token, 14-day expiry). `POST /api/auth/signup|login|logout`, `GET /api/auth/me`;
  the session lives in an HttpOnly, SameSite=Lax cookie, so no token is ever exposed to JavaScript.
- **Ownership**: `user_id` on `version_control_keys`, `llm_keys`, `code_reviews` and `settings`
  (one settings row per account). Every route depends on `get_current_user` and scopes its queries;
  another account's key or review is a `404`, not a `403`.
- **Per-account credentials**: each account keeps its own GitHub/GitLab tokens and Claude/OpenAI/
  Ollama keys with its own active selection. Background jobs resolve keys through the review owner.
- Frontend: `AuthProvider`, `/login`, `/signup`, a `RequireAuth` guard, and the signed-in email plus
  sign-out in the nav.

### Changed

- Migration `0008_users_and_ownership` adds the two tables and the four `user_id` columns, then
  enforces NOT NULL and a unique `settings.user_id`. Existing rows are attached to a disabled
  `legacy@localhost` account (no usable password hash) instead of being dropped.
- `settings` is no longer a singleton: `get_or_create(db, user_id)`.
- The frontend only mounts `SettingsProvider` behind the guard, so a signed-out visit no longer
  fires an authenticated request.

### Verified

- Migration round-tripped on scratch SQLite and PostgreSQL (`upgrade → downgrade 0007 → upgrade`),
  including the legacy backfill (owner assigned, `verify_password(..., '!')` false).
- 152 backend tests pass, including `tests/test_auth.py` (hash round-trip, duplicate, weak password,
  bad email, wrong password, logout, 401 on every private route, hashed-at-rest sessions, expiry)
  and `tests/test_isolation.py` (cross-account keys, settings and reviews are invisible and
  unreadable); `npm run build` clean.
- Live: two accounts created over HTTP; B listed no keys, `needs_setup: true`, and got `404` for
  A's review, events, discuss and apply; A's review ran with A's GitLab + Ollama keys; logout made
  the same call `401`.
- Browser: signed-out `/` → `/login`; sign-up → `/setup` with the new email in the nav; sign-out →
  `/login`; signing in as the account that owns a review showed that review and no one else's.

---

## Phase 11 — Re-evaluated verdict & `#` autocomplete — 2026-11-08

Plan: `docs/plans/phase_11_plan.md`.

### Added

- **Verdict re-evaluation** (`app/services/verdict.py`): after a discussion submit, one extra model
  call reads every thread — original finding, latest conclusion, reviewer's last message, withdrawn
  marker — and returns `{verdict, confidence, rationale}`. The review's opinion is updated and
  returned in the same response.
- **`code_reviews.suggested_verdict_note`** (migration `0007_verdict_note`): one line explaining the
  opinion, surfaced under the AI opinion in the action bar.
- **`DiscussResponse.opinion_refreshed` / `warnings`**: tells the UI whether the opinion moved, and
  why it did not.
- **`#` mention picker** (`MentionMenu.tsx`): typing `#` in a composer lists this review's threads
  (ordinal, `path:line`, excerpt), digits filter, `↑`/`↓` move, `Enter`/`Tab`/click insert `#N`,
  `Esc` and blur close. The thread being edited is excluded.

### Changed

- `POST /api/reviews/{id}/discuss` now performs one review-level call in addition to the per-thread
  replies; the verdict pass is advisory — a provider error, timeout or unparsable answer keeps the
  previous opinion and adds a warning instead of failing the submit.
- The action bar shows the refreshed verdict, its confidence and the rationale; submitting reports
  "AI opinion updated to APPROVE (88%)" in the notice line.

### Verified

- 140 backend tests pass (8 new in `tests/test_verdict.py`: normalisation, prompt shape, refresh,
  failure isolation, unparsable answer); `npm run build` clean.
- Live run: ingest produced `REQUEST_CHANGES · 79`, a discussion submit moved it to `APPROVE · 88`
  with the rationale persisted, `opinion_refreshed: true`.
- Browser: typing `#` listed `#2 · app/services/token_verifier.rb:15 · **Low** — …`, `2` filtered
  to that one entry, `Enter` produced `Refer to #2 ` and closed the menu; the footer showed
  "Approve · 88%" with its rationale.

---

## Phase 10 — Provider credentials (GitLab + more LLMs) — 2026-11-08

Normalises credentials instead of keeping one GitHub token and one model's keys in `settings`, and
adds GitLab merge-request support. Plan: `docs/plans/phase_10_plan.md`.

### Added

- **`version_control_keys`** table: one row per token (`github` | `gitlab`), optional `base_url`
  for self-hosted GitLab, optional label.
- **`llm_keys`** table: one row per provider (`claude` | `openai` | `ollama_cloud` |
  `ollama_local`) with `api_key`, `base_url` and an optional `default_model`.
- **Migration `0006_provider_keys`**: creates both tables, adds `settings.version_control_key_id`
  / `settings.llm_key_id` and `code_reviews.vcs`, backfills existing credentials into rows, then
  drops the six legacy columns. Downgrade restores them from the active keys.
- **Keys API**: `GET|POST /api/keys/version-control`, `PATCH|DELETE /api/keys/version-control/{id}`,
  `POST /api/keys/version-control/{id}/test`, and the same set under `/api/keys/llm`. Secrets stay
  masked unless `?reveal=true`.
- **GitLab support** (`app/services/gitlab_service.py`): merge-request URL parsing (nested groups,
  self-hosted hosts), `GET /projects/:id/merge_requests/:iid`, paginated `/diffs` re-rendered as a
  unified diff, `diff_refs` captured for inline positions, notes/discussions/approve.
- **Provider dispatch** (`app/services/vcs.py`): `PullRef`, `parse_pr_url`, `fetch`, `fetch_diff`,
  `publish` — GitHub and GitLab behind one interface, with the mandated body in one place.
- **OpenAI transport** (`openai:<model>`): chat completions, `/models` listing, `response_format`
  JSON mode, `OPENAI_BASE_URL` override.
- **Credential resolution** (`app/services/keys_service.py`): active key first for the requested
  provider, otherwise the oldest key of that provider — so a review keeps working when the operator
  switches the active credential.

### Changed

- **`settings` is now pointers, not secrets**: `{version_control_key_id, llm_key_id}` plus a
  read model that resolves both into masked summaries. `needs_setup` is true until both resolve.
- `POST /api/settings` patch semantics: an absent field leaves the selection, an explicit `null`
  clears it.
- `GET /api/models` is built from the configured keys and returns `preferred` (the active key's
  `default_model`) instead of `ollama_mode`.
- `POST /api/reviews` resolves the token from the URL's host (GitHub or GitLab) and the model's
  credential from its prefix; `code_reviews.vcs` records the host for apply.
- Publishing: GitHub keeps one review with inline comments (and the 422 body-only retry); GitLab
  posts one note plus one discussion per finding and attempts an approval for `APPROVE`.
- `POST /api/settings/test-connection` now targets `version_control` and `llm` (the active keys).

### Removed

- `settings.github_token`, `claude_api_key`, `ollama_api_key`, `ollama_mode`, `ollama_base_url`,
  `ollama_model` — replaced by the two key tables.
- The `GITHUB_API_URL`-only endpoint configuration: a key may pin its own base URL, with the env
  var still acting as the default.
- The old `SecretField` component (the key manager replaces it).

### Fixed

- Migration `0006` is dialect-agnostic (`batch_alter_table`), so the schema round-trips on both
  SQLite and PostgreSQL; verified `upgrade head` → `downgrade 0005` → `upgrade head` on both.

### Verified

- Migration `0006` up/down/up on both SQLite and PostgreSQL, with the backfill producing one
  `github` key, one `claude` key and one `ollama_cloud` key (carrying the old default model) from
  a legacy settings row.
- 132 backend tests pass; `npm run build` passes (tsc + vite).
- Live run against a mock GitLab (`/api/v4`) and mock Ollama: an MR URL ingested with a converted
  unified diff, findings anchored to lines 14/15, `code_reviews.vcs = gitlab`, discussion worked,
  and Apply posted the mandated note plus one discussion per thread with
  `base_sha`/`start_sha`/`head_sha`/`new_path`/`new_line`, followed by `POST /approve`.
- Settings UI renders both families with masked secrets, active selection, per-key test and delete;
  the review header shows `GitLab · group/project!7`.

---

## Phase 9 — PostgreSQL as the application database — 2026-11-08

Plan: `docs/plans/phase_9_plan.md`.

### Added

- **`backend/scripts/migrate_sqlite_to_postgres.py`**: rake-style copy task. Applies migrations to
  the target, refuses a non-empty target without `--truncate`, copies parents-first in one
  transaction, re-attaches UTC on `timestamptz` columns, resets id sequences, re-counts both sides
  and rolls back on mismatch. Supports `--source`, `--target`, `--dry-run`.
- `tests/test_db_migration_script.py`: URL resolution, UTC coercion, refusal guards.
- Startup logs the resolved database and skills paths.

### Changed

- **PostgreSQL is the default** (`postgresql+psycopg://localhost:5432/code_review`); `psycopg` 3
  added to `requirements.txt`, `backend/.env` now points at the local database.
- SQLite remains supported — the test suite runs on a temporary SQLite file.
- README: requirements, `createdb` step, env table and a dedicated migration section.

### Fixed

- Naive SQLite timestamps no longer shift by the server's offset when copied into PostgreSQL.

---

## Phase 8 — Cross-referencing, verdict opinion & finalisation — 2026-11-07

Plan: `docs/plans/phase_8_plan.md`.

### Added

- **`#N` cross-references** in discussion messages: resolved to the referenced thread's file, line,
  original finding and latest conclusion, then appended to the model prompt as a "Referenced
  threads" block. Chips in the UI jump to that thread.
- **AI verdict + confidence**: the review contract accepts `{verdict, confidence, findings}` (bare
  arrays still accepted), stored as `code_reviews.suggested_verdict` /
  `confidence_percentage` (migration `0005_review_intelligence`) and shown in the action bar with
  a one-click "use it".
- **Summarise + prune pass** (`app/services/summarise.py`) before publishing: one GitHub-ready
  comment per thread, and a thread is withdrawn when the model conceded during discussion.
  `review_threads.summary` / `dropped` added.
- Migration `0005`: `suggested_verdict`, `confidence_percentage`, `summary`, `dropped`.

### Changed

- Publishing body is fixed to
  `Code review completed with {n} inline findings, discussed and verified by human - By Code Review Master`,
  where `n` counts the comments that survived pruning. The free-text summary field is gone.
- Withdrawn threads are excluded from the payload and surfaced as a warning.
- The summariser is best-effort: on failure, publishing falls back to the last message per thread.

### Fixed

- Dropped threads are reported in the apply response (`dropped[]`) and rendered with a `withdrawn`
  badge instead of silently vanishing.

---

## Phase 7 — Skill management & process visibility — 2026-11-07

Plan: `docs/plans/phase_7_plan.md`.

### Added

- **Skills tab (`/skills`)**: browse the library, upload a single `.md`/`.txt`, and manage **Core
  Skill Foundations** created from a folder or a `.zip` (single wrapper folder stripped, markdown
  only, traversal/symlink/size/entry-count guards, default foundation protected from deletion).
- **Foundation selection** per review, stored in `code_reviews.skill_foundation` (migration `0004`)
  and reused for that review's discussions.
- **Live progress over SSE**: `POST /api/reviews` returns `202` and the job streams
  `progress`/`done`/`error` events on `GET /api/reviews/{id}/events`, with history replay for late
  subscribers and orphaned `running` rows reconciled to `failed` at startup.
- **Copy context** action on each discussion card (`path:line` + diff hunk).

### Changed

- Review creation moved from a blocking request to a background job; cheap validation still
  happens on the request so bad input is a `4xx`, not a failed job.
- Progress text replaces the static "the model reads the diff…" placeholder.

### Removed

- The blocking ingest path from the HTTP request handler.

---

## Phase 6 — Ollama Cloud as the default & first-run guide — 2026-11-07

Plan: `docs/plans/phase_6_plan.md`.

### Added

- **Ollama Cloud** (`https://ollama.com`, bearer API key) as the default Ollama transport, with the
  local daemon kept as an explicit alternative. Migration `0003` adds `ollama_api_key` and
  `ollama_mode`, backfilling existing non-cloud rows to `local`.
- **`/setup` guide** shown instead of the dashboard until a version-control token and a model
  credential exist (`needs_setup` is server-derived).
- Distinct model-id prefixes `ollama-cloud:` and `ollama-local:`; legacy `ollama:` resolves to
  cloud.

### Fixed

- A review keeps its transport after Settings change, because the prefix is persisted in
  `model_used`.

---

## Phase 5 — Publish to GitHub — 2026-11-07

Plan: `docs/plans/phase_5_plan.md`.

### Added

- `POST /api/reviews/{id}/apply`: one GitHub review with inline comments (`path`, `line`,
  `side: RIGHT`), a verdict (`APPROVE` / `REQUEST_CHANGES` / `COMMENT`) and a summary body.
- Comment bodies come from the agreed conclusion of each thread, prefixed with
  `**AI Review Conclusion:**` when the thread was actually discussed.
- Applied reviews record the verdict and review URL and refuse a second apply (`409`).

### Fixed

- Anchors are re-validated against the **current** diff before posting; one invalid anchor makes
  GitHub reject the entire review, so a `422` retries body-only and surfaces a warning.

---

## Phase 4 — Interactive discussion — 2026-11-07

Plan: `docs/plans/phase_4_plan.md`.

### Added

- `POST /api/reviews/{id}/discuss`: bulk submit, one model call per thread via
  `asyncio.gather`, per-thread success/failure in the response.
- Reviewer messages are persisted before the model call, so a failed thread keeps its input and the
  draft can be retried.

### Fixed

- Discussion replies are plain prose — Ollama's `format: json` is applied to review generation only,
  otherwise the model was forced into JSON for chat.

---

## Phase 3 — Review workspace — 2026-11-07

Plan: `docs/plans/phase_3_plan.md`.

### Added

- Split-pane workspace: code context on the left, discussion cards on the right, linked selection
  and matching ordinals.
- Sticky action bar with verdict selection, bulk submit and apply.
- Dashboard listing of reviews with status, model and thread count.

### Fixed

- Stored diff snippets are rebuilt from the parsed hunk rather than trusting the model's quoted
  context.

---

## Phase 2 — Ingestion, anchoring & prompting — 2026-11-07

Plan: `docs/plans/phase_2_plan.md`.

### Added

- GitHub PR parsing and fetch of metadata + unified diff (`application/vnd.github.v3.diff`).
- Diff parser that skips lockfiles, minified/binary/generated files and vendored trees, and anchors
  findings to real RIGHT-side lines.
- Relevance-budgeted skill library loading and the review output contract (strict JSON findings).
- Review persistence: `code_reviews`, `review_threads`, `thread_messages`.
- Model dispatch for Claude and Ollama, with JSON extraction tolerant of fences and prose.

---

## Phase 1 — Foundation — 2026-11-07

Plan: `docs/plans/phase_1_plan.md`.

### Added

- FastAPI backend, React/Vite frontend, SQLAlchemy 2.0 + Alembic (`0001_initial_schema`).
- Singleton `settings` row with masked-by-default secrets, `GET`/`PUT /api/settings`,
  connection probes that return failures as data.
- Local-first model: nothing leaves the machine except the diff sent to the chosen provider.

---

## Housekeeping (across phases)

- **Reverted** — phase 18 (workspace panes filling the space above the action bar) was backed
  out at the operator's request. `SplitPane` keeps its `62vh`/`64vh` pane caps and
  `ReviewDetailPage` keeps `pb-44`; the `--action-bar-h` measurement in `StickyActionBar`
  is gone with it, and `docs/plans/phase_18_plan.md` was removed so the plan folder still
  describes only what shipped.
- **Fixed** — uvicorn's reloader always watches the working directory; the documented start command
  uses `--reload-exclude` patterns so editing a test does not restart the server mid-review.
- **Fixed** — database verification uses throwaway URLs. The real database is never deleted or
  truncated to "start clean" (see `AGENTS.md` → Database).
- **Added** — `AGENTS.md`: plan-first rule, architecture, conventions, definition of done;
  `docs/plans/phase_1_plan.md` … `phase_10_plan.md`; `README.md`; `.gitignore`.
- **Added** — folder-scoped rules: `backend/rules/` and `frontend/rules/` refine the root
  `AGENTS.md` for their area, and the next phase number is read from `docs/plans/` rather than
  hardcoded.
- **UI polish** — copy-file-path icon on the code panel, `Copy context` on the discussion card,
  open-in-GitHub link on the review title, AI verdict + confidence in the action bar.
