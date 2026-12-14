# Web Review Rules

These rules apply to the HR web app only, and are read after the shared frontend rules. They cover module and route wiring, React state and effects in the browser, Hero Design and accessibility contracts specific to the installed components, internationalization, forms, API hooks, filters and tables, source organization, the web test and evidence mechanics, and the browser-side counterexamples. Authorization, data-fetching state, types, test-authoring quality, evidence layers, and the naming and feedback conventions live in the shared file and are not repeated here.

## Module, route, and authorization wiring

Must when introducing or changing a routed feature, scoped to the actual entry and owners.

- Trace the rendered route before changing a permission-gated page.
- For a new HR web app module, verify the current three-touch module wiring. Then inspect only the owners the path actually uses: `routeConfig`, `publicRouteConfig`, or a special app entry; module/index export; reducer/store; epic/effect; provider; and permission mapping.
- Prefer the current `authorizationV2` shape for new authenticated routes. Do not require an untouched legacy route to migrate merely because it uses the older contract.
- Use the existing owner and selector for a resource, permissions included. Do not add a second fetch, a second refetch path, or a widened API version scope without proving the current path requires it; two triggers that both call the same fetch issue one request each and race to write the same slot.
- Check a readiness handler for an error value that can be the empty string. `dataReadyHandler(loading, data, error)` reports ready only when `error` is non-empty, so a bare `{ status: 500 }` parses to `error === ''`, stays not-ready, and spins forever instead of reaching the retryable `<Result>`.
- When a gate is added to a module that already owns a permissions request, require the key in that module's `apiCalls/getPermissions` and read it through the module selector. A `useCheckFeatureFlag` read inside a component issues a request per mounting instance and leaves the module with two sources of truth that can disagree.

Report missing wiring only when the current module contract requires it and the changed feature is unreachable, unguarded, or incorrectly registered.

- **Hoist a route's authorization wrapper to a module constant, and treat the wrapped component with its error branch as the route's contract** — a wrapper built inline changes component identity on every render and remounts the subtree; a route file that later points at the unwrapped leaf loses the authorization and its error branch with it, and the diff reads as a rename.
- **Count distinct query keys, not call sites, before reporting duplicate flag requests: a hook that keys its cache by flag code shares one stored result and one in-flight request, so many rows reading one flag issue one call.** — A reviewer asks for a hoist or an extra prop to fix a request fan-out that does not exist, while the real cost sits in how many distinct keys mount.

## React state and effects

