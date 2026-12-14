# Why today's findings were declined — 2026-12-14

Every finding the reviewer published today and the author declined, read by hand, with the reason taken
from the author's reply. The point of the count is to aim the next change at the real failure: the
reviewer's judgement was rarely the problem; its **evidence** was.

Source: the 54 answered findings the learning pass read (`code-review` foundation, 18 reviews,
`Thinkei/{reports-service,employment-hero,frontend-core,workflow-engine}`). Declined: 23.

Two of the 23 are not this reviewer's at all — they carry a `<!-- guardrail-finding:ux/copy:… -->`
marker and were imported from another producer — so the table covers the **21** that are ours.

| Reason | Count | Share |
| --- | --- | --- |
| The mechanism it called missing is already there | 9 | 43% |
| The ticket, AC or plan specifies the behaviour | 8 | 38% |
| Intentional design / out of scope for the diff | 2 | 10% |
| A rule the library already carries was ignored | 2 | 10% |

**17 of 21 (81%) were declined because the finding did not read the line that settles it.** Not because
the claim was a matter of taste, and not because the reviewer was too harsh — because a guard, an
initializer, a serializer, a data flow or an acceptance criterion had already answered it.

## The mechanism it called missing is already there — 9

| Finding | What settled it |
| --- | --- |
| `workflow_definition.id` dereferenced after an existence check | `check_workflow_definition_exists!` raises `RecordNotFound` (404) before the dereference |
| Wrong parent version for a nested action id | `WorkflowDefinition` is one row per workflow; versions live on states/actions and are read via `for_version(parent.version)` |
| Payload schema accepts `null` for a boolean | the schema's `boolean` rejects `null` and strings; handler and snapshot treat only `== true` as on |
| `answers` hash read before it is fully populated | `answers` is only read when no owner matched, and then every pair has been evaluated |
| Due-date fields lost when `schedule_number` is zero | `number_day`, `date_relation`, `date_type` are compared separately from the delay fields |
| 3s budget with no per-call deadline | `config/initializers/grpc.rb` sets a 1s client timeout (10s in dev) with `max_retries: 0` |
| `guarded` swallows errors into `UNKNOWN` | an unknown answer yields a `may_share_member` finding, never a false negative; the cache only avoids repeating a failing call |
| `before_snapshot` taken after the update | it is taken at `update.rb:26`, before `update_workflow_definition_with_json!`, so it reads the pre-update version |
| `TopBar` defaults `isOwner` to false and could hide a button | `TopBar` has one production render site, which passes the prop; the default is the planned safe design |

## The ticket, AC or plan specifies the behaviour — 8

| Finding | What settled it |
| --- | --- |
| `readonly?` blocks `touch` and counter updates | the plan asks for model-level append-only; DB enforcement is out of scope |
| A step created from `{}` counts as before-false | specified behaviour; `changed_by_id` is nullable so a missing member id cannot fail the save |
| New tracking call runs on save-and-publish | flag-gated by where the ref is written (AC 4.4: no overlap tracking property when off) |
| Spinner shown while a re-check is pending | intended, and keeps older conditions from showing (AC 1.8) |
| Trigger display name lowercased mid-sentence | the task's copy table asks for the lowercased `trigger_display_name` (AC 1.3) |
| First group kept past the truncation limit | AC 1.7 requires always showing at least the first group |
| Spinner hidden for owners during the rename-flag load | matches the task's "wait for the column-rename flag before deciding" |
| New route has no feature gate | AC 4.5 requires the check to answer with `workflows_duplicate_action_detection` off; the flag only gates the frontend |

## Intentional design / out of scope — 2

| Finding | What settled it |
| --- | --- |
| Two overlap paths pick different initial triggers | by design: saved definitions use the initial transition, the editor uses the flagged initial-trigger node |
| Custom condition with `apply_to` but no `option_value` is dropped | intentional: the overlap check reads only fully written rows; the saved payload is unchanged |

## A rule the library already carries was ignored — 2

| Finding | Rule it contradicted |
| --- | --- |
| "`t` is used here but is not imported" (4 runs, 1 decline) | `frontend-review.md`: "Reference the global SWC `t` macro directly; never import `t`" |
| "Style preference" on a return type | the library forbids findings a formatter or lint decides — the model wrote "Style preference" in the comment itself |
| ("Low, a question for the author" on the trigger helper) | the library: a question is not a finding |

## What this changes

- **Nothing new for the 17 evidence failures.** `rule-verification.md` already says all of it ("The
  mechanism you call missing", "The change's own contract decides first", "Semantics at the pinned
  version"), and phase 80 added the domain facts this day kept re-litigating (guard order, `for_version`,
  schema `boolean`, the gRPC initializer, `dpf:` owners, paging metadata). Repeating them as more prose
  is not the fix.
- **The `t` claim becomes a decision, not advice** (phase 82): a filter drops it before the review is
  published and says so in the notes.
- **The rejected style and question findings are the honest next target.** They are self-contradicting
  to a reader and both are already forbidden, so a prompt-level "severity is not a hedge" line, or a
  second filter entry once one of them is decidable mechanically, is where the next gain is.
