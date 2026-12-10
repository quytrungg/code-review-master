# Workflow engine: events and runs

Every rule here came from a review comment on a merged pull request in `Thinkei/workflow-engine` in the two
months to 2026-12-10. The mechanism named in the rule is what settles the claim; the class and the line are
the evidence.

## How an event finds its time

- `ActionEvent#process!` computes `run_at` from the `resource_context` **snapshot** the event was created
  with. A later trigger that re-times the run cannot move an event that is already queued, because the
  rescheduler only updates rows that exist. A "stale date" finding therefore names the gap: the interval
  between the create and the trigger commit, and the absence of a re-read under the run lock.
- `run_immediately_in_window?(nil)` returns **true** (`action_event.rb`): a nil `run_at` publishes at once,
  and that is the designed behaviour for an event with no reference date. Do not ask for a nil guard here;
  ask what the reference date was and whether the trigger was supposed to supply it.
- A `create_task` or `send_notification` timed relative to a field the trigger does not supply has no
  source for its due date and runs immediately. Publish does not examine schedule references, so this
  passes validation silently — the finding is real when it names the field and the trigger.
- `trigger_within` is stored in **seconds** and `Duration#to_i` is seconds, so the day divisor is
  `1.day.to_i`. A "unit mismatch" claim on an anniversary offset is refuted by the column type.
- `next` inside a block is not an early return from the method. Where that block is the method's last
  expression, `next` ends the method's value — as in `TriggerEvent#poll_and_reschedule`, where the
  reschedule is deliberately skipped once the run is destroyed.

## Flags gate a publish, not a chain

- `process!` returning early before `create_next_event!` ends a schedule's chain permanently: the schedule
  stays `active`, and turning the flag back on does not resume it until the definition is republished. A
  flag check that guards a publish belongs **after** the next event is queued; only `published?` may stop
  the chain.
- `WorkflowKeyDates.enabled_for?` reads the flag for `state.workflow_definition.organisation_id`, which for
  the default definitions (leave, expense, timesheet) is the **system** organisation, while `TriggerEvent`
  gates on the event's own organisation. The two paths can therefore disagree for one run; name both
  reads before calling one of them a defect.
- `already_ran_for_sub_resource?` returns true when `sub_resource_key` is nil, and that key is nil whenever
  the sub-resource flag is off. A yearly-date trigger added to the once-per-sub-resource list is therefore
  skipped for every organisation with the flag off — a flag-off behaviour change, not a guard.
- A flag that gates logging rather than the effect loses the evidence: `stopped!` writes `alert_code` only
  while `workflow_run_failure_alerts` is on, so a summary reading `alert_code` reports "other" for a run
  that stopped for a missing recipient. Log the stop code unconditionally and gate the alert.

## Skips, stops and what the run does next

- Action events are **outgoing publishes**; run progress comes from trigger events. A skipped action does
  not hold the run by itself. The stall claim is only true when a named later step waits on that action's
  outcome — form completion, a one-on-one, an approval — so quote that step.
- A notification is skipped only when the manager is its sole recipient; `request_approval` still runs with
  its backup approvers. Read the publisher's recipient groups before generalising a skip rule.
- Per-action knowledge belongs in the publisher. A shared constant listing action names
  (`PRIMARY_MANAGER_ACTION_NAMES`) both drifts and misses actions the factory routes by payload — the
  reviewed change was declined on exactly that ground, so propose the publisher-side hook, not a longer
  list.
- A skip must be idempotent. `skip_for_missing_primary_manager!` creates an attempt and logs
  `action_skipped`; without the existence check a redelivery duplicates both. When you report an
  atomicity gap, name the transaction and the retry that exposes it.
- Every stop goes through `WorkflowInstance#stopped!(reason:)`, which always records a reason. A
  `Condition not met.` inference that outranks a recorded stop reason is a product decision, not a bug —
  quote the spec that pins the priority before asking to invert it.
- Stop reasons are persisted English literals matched **word for word** by the frontend `REASON_MAP`. A
  request to translate or reword one changes a stored value and breaks that match; the finding is only
  valid against the storage contract, not the locale file.

## Sub-resource keys

- A sub-resource key is a string column (`db/schema.rb`), and comparison is by string equality. An integer
  year compared against `'2024'` never matches, so a once-per-year guard silently never fires — check the
  column before writing the comparison claim either way.
- Keys carry their field: `certification_id:9702`. Legacy rows hold the bare id, and a run bound under the
  old form is not skipped for another certification's events. When a change alters key parsing, look for
  rows written by the previous format before accepting it.
- Adoption is a destructive step. `adopt_unbound_waiting_instance` stops every other unbound waiting run
  that matches the identity; it runs inside the event path, is not locked, and has no unique constraint, so
  two concurrent events can adopt the same row or create two keyed runs. Report the missing lock as the
  defect, and say that the stops are a side effect the PR description must carry.

## Locks, transactions and the no-I/O rule

- The engine must not block on I/O inside a run lock. `process_next!` wraps `process!` in a transaction and
  the key-dates path takes `workflow_instance.lock!`, so a blocking gRPC call with retry sleeps inside that
  lock holds a row and a connection for seconds. Resolve recipients before the lock, or pass them in.
- A wrapper that rescues inside the outer transaction commits what the raise was meant to roll back.
  `ResourceQueuedEvent.inherited` rescues every exception from `process!` into `handle_error`, which only
  logs, so an explicit savepoint is what actually rolls the stop back. A "why is this transaction here"
  question is answered by that rescue chain.
- A rescue that turns an error into "not skipped" hides a broken rule on the stop path. Fail-safe is right
  for a read; on a write path, report the error through the repo's error reporter or let it propagate.
- Reading a set of rows and then writing them one by one is not isolation. `reschedule_actions` loads all
  queued events first, and a stop inside the loop deletes them in the database while the loop keeps
  iterating the stale array — the finding is "stale in-memory set after a destructive write", not "missing
  transaction".
- A scheduled action that fires between the row lock and the re-time (`SKIP LOCKED`) is not re-timed.
  Skipping in-flight rows is deliberate; the defect to look for is a row that was never locked and updated
  after it had already run.

## Summaries and the run log

- `RunSummaryBuilder` reads flags, attempts and payload keys to infer an outcome. Every inference must
  name its evidence: `missing_recipient_stop?` reads `alert_code`, which is written only with the alerts
  flag on; a retry claim must compare against the counter `ActionEventAttempt#process!` actually uses
  (`total_failures <= max_retries`), not `failures < max_retries`.
- `recipient_member_id` scans `RECIPIENT_KEYS`, which includes `requester_id` and `sender_id`, so a
  non-recipient step reads as "sent to the requester". A "wrong recipient" finding quotes the payload key
  and the step's action type.
- The builder catches every `StandardError` and returns `{error: true}` with a 200. A silent summary is a
  real finding when the failure is a code path (nil access, bad payload shape), and the fix is to report
  it, not to widen the rescue.
- A summary constant that duplicates a model constant (`WAIT_NODE_INVOKED_TRIGGER`) drifts; reference the
  model's constant.
- A list query builds its per-status subqueries from `WorkflowInstance.all` while the outer query filters
  by definition and organisation. Correct output, table-sized cost: the subquery must start from the
  filtered scope.