- Reset page to `1` when a material filter changes and the endpoint's pagination contract would otherwise request an invalid/stale page.
- When reviewing a widened mount condition, read the first guard inside the mounted component before accepting the widening. A second key checked there, commonly a legacy uplift flag published only for a narrower cohort, returns `null` and the widened outer gate renders nothing at all; the outer gate and that inner guard have to resolve through the same selector.
- Prefer component or store state for a value render reads, and reserve `useRef` for a value no render depends on: a ref update neither schedules a render nor appears in devtools, so state written through a ref shows a stale UI and a poll that reads it misses the update that should have restarted it. Treat a ref as the exception, not a convenience: a new `useRef` is one of four things — a DOM node or imperative handle, a timer, listener, or subscription handle, an integration object that must not re-create per render, or a previous value read inside an effect — and a ref added for anything else is state in disguise. Ask which of the four it is before accepting it, and state the answer in the finding when it is none of them.
- A ref, default parameter, or lazily-initialised state seeded from a prop captures the first render's value. When the prop can change identity, seed from state and reset on the new identity, or derive the value at use instead of storing it once.
- Do not declare components inside components. Inline one-off JSX or extract a named component; a nested declaration remounts on every parent render and defeats memoization. Wrapping the declaration in `useCallback` or `useMemo` does not rescue it: the identity is stable while the closure still captures the parent's render, so the child re-renders with every parent state anyway and its hooks reset whenever the memo does not hold.
- Compose at the call site rather than threading data through a helper. Passing a value into a helper that only forwards it creates an illusion that the helper owns it; spread it at the caller instead.
- Keep branch shape aligned with the actual states: `true`, `false`, and `null` are not interchangeable. A gate that checks only `=== true`/`=== false` silently misses the absent/legacy `null` state.
- Keep props types scoped to one component and name the type for its owner (`BreakdownRowProps`, not `Props`); move shared concepts to `types.ts` once multiple files consume them.
- For large UI work, separate composition/routing, state/effects, pure transforms, visual sections, contracts, and tests only where each concern has independent ownership.
- Gate the hook call, not the JSX it feeds. Hooks run unconditionally before any `&&` in the return, so `{ff && <Section/>}` removes output while the flag read, the permission selector, and the data hook above it still execute their effects, fetches, and tracked events on every render.
- Do not mount a form or wizard before the request that shapes it has resolved. A mounted form captures `initialValues`, its default step, and its first option list once, so a draft arriving in a later commit either leaves the stale default or forces a re-initialisation that discards what the user typed.
- Treat an "already ran" `useRef` latch in an effect as the symptom of a wrong dependency array: the latch exists because the effect also depends on `fields`, a destructured callback, or an options array whose identity changes every render. The repeats are swallowed, but the body still runs and the latch is invisible to lint.
- Treat module-scope mutable state as shared by every mounted instance. A queue, cache, or in-flight flag declared at module scope and drained by a hook runs once per mount point: the form and the table that both mount the hook each drain it, the second instance resets the flag after the first has already started, and one item is submitted twice or lost. Give the state an owner that outlives the instances — a provider, a store slice, or a module singleton with an explicit lifecycle and cleanup — or key it by consumer; prove it with a spec that mounts the hook twice.
- Hoist module constants out of the component, and memoise only a collection that crosses a dependency array, a memo boundary, or a `setState`. A `.filter`/`.map`/object literal in the body is a new reference every render, and feeding one to `setState` inside an effect re-runs the effect on the state it just wrote. A default parameter has the same trap: `({ rows = [] })` allocates a fresh array for every caller that omits it, so a `useMemo` or effect keyed on `rows` re-runs on every render while the value never changed.
- Use the hook's `onComplete` instead of a watcher effect on `[fetching, data]`, and derive the next polling step from the returned result rather than forcing `SEQUEL_FETCH` inside the fetcher.
- Do not add, reorder, or extend a dependency array without naming the re-run it must cause. One-shot reference data and its scalar `isLoading` readiness flag have no identity churn to defend against, so the dep only creates a second trigger; a function identity that can change does belong there.
- Call the hook where its data is consumed. A hook lifted into a parent only to hand `fetchData`/`refetch` down keeps the subscription, the loading flag, and the cache entry there, so every fetch-state change re-renders the parent and its siblings; a one-line `const handleRetry = () => fetchData()` adds a fresh identity per render and no behaviour.

- Compute a derived value with `useMemo`, not an IIFE in the render body. `(() => { ... })()` inside JSX runs on every render and returns a new value each pass, so a memoised child or an effect that consumes it re-runs on state that did not change; move the body into `useMemo`, or into a module function when it takes no props, so the identity is stable and the work is skippable.
- Keep every hook call above the first early return and outside every branch. A `useState` or `useSelector` placed after an `if (...) return` runs on some renders and not others, so the value resets or React throws on the next pass; hoist the hook and derive the branch below it. The exception is a hook that belongs to a subtree genuinely mounted only on that branch — then the subtree is its own component.
- A function that returns JSX is a component or it is not. A lowercase `renderThing()` helper that closes over parent scope cannot be memoised, is invisible to the profiler and to component-name linting, and reads to the next reader as a hook; inline it as a ternary in the parent's return when it carries no state, or declare it as a component with its own props when it does — at module scope, never inside the parent, because a component declared inside another is the remounting declaration this section forbids.
- When a flag selects between two renderings, branch at the mount and return each version whole rather than threading the flag through a shared body. Each branch then owns its props and its tests, and the shared body has no condition to re-check on the next change; keep the shared body only where the two versions differ in a single attribute.
- **Guard a double submit with a latch set synchronously before the await and cleared in a finally block: a state flag applies after the render, so two events from the same tick both pass the check.** — A double Enter or double click sends the request twice, duplicating a mutation the user performed once.
- Two setters called in one effect body reach a single render: React 18 and later batch them. A "torn
  render" finding names what separates them — an `await`, a timeout, a second effect, or a stale closure —
  or it is not a finding. `package.json` pins the version; quote it.
