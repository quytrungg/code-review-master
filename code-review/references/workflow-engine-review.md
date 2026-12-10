# Workflow engine domain review

The entry point for a change in `Thinkei/workflow-engine`, in the workflow-engine code of
`employment-hero` (publishers and `Application::*`), or in the `heroFlow` module of `frontend-core`. Read
the orientation map, then the subject files the change touches — and nothing else. Each bullet is one rule;
where a rule conflicts with the code under review, the code wins.

## Orientation

Read this before the rules, because most engine defects are a value that is right in one of these layers
and missing in the next.

- **A definition is a versioned JSON document.** `WorkflowDefinition` loads `states`, `transitions` and
  `actions` from JSON through `WorkflowDefinitionJsonLoadable`, which registers rows into
  `transitions_by_key` / `actions_by_key` at create time. A save bumps the version, and the version's
  summary fields (`created`, `closed`, `max_version`) are part of the same write.
- **An application is a trigger catalogue.** `WorkflowApplication` holds a `resource_schema`, the stored
  trigger types built from the payload schema files in `app/payload_schemas/applications/<app>.json`, and
  the editor properties the serializer emits. Trigger metadata (`dpfFields`, `conditionFilters`,
  `operatorFilters`, `allowedActionTypes`, `requestOnlyVariables`, `initiate_only`) lives there.
- **A run is a sequence of events, not a state machine call.** `WorkflowInstance` owns the state; work
  happens in `WorkflowEvent::TriggerEvent`, `ActionEvent`, `ScheduleExecutionEvent` and
  `ResourceEndedEvent`, each queued with a `run_at` and processed through `ResourceQueuedEvent`.
  `ActionEventAttempt` records each downstream call and its retries.
- **Publishers own per-action knowledge.** `ActionEventPublishers::Factory` routes an action by its payload
  (`notification_type` picks `NotificationPublisher`, and so on). The shared `ActionEvent` must not grow
  per-action branches.
- **Schedules are rows, not definitions.** `WorkflowSchedule` carries `status` (`active`, `paused`),
  `resource_type`, `schedule_params` and `resource_filter`; `ScheduleExecutionEvent` keeps the daily chain
  alive by queueing the next event.
- **The main app supplies the payloads.** Publishers in `employment-hero` send the event context over
  Kafka; the engine reads it, the frontend edits definitions, and the DPF (data-pipeline field) lists in
  the schema decide which details later steps can use.

## Choose from the change, not the title

| Read | When the change touches |
|------|-------------------------|
| `references/workflow-engine/events-and-runs.md` | a `WorkflowEvent::*` class, `WorkflowInstance`, run scheduling and re-timing, stop reasons, run summaries, condition evaluation, sub-resource keys, or a lock/transaction in an event path |
| `references/workflow-engine/definitions-and-applications.md` | `WorkflowDefinition*`, `WorkflowApplication`, a `payload_schemas/*.json`, trigger metadata (`dpfFields`, `dpfSuppliedVariables`, `allowedActionTypes`, `requestOnlyVariables`, `initiate_only`), the definition editor's validation, publish/unpublish, or an audit trail |
| `references/workflow-engine/heroflow.md` | the `frontend-core` module `apps/hr-web-app/src/modules/heroFlow`: the workflow list, the definition editor, run logs, approvals, and the `workflow_*` API calls |

## Rules for the choice

- Cap the set at two subject files. A change that needs three is usually an engine change plus a frontend
  change; split it and say so.
- The engine is a shared platform: a rule that names a class, a constant or a column is a rule about every
  application on it. Never write a rule that only holds for leave, expense or onboarding without naming the
  application it holds for.
- A change to a payload schema has a companion change in the main-app publisher and often a frontend
  change. Name the companion, and treat the companion being absent as a finding only when the gap breaks
  the change in front of you.
- The repository carries its own agent rules (`.claude/rules/*.md`, `CLAUDE.md`, `AGENTS.md`). Where they
  conflict with this file, the repository wins; say which one decided.
- Write the subject files read into the step ledger.
