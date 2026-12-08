# Phase 70 — The re-run dialog: close on start, open instantly

Two defects in the phase-66 dialog, both visible the moment it is used.

1. **It does not close.** `onStarted` navigates to the new review, and the page component is reused
   across ids, so `rerunOpen` stays `true` and the dialog sits over the review that was just created.
2. **It waits on the model list.** Every open calls `api.listModels()`, which probes the configured
   providers, so the select is empty and *Start review* is disabled for as long as that takes — even
   though the model to use is already known (the source review's).

## Objective & Scope

**In scope**

- `onStarted` closes the dialog before navigating.
- A shared, short-lived **model catalogue cache** (`lib/modelCatalog.ts`): one in-flight request
  de-duplicated across callers, a 60 s TTL, and an explicit `invalidateModelCatalog()` for actions that
  change availability (saving a key, testing a connection).
- The dialog uses the cache, and **does not block on it**: the source review's model is preselected and
  startable immediately; the select fills in when the catalogue arrives, with a quiet "checking
  availability…" hint instead of a dead button.
- New code review uses the same cache, so opening two dialogs back to back costs one probe.

**Out of scope**

- No backend change (the API already validates the model id and answers `422` for an unknown one).
- No background preloading of the catalogue at app start — that would spend a provider probe on every
  page load, including for people who never open a dialog.
- No change to the review flow itself.

## High-Level Design

```mermaid
sequenceDiagram
    participant U as Reviewer
    participant D as RerunModal
    participant C as modelCatalog cache
    participant A as /api/models
    U->>D: open dialog
    D->>C: loadModelCatalog()
    alt cached and fresh
        C-->>D: list (instant)
    else cold
        C->>A: one request (deduped)
        A-->>C: list
        C-->>D: list
    end
    D-->>U: model preselected from the review, Start enabled
    U->>D: Start review
    D->>D: onStarted → close, then navigate
```

## API Contracts & Schema

None — this is client state. No migration, no endpoint change.

## Target File Map

**New** — `docs/plans/phase_70_plan.md`, `frontend/src/lib/modelCatalog.ts`.

**Changed** — `frontend/src/components/RerunModal.tsx`,
`frontend/src/pages/ReviewDetailPage.tsx`, `frontend/src/components/NewReviewModal.tsx`,
`CHANGELOG.md`.

**Left alone** — `api.listModels` itself (the cache wraps it), the backend, `StartReviewModal` and the
panels that only read the catalogue on mount.

## Ordered Steps

1. Plan — this file.
2. Cache module — promise de-duplication, TTL, invalidate.
3. RerunModal — use the cache, preselect the review's model, allow start while loading, close on start.
4. Page — close the dialog in `onStarted` before navigating.
5. NewReviewModal — use the cache.
6. Gate — `npm run build`; exercise both dialogs against the running app.

## Verification

- `npm run build` green.
- Open *Review again* twice: the second open renders the model immediately (one probe for both).
- Start a re-run: the dialog disappears and the new review's page loads.
- With the catalogue still loading, *Start review* is enabled for the preselected model, and an
  unavailable one is still refused by the API (`422`) with the message shown in the dialog.
