# Backend rules

Applies to everything under `backend/`. Root `AGENTS.md` governs; these are the local details that
would be noise at the repo root.

`route → service → model/session`: a route validates, calls one service and maps its exception to a
status; services never import FastAPI. The review contract lives in `review-flow.md`, providers and
keys in `providers-and-keys.md`, data safety in `database.md`, PII in `privacy.md`.

## Services

`vcs` (fetch/publish dispatch by host) · `github_service` · `gitlab_service` · `keys_service` ·
`claude_oauth_service` (Claude sign-in: PKCE state, code exchange and access-token refresh) ·
`diff_parser` · `skill_loader` · `skills_service` · `prompts` · `llm_service` · `review_pipeline` ·
`review_units` (packs a large diff into per-file parts) · `checks_service` (deterministic pre-pass
packs: data-driven rules, anchored through the pipeline) · `watch_service` (watches, ticks,
delta reviews) · `policy_service` (standing policies evaluated on the watch tick) · `thread_sync` ·
`discussion` · `references` (`#N`) · `summarise` · `verdict` · `apply_service` · `progress` ·
`review_notifications` (which finished reviews are still unread, and acknowledging one) ·
`auth_service` · `secrets`, `settings_service` · `ledger` (one `llm_calls` row per call, own
session, never raises) · `analytics` (the `/api/analytics` aggregates and a review's usage line) ·
`finding_search` (normalised finding key, cross-review search, recurring groups) · `comparison`
(two reviews of one diff: merge buckets and the second run's estimate) ·
`github_inbox_service` (PR inbox: search-based discovery, turn-taking detection, quick reviews,
comment polish) · `skill_analyzer_service` (skill evolution: aggregates the review history,
asks a model to propose guideline edits, validates them against the filesystem) ·
`agent_sessions_service` (the evolve analysis' optional local agent session stores: read-only
readers for Claude Code, Codex and Hermes, correction scoring, and the prompt excerpt).

## Routes and errors

- **Errors** are mapped at the route boundary: `PipelineError(detail, status_code)`, `SkillError`,
  `GitHubError`, `LLMError` → `400` malformed or nothing accepted · `404` unknown review/model/round
  · `409` everything already applied, duplicate foundation · `422` unusable request · `502`
  upstream. Connection probes return `ok: false` + detail, never a 5xx.
- **New route modules** live in `app/api/routes/` and must be mounted in `app/api/router.py`
  (`api_router.include_router(...)`), or they simply do not exist.
- **Routes return pydantic models**, never ORM objects. If a response needs a field, add it to the
  schema in `app/schemas/` and build it with a `from_row`-style classmethod.
- **Every new route is owned.** Non-auth routes are mounted with `Depends(get_current_user)` in
  `app/api/router.py` and take `user: CurrentUser`; pass `user.id` into the service and filter by it.
  Another account's row is a `404`. Public routes belong only to `/api/auth/*`, `/api/health` and
  `POST /api/watches/tick` — the last because a cron job cannot hold a session cookie: it
  authenticates with `WATCH_TICK_SECRET` (`hmac.compare_digest`, `503` when the secret is unset) and
  must never be moved behind or in front of the session dependency by accident. That tick also
  evaluates standing policies, so it is the only public path that can start a model call.
- **A new service module** is added to the roster above in the same change.
- **Serverless skills are read-only** — `skills_service.require_writable()` raises
  `SkillError(..., 403)`, `GET /api/skills` reports `uploads_enabled: false`, and the UI hides write
  controls. The bundled `code-review/` library is the source there; runtime uploads need object
  storage (phase 21).

## Services and background work

- **Background work** opens its own `SessionLocal()` inside the task (the request session is closed
  by then) and must publish progress events; see `app/services/review_pipeline.py`.
- **Network calls are always inside a service function** in an `app.services.*` module, so a test can
  monkeypatch `app.services.<module>.<function>` instead of mocking HTTP.
- **Logging** uses a module-level `logger = logging.getLogger(__name__)`; never `print`, never log a
  secret, prompt or full diff.

## Costs

`app/core/pricing.py` is the only price source: published list prices per 1M tokens, matched by
model prefix, standard tier only. `ollama-local` is in `FREE_PROVIDERS` because it runs on the
operator's hardware; every hosted provider — Ollama Cloud included, metered since 2026-08-31 — is
priced. A model with no row returns `None` (the UI shows `—`), never `0`. A family row
(`claude-sonnet`) prices every generation and dated snapshot of that family that has no exact row of
its own and is a **ceiling**, the highest rate published for the family — so a model the table has
not caught up with is over-estimated, not under-reported. Add an exact row (`claude-3-haiku`) when a
generation's rate differs; longest prefix wins, so it overrides the family automatically. When a row
already in the ledger is mispriced or unpriced, the repair is `scripts/backfill_llm_costs.py` (dry
run by default), recorded in the phase plan — not a migration.

## Schema and time

- **Alembic revisions** are `alembic/versions/NNNN_slug.py` with `revision = "NNNN"` matching the
  filename prefix and `down_revision` pointing at the previous one. Hand-edit; never auto-generate a
  schema change without reviewing the produced DDL.
- **Timestamps** come from `app.db.base.utcnow`; never call `datetime.now()` without a timezone.

## Skill library writes

- The default foundation at `SKILLS_DIR` is written by three things only: the upload endpoint, the
  evolution apply, and `skill_source_service.update()`. All three call
  `skills_service.require_writable()`; a serverless deployment refuses with `403` instead of writing
  to `/tmp`.
- **An update from the source never risks the working copy.** Clone, validate (`SKILL.md` present,
  version parsed) and copy into a sibling directory first; only then move the live tree aside as
  `SKILLS_DIR.bak-<timestamp>` and rename the new one in. A failure before that point leaves the
  library byte-identical, and the response says so instead of raising.
- **A refusal is a warning.** No `git`, no network, no permission on the source repository: return
  `ok: false` with the reason and keep reviewing with the installed version — the same shape the
  credential probes use, so the page can explain it.

## Skill library reads

- `GET /skills/{id}/files`, `GET /skills/{id}/file?path=…` and `POST /skills/{id}/preview` (phase 68)
  are read-only: no `require_writable()`, so the browser works on a serverless deployment. They are
  behind the same session as the rest of `/api`.
- **A read is validated like a write.** `read_foundation_file` runs `sanitize_relative_path` (so `..`,
  absolute paths and non-rule suffixes are a `400`) and then `_resolve_inside`, which proves the
  resolved target is still under the foundation. Never join a request path onto the root without both.
- **The preview calls the loader, not a copy of it.** `preview_foundation_bundle` uses the same
  `skill_loader.load_bundle(hints, root, overlays)` the pipeline calls, so "what a review of these
  files reads" cannot drift from what a review actually reads.
- The list returns paths and sizes only; a file body is fetched on selection, and one longer than
  `MAX_BROWSER_CHARS` is truncated for the viewer rather than refused (the file on disk is untouched).


## The daily learning pass

- `POST /skills/learn-today` (phase 74) is the only place that turns review outcomes into library edits
  on a schedule of one day. Never the whole history — that is Evolve's job.
- The outcome of a finding is the **reviewer's own reply on the pull request** (phase 76):
  `Accepted. …` / `Declined. …`, read by `outcome_service` at learn time from one comment list per PR
  reviewed in the last 7 days. A review's own import cannot hold that answer — the import happens before
  we post. Do not infer a decline from tone, and never count silence as acceptance: a finding with no
  reply is `unanswered`.
- It writes two things and only one of them is code: exact-match edits to the chosen foundation when
  `apply` is true (through `apply_file_changes`, so a backup exists), and a markdown suggestion for
  `EH-POC/eh-skill-hub` at `docs/suggestions/eh-skill-hub-code-review-<date>.md`.
- **Never push the suggestion.** Commissioning said so explicitly: it is a file for a human to review,
  not a pull request. The service has no git call and must not grow one.
- The call uses `LLM_EVOLVE_MAX_TOKENS` and the OpenCode reasoning override, like Evolve — a reasoning
  model spends the whole output budget before the JSON begins.
