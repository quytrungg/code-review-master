# Review rubric

The decision procedure for a pass: how to scope it, how to validate a candidate finding, how to grade it, what posture to recommend, and how much weight the evidence carries. It is not a checklist that needs one comment per category.

## Scope and freshness

Record, before findings:

- repository and package;
- the base and the exact head commit;
- the changed files, and the user-visible or developer-visible path each affects;
- the applicable `AGENTS.md`, package guidance, API schema, and ticket or pull-request contract;
- whether evidence is source-only, test-backed, CI-backed, deployed, or runtime-observed.

Without an immutable repository, base, head, and changed-file set, return a scope-unresolved result rather than findings or an approval. If the target moves after analysis, invalidate the affected findings and refresh before the decision, and again before any write. A plan-only review pins the current baseline and reports proposed design risks, not defects in unwritten code.

## Map the changed contract

For each material change, answer:

- Who owns the decision: server, transport or DTO mapper, state owner, route, component, storage layer, or test fixture?
- What are the meaningful states, including unknown, loading, empty, partial, unauthorized, error, retry, and stale identity?
- Which identifier controls tenant, member, or organisation context?
- Which caller and downstream consumer rely on the changed shape or side effect?
- Which platform, provider, locale, feature flag, permission, or migration state narrows the contract?
- Is that exact state supported today, intentionally excluded, or newly exposed by this change?

Do not review a patch fragment in isolation when its correctness depends on an adjacent owner.
- **When one stored row starts standing for a series, enumerate every reader of that table and report the readers that still assume one row per date as one finding naming each site; a per-reader finding fixes one surface per round.**

## High-signal passes

### Correctness and data

- Check branch conditions, transformations, null, undefined and omission semantics, stable identifiers, deduplication, ordering, and mutation outcomes.
- Verify request URL, method, params and payload, response shape, mapper, cache key, invalidation, and rendered use.
- Confirm that explicit error and readiness states are neither silently converted to success nor left loading forever.

### Authorization, privacy, and identity

- Trace the authoritative server or action boundary before treating a flag, menu, route guard, or client state as authorization.
- Verify that sensitive fields are projected or redacted by the owning contract and are not reconstructed from raw client data.
- Include every identity dimension that can change the result, and confirm reset or invalidation on identity transitions.
- Treat credible cross-tenant access or raw sensitive-data exposure as critical; a UI-only presentation discrepancy is lower.

### Architecture and maintainability

- Keep route and entry files as composition boundaries, and domain behaviour in the narrowest owner.
- Reject an abstraction with one speculative consumer, and a wrapper that conceals the real transport or lifecycle contract.
- Check the registration and ownership surfaces: route, reducer or store, effect, provider, navigation root, background handler, `CODEOWNERS`, and release metadata where applicable.
- Prefer explicit domain types over casts and widened generic containers.

### UI and lifecycle

- Check stale closures, dependency identities, premature effects, duplicated state, wrong remount assumptions, and accessibility semantics.
- Verify behaviour on the platform and navigation lifecycle the change supports, not an imagined web unmount model.
- Treat optimization helpers as conditional tools: require a real identity, dependency, or cost reason.
- **When a response is applied to shared state, guard the write on the identity of the request that produced it; a page counter, a per-member store entry or a sequence the next run replaces does not identify a chain, and a superseded reply will settle the newest run.**

### Tests

- When behaviour-bearing changed code lacks owning coverage, require focused assertions on observable behaviour: request contract, visible state, emitted event, persistence, navigation, or cleanup.
- Do not demand duplicate coverage for docs and configuration, for a pure transform already proved at its owner, or for an unchanged shared boundary.
- Check that mocks preserve the boundary under test and do not encode impossible production shapes.
- Dynamic end-to-end data must be marker-owned, idempotent, independently cleaned up, and scoped to the tested tenant, provider, and platform.

## Validate a candidate finding

