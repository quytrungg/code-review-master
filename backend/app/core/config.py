from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Environment-driven application configuration."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg://localhost:5432/code_review"
    skills_dir: str | None = None
    # Built frontend to serve from the same origin (the container image sets this).
    # Unset during development, where Vite serves the UI on :5173.
    frontend_dir: str | None = None
    # Uploaded Core Skill Foundations live here, one directory per foundation.
    foundations_dir: str | None = None
    skill_file_max_bytes: int = 2_000_000
    foundation_max_files: int = 500
    foundation_max_chars: int = 20_000_000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    ollama_timeout_s: float = 10.0
    llm_timeout_s: float = 180.0
    github_api_url: str = "https://api.github.com"
    # GitLab host used when a key does not pin its own base URL.
    gitlab_base_url: str = "https://gitlab.com"
    github_timeout_s: float = 30.0
    # Fernet key(s) for encrypting provider credentials at rest. Comma-separated: the first
    # encrypts, every entry decrypts (rotation). Never store it in the database or the repo.
    credentials_encryption_key: str | None = None
    # Serverless mode (Vercel): no migrations or orphan sweep at startup, NullPool engine,
    # read-only skills and no local Ollama. Local and Docker runs keep the default.
    serverless: bool = False
    # Invite-only deployments set this false after the first account exists.
    signup_enabled: bool = True
    # Hosted Ollama (API key auth). Local mode uses the URL stored in settings instead.
    ollama_cloud_url: str = "https://ollama.com"
    # OpenAI-compatible endpoint for the `openai:` provider (Codex/GPT models).
    openai_base_url: str = "https://api.openai.com/v1"
    # Claude sign-in (OAuth). The defaults are the public Claude Code client; a deployment with its
    # own registration overrides any of them without a code change. No secret lives here.
    claude_oauth_client_id: str = "9d1c250a-e61b-44d9-88ed-5944d1962f5e"
    claude_oauth_authorize_url: str = "https://claude.ai/oauth/authorize"
    claude_oauth_token_url: str = "https://console.anthropic.com/v1/oauth/token"
    claude_oauth_redirect_uri: str = "https://console.anthropic.com/oauth/code/callback"
    claude_oauth_scopes: str = "org:create_api_key user:profile user:inference"
    # Claude's newer generations think before answering, and the thinking tokens are charged to
    # `max_tokens` — a review call could spend the entire budget (8192, then 32768 in phase 79)
    # deliberating and return no text at all. "disabled" sends `thinking: {"type": "disabled"}` on
    # every Claude request; "default" omits the field and leaves the model's own choice in place.
    # The other providers have their own knobs (`LLM_*_REASONING_EFFORT`); this is Claude's.
    claude_thinking: str = "disabled"
    # Budgets. The skill library is far larger than a prompt, so it is sampled by relevance: the entry
    # file, the review contract, the changed stack's router, then the domain files that matched the
    # changed paths. Raised from 80,000 in phase 81, where the two frontend files alone (40,609 +
    # 42,552) could never fit beside the contract, so a React change shipped without the rules that say
    # how this repository writes a React claim.
    skills_max_chars: int = 120_000
    diff_max_chars: int = 60_000

    # Skill library source (phase 62). The default review-skill library can be refreshed from a git
    # repository instead of a redeploy: `skills_source_url` empty disables the feature. The process
    # uses the operator's ambient git credentials (SSH key, credential helper) exactly as a shell
    # would — no token is stored in the app, and a refusal is reported, never worked around.
    skills_source_url: str | None = None
    skills_source_ref: str = "main"
    skills_source_path: str = "skills/code-review"
    skills_source_timeout_s: int = 60
    # Past `diff_max_chars` the diff is reviewed in parts instead of being truncated: each part
    # holds whole files up to this many rendered characters, at most `llm_review_concurrency` in
    # flight. A single file larger than one part gets a part of its own.
    review_unit_chars: int = 25_000
    llm_review_concurrency: int = 3
    # Upper bound on findings stored for one review, highest severity first: several parts can each
    # return a full set, and a review nobody can read is not a better review.
    review_max_findings: int = 60
    llm_max_tokens: int = 16384
    # Review ingest (phase 51): a reasoning model can spend the shared budget before writing the
    # findings JSON and return empty content with `finish_reason: length` (review 24). Reviews get
    # their own floor; `reasoning_effort: none` is sent only to the OpenCode relay, which accepts it.
    # It outgrew the shared default in phase 79: a truncated chat call costs a message, a truncated
    # ingest costs the whole review (`failed`, every finished part discarded), so ingest gets the
    # largest budget. `claude-haiku-5-5` accepts 64000 here; 32768 is the working headroom.
    llm_review_max_tokens: int = 32768
    llm_review_reasoning_effort: str = "none"
    # Skill evolution (phase 34): the meta-analysis reads the foundation's rules and the last
    # 30 days of review history. Both are capped so one prompt cannot outgrow the context.
    evolution_skill_max_chars: int = 60_000
    evolution_history_max_chars: int = 24_000
    # The evolve answer is a JSON document of file edits, not a short review finding, and a
    # reasoning model can spend the whole shared budget before writing it (phase 50). It gets its
    # own floor; `reasoning_effort: none` is sent only to the OpenCode relay, which accepts it.
    llm_evolve_max_tokens: int = 32768
    llm_evolve_reasoning_effort: str = "none"
    # Local CLI-agent sessions (phase 48). One location per tool; unset resolves to the operator's
    # home directory. The caps keep one scan bounded: only the newest files inside the window are
    # opened, no single file is read past its byte cap, and the prompt text has its own budget.
    claude_sessions_dir: str | None = None
    codex_sessions_dir: str | None = None
    hermes_state_db: str | None = None
    agent_session_max_files: int = 300
    agent_session_file_max_bytes: int = 2_000_000
    agent_session_max_messages: int = 4_000
    agent_session_max_chars: int = 16_000
    # Where foundation backups are written before an in-place apply. Unset → <foundations_dir>/.backups
    backups_dir: str | None = None

    # Watches. Locally/Docker an asyncio loop checks every `watch_interval_minutes` (0 disables it);
    # serverless starts no loop and uses POST /api/watches/tick, authenticated by `watch_tick_secret`
    # (Vercel Cron sends it as the bearer token). The per-tick caps keep one tick inside a request.
    watch_interval_minutes: int = 10
    watch_tick_secret: str | None = None
    watch_max_checks_per_tick: int = 20
    watch_max_reviews_per_tick: int = 2
    # Standing policies are evaluated on the same tick. `max_active` is per policy; this caps how
    # many policy-started reviews one tick may begin, so a request never runs unbounded.
    policy_max_reviews_per_tick: int = 2
    # A claim older than this is treated as abandoned (a tick crashed mid-create) and retried.
    policy_claim_stale_minutes: int = 10

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def encryption_keys(self) -> tuple[str, ...]:
        """The configured Fernet key set, current key first; empty when unset."""
        raw = self.credentials_encryption_key or ""
        return tuple(part.strip() for part in raw.split(",") if part.strip())

    @property
    def resolved_database_url(self) -> str:
        """Resolve relative SQLite paths against the backend directory.

        Keeps `sqlite:///./app.db` stable no matter which cwd uvicorn is started from,
        while leaving absolute paths and non-SQLite URLs untouched.
        """
        prefix = "sqlite:///"
        if not self.database_url.startswith(prefix):
            return self.database_url
        path = self.database_url[len(prefix) :]
        if path in ("", ":memory:") or Path(path).is_absolute():
            return self.database_url
        return f"{prefix}{(BACKEND_DIR / path).resolve()}"

    @property
    def resolved_skills_dir(self) -> Path:
        """Locate the local review-skill directory.

        An explicit SKILLS_DIR wins; otherwise prefer the repository-level
        `./code-review` folder and fall back to `backend/code-review`.
        """
        if self.skills_dir:
            candidate = Path(self.skills_dir).expanduser()
            return candidate if candidate.is_absolute() else (BACKEND_DIR / candidate).resolve()
        repo_candidate = REPO_ROOT / "code-review"
        if repo_candidate.is_dir():
            return repo_candidate
        return BACKEND_DIR / "code-review"

    @property
    def resolved_foundations_dir(self) -> Path:
        """Directory holding uploaded Core Skill Foundations (one folder each)."""
        if self.foundations_dir:
            candidate = Path(self.foundations_dir).expanduser()
            return candidate if candidate.is_absolute() else (BACKEND_DIR / candidate).resolve()
        return REPO_ROOT / "code-review-foundations"

    @property
    def resolved_backups_dir(self) -> Path:
        """Directory holding foundation backups written before an in-place apply.

        It lives outside every foundation root, so a backup is never loaded into a prompt, and
        inside the uploaded-foundations directory, which is git-ignored.
        """
        if self.backups_dir:
            candidate = Path(self.backups_dir).expanduser()
            return candidate if candidate.is_absolute() else (BACKEND_DIR / candidate).resolve()
        return self.resolved_foundations_dir / ".backups"

    def _resolve_path(self, value: str | None, default: Path) -> Path:
        """Resolve a configured path against `backend/`, or fall back to the given default."""
        if not value:
            return default
        candidate = Path(value).expanduser()
        return candidate if candidate.is_absolute() else (BACKEND_DIR / candidate).resolve()

    @property
    def resolved_claude_sessions_dir(self) -> Path:
        return self._resolve_path(self.claude_sessions_dir, Path.home() / ".claude" / "projects")

    @property
    def resolved_codex_sessions_dir(self) -> Path:
        return self._resolve_path(self.codex_sessions_dir, Path.home() / ".codex" / "sessions")

    @property
    def resolved_hermes_state_db(self) -> Path:
        return self._resolve_path(self.hermes_state_db, Path.home() / ".hermes" / "state.db")

    @property
    def resolved_frontend_dir(self) -> Path | None:
        """Built frontend directory, or None when the API runs on its own.

        Relative paths resolve against `backend/`, matching `SKILLS_DIR`.
        """
        if not self.frontend_dir:
            return None
        candidate = Path(self.frontend_dir).expanduser()
        return candidate if candidate.is_absolute() else (BACKEND_DIR / candidate).resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()