- A flag that should switch work off belongs inside the hook (`useColumnFreeze({ enabled })`), because a
  conditional call breaks the Rules of Hooks. Read the hook's parameters before proposing the branch.
- Identity questions about primitives are value comparisons: a `string` or `undefined` passed as a prop is
  compared by value, and `.every()` over the same values keeps the previous state identity, so neither
  re-renders children nor allocates per pass.

## Selectors and derived state

- Build a memoized selector with `createSelector` when its result is an array, an object, or a value a dependency array consumes. A plain function returns a new reference on every call, so `useSelector` compares unequal each render and every memoized consumer re-renders with it; `createSelector` returns the previous result when the inputs are unchanged.
- Search the module for an existing selector over the same slice before adding one, and name the difference when you keep the new one. Two selectors over the same inputs are two sources of truth that drift apart on the next change; a deliberate temporary duplicate carries the canonical selector's name and a removal condition in a comment.
- Keep a selector's output reference stable when it reaches an effect, a dependency array, or a child's props. A selector that returns `Object.values(map)` or `.filter(...)` builds a fresh array per store update, so the effect or poll it feeds restarts on state that did not change.
- Never place a ref in a dependency array. Its identity never changes, so the entry never fires and the effect closes over the first value it saw; read `ref.current` inside the effect body and depend on the value the ref mirrors.

- Cache the base path and append the per-request identity at the call site, rather than memoising a selector per subject. `createSelector` over `${scopePath}/members/${memberId}` builds a new memoised instance per member, so the cache grows without bound and a member id that changes on every render rebuilds the URL each time; cache `${v4OrgScopePathSelector(state)}/members/` once and concatenate the id in the hook or in `extractEndpoint`.
- Never hand a curried selector to a slot that expects a value. `(memberId)(state)` reads as a selector call but is a factory applied to a string, so a caller that passes it straight to `useSelector` receives a function rather than the selected value, and the render silently shows the function or throws on the next read. Read the id from props or state, `useSelector` the stable base, and compose the two in a plain expression.

## Hero Design and accessibility

- Use Hero Design components first. Do not hand-roll an equivalent control without a demonstrated component gap.
- Follow current Hero API contracts. Known patterns include:
  - `Filters.Trigger` hidden state renders `undefined`;
  - mandatory `Filters.Filter` supplies both `onChange(value)` and `commit(value)`;
  - filter labels use `leftAddon={() => <Filters.Label />}`;
  - `FilterValue` is a type import;
  - `Table` uses `noData` and a boolean `loading`;
  - `Tag` intents must be supported by the installed Hero version.
- Treat an exact prop recipe as version-scoped. Confirm the installed component contract before raising it.
- Clear a modal's transient state in its close path, not at the next open, and hand the mutation the complete entity the modal was given rather than a hand-picked slice such as `{ id: rowData.id }`.
- Render `Modal` last in the returned tree, and drive a multi-step flow from one explicit state value instead of opening a second modal from inside the first. Hero modal surfaces share a stacking context, so at equal stacking the later element in the tree paints on top and receives the click.
- Check the precondition the client already holds before firing a mutation, and derive a control's pending and disabled state from the in-flight request rather than from a second condition.
- Route spacing through the layout primitive (`Box margin`/`padding`) and colour and typography through the Hero theme scale. An inline `style` object restates a value the theme scale already owns and bypasses skin and theme overrides; suppress for a known-temporary adjustment the author expects to be replaced.
- Adjudicate a pixel change against the demo capture attached to the PR, not against a linked ticket, and keep contrast, density, and overflow findings non-blocking unless the defect hides information.
- Resolve a suspected Hero prop mismatch against the installed declaration or the docs it ships with; a hedged recollection or a recipe from another app is not evidence. `Spinner` takes `text` rather than `loading`, and `font size` accepts a raw number.
- A merely different DOM structure is not itself a finding.
- Read which props the wrapper forwards before asking an element to take a handler. `Box` forwards
  `onClick` plus `aria-*`/`data-*` and drops `onMouseDown`, `onKeyDown`, `onFocus`, `onBlur` and the mouse
  enter/leave pair, so a control that needs those keeps its native element — swapping it to `Box` silently
  loses the behaviour and usually breaks the specs that cover it.
