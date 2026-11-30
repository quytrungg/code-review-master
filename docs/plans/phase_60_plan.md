# Phase 60 — OpenCode Go is a plan, not a URL you have to remember

Plan for the change that makes the two OpenCode hosts a first-class choice in Settings and turns a
`402 Insufficient balance` into an instruction instead of a bill.

## Objective & Scope

A Go subscription key added with no base URL defaults to the Zen host. Zen authenticates the token,
lists the catalogue, and then refuses the first completion with `HTTP 402 Insufficient balance …
pay-as-you-go`, which names OpenCode's billing and not the mistake. The operator has no way to tell
Zen from Go in the UI, and the key's Test button reports healthy because listing models is not
billed.

**In scope**

- A **plan** selector for the OpenCode provider in Settings → Model providers: `Zen` (default),
  `Go`, `Custom URL`. No URL typing for the two real plans.
- Host-aware labels: the key's Test result and the review picker's note name the host that answered
  (`OpenCode Go` / `OpenCode Zen`), so "which host is this key on" is answerable from the UI.
- A `402` from the **Zen** host becomes an error that says a Go subscription must call the Go host
  and how to switch, while a `402` from the Go host names an exhausted quota. The provider's body is
  still appended, truncated, for debugging.
- The same mapping on the streaming path (discussion), not only the completion path.
- Tests for the classification, both `402` wordings, the catalogue note and the probe label.
- `README.md`, `CHANGELOG.md`, `backend/rules/providers-and-keys.md` and the `AGENTS.md` gotcha list.

**Out of scope**

- **No retry across hosts.** A silent Zen → Go retry would bill a different account than the one the
  operator selected and would hide the misconfiguration; the plan says the error must teach instead.
- No schema change and no migration: `llm_keys.base_url` already stores the host, and NULL already
  means "the provider default".
- No pricing-table work: `core/pricing.py` has no OpenCode entries today and this phase does not add
  them.
- No model capability checks per host (the Go catalogue is smaller than Zen's, and the picker
  already reflects whichever catalogue the key can read).
- No change to the OpenAI or Ollama providers' base-URL field.

## High-Level Design

The plan is derived from the stored base URL at the point of use — nothing new is persisted, so a
key written before this phase (and a key written by a script) classifies correctly.

```mermaid
flowchart LR
    form["Settings → Model providers<br/>Plan: Zen | Go | Custom"] -->|base_url| row[("llm_keys.base_url")]
    row --> eff["LLMKey.effective_base_url<br/>(NULL → Zen default)"]
    eff --> plan{"opencode_plan()"}
    plan -->|"/inference/go/"| go["OpenCode Go"]
    plan -->|"opencode.ai/inference"| zen["OpenCode Zen"]
    plan -->|"anything else"| custom["Custom host"]
    go --> call["POST /chat/completions<br/>+ x-opencode-session"]
    zen --> call
    custom --> call
    call -->|"200"| ok["findings / reply"]
    call -->|"402 on Zen"| hint["'A Go subscription must call the Go host —<br/>set the key's plan to OpenCode Go'"]
    call -->|"402 on Go"| quota["'The Go quota is exhausted'"]
```

Classification is a pure function over a string, so it is testable without a network:

```mermaid
stateDiagram-v2
    [*] --> inspect
    inspect --> Go: url contains "/inference/go/"
    inspect --> Zen: url starts with "https://opencode.ai/inference"
    inspect --> Custom: any other host
    Go --> [*]
    Zen --> [*]
    Custom --> [*]
```

## API Contracts & Schema

**No Alembic revision.** `llm_keys` already carries `base_url` (nullable `text`); Zen stays `NULL`
so existing rows need no backfill. `alembic_version` stays at `0025`.

The wire format does not change either — the frontend maps the plan onto the existing field:

```json
POST /api/keys/llm
{
  "provider": "opencode",
  "api_key": "oc-…",
  "base_url": "https://opencode.ai/inference/go/openai/v1",
  "default_model": "deepseek-v4.1-flash",
  "label": "OpenCode Go"
}
```

`base_url: null` means Zen. The two constants are:

