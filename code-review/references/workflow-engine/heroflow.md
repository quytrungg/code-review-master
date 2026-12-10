# Workflow engine: the heroFlow editor

Rules from the review comments on merged `frontend-core` pull requests that touch
`apps/hr-web-app/src/modules/heroFlow`, two months to 2026-12-10. The editor is a client of the engine's
contract: most refuted findings ask it to validate something the engine owns, or to restyle something the
design system does not support.

## The editor mirrors the engine's contract, it does not invent one

- `utils/validateWorkflowDefinition.tsx` mirrors the engine's publish rules. A check the engine does not
  perform cannot be added here as a fix: save-time recipient validation does not exist in `workflow-engine`,
  the organisation-recipient rule is enforced at **send time** in the main app
  (`timesheet_email_safeguards.rb`, `invalid_recipient`), and adding a save-time gate is a workflow-engine
  change and a product question. Report the gap as a question with the owner named, not as a defect.
- The block-on-publish gate covers broken DPF references and an invalid recipient, because publish is the
  last point the editor controls. A finding that asks for the same rule in a second panel repeats a gate
  that already runs on save.
- A token that is not in the schema map — a DPF reference, a custom field — is not an engine field and must
  not be flagged by a trigger-field rule. The check that fires on it is the defect.
- The editor's unit for a rule is "every trigger a step can be reached from", not its parent trigger. A
  field invalid for one parent trigger renders blank for that path, so the check and the publish validator
  both apply the whole trigger subset; the reviewer's "only the parent" reading is the one to refute.

## The ticket and the plan decide copy, order and scope

- Every label, error sentence and empty state this module shows is pinned somewhere. The pattern in
  declined findings is exact wording: `"Remove external email addresses. Timesheet workflow emails can only
  go to people in your organisation."` is AC 1.7 verbatim, `"Workflow Template Hub"` is US-001 AC1/AC2 and
  must match the hub page it links to, and `"Ran straight away: …"` is rendered by the engine's locale file.
  Quote the AC before proposing a rewording.
- Plan appendix entries carry the decisions the ACs leave open: the read-only Hero Input anchor for the
  grouped picker (T1-A1), holding the application fetch until the flag resolves (T2-A1/T2-A2), the Wait-node
  upstream-trigger walk (T4-A14), the multi-trigger copy points (T4-A12/T4-A13). A finding that reverses one
  of them is a decline, and the review should say which entry it is reversing.
- "New picker UI", "label mapping" and a "Workflow Settings navigation" can be explicit non-goals. Read the
  ticket's out-of-scope list before asking for a new surface; the raw token used as a picker label was
  accepted because the plan said to acknowledge and ignore label mapping.

## Hero Design is a hard boundary

- `PageHeader`'s breadcrumb item type requires `href: string`, so the last crumb carries a placeholder and
  renders as a non-anchor. The spec asserts `closest('a') === null`; asking for the `href` to be dropped is
  asking for a type error.
- Hero `Select` cannot host the grouped picker; the approved shape is a read-only `Hero Input` anchor. A
  "use the select" finding reopens a plan amendment.
- Picker rows render with role `menuitem`, not `option`, and the checked state is `aria-current`, not
  `aria-selected`. A role query that assumes the listbox shape fails against the component the design
  system ships.
- `Box` forwards `onClick` plus `aria-*`/`data-*` only. Anything needing `onMouseDown`, `onBlur` or a key
  handler keeps its native element.

## The grouped picker's own mechanics

- Rows call `preventDefault` on `mousedown` (`GroupedPickerContent.tsx`), so focus stays in the input and its
  `blur` does not fire on a pick; a pick ends with `input.onBlur(token)`. "The field is marked touched with
  an empty value" is refuted by that handler, not by the absence of a guard.
- `GroupedPickerContent` hides the group heading when no `triggerName` matches, so the step name shows once.
  A "rendered twice" finding reads the JSX call site and not the component.
- `ConditionItem` resolves the selected label in order: the group options, then an unsupplied-field option,
  then `propertyNames`, and only then the raw value. A saved retired field still shows its name, so a
  "raw token shown to the user" finding must name which of the three misses.
- A `redux-form` `ConnectedField` calls the `onChange` prop **before** dispatching, so a custom
  `onReferenceChange` runs. The finding "the handler is never called" is a framework claim that the prop
  wiring refutes.
- `useStableStringArray` returns a stable identity (`parentTriggerNames`), and `toPlainData` returns plain
  objects by the same reference, so a `visited` set does match repeats. A memo or cycle claim quotes the
  helper before it quotes the call site.

## Flags and field metadata

- One gate, one place. The engine's serializer (`workflow_application_serializer.rb`) marks a new field
  `wf:hiddenFromPicker` when the flag is off, so a second frontend gate duplicates it and can disagree.
  Field metadata (`wf:hiddenFromPicker`, `wf:notificationVariableTriggers`) is the signal the plan chose; the
  frontend has no value for the engine flag.
- `useCheckFeatureFlag` is shared: a flag request that never settles is that hook's behaviour, not this
  module's defect. The approved dependency list is `[isFlagReady]`, and a later flag change must not
  refetch — a per-mode cache name reintroduces the refetch the plan forbids.
- A flag-off path is part of the contract. ACs that pin flag-off behaviour make "the check runs flag-off"
  the defect, not the feature: the check stays inactive while the fields are hidden.

## The run log reads the engine's words

- Wording for an engine reason comes from the engine. `Ran straight away: …` is rendered by
  `workflow-engine/config/locales/en-AU.yml`, so prefixing it again in the frontend duplicates it; and a
  translated sentence cannot be built from the run log because the reason is an unstructured string.
- `missing_recipient_reason` exists only on runs with workflow-field recipients, and it must still render
  when the flag is later turned off — the field is history, not live configuration.

## What the editor is not

- Event tracking is scoped to the application the event belongs to (`TIMESHEET_SUBMISSION_APPROVAL` →
  Timesheets), because the counts belong to that publish event. A "missing module" finding reads the block
  above it.
- A memo is not a cost until it recomputes; a claim about one reads the dependency identities first
  (`workflowNodes` is the saved node set the gate reads; the memoised value only drives the display).