- Hero `Radio` forwards neither `aria-disabled` nor `aria-describedby`, and a native `disabled` removes the
  option from the tab order. When an acceptance criterion requires focus to stay on an unavailable option,
  the option stays focusable and carries the reason in its accessible name instead.
- **Query a select's popup by its accessibility roles: the component renders the menu as a listbox with one option role per item, so a role query reaches the same node without element ids or node-access lint suppressions.** — A DOM walk by id and aria-controls suppresses the accessibility tree the assertion exists to prove, and breaks on any internal markup change.
- **Render an in-app text link with the design system's inline-text button: the link variant renders an anchor, requires an href, and forwards neither a ref nor a mouse-down handler, so a control that must keep an input focused cannot use it.** — A fake href is invented to satisfy the prop, or the dropdown closes on blur because the focus-preserving handler never reaches the element.

## Internationalization

- Reference the global SWC `t` macro directly; never import `t`. The build injects `t` into every module, so no file provides it and no file needs to: a missing import is not evidence of a missing binding. Neither the finding nor the question "`t` may be out of scope here" is reportable — the second is the shape that costs a turn and gets declined.
- Keep plural grammar inside ICU syntax rather than concatenating counts or branching English in code.
- Call `Intl.formatMessage` inside a function body or `useMemo`, not as an eager module-scope value.
- Build module-scope translated configuration through a factory. Route-config `title` and applicable breadcrumb text use the current callable form rather than root-scope translation.
- Preserve an existing key when meaning and context remain the same. Create a scoped key when one key spans unrelated meanings.
- Add every new message id to the `en-AU` base file and drop an override whose text equals the base value. A regional file is an override layer, not a copy of the base: the installed resolver falls back per message to `en-AU` then to the id, so a new id needs no entry in `en-GB` or `en-CA` and its absence there is not a finding. The defect is the inverse — an id that exists only in a regional file, which renders the raw id in every locale the base serves.
- Require the `t` macro for every id the diff introduces, and use `t({ id, message })` rather than `Intl.formatMessage({ id })` when touching an existing id: `t` is a compile-time SWC macro and its `message` becomes the `defaultMessage` the resolver consults before falling back to the id.
- Reject a `*` baked into a message value. The field's own `required` prop owns the marker, and an asterisk inside the string enters the accessible name, is announced as "asterisk", and cannot be restyled by the design system.
- Check that a new id names the slot it fills (`.title`, `.description`, `.error`) and that its value belongs to its namespace. An id generated from the English sentence, or a feature-named id holding body copy, is the scope contract going wrong.
- Do not ask for a shared key until a third consumer exists or the meanings have diverged. Lifting a string out of its feature namespace makes every future copy change a cross-feature negotiation.
- When a diff edits locale copy, check it against the requirement and that locale's established terminology, sweep the sibling keys that share the term, and ask for the PO answer instead of proposing wording.
- Open the call site of every added or edited message and confirm each placeholder exists in the values object. A mismatch is not degraded: `intl-messageformat` throws that the context variable was not provided, so the branch dies.
- **Keep copy that must render verbatim in one language out of the translation macro: wrapping it makes the string a translatable message that any locale override can replace.** — A legally reviewed sentence is silently rewritten by a locale overlay, and the file's own consistency argument then forces the rest of the copy into the same pass.
- **Never bind a local identifier named like the translation macro: a callback parameter with that name shadows the global macro inside the scope, so a translation call there resolves to the local value or fails to compile.** — The shadowing is invisible in review, produces a type error attributed to pre-existing tooling, or translates the wrong string.

