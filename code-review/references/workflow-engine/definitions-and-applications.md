# Workflow engine: definitions, applications and the editor contract

Rules drawn from the review comments on merged `workflow-engine` pull requests in the two months to
2026-12-10. A payload schema is an API: the editor, the main-app publisher and the run all read it.

## A payload schema is a contract with three readers

- `dpfFields` is what the step-detail picker offers, and it must list only keys the event really carries.
  Adding a field unconditionally offers it to organisations whose event does not send it; the finding
  quotes the publisher that omits the key.
- `dpfSuppliedVariables` is what a recipient picker resolves against. When it lists fewer keys than
  `dpfFields`, a recipient chosen from the missing set resolves to nothing and stops the run with
  `missing_recipient`. Compare the two lists in the same change.
- A `display_name` must be a **locale key**. `WorkflowApplicationSerializer` runs `I18n.t` on it, so plain
  English renders as "Translation missing" in the editor, and a missing `en-AU.yml` entry leaves a picker
  chip with no label. Nine tagged person fields across four applications were declined for exactly this.
- `wf:isDpfIncludedVariable` marks a field as snapshot-eligible. The repository's own DPF rule requires an
  explicit confirmation in the PR body for personal or health-adjacent fields, an alias key
  (`wf:dpfVariableAliasKey`) for non-readable enum codes, and a same-change update of the main-app mirror
  fixture (`spec/fixtures/workflow_engine/trigger_dpf_fields.json`). A missing mirror is drift, not style.
- Renaming or retyping a `resource_schema` property breaks every already-published workflow that
  referenced the old name, because `condition_expression` is validated only at save/publish time. A rename
  is a migration with a backfill or a version gate, never a metadata flip.
- Copying one field list into sixteen triggers means every change edits sixteen places by hand. The
  reviewer's ask is one shared base merged at load time (`merge_trigger_types` in
  `app/models/application/base.rb`), or a check that the copies agree.

## Owners, versions and paging

- A `dpf:` owner reference is not a member id. Passing one to a member-id lookup
  (`get_members_by_legacy_ids`, a `subscribed` batch) produces ids the comparison can never match, so a
  task that really does share a team is reported as `may_share_member` or unknown. Compare dynamic
  references as their own case and keep the numeric ids for the lookup.
- A full page returned without pagination metadata is unknown, not complete. `per: PER_PAGE` with no
  `total_pages` stops after the first page and silently truncates a larger team, so the answer is unknown
  and the finding says the metadata was missing — never that a full page is the whole set.
- `WorkflowDefinition` is one row per workflow; versions live on states and actions and are read through
  `for_version(parent.version)`. A "wrong parent version" claim quotes the `for_version` call it disputes,
  not the memo key that happens to carry `parent.id`.
- An existence check that raises before the dereference settles a nil-dereference claim.
  `check_workflow_definition_exists!` raises `RecordNotFound` (404) before `workflow_definition.id`, so a
  foreign-organisation id never reaches the line. Read the guard's raise, in order, before grading it.
- A `guarded` wrapper rescues only the boundary failures it names — `EhProtobuf::BaseError`,
  `GRPC::BadStatus`, `Timeout::Error`, `SystemCallError`. The narrow form is right: an unknown answer
  becomes `may_share_member`, never a silent match. A "this rescue is too wide" finding names the
  programming error it would swallow, not the rescue's existence.
- Before reporting a missing gRPC deadline, read the client timeout the initializer already sets —
  `config/initializers/grpc.rb` gives `EmploymentHero` 1s in production and 10s in development, with
  `max_retries: 0`. A budget checked only before each call is a different claim.
- A payload schema's `"type": "boolean"` rejects `null` and strings, so an optional boolean that is not
  in `required` is not an unvalidated null; the handler and the snapshot treat only `== true` as on.

## Scheduled triggers are a narrow contract

- A scheduled run carries **no request**. Every placeholder that needs the request — a URL, a submitter
  name, an approval decision, a form status — renders empty unless the trigger declares it in
  `requestOnlyVariables` and publish refuses it. The validator only refuses fields another trigger supplies
  or a non-employee group, so an unlisted request field passes publish and renders empty.
- `validate_scheduled_trigger` returns early when a trigger lists neither `allowedActionTypes` nor
  `dpfFields` — compliance passes unchanged, which is the specified behaviour. A "validator does nothing"
  finding on that trigger is a decline.
- A step timed from a date the scheduled trigger does not supply runs immediately, because publish never
  examines schedule references. Name the field and the trigger; that is the finding.
- Action and approver fields referenced through the resource schema are not scanned, and a child workflow
  invoked from a scheduled run is not checked at all. Both are real gaps when the change extends scheduled
  triggers into a new application.
- The publish error prefixes ("Condition on", "Message detail") are English literals in a user-facing
  message. They belong in the locale file like every other editor string.

## Triggers and the definition version

- A trigger that may only start a run uses `initiate_only` — the column `TriggerValidator` checks. The
  near-miss key (`initial_only`) is silently ignored, so an editor that accepts a non-initial transition
  is the defect, and it is caught by the validator rather than by the schema.
- `WorkflowDefinitionJsonLoadable` registers each row into `transitions_by_key` / `actions_by_key` as it
  creates it. A duplicate key in the JSON therefore reuses the first row instead of opening a second one;
  a "duplicate entry leaves two open rows" finding is refuted by the create path, not by the JSON.
- A version bump writes the version's summary fields (`created`, `closed`, `max_version`) in the same
  write. A history entry assembled from in-memory rows the caller has already bypassed with `update_all`
  records the pre-write value, or a no-op — the audit must read the row it actually wrote.
- `handle_rollback_error` ends with `raise ActiveRecord::Rollback`. A validator that records an error
  without that raise lets the save continue into `update_nested_workflow_definitions!`, so a failed
  scheduled-trigger validation reports success — check that the raise follows the validation call.
- `return if changes&.none?` placed after a stamp restore or a marker clear skips `fully_validate!` for a
  save that did change server-owned state, and the caller sees success. Read what ran before the guard.
- A setting changed in code is not a setting changed in the database. `workflow_editor_properties` reaches
  stored trigger types only after `Application::Base.reset!` (or a `.reset!` on the application) is run;
  the PR body must name that step, or the deployed editor keeps serving the old lists.
- The yearly deleted-date marker stores **one** field id. Deleting a second yearly field overwrites the
  first, and clearing it on the second field's re-date unblocks a definition that still points at the
  deleted one. A per-id marker with a per-id idempotency check is the shape; an audit written after the
  marker commits is lost on retry unless the marker records `audited: false`.

## Permissions and the API surface

- A permission check in a definition service belongs in `WorkflowEnginePolicy`, not inline. A reviewer's
  one-line "use the policy instead" is the organisation's rule, and it is a finding when a new service
  invents its own check.
- A rename of a class constant used by the API surface (`::Application::Recruitment.name` instead of a
  local string) is the convention; a resolver referenced but never defined anywhere in the repository is a
  release blocker, not a style note.
