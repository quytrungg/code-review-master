# Phase 62 — Update the review-skill library from its source, without ever losing the working copy

Plan for the change that lets the operator pull the newest `code-review` skill into a running
install, and that refuses safely — warning, old files intact — when the machine cannot read the
source repository.

## Objective & Scope

The app reads its default skill foundation from `SKILLS_DIR` (the bundled `code-review/` in a
checkout, `/data/code-review` in Docker). Nothing refreshes it: the bundle shipped at skill version
**1.17.1** while the hub's `main` is at **1.35.0** — 684 changed lines and 16 files (adjudication,
declined-findings audit, `reports-domain/`, `leave-domain/`) that no review has ever seen. Docker is
worse: `docker-entrypoint.sh` seeds `/data` only on **first** start, so an existing volume keeps the
old copy across image rebuilds.

**In scope**

- `GET /api/skills/source` — what the library source is configured to be, the installed version, and
  whether the process may write.
- `POST /api/skills/source/check` — compare the installed version with the source's, without
  touching the filesystem beyond a temp directory.
- `POST /api/skills/source/update` — replace `SKILLS_DIR` with the source's `skills/code-review`
  tree, atomically, keeping a backup.
- A **Library source** card on the Skills page: configured URL/ref, installed vs available version,
  **Check for updates** and **Update library**.
- Failure is a **warning, not a crash**: unreachable host, missing permission, no `git`, a source
  without `SKILL.md`, or a version that cannot be parsed all return `ok: false` with the reason, and
  the installed library is left byte-identical.
- Tests against a real local git repository (a `file://` remote), so no network and no mocks of git.

**Out of scope**

- No scheduled auto-pull inside the app. A cron/launchd entry calling the update endpoint is the
  operator's choice; the plan documents the one-liner instead of shipping a loop that rewrites the
  skill library unattended.
- No credential storage. The process uses the operator's ambient git configuration (SSH key,
  credential helper) exactly as a shell would; a token in the app's database would be a new secret to
  protect for no gain.
- No editing of individual files through this API — that is the existing upload flow.
- No schema change: the source is environment configuration (`SKILLS_SOURCE_*`), not per-account
  state, so there is no migration.

## High-Level Design

```mermaid
flowchart TD
    ui["Skills page → Library source<br/>Check / Update"] --> api["/api/skills/source[/check|/update]"]
    api --> svc["skill_source_service"]
    svc --> cfg{"SKILLS_SOURCE_URL set?"}
    cfg -->|no| unset["ok:false — 'no source configured'<br/>(library untouched)"]
    cfg -->|yes| writable{"serverless?"}
    writable -->|yes| ro["403 — read-only deployment"]
    writable -->|no| tmp["clone --depth 1 into a temp dir"]
    tmp -->|"network / permission / git missing"| warn["ok:false + reason<br/>installed library untouched"]
    tmp --> ok["validate: SKILL.md present, version parsed"]
    ok -->|invalid| warn
    ok --> cmp{"same version as installed?"}
    cmp -->|yes| same["ok:true, updated:false<br/>'already at 1.35.0'"]
    cmp -->|no| swap["backup SKILLS_DIR → .bak-<ts><br/>copy new tree → SKILLS_DIR.new<br/>rename into place"]
    swap --> done["ok:true, updated:true<br/>from_version → to_version, files"]
```

Two invariants the implementation is built around:

1. **Nothing is written into the live directory until the incoming tree has been validated.** The
   clone, the version read and the file count all happen in `tmpdir`.
2. **The swap is a rename, not a delete-then-copy.** The previous tree is moved aside as
   `SKILLS_DIR.bak-<timestamp>` first, so a crash between the two renames leaves a recoverable copy
   and the endpoint reports where it is.

```mermaid
sequenceDiagram
    participant U as Skills page
    participant A as POST /skills/source/update
    participant S as skill_source_service
    participant G as git
    U->>A: Update library
    A->>S: update()
    S->>S: require_writable(), source configured?
    S->>G: git clone --depth 1 --branch <ref> <url> <tmp>
    alt clone fails (auth, network, missing git)
        G-->>S: non-zero exit + stderr
        S-->>A: ok=false, detail="…permission denied…"
        A-->>U: 200 warning banner, library untouched
    else clone ok
        S->>S: read <path>/SKILL.md, parse version
        S->>S: move SKILLS_DIR → SKILLS_DIR.bak-<ts>
        S->>S: rename tmp/<path> → SKILLS_DIR
        S-->>A: ok=true, from/to version, file count
        A-->>U: 200 success, new version shown
    end
```

## API Contracts & Schema