## Forms

- Use HeroForm/form-v2 for new or explicitly migrated forms.
- In a migration, preserve current behavior first: validation timing, dirty state, submission, reset, dynamic fields, error display, and request payload.
- Do not demand cleanup or framework-wide refactoring in the same change unless the task includes it.
- Legacy form libraries may remain on untouched paths; migration parity is contextual, not a universal defect.
- When a field is gated as required in code, confirm the spec, acceptance criteria, and manual verification steps agree. A code/spec contradiction makes the manual checklist fail as written; flag it and ask which contract wins rather than assuming the code is right.
- Hoist a field's `validate` and `options` arrays out of the render body: module constants when unconditional, `useMemo` when they depend on props. `Field` re-registers whatever array it is handed on each render, so an inline array is a new validation contract every time.
- When a section stops rendering or becomes read-only, clear the values it owned and keep their validators. Unmounting a `Field` does not remove its value from redux-form state, and the same flag that hides it usually strips its `validate` array, so a hidden field is submitted without validation.
- Decide whether a field changed against `getFormInitialValues`. A `!!value` test collapses `false` into absent, so clearing a checkbox emits no request, and a `touched`-gated check never fires for a value the user did not edit.
- Filter a select's options on the row's discriminating field, not on the container's type: `Array.isArray(c.timesheet_accrual_rules)` is true for every category row, so a TOIL-only predicate admits everything. Clear or refetch the stored value whenever the parent key or the option set changes.
- Write each logical value to one field name and let the serialiser decide the payload shape. Never let `isFormDirty` select the field name or the value source: a generator and its paired `onChange` that switch on opposite polarity make the payload key depend on edit order.
- Derive a form's default value from the fetch or store state that owns it, on every code path that renders the field. `useState(defaultFromFetch)` initialises before the fetch resolves and never re-runs, and a `new Date()` inside a permission-gated selector is stale for every other member.
- When a field is gated as required, check that its `validate` array still proves the type submit expects. The array reports the first error, so `[required, numberRequired, positiveInteger]` makes the user's message depend on position while the later validators stay unreachable.
- Leave a value the API did not send absent in form state. `String(initialValue || 0)` in a shared inline-editing hook writes `0` for `undefined`, `null`, and `''` alike and hands it back on blur, so every call site commits a value the user never entered.
- Read form values through `formValueSelector`/`getFormValues`/`getFormInitialValues`, and keep non-value flags such as `disabled` as form fields rather than mirroring them into a React context beside redux-form.
- **Pair an inline validation message with the guard that blocks submit: copy that states an invalid combination while the form still submits turns a client-side rule into a server rejection.** — The user reads a red message, saves anyway, and meets an error they cannot act on, while the client rule looks implemented.

## API hooks, filters, and tables