| plan | base URL |
| --- | --- |
| Zen | `https://opencode.ai/inference/openai/v1` |
| Go | `https://opencode.ai/inference/go/openai/v1` |

`GET /api/models` entries change only in their human-readable `note` (the id and availability are
untouched):

```json
{ "id": "opencode:deepseek-v4.1-flash", "provider": "opencode", "available": true,
  "note": "OpenCode Go" }
```

A failed OpenCode completion raises `LLMError` with `status_code: 402` and this shape:

```
OpenCode Zen returned HTTP 402: Insufficient balance … This key may be an OpenCode Go
subscription pointed at the Zen host — open Settings → Model providers and set the plan to
OpenCode Go. If it is a Zen key, top up the balance instead.
```

## Target File Map

**New**

- `docs/plans/phase_60_plan.md` — this document.

**Changed**

- `backend/app/services/llm_service.py` — `OPENCODE_GO_URL`, `OPENCODE_PLAN_*`,
  `opencode_plan()`, `opencode_label()`, `_opencode_http_error()`; wired into `_generate_openai`
  and `_stream_openai`.
- `backend/app/api/routes/models.py` — the OpenCode note names the host.
- `backend/app/services/keys_service.py` — the probe label names the host, so Test says which one.
- `backend/tests/test_opencode_transport.py` — classification, both `402` wordings, note and label.
- `frontend/src/components/KeyManager.tsx` — plan selector for `opencode`, plan label on the key
  row, URL input kept for every other provider.
- `backend/rules/providers-and-keys.md` — the Zen/Go rule plus the error mapping.
- `README.md` — how to add a Go key.
- `CHANGELOG.md` — Phase 60 entry.

**Proposed, not applied here**

- `AGENTS.md` §12 gotcha ("one OpenCode provider, two hosts") — that file is a protected
  agent-instruction file, so the edit needs an explicit approval. The wording is ready; apply it
  separately rather than smuggling it in with this change.

**Left alone**

- `backend/alembic/` (no revision), `backend/app/models/keys.py` (defaults stay correct: Zen is the
  default, Go is the override), `frontend/src/types/index.ts` (`base_url` is still the field),
  `backend/app/core/pricing.py`.

## Ordered Steps

1. **Plan doc** — this file. Verifiable: `git status` shows it added.
2. **Backend classification** — constants plus `opencode_plan` / `opencode_label`, no call site yet.
   Verifiable: `pytest -q -k opencode` green, including the new classification tests.
3. **Backend error mapping** — `_opencode_http_error` used by both the completion and stream paths.
   Verifiable: a mocked `402` on the Zen host raises the Go hint; the same `402` on the Go host
   does not; a real key's `402` still carries `status_code == 402`.
4. **Host-aware labels** — models route note and key-test label. Verifiable: `/api/models` note is
   `OpenCode Go` for a Go key, and `POST /api/keys/llm/{id}/test` returns a detail naming the host.
5. **Frontend plan selector** — `Zen | Go | Custom URL` for `opencode` only, plus the plan label on
   the key row. Verifiable: `npm run build` (tsc) green; manual check that the URL field appears
   only for `Custom URL` and that adding a Go key stores the Go base URL.
6. **Docs** — rules, README, CHANGELOG. Verifiable: the rule states the mapping the code
   implements. The `AGENTS.md` gotcha is proposed separately (protected file, needs approval).
7. **Full gate** — `cd backend && pytest -q`; `cd frontend && npm run build`; a live check against
   the operator's own Go key.

## Verification

- `cd backend && pytest -q` — whole suite green, including the new OpenCode cases.
- `cd frontend && npm run build` — `tsc -b` + Vite build green (no test runner in this project).
- Live, with the operator's Go key on `deepseek-v4.1-flash`:
  `probe_openai` through `keys_service.credentials_for()` reports `ok` and the Go catalogue, and one
  64-token completion returns `OK` — the same call that answered `402` on the Zen host.
- Regression: a key with `base_url = NULL` still resolves to Zen and still reports as `OpenCode Zen`.
- No migration is created, so `alembic current` and `alembic heads` both stay `0025`.