**No Alembic revision.** The source lives in environment variables; `alembic_version` stays `0025`.

| setting | default | meaning |
| --- | --- | --- |
| `SKILLS_SOURCE_URL` | empty | git URL of the skills repository; empty disables the feature |
| `SKILLS_SOURCE_REF` | `main` | branch/tag to read |
| `SKILLS_SOURCE_PATH` | `skills/code-review` | path inside that repo holding the skill |
| `SKILLS_SOURCE_TIMEOUT_S` | `60` | ceiling for the git call |

```json
GET /api/skills/source
{
  "configured": true,
  "url": "git@github.com:EH-POC/eh-skill-hub.git",
  "ref": "main",
  "path": "skills/code-review",
  "installed_version": "1.17.1",
  "file_count": 27,
  "writable": true,
  "git_available": true
}
```

```json
POST /api/skills/source/check
{
  "ok": true,
  "detail": "1.17.1 installed, 1.35.0 available",
  "installed_version": "1.17.1",
  "remote_version": "1.35.0",
  "update_available": true,
  "warnings": []
}
```

A source this machine may not read is a **200 with `ok: false`**, never a 5xx — the same convention
the credential probes use, because the page must be able to say why:

```json
{ "ok": false, "detail": "git clone failed: Permission denied (publickey) …",
  "installed_version": "1.17.1", "remote_version": null,
  "update_available": false, "warnings": ["The installed library was not changed."] }
```

```json
POST /api/skills/source/update
{
  "ok": true,
  "updated": true,
  "from_version": "1.17.1",
  "to_version": "1.35.0",
  "files": 43,
  "backup": "/…/code-review.bak-20261204T143000",
  "detail": "Updated 1.17.1 → 1.35.0 (43 files).",
  "warnings": []
}
```

`403` only when the deployment is read-only (`SERVERLESS=true`), `422` when the source is not
configured at all — both are configuration errors the operator must fix, not warnings.

## Target File Map

**New**

- `docs/plans/phase_62_plan.md` — this document.
- `backend/app/services/skill_source_service.py` — status, check, update.
- `backend/app/schemas/skill_source.py` — the three response models.
- `backend/tests/test_skill_source.py` — local-git fixtures for update, no-op, unreachable, invalid,
  read-only, unconfigured.

**Changed**

- `backend/app/core/config.py` — the four `skills_source_*` settings.
- `backend/app/api/routes/skills.py` — three routes.
- `backend/app/schemas/skills.py` — re-export the new models with the rest of the skill schemas.
- `frontend/src/services/api.ts`, `frontend/src/types/index.ts` — the client side.
- `frontend/src/pages/SkillsPage.tsx` — the **Library source** card.
- `backend/.env.example`, `README.md`, `DOCS.md`, `CHANGELOG.md`, `backend/rules/conventions.md`
  (the write guard and the "never lose the working copy" rule).

**Left alone**

- `backend/alembic/`, `docker-entrypoint.sh` (seed-once behaviour stays; the update endpoint is the
  supported way to refresh an existing volume), the upload/evolution flows.

## Ordered Steps

1. **Plan doc** — this file.
2. **Service** — `status()`, `check()`, `update()` with the temp-dir/rename discipline. Verifiable:
   the new pytest module drives it against a `file://` repo and asserts the on-disk tree.
3. **Failure paths** — unreachable remote, source without `SKILL.md`, unparsable version,
   `serverless`. Verifiable: each returns `ok: false`/`403` **and** the installed tree's hashes are
   unchanged (the test hashes the directory before and after).
4. **Routes + schemas**. Verifiable: `pytest -q` green, including a 422 for an unconfigured source.
5. **Frontend card** — version pair, Check, Update, warning banner. Verifiable: `npm run build`.
6. **Docs** — `.env.example`, README, DOCS, CHANGELOG, conventions rule.
7. **Full gate** — `cd backend && pytest -q`; `cd frontend && npm run build`; a live check against
   the real hub.

## Verification

- `cd backend && pytest -q` — whole suite green, including the new module.
- `cd frontend && npm run build` — green.
- Live: with `SKILLS_SOURCE_URL` pointed at the hub, **Check** reports `1.17.1 → 1.35.0`, then
  **Update** rewrites `SKILLS_DIR`, the Skills page shows `1.35.0`, and `git status` in the checkout
  shows the updated `code-review/` tree (the operator decides whether to commit it).
- Failure proof: point the URL at a path this machine cannot read, run **Update**, and confirm the
  warning names the reason while the installed version and file hashes are unchanged.
- `alembic current` == `alembic heads` == `0025`.