- For established `useApi` usage, dependencies must contain the identity/params that should refetch. Use the repository's current notification convention for read-only fetches.
- Keep endpoint-specific filters and pagination with the table section they control. Do not assume sibling endpoints accept identical parameter names or omission semantics.
- Debounce network-driving filter state where current peers and UX require it; tests may replace the debounce with a deterministic passthrough.
- During a staged Hero filter migration, preserve the current values, reset behavior, warnings, search, pagination, and test affordances that belong to that slice. Raise only a demonstrated parity regression; do not impose one universal migration sequence or require future phases in the current PR.
- Convert pagination strings to numbers when the API contract is numeric.
- Preserve full multi-value arrays; map/filter the full value rather than silently using the first item.
- Render null/undefined fallback at column creation, commonly `value ?? '—'`, while preserving the transport value.
- Handle an empty array explicitly before mapping where empty has a distinct display contract.
- Mock fetch-options responses using the real envelope used by the current hook; do not generalize a historical `{ data: { items: [...] } }` shape to unrelated APIs.
- Put an identity that shapes the request (organisation, member, employee, scan id) in `useApi`'s `deps` array or pass it through `fetchData(params)`. Interpolating it into the endpoint string builds a new URL every render while the hook keeps the fetcher captured at mount, so the request does not follow the identity.
- Debounce the value, and keep the debounced function referentially stable. `debounce(delay, fn)` built in the component body allocates a new timer every render and orphans the pending one, so the final keystroke is dropped and the list shows results for an earlier query; use `useDebounce` with an effect on the debounced value.
- In an items-per-page handler forward both `Number(value)` and the page index held in state, because the setter updates component state and does not refetch on its own. Declare pagination fields required in the hook's params generic when the hook is never called without them.
- Build request params with `generateGetURL(base, paramsObject)`, which encodes values and drops nil entries. A hand-interpolated `?key=${encodeURIComponent(value)}` double-encodes values containing `&`, `/`, or a space and serialises `undefined` as the literal string.
- Call a `...SelectorCreator({ host, version })` once and `useSelector` the resulting scope path, then build the endpoint in `extractEndpoint` from `params`. Do not name a creator `...Selector`, and do not branch on `typeof endpoint === 'function'`, which lets a creator land in the function slot without an error.
- Confirm the endpoint's complete-set semantics before adding a pager or a `page` param: a paginated fetch with client-side search searches only the loaded page, and a `page` param on an endpoint that returns everything makes the pager lie about the total.
- Compare a hardcoded `staleTime` or cache TTL against the screen's stated refresh cadence, and treat a 304 as browser revalidation rather than an app cache hit. A five-minute `staleTime` on a dashboard specified to re-read every 20 seconds serves the whole window from cache.

Raise a finding only for a concrete request, rendering, cache, or state consequence — not for deviation from an incidental peer shape.

- **Add request-shaping params to the cache identity in the same change that adds them to the request** — a hook that gains a payroll, filter, or page param while its key stays constant serves the previous params' cached payload for the new call, and a write that follows then applies a body built for one identity to data loaded for another.
- **A deferred endpoint builder closes over the render that created it** — an `endpoint: state => …` inside a stable callback that was created with an empty dependency list builds the URL from the record that was current at creation, so an edit or delete can address the previous row. Prove it with a rerender inside one mount asserting the old URL is not re-requested.
- **Build an update body from the fields the update endpoint accepts, not by omitting fields from the create body** — an `Omit`-derived update type still carries what create accepts and update refuses, so a field the form renders as disabled is submitted and the server answers 422 for a field the user could not edit.
- **Page a list by a unique tiebreaker and treat a client-side de-dupe as a guard rather than a fix: an offset query over a non-unique sort can repeat one row and skip another, and de-duplication cannot restore the row that was never returned.** — A row silently disappears from a browse or report list, and the de-dupe that hides the repeats makes the loss look fixed.

## Components and source organization

- Every new frontend-core file or folder requires CODEOWNERS coverage unless a newer path-specific instruction explicitly supersedes the root rule.
- Check every fetch-in-an-effect hook against its mount count: with more than one simultaneous mount point the fetch belongs at the module or route root, with one consumer it belongs in the component that renders the data. `autoCleanUp: false` keeps the response but does not dedupe concurrent callers.
- Import from the file that declares the symbol, not from a sibling's `index` barrel: the barrel re-exports consumers, so a value import closes a cycle that initialises in a different order than the module graph reports.
- Trace any import that leaves its module. It must resolve through `modules/shared/<domain>` or a `packages/eh-utils` entry, and module-specific logic must not be added to those shared owners. A module `index.ts` re-exporting selectors and constants becomes a cross-module API, and a shared hook importing a component's `formatNumber` makes the hook depend on the component.
- Split by export status, not by file size. In a `Component/index.tsx` the single export is the owner, and every additional `export` becomes an independent import target whose props are now a public contract; a second component that only the owner renders stays unexported in the same file.
- When a PR clones a screen, find the shared visual section. Screens that differ only in data (icon, copy, options) stay one parameterised component; screens that differ in flow (create vs edit, employee vs open shift) share the presentational part, with each flow in a thin wrapper owning its submit and initial values.
- Report an optional prop or flag whose only non-default value comes from a test or from a caller that does not exist yet. The test then proves a branch production never takes, and the extra prop widens the contract before its second consumer exists.
- Constrain a private component's visual prop to the variants it supports, or collapse it to a boolean when only two states exist (`size: 'small' | 'large'`, not a `size` translated at every call site). Suppress for a genuinely continuous scale such as a chart or resizable panel.