Fill this record before reporting. A missing field turns the finding into a conditional question or an evidence gap, not a defect.

| Field | Required content |
|---|---|
| Location | Smallest changed line or symbol that owns the defect |
| Trigger | Specific input, state, timing, platform, or caller, and for an exceptional path the call site that can produce it |
| Path | Reachable sequence from the change to the consequence |
| Expected | Current authoritative contract |
| Observed | What this code does under the trigger |
| Impact | User, data, security, release, or maintenance consequence |
| Evidence | Source, test, or runtime proof, with its freshness |
| Suppressions checked | Guards, callers, tests, generated types, migration exceptions |
| Correction | Smallest contract-aligned direction, not an unsolicited redesign |

Suppress the finding completely when current evidence disproves reachability. Treat missing evidence as approval-blocking only when a named acceptance or repository gate requires it. For a latent defect made newly reachable, locate the changed reachability edge and cite the unchanged callee as downstream evidence; suppress when no changed edge or ownership link exists.

An unverified claim leaves the findings list. When the record's Evidence field names something the pass did not read, the candidate moves to the questions section with the observation that would settle it, and it is never published with a hedge attached. A conditional clause of the form "if X does not Y, then…" is not evidence: read X, then either fill the record or move the candidate. The word unverified travels with the question, never with a graded finding, because an author reads a published hedge as an assertion.

A claim that a recorded decision already answers is context, not a defect. Read the pull request body's scope and descope lines, the linked ticket's description and acceptance criteria, and any decision record the ticket names, before grading a behaviour. **A finding that rests on an acceptance criterion quotes the criterion's own words and the comment, field or file it came from.** A criterion left unread keeps the item in the evidence gaps, with its severity settled once someone reads it. When one of them requires, chose, or excluded the behaviour under review, the candidate is dropped and the ledger records the document that settled it; when a later commit changed that behaviour, cite the newer commit and grade against it.

Two surviving mechanisms are a question, not a graded claim. When the checks leave more than one explanation for the behaviour, name each one and the observation that would separate them; the verdict never depends on which is true, because a finding that cannot choose has not found the defect yet.
- **A batch is posted only after each item names the suppressions it checked — the mirror surface, the writer that fixes the format, and every existing decline thread — because a set withdrawn in full costs more trust than the findings were worth; a candidate with an unchecked suppression stays a question.**

## Severity

Severity follows impact and reachability, never rhetorical strength.

A domain reference may state a typical band beside the rule it carries, and several do. The band orients the grade and never decides it: where a band and this table disagree, the table decides and the review says which one it applied. A band that reads "critical/high for reachable access" is the common case, because reachability alone settles High and leaves Critical to the confirmed raw exposure or cross-tenant operation named below.

| Level | Use when | Do not use when |
|---|---|---|
| Critical | Confirmed raw protected-data exposure, unauthorized cross-tenant operation, or broad destructive corruption | A flag or UI guard is merely missing without an exploitable backend path |
| High | A supported path produces a bounded privacy or authorization failure, wrong mutation or data, data loss, an indefinite critical flow, or a named current gate blocks or misroutes release | Only optional cleanup, taste, an unproven migration risk, or a non-blocking process omission exists |
| Medium | A bounded functional, accessibility, lifecycle, performance, test, or maintainability failure | Tooling prevents it automatically, or the impact is hypothetical |
| Low | A concrete, narrow, non-blocking issue worth fixing | Personal wording or a stylistic preference alone |

**An objection that the change does something the ticket neither names nor forbids, or words it differently, is a decision ask at Medium or below with the ticket line quoted.** High needs a state the head makes reachable, and a product call belongs to the ticket owner.

Confidence is separate from severity. A high-impact hypothesis with incomplete reachability is not yet a high-severity finding.

