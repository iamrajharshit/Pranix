# SPDX-License-Identifier: AGPL-3.0-only
"""Typed settings. Secrets are SecretStr and are only ever shown as short fingerprints (CFG-02)."""

from __future__ import annotations

import hashlib
from functools import cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# In a source checkout: <repo>/backend/src/pranix/config/settings.py. In the Docker image these
# paths do not exist and nothing below changes anything.
BACKEND_DIR = Path(__file__).resolve().parents[3]
REPO_DIR = BACKEND_DIR.parent
PATH_FIELDS = ("ephe_path", "geo_db_path", "fonts_dir", "web_dist")


def _resolve(value: str, default: str) -> str:
    """Make a data path work whichever folder the server was started from.
    Relative paths are tried against the working folder, backend/ and the repo root; the Docker
    default (/app/data/...) falls back to the repo's data/ folder when it is not there."""
    p = Path(value)
    if value == default and not p.exists():  # checked first: "/app/..." has no drive on Windows
        local = REPO_DIR / "data" / p.name if p.parent.name == "data" else REPO_DIR / "web" / "dist"
        return str(local) if local.exists() else value
    if p.is_absolute() or value.startswith(("/", "\\")):
        return value
    for base in (Path.cwd(), BACKEND_DIR, REPO_DIR):
        if (base / p).exists():
            return str((base / p).resolve())
    return value


FakeMode = Literal["off", "ok", "invalid_json", "numerals", "fear", "unknown_fact", "slow", "rate_limited", "down"]