- Keep a data-fetching hook with the API layer (`apiCalls/`) rather than beside the component that first consumed it, and a pure formatter or guard with no React dependency in `utils`. A request hook instantiated in a feature folder ties its endpoint to one screen's lifecycle, so the next consumer duplicates the call or imports across the feature boundary; a helper that needs no React belongs where it can be imported without a component.
- A wrapper with no behaviour of its own is not a layer. A single-use component that forwards props and adds nothing is inlined at the call site, because it adds a hop to every read and splits one render path across two files; keep the extraction when it names a concept other code refers to, holds state, or is the seam a test targets.

## Web tests

- Give each scenario its own `it`. A spec that arranges two cases in one block stops at the first failing assertion, reports one name for two behaviours, and hides the second failure until the first is fixed.
- Use React Testing Library assertions on observable behavior.
- For API behavior, assert exact URL/method/params or payload, then assert the DOM/state after the awaited request boundary.
- Before inserting a test block, confirm the containing `describe` scope and the setup the new case inherits.
- Prefer `it.each` table form for any case that differs only in input and expected result, including locales that share the same behavior/flag; a table reads as the contract while a repeated block hides the one row that differs.
- Do not add or update snapshot tests in `frontend-core`; use explicit React Testing Library assertions. Mention an existing untouched snapshot only when the reviewed change makes it relevant.
- Test selectors should follow the component's current public/test contract; `Filters.Trigger` commonly uses `data-test-id="item-{filterKey}"`.
- Anchor an endpoint assertion at the start of the URL, not only with a trailing `$`. `getMainAppHost()` reads an environment variable, so a suffix-anchored regex accepts `undefined/api/v4/...` and passes on a base whose host is missing; assert `^${getMainAppHost()}/...` so an unset host fails the case. When a case asserts that a session value never appears in the path, confirm the fixture populates the slice the selector reads: `currentMembershipIdSelector` reads `currentMemberSelector`, so a hand-added `session.currentMembershipId` never reaches it and the negative assertion cannot fail.
- Write a request assertion as `await expect(fetchMock).toBeFetched(url, opts)`. A bare `expect(fetchMock).toBeFetched(url)` constructs the promise and discards it, so the test passes whether or not the request was made; `return expect(...)` is equivalent and a 304-style already-resolved mock is the only exception.
- Prefer an async matcher that asserts the awaited request boundary and the exact payload in one assertion (for example `await expect(fetchMock).toBeFetched(url, { body: {...} })`) over a `waitFor` plus a separate `JSON.parse`/`toMatchObject` on the captured body. A fetch matcher proves the request was made with the given body; it does not prove the response-driven re-render, so still assert the visible DOM/state after the awaited boundary.
- Await the request boundary once, then use synchronous `getBy*` for every DOM consequence. `findByText` resolves on whichever commit renders the text, which can be the same commit that starts the fetch, so a chain of them is not a chain of boundaries: the first asserts against pre-response state and the second waits again on an already-settled tree. Use `findBy*` only when the appearance itself is the contract and no request precedes it.
- Pair each query with the matcher that adds information. `getBy*` already throws when the node is absent, so chain `.toBeVisible()`; use `queryBy*` with `.not.toBeOnTheScreen()`/`.not.toBeInTheDocument()` for absence and `getAllBy*().toHaveLength(n)` for counts. `toBeDefined`, `toBeTruthy`, and `toBeInTheDocument` pass for a node that is mounted but hidden.
- Assert the outcome from `store.getActions()` or the fetch mock, and add the negative assertion that proves the guard did not also fire. `expect(dispatch).toHaveBeenCalledWith(action)` inside an epic proves only that the code's own call reached its own spy, and nothing about the log.
- In a parent or screen spec, render the real child and stub only the transport. A `jest.mock('./ChildForm')` stand-in re-declares the child's props and renders filler, so the parent→child contract never executes and the test cannot fail when the real child's props or guards change.