Severity is also capped by the evidence class that carries it. A consequence that appears only under runtime conditions — request volume, cache lifetime, a race between two responses, the permissions payload a real tenant returns, a retry after a timeout — stays Medium until it is observed, because source reading establishes the code path and not the state that triggers it. Reachability proved from source is enough for a High that rests on structure: a missing authorization check on a route the diff makes reachable, a mutation that writes the wrong column, a value that is nil on the only path that reads it. **A High names the structural fact the head proves and quotes it at the path it names.** It is not enough for one that rests on what the system does while running. State the class beside the grade, and state the observation that would raise it.
- **Grade a defect on the widest state a supported parameter exposes, not on the call sites that exist today; a latent grade names the guard that makes the state unreachable, and a documented parameter the head makes reachable is a structural finding, not a latent Low.**

## Decision posture

- `request changes`: at least one validated critical or high issue, or a concrete medium issue that violates the acceptance contract.

Every `request changes` verdict names, in one line beside the verdict, which condition holds and the finding number that carries it. The four levels in the severity table are the closed set a finding heading carries; a heading token outside them is recorded as `partial` in the ledger.
- `comment`: an actionable medium or low issue, a conditional evidence question, or a scoped preference that benefits from discussion.
- `approve`: no validated blocking issue at the pinned head; state the remaining evidence limits.

A finding whose correction would change a recorded decision is a request, not a defect. When the pull-request body, an acceptance criterion, or a prior operator decision states the behaviour this change implements, a candidate that grades that behaviour as wrong moves to a decision-conflict section naming the decision and the line that records it, and the post-or-defer split treats it as an ask. A pass that does not say which decisions it read has not cleared this gate.

Read the ledger's dropped column before requesting changes. When a pass's candidates outnumber the kept set by more than two to one, read the dropped reasons before the verdict is set, state the verdict against the kept set alone, and record the ratio beside it. A count that is written and never read is a number, not a check, and a verdict inherited from the raw candidate count asks the author to answer claims the reviewer already discarded.

These are recommendations until the operator authorizes the write. Posting, requesting changes, and approving are all writes, and each needs a refresh of the head, the threads, and the checks immediately before execution.
- **Before requesting changes on behaviour the diff moves, quote the contract line or recorded decision that fixes the expected behaviour; where only the merge base defines it the item is a decision ask, and the verdict stays comment.**

## Evidence authority

Current target code, tests, product contracts, security rules, API schemas, repository instructions, and verified runtime behaviour outrank any guidance in this skill.

- A repository pin or a historical implementation establishes what was inspected at that point; refresh exact tool, API, component, and wiring claims against the current target before reporting a defect.
- A green test, build, merge, or deployment proves only its own layer. Do not infer device, browser, tenant, provider, or production behaviour without proof at that boundary.
- Keep the evidence classes apart when deciding whether a rule applies: repository contract at a known revision; implementation patterns that corroborate a rule without proving it universal; counterexamples that narrow a broad rule and supply suppressions to check; runtime or deployment evidence that applies only to the environment, revision, identity, platform, and path actually exercised.
- A delegate's finding is a candidate, not evidence. It enters the report only after you reproduce its quoted line at the head commit yourself, and the delegate's stated confidence is not the finding's confidence.
- A performance claim carries its measurement. An index, cache, or N+1 candidate cites `EXPLAIN`, a measured row count, or a timed comparison at the reviewed head. A claim the reviewer itself labels unmeasured belongs in the questions section: the label does not stop an author reading it as a request, and an unmeasured index request asks for a schema change on faith.

## Confidence and applicability

- A rule stated as must or should still requires a supported reachable path, a current contract, an observable consequence, and checked suppressions.
- A rule stated as prefer guides readability or design; do not report it as a defect without a concrete contract or consequence.
- Fixed tone formulas, universal memoization requirements, unconditional mobile navigation rules, and mandatory migration sequences are not implied by anything here.
- When applicability is uncertain, lower the confidence, ask one focused question, or suppress the finding.