class Settings(BaseSettings):
    # Real environment variables win; a local .env fills the rest. It is found next to the code
    # (repo root or backend/) or in the working folder, so the start folder does not matter.
    # .env is git-ignored. On Render there is no .env: values come from its secret store.
    model_config = SettingsConfigDict(
        env_prefix="PRANIX_",
        env_file=(REPO_DIR / ".env", BACKEND_DIR / ".env", "../.env", ".env"),
        extra="ignore",
    )

    env: Literal["dev", "test", "prod"] = "dev"
    service_mode: Literal["all", "distributed"] = "all"
    ephe_path: str = "/app/data/ephe"
    geo_db_path: str = "/app/data/geonames.sqlite"
    fonts_dir: str = "/app/data/fonts"
    web_dist: str = "/app/web"
    # Meaning-keyed AI cache (D70): a SQLite file on a writable volume; empty = in-memory only.
    cache_path: str = ""
    feature_chat: bool = False
    feature_inspect: bool = False  # Chart Inspector (plan §15.7 launch gate); turn on in .env to try it
    feature_passkeys: bool = False
    max_profiles_per_user: int = Field(default=5, ge=1, le=20)
    guest_ttl_seconds: int = Field(default=86_400, ge=60, le=86_400)
    guest_cache_max: int = Field(default=2_000, ge=10, le=50_000)
    rate_profiles_per_min: int = Field(default=30, ge=1)
    rate_places_per_min: int = Field(default=60, ge=1)
    rate_insights_per_min: int = Field(default=20, ge=1)
    # Cards worked out at once across all dashboards (one shared pool; providers have their own buckets)
    card_workers: int = Field(default=8, ge=1, le=64)
    rate_images_per_min: int = Field(default=10, ge=1)
    rate_inspect_per_min: int = Field(default=60, ge=1)  # cheap: built in milliseconds (plan §8)
    rate_inspect_reading_per_min: int = Field(default=30, ge=1)  # may call an AI provider (plan §8)
    rate_chat_per_hour: int = Field(default=20, ge=1)  # guests, FR-CHAT-05; signed-in limits come with A1
    chat_workers: int = Field(default=8, ge=1, le=64)  # threads that read provider streams for VEDA (V1)
    # Library: production serves approved entries only (FR-LIB-03); dev/test also serve drafts.
    library_allow_drafts: bool | None = None
    # AI providers (insights chain, FR-LLM). Model names change: verify against each console.
    # D87 (owner, 28 Nov 2026): pinned stable models, never a "-latest" alias that can change under us
    gemini_models: list[str] = ["gemini-3.8-flash", "gemini-3.6-flash"]
    gemini_thinking_level: Literal["low", "medium", "high"] = "low"
    gemini_rpm: int = Field(default=10, ge=1)
    # D87: llama-3.3-70b-versatile was retired on 16 Aug 2026; gpt-oss is Groq's free production line
    groq_models: list[str] = ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]
    groq_rpm: int = Field(default=30, ge=1)  # free plan, per model
    groq_tpm: int = Field(default=8000, ge=100)  # free plan tokens a minute, per model: the tight limit
    groq_reasoning_effort: Literal["low", "medium", "high"] = "low"
    # Share of those tokens kept for chat. Not the request share: a card reading costs about 1,800 tokens,
    # so readings need at least that much a minute or Groq could never serve one (D87)
    groq_chat_token_share: float = Field(default=0.7, ge=0.0, le=1.0)
    # Share of Groq's free quota kept for VEDA chat; readings get the rest (D82 §2 budgets, §6)
    groq_chat_share: float = Field(default=0.8, ge=0.0, le=1.0)
    # Local model (F5, D77): one setting group for both places it runs.
    #   PC:     PRANIX_LOCAL_LLM_URL=http://localhost:11434/v1   PRANIX_LOCAL_LLM_MODEL=gemma4:e2b   (Ollama)
    #   Oracle: PRANIX_LOCAL_LLM_URL=http://llm:8080/v1          + PRANIX_LOCAL_LLM_API_KEY          (llama.cpp)
    local_llm_url: str = ""
    local_llm_model: str = "gemma4:e2b"
    local_llm_timeout_s: float = Field(default=60.0, ge=1.0, le=600.0)
    local_llm_rpm: int = Field(default=6, ge=1)
    local_llm_concurrency: int = Field(default=1, ge=1, le=8)
    # Where Gemma, the last AI before curated text, comes from (D91). One switch:
    #   local       the OpenAI-compatible server at PRANIX_LOCAL_LLM_URL: Ollama on the PC, or llama.cpp
    #               on a server ("ollama" is accepted as another name for it)
    #   openrouter  Gemma on OpenRouter's free tier, with OPENROUTER_API_KEY. Chart facts only, never
    #               typed chat: free endpoints may keep or train on prompts (D32, D91)
    #   off         no Gemma at all
    gemma_source: Literal["local", "openrouter", "off"] = "local"
    openrouter_model: str = "google/gemma-4-26b-a4b-it:free"
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_timeout_s: float = Field(default=30.0, ge=1.0, le=300.0)
    # OpenRouter's free models: 20 requests a minute, and 50 a day (1,000 a day once the account has
    # ever bought 10 credits). Failed calls count too. Set openrouter_rpd to your account's limit.
    openrouter_rpm: int = Field(default=20, ge=1, le=20)
    openrouter_rpd: int = Field(default=50, ge=1, le=1000)
    # Gemma 4 can think before it answers. Off by default: a card needs wording, not reasoning, and
    # thinking makes each answer slower. When on, the reasoning text is still never returned or kept.
    openrouter_reasoning: bool = False
    # Which chain the insights use: "default" = Gemini free -> Groq -> local -> curated;
    # "dev" = local only (offline, zero cost); "cloud" = Gemini and Groq only (no local model).
    llm_chains: Literal["default", "dev", "cloud"] = "default"
    # Background re-wording (D77): a reading served as curated text is re-worded later by the local
    # model, one at a time, and cached for the next reader. Needs gemma_source=local and
    # PRANIX_LOCAL_LLM_URL; with OpenRouter the small daily quota is kept for live readers (D91).
    background_reword: bool = True
    background_reword_max: int = Field(default=200, ge=1, le=5000)
    # Test-only fake provider (F1): replaces every real provider; refused in prod.
    # D88 (owner, 28 Nov 2026): "How VEDA answered" in the chat panel: the masked question, the facts and
    # prompt sent, the raw answer and every replaced sentence, sent only to the browser that asked, never
    # logged or stored. Development and tests only; prod refuses to start with it on.
    chat_debug: bool = False
    # Calls each cloud provider may hold at once (15 Dec 2026): a dashboard asks for its cards in parallel,
    # and a free tier refuses a burst; a card that finds a provider full moves straight to the next one.
    llm_max_inflight: int = Field(default=2, ge=1, le=16)
    llm_fake: FakeMode = "off"
    llm_fake_delay_ms: int = Field(default=0, ge=0, le=60_000)
    # Behind our own proxy only: rate limits read X-Forwarded-For from the right, skipping
    # proxy_hops - 1 trusted proxies (Caddy alone = 1). Never trust the header without a proxy.
    trust_proxy: bool = False
    proxy_hops: int = Field(default=1, ge=1, le=5)
    map_tile_url: str = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"

    # Secrets (required in prod, optional in dev/test)
    database_url: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    groq_api_key: SecretStr | None = None
    local_llm_api_key: SecretStr | None = None
    # Read from PRANIX_OPENROUTER_API_KEY or, as OpenRouter's own docs name it, OPENROUTER_API_KEY
    openrouter_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("openrouter_api_key", "PRANIX_OPENROUTER_API_KEY", "OPENROUTER_API_KEY"),
    )
    log_pepper: SecretStr | None = None
    chart_key_pepper: SecretStr | None = None

    @field_validator(
        *(
            "database_url",
            "gemini_api_key",
            "groq_api_key",
            "local_llm_api_key",
            "openrouter_api_key",
            "log_pepper",
            "chart_key_pepper",
        ),
        mode="before",
    )
    @classmethod
    def _blank_is_missing(cls, v: object) -> object:
        # "PRANIX_GROQ_API_KEY=" in a .env means "not set", never an empty key or empty pepper.
        if isinstance(v, SecretStr):
            v = v.get_secret_value()
        return None if isinstance(v, str) and not v.strip() else v

    @field_validator("local_llm_url", "openrouter_base_url")
    @classmethod
    def _http_url(cls, v: str) -> str:
        v = v.strip()
        if v and not v.startswith(("http://", "https://")):
            raise ValueError("must start with http:// or https://")
        return v.rstrip("/")

    @field_validator("gemma_source", mode="before")
    @classmethod
    def _gemma_source_names(cls, v: object) -> object:
        # "ollama" and "llamacpp" both mean the local OpenAI-compatible server
        if isinstance(v, str):
            v = v.strip().lower()
            return "local" if v in ("ollama", "llamacpp", "llama.cpp") else v
        return v

    @model_validator(mode="after")
    def _resolve_paths(self) -> Settings:
        for name in PATH_FIELDS:
            setattr(self, name, _resolve(getattr(self, name), type(self).model_fields[name].default))
        return self

    def secret_fingerprints(self) -> dict[str, str]:
        """Names and 6-char fingerprints only; never the value."""
        out = {}
        for name, value in self:
            if isinstance(value, SecretStr):
                out[name] = hashlib.sha256(value.get_secret_value().encode()).hexdigest()[:6]
            elif name in SECRET_NAMES:
                out[name] = "missing"
        return out

    @property
    def allow_drafts(self) -> bool:
        return self.library_allow_drafts if self.library_allow_drafts is not None else self.env != "prod"

    @property
    def chat_debug_on(self) -> bool:
        """D88's view, belt and braces: never in prod, even if the start-up check were skipped."""
        return self.chat_debug and self.env != "prod"

    def problems(self) -> list[str]:
        """Prod must have the peppers. The database becomes required with accounts (P1.5);
        missing AI keys are allowed: insight cards then use curated library text (FR-LLM-16)."""
        if self.env != "prod":
            return []
        out = []
        if self.chat_debug:  # D88: the developer view shows prompts and raw answers
            out.append("chat_debug must be off in prod")
        if self.llm_fake != "off":
            out.append("llm_fake must be off in prod")
        if self.library_allow_drafts:  # FR-LIB-03: production serves owner-approved entries only
            out.append("library_allow_drafts must be off in prod")
        if self.llm_chains == "dev":
            out.append("llm_chains=dev is for a developer machine, not prod")
        if self.gemma_source == "local" and self.local_llm_url and self.local_llm_api_key is None:
            out.append("local_llm_api_key is required in prod when local_llm_url is set")
        if self.gemma_source == "openrouter" and self.openrouter_api_key is None:
            out.append("gemma_source=openrouter needs OPENROUTER_API_KEY")
        for n in REQUIRED_IN_PROD:
            v = getattr(self, n)
            if v is None:
                out.append(f"{n} is required in prod")
            elif len(v.get_secret_value()) < MIN_PEPPER_CHARS:
                out.append(f"{n} must be at least {MIN_PEPPER_CHARS} characters in prod")
        return out


SECRET_NAMES = (
    "database_url",
    "gemini_api_key",
    "groq_api_key",
    "local_llm_api_key",
    "openrouter_api_key",
    "log_pepper",
    "chart_key_pepper",
)
REQUIRED_IN_PROD = ("log_pepper", "chart_key_pepper")
MIN_PEPPER_CHARS = 32  # e.g. python -c "import secrets; print(secrets.token_hex(32))"


@cache
def get_settings() -> Settings:
    return Settings()
