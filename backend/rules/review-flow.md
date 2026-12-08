# Review flow — ingest, progress, rounds, sync, publishing

Applies to everything under `backend/`. This is the product contract the whole app is built around;
root `AGENTS.md` §5 only points here.

## Ingest is a job

`POST /api/reviews` validates cheaply and returns `202`; the work runs in the background and streams
stages over `/events`. An exception the pipeline does not expect (a DB error, a bug in an importer)
is caught at the `run_ingest` boundary, rolled back, logged with its traceback, stored as `failed`
with the exception's first line only, and published as a terminal `error`. A review must never stay
`running`.

## Progress is a table, not memory

- Stages are rows in `review_events`. `progress.publish` owns a short session and never raises;
  `subscribe` polls `seq > last` every 0.5 s and yields `None` for the keep-alive. A late client
  replays from `seq=1`, and `MAX_EVENTS_PER_REVIEW = 200` prunes old rows on insert.
- Locally the ingest job is an `asyncio` task. In serverless mode it is a Starlette **background
  task**, because `asyncio.create_task` dies with the response. The `vercel` SDK is not a dependency
  (it needs pydantic ≥2.12).

## A large diff is reviewed in parts, never truncated

`review_units.plan_units` is the only decision point: a diff whose rendered files fit
`diff_max_chars` is **one** call (its own verdict is the review's), and anything past that is packed
into parts of whole files of at most `review_unit_chars`, at most `llm_review_concurrency` in
flight. Never split a file; a file larger than a part gets a part of its own and loses whole hunks
from the end, with the count stated in the prompt and in `code_reviews.notes`. A first hunk that
alone overflows is cut mid-hunk (nothing else could be shown) and reported the same way.

Each part is a normal `ingest` call: same system prompt, `part i of n` in the user prompt, its own
`llm_calls` row. Anchoring stays global — every finding is anchored against the full parsed diff,
so a part can never introduce an anchor the diff does not have. After anchoring: dedupe per
`(path, line)` keeping the longest body, then cap at `review_max_findings` by severity. A review
with more than one part gets one extra `verdict` call over the merged findings, because no part saw
the whole change; if it fails, the opinion stays empty and the review is still `draft`.

Partial failure is not a failed review: the parts that landed are published as `draft` with one note
per failed part naming the files it did not cover. Every part failing is a failed review, exactly as
a single failed call always was.

## A watch reviews the delta it already fetched

`watch_service.tick` is the only caller of `vcs.compare`. Per enabled watch it fetches the PR head,
and — when it moved — claims the delta with a compare-and-set `UPDATE … WHERE last_seen_commit_id =
<old>` issued in the same transaction as `create_running_review`, so two ticks cannot both insert a
review (`UNIQUE(watch_id, commit_id)` is the second guard). It then hands `execute` the PR and the
`compare(old…new)` diff it already has: a delta review must never refetch the whole change, and the
one place that still reads the full diff is apply's anchor re-validation, which is correct because a
delta's lines are a subset of the pull request's.

`last_seen_commit_id` advances at creation, not at success: a failed delta review is visible as
`failed`, the watch keeps moving with later pushes, and the operator can re-run that URL by hand.
A watch with no base (`NULL`, e.g. created from a review that never fetched) adopts the current head
on its first check instead of reviewing the whole PR by accident.

The scheduler is the deployment's, not the service's: locally the lifespan starts an asyncio loop
(never when `SERVERLESS=true` or `WATCH_INTERVAL_MINUTES=0`); serverless uses
`POST /api/watches/tick` from `vercel.json`'s cron, which runs its reviews inline so they survive the
response. A tick never holds a transaction across the ingest: the review row is committed first, then
`run_ingest` opens its own session like any other ingest.

`POST /api/watches/{id}/check` is the same claim on demand — `claim_delta` is the one implementation,
and the route schedules the ingest instead of awaiting it, so the click answers `202` with the review
id and the workspace streams its progress. `enabled` gates the tick's poll only: a paused watch can
still be checked by hand, and a check never resumes it. One head, one review, either way — the CAS
claim and `UNIQUE(watch_id, commit_id)` are what make a double click a no-op.

## Startup differs by mode

- Local and Docker: `init_db()` (alembic upgrade head) and `fail_orphaned_reviews()` at startup —
  one long-lived process owns every job, so a leftover `running` row cannot finish.
- `SERVERLESS=true`: neither. Migrations are a release step, and another instance may own the
  review. Reads call `mark_stale_running_reviews()` (10 minutes > `maxDuration`), which fails the row
  and publishes a terminal event. Never run `fail_orphaned_reviews()` where instances share a DB.

## Anchoring is mandatory

Store a finding only if it maps to a real RIGHT-side diff line, and rebuild the stored `diffHunk`
from hunk context — never the model's quote. Re-validate anchors at apply time. On GitHub a rejected
review is a `502`; there is no retry (the body-only retry disappeared with the review body).

## Threads are one kind, with rounds

- `origin` is `AI_GENERATED` or `GITHUB_EXISTING`; `github_root_comment_id` is the PR thread id (set
  at ingest for imported threads, backfilled from the review's comments after the first apply for
  AI ones).
- Every inbound comment opens a `ThreadRound`: `drafting` → `pending_apply` → `published` or
  `resolved_no_reply`. Discussing a closed round opens a new one. An imported round 1 is `published`
  because it already exists on GitHub; an AI round 1 is `drafting` (undecided) and is not published
  until the reviewer accepts it.
- Two decisions, and only an accepted round can be published: **accept** (`pending_apply`; one
  round-scoped model pass writes the GitHub comment, and the reviewer may save their own wording)
  and **push back** (`resolved_no_reply`, plus `dropped` on an AI round 1). `publish`/`resolve` are
  aliases. Apply posts the accepted text and never rewrites it; only a thread without accepted text
  falls back to the summarise-and-collate pass.
- **Bulk decisions reuse those rules, not a parallel copy.** `POST /reviews/{id}/rounds/bulk-decision`
  loops `apply_service.decide_rounds`, which calls `decide_round` per round and collects a
  `skipped: [{round_id, reason}]` list instead of failing the request — a published round, an
  unknown id, or a round with nothing to post must not sink the other twenty. The one deliberate
  difference is the wording: a bulk `accept` passes the round's existing draft (`final_summary`, else
  the copilot's last message) in as the summary, so no model call runs per round; a single Accept
  still re-summarises. Both endpoints therefore need the same status checks, and a new rule about
  who may decide a round belongs in `decide_round`.

## The AI opinion can be argued with

`suggested_verdict` / `confidence_percentage` / `suggested_verdict_note` are advisory: ingest (or the
merged-findings pass) writes them, a discussion round re-evaluates them, and a push-back contests
them. `POST /reviews/{id}/verdict/pushback` sends the reviewer's argument plus the same review state
through one `pushback` call: an **agreeing** answer rewrites the opinion, a **disagreeing** one is
recorded and changes nothing. Every exchange is a `verdict_pushbacks` row, newest first on
`GET …/verdict/pushbacks`. It never publishes and never touches the apply gate — the reviewer still
picks the event; a comparison review, a `running` review, or a review with no opinion is `409`, a
missing key is `422`, and a failed or unreadable answer is `502` with nothing written.

## Discussion has two transports

`POST /discuss` (JSON) answers everything behind one gather and keeps the reviewer's message even
when the model fails; `POST /discuss/stream` (SSE) streams per-thread deltas and writes each
thread's user + assistant messages **atomically on completion** — a failed or client-aborted
thread persists nothing, the draft stays client-side, and `done` is never sent on abort. Both
share `discussion.prepare_discussion`, which appends the incoming question to the prompt as a
transient tail because the streaming path may never persist it.

## Sync is idempotent by comment id

`thread_sync.known_comment_ids` covers roots, round inbound and published ids, and
`thread_messages.github_comment_id`. Identity is never the author: the operator replies from the
same GitHub account the token uses, so a comment is this review's own only when its
`pull_request_review_id` matches the id in the review's `github_review_url`. Sync heals AI threads
whose root id was never stored by matching the posted text. Apply posts only `pending_apply` rounds;
an apply with nothing pending is a `409`. Imported discussions and replies are GitHub-only.

## A comparison is a sibling review, and it never publishes

`POST /api/reviews/{id}/compare` creates a second review of the same PR with
`parent_review_id`/`trigger='comparison'` and the primary's `commit_id`; the pipeline keeps that
commit (warning when the head moved) and skips the PR-comment import, so the second run is
findings-only. `comparison.merge` buckets the two finding sets: same file, at most two lines
apart, and either the same normalised key or the identical line — `both` is evidence, not a score.
Apply on a comparison review is a `409`; accept and apply the primary.

The one way a comparison's finding reaches the PR is `POST /{id}/comparison/adopt` (phase 75): it copies
the named comparison threads into the **primary** as `PENDING_APPLY` threads whose `source_review_id` is
the comparison review, deduping on `(file_path, norm_key)`. The comparison still has no publish path —
"one review publishes" survives because the copy lives in the primary, and the primary's Apply anchors,
summarises and posts it like any accepted finding.

## Skill sets layer over a foundation — they are not copies

A foundation replaces the whole rule folder, so an addition used to mean copying all 42 files. A
review instead names one base foundation plus any number of **sets** (`code_reviews.skill_overlays`, a
JSON list of foundation ids) and `skill_loader.load_bundle(..., overlays=[…])` merges them when the
prompt is built:

- keyed by **relative path** — a set file at `references/x.md` replaces the base file at the same
  path; a path the base does not have is added;
- the base entry file (`SKILL.md`) still leads, because entries are detected at the merge root;
- nothing is written to disk, so the base keeps tracking its source (`SKILLS_DIR`, the library
  source, the next update).

Three things this costs, and the rules that follow from them:

1. **The budget is shared.** Sets are cheap on disk and not free in the prompt: they compete for
   `SKILLS_MAX_CHARS` with the base references, so a large set can evict a large base file
   (`references/frontend-review.md` is 39k). Keep a set to a handful of rules, and raise the budget
   rather than adding a big set if both are needed.
2. **The common-root strip bites.** `create_foundation_from_files` strips a directory every uploaded
   file shares, so a single-file upload of `references/x.md` lands as `x.md` at the root and *adds*
   instead of replacing. To replace, upload inside a wrapper directory (`set/references/x.md`).
3. **Resolution is early and loud.** `create_running_review` calls `skills_service.overlay_paths`, so an
   unknown set is a `422` on the request; at prompt time a set that has since been deleted degrades to
   "base only" rather than failing the review. Re-runs carry the source review's sets forward, like
   `include_fix`.

## A re-run is a new review that points back

`POST /api/reviews/{id}/rerun` (phase 63) creates a **new** review from the source's `pr_url`,
`model_used` and `skill_foundation`, with `parent_review_id` set and `trigger` left `NULL` — the same
"the operator started this" meaning a hand-started review has. Never reset a row in place: its
threads, rounds and `applied` state are the record of what was published. The new review fetches the
PR itself, so it analyses the head at that moment and the skill library installed at that moment;
`rerun_review()` owns the guards (source still `running` → `409`, comparison → `409`, another
running review for the same PR → `409`, no recorded model → `422`), and re-running a re-run extends
the chain rather than looping.

Phase 66 adds two things to that call. A body may name the **model** to spend (defaulting to the
source's `model_used`) and `audit_declines` (default `true`): the new review then re-reads every
finding the source **conceded** — dropped, closed with no reply after a pushback, or resolved after an
inbound reply — and stores `correct` / `reopen` / `unclear` per finding in `decline_audit`, shown as a
card. It skips a finding nobody argued with and one we answered after their pushback, and skips a file
that is no longer in the diff. Advisory only: nothing is re-filed or published. The audit reads what
the app recorded, so a decline that was never synced is invisible — sync GitHub replies, concede the
thread, then re-run. `NULL` means "no audit ran", which is not "nothing was declined".

## A turn numbers the pass, and it stays private

`code_reviews.turn_number` (phase 67) is 1 for a review the operator started and `parent.turn_number
+ 1` for anything created from a parent — a watch delta or a re-run. It is derived once, at creation,
so deleting a middle review cannot renumber a chain.

The turn is **ours** (phase 69). It is recorded on the round, not rendered for the PR author:

- `thread_rounds.published_turn` is set when a round publishes — the inline findings of a review and
  every reply — so a query answers "which pass posted this" without reading a comment body.
- `apply_service._with_turn` appends only a hidden marker to the published body:

```
**Medium** — the gate reads the derived flag …

<!-- cr-turn:2 review:61 -->
```

Two rules follow. The marker is added at publish, never to the draft the reviewer approves, so what
they read and what is stored stay clean; and the helper is idempotent on `<!-- cr-turn:`, so an apply
that retries cannot stack markers. A **visible** footer was phase 67's mistake: it published our
bookkeeping, which is why the turn now appears only in the app (`Turn N` in the header, `turn N` on a
published round).

## A prior turn's comment is its own kind, and its decline is auditable

Import files a PR comment as `GITHUB_EXISTING` — except a comment this tool published, which carries
the hidden `cr-turn` marker (phase 69). Phase 71 reads it back: `origin = PRIOR_REVIEW` with
`source_review_id`/`source_turn`, and the marker is stripped from the stored body. The workspace has a
**Previous review** tab for those; they are **not** part of AI Findings, because they are not this
review's work. Rows imported before the change are fixed by
`scripts/backfill_prior_threads.py --dry-run|--`.

The decline audit reads two records, not one:

- the parent review's own state — dropped, closed with no reply, resolved after an inbound reply;
- the replies **this** review imported, keyed by `github_root_comment_id`. A published finding whose
  last external message is not from the comment's author is a finding we never answered — a decline —
  even when the parent never synced that reply. `evidence_from_imports` builds it; a reply authored by
  us means we answered and is not a decline.

## A review can be asked not to propose fixes

`code_reviews.include_fix` (phase 64, default `true`) decides whether findings prescribe a remedy.
It is read at both places a comment body is written: `prompts.build_output_contract(include_fix)`
for ingest and `summarise.build_round_contract(include_fix)` for the round summariser. Both build
their variant by swapping **one clause** in the contract — never a second copy of the prompt — so the
fix-on text stays byte-identical and the two variants cannot drift. The flag is set when the review is
created and cannot retroactively un-write text; start a review (or a **Review again**) with it off
instead of flipping it afterwards.

## Deterministic checks run before the model

`checks_service` packs are data (id, rules) and off unless `settings.check_packs` lists them. Hits
are anchored through `anchor_findings` on added lines only, stored as `origin='CHECK'` threads, and
capped per pack; a model finding on a check's line loses the dedupe because the check is certain.
The user prompt lists the reported `path:line` pairs, and the review note names the counts. Key
patterns skip test/fixture/mock paths — that is the v1 false-positive control.

## Policies ride the watch tick

`watch_service.tick` evaluates every enabled policy after the watches; serverless uses the same
`POST /api/watches/tick`, so there is no second scheduler. A matching `needs_review` cached row
with no linked review is claimed with a compare-and-set `cached_prs.policy_claim_at`, then a review
is created with `trigger='policy'` and `policy_id`. `max_active` counts that policy's
`running|draft|in_discussion` reviews; a failed creation releases the claim, and a stale claim
expires. A policy does **not** auto-create a watch: a watch spends outside `max_active`.

## The inbox keeps reviewed rows reviewed

`cached_prs.status` is the user's latest own action (`approved`, `request_changed`, `commented`) or
`needs_review` when there is none. A later reply never rewrites that status: it only sets
`has_unread_replies`/`unread_replies_count`. `needs_attention` means `status = 'needs_review' OR
has_unread_replies`; `GET /api/inbox?attention=true` and the navbar badge both use that set. Rows
needing attention sort first and reviewed clean rows sort last. `status=reviewed` is a filter-only
token matching the three reviewed statuses — `reviewed` is never stored. Discovery is windowed:
sync only searches PRs created in the last two calendar months, so an older cached row leaves the
inbox on the next sync.

## Findings carry a normalised key

`review_threads.norm_key` (revision `0021`, backfilled) is the first twelve lower-cased,
severity-stripped words of the finding. Search is a portable `LIKE` on that key plus assistant
text — no FTS, so both engines behave alike. "Seen before" means same repository and same key;
the recurring panel groups by repository and key in SQL. Copy says "similar", never "duplicate".

## Publishing is inline comments only

The review is created with no `body`; the comments carry the findings. Nothing to publish is an error
(`422` when pruning leaves nothing, `502` when GitHub rejects): never an empty review, and dropped
threads are never posted. One exception: an `APPROVE` with nothing pending is an approval with no
comments — the PR is the whole message. An approval is a **state change on the pull request, not pending content**, so a review that
already published a `COMMENT` may still approve (phase 45); `approval_published` on `code_reviews`
records that it did, and a second bare approval is `409`. `COMMENT`/`REQUEST_CHANGES` with nothing
pending keep the old errors (`409` when applied, `400` otherwise). The AI opinion is refreshed after
each discussion submit; a failed pass keeps the previous verdict and warns.