- Wait on the mock's own settled signal instead of flushing it. `fetchMock.flush()` drains the queue and lets the assertion run against whatever has rendered, so the case passes whether or not the request was made and a call issued during mount is invisible to it. `await expect(fetchMock).toBeFetched(url, opts)` fails when the call is missing and settles the boundary in one step; reserve a flush for a rejection the matcher cannot express, and say why in a comment.
- Register the endpoint the case asserts, not a wildcard that accepts any URL. A route keyed `glob:*` or `**/leave_balances/**` matches the request the test forgot to expect and the wrong one it did make, so the assertion separates neither. Register the exact path with its query, and add a second route only for a call the case needs but does not grade.
- Restore every spy or mock the file installs. A `jest.spyOn` installed in a `beforeEach` without `afterEach(() => jest.restoreAllMocks())` stays installed for the rest of the file, so a later example passes on the previous example's stub and the file cannot be run in isolation. Restore in `afterEach`, and read the file's existing teardown before adding a second pattern.
- Make the example's name claim only what its matcher proves. A case named for a visible state that asserts presence (`getByTestId` resolves) passes for a node that is rendered but hidden, so the name and the matcher disagree and the regression the name promises is untested. Pair the name with `toBeVisible`, or rename the case to the presence it actually asserts.
- Assert the literal the reader sees, not a value the test computes with the code under test. `const expected = mapDetailRow(...)` followed by an assertion on its output proves the mapper is deterministic, nothing more: a wrong formatter, a rounding mode, or a unit error moves both sides together and the case stays green. Write the literal string and the literal number in the expectation.
- **Open the surface before asserting that an item is absent: an absence assertion that runs while the popup or list is still closed passes in every implementation, including the one that renders the item.** — The negative case is written, looks green, and proves nothing, so the regression it names stays untested.
- **Prove an ordering rule against the order production produces and with the reordering function allowed to reorder: a fixture that places the special item inside the group the rule tests, plus a shuffle stub that returns its input, passes for every eligibility bug.** — The feature reads correct, ships, and the special item keeps its position in production while the suite stays green.

## Web validation and delivery

Use the current repository and package instructions, command names, and project names. Root defaults are Node `22.22.0+`, Yarn Berry `4.10.3`, and scoped Prettier; package-specific Jest/test-ci/lint-ci wrappers are what CI runs.

- The review gate's lint config (currently `eslint-code-review.config.js`, with root-relative paths) is run by CI, not here. When its result appears in the evidence, read it rather than reproducing it.
- Format touched files only when write authorization covers implementation cleanup; otherwise inspect and report gate status without formatting or mutating files.
- Add a changeset for an external library when current `project.json` metadata requires it.
- Depend on a sibling package in a private monorepo library's `package.json` with `*`, and reserve caret ranges for packages that are actually published: a caret on a private sibling resolves against the registry instead of the monorepo copy.
- Report warnings, skipped gates, and unavailable runtime evidence explicitly.

Do not call a change shipped because source, CI, merge, or deployment alone succeeded.

## Web evidence

- Focused React Testing Library tests prove component behavior under their mocks.
- API mock assertions prove client request construction, not server acceptance.
- Browser-driven E2E evidence proves only the exercised route, account, flag, permission, and environment.
- A source route match does not prove redirects, authorization, or runtime data.

### The app's own checks are CI's

Jest and the `tsgo --noEmit` type-check belong to the pipeline. This review does not run them, does not create a worktree for them, and does not switch a shared checkout's branch for them: a local run is a simulation against one revision, and the pull request's own check run on the head is the evidence.

What the evidence class still decides: the app's type-check is **not** green at base, so a standing set of errors in modules the change never touches is normal, and the usable assertion is that the error **file surface** is unchanged between base and head and that no touched file appears — never that the command exits 0. A green JavaScript suite never proves a native or background integration.

## Web gotchas

### UI and forms

- Filter pagination reset and debounce are endpoint/UX-specific. Require a concrete stale-page or request-volume consequence.
