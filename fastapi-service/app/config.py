from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    max_closet_images_per_user: int = 20

    # A runaway and abuse bound, NOT a free-tier cap (req-phase03.md §5.1,
    # MV-6). Once generation is debited from the coin wallet this applies to
    # paid runs too. Its job is to bound the damage from a bug, an automation
    # loop, or a stolen account -- cases where a balance check catches nothing,
    # because in all three the coins are genuinely present.
    max_daily_generations_per_user: int = 5

    # Coin cost tiers, priced by marginal cost class: image generation >>
    # image analysis >> metadata operations (req-phase03.md §5.1, MV-5).
    # Declared here as one table so no call site carries a price literal.
    # Only generation is priced above zero in this milestone; the other two
    # exist so that pricing them later is a config change rather than a hunt
    # for the places that should have charged.
    coin_cost_generation: int = 1
    coin_cost_analysis: int = 0
    coin_cost_metadata: int = 0

    # One-time grant for a new account, sized at four generations (ADL-048).
    # Four is the number of completed coordinate images the free magazine
    # composes from (§9.1), so a fully-spent grant yields exactly one issue's
    # material. Issued through the ledger like any other credit -- there is no
    # recurring drip of any kind.
    signup_grant_coins: int = 4

    google_cloud_project: str | None = None
    firebase_project_id: str | None = None
    firestore_database_id: str = "(default)"
    firestore_emulator_host: str | None = None
    firebase_auth_emulator_host: str | None = None

    gemini_api_key: str | None = None
    google_genai_api_key: str | None = None
    google_genai_use_vertexai: bool = False
    image_analysis_model: str = "gemini-2.5-flash"
    embedding_model: str = "gemini-embedding-001"
    embedding_dimensions: int = 768

    elasticsearch_url: str = "http://localhost:9200"
    elasticsearch_host: str | None = None
    elasticsearch_api_key: str | None = None
    elasticsearch_ca_certs: str | None = None
    elasticsearch_ssl_assert_fingerprint: str | None = None
    clothing_items_index: str = "clothing_items"

    cors_allow_origins: str = "*"

    r2_endpoint_url: str | None = None
    r2_public_endpoint_url: str | None = None
    r2_account_id: str | None = None
    r2_access_key_id: str | None = None
    r2_secret_access_key: str | None = None
    r2_bucket_name: str = "gen-fashion-images"

    task_queue_mode: str = "local"
    cloud_tasks_queue_embed: str | None = None
    cloud_tasks_location: str = "asia-northeast1"
    adk_internal_base_url: str = "http://localhost:3000"
    # Base URL of the fastapi-service itself, used to reach its own /internal/*
    # worker routes (e.g. /internal/tasks/process-upload). Distinct from
    # adk_internal_base_url (the ADK run-session target). Falls back to
    # adk_internal_base_url when unset to preserve older single-URL behavior.
    fastapi_internal_base_url: str | None = None

    # Shared secret guarding the /internal/* worker routes. Sent by the task
    # producers (LocalHttpTaskQueueAdapter / CloudTasksAdapter) and verified by
    # require_internal_secret. Unset => the internal routes are locked (503).
    internal_task_secret: str | None = None

    # Production OIDC hardening (Milestone 0 / MD-8).
    # Service account email that Cloud Tasks uses to mint OIDC tokens for the
    # fastapi worker route. When set, CloudTasksAdapter attaches an OIDC token
    # and require_internal_secret also verifies it. Unset locally → shared-secret
    # only (backward-compatible with make dev).
    internal_invoker_sa: str | None = None

    @property
    def project_id(self) -> str:
        return self.google_cloud_project or self.firebase_project_id or "gen-fashion-local"

    @property
    def auth_project_id(self) -> str:
        return self.firebase_project_id or self.project_id

    @property
    def firestore_project_id(self) -> str:
        # Firestore data lives in the Firebase project (same namespace the
        # frontend + auth use), which differs from the Vertex AI / compute
        # project (google_cloud_project) in local dev. In production all three
        # are the same project, so this is a no-op there.
        return self.firebase_project_id or self.project_id

    @property
    def resolved_elasticsearch_url(self) -> str:
        if self.elasticsearch_host and self.elasticsearch_url == "http://localhost:9200":
            host = self.elasticsearch_host
            if host.startswith("http://") or host.startswith("https://"):
                return host
            return f"http://{host}"
        return self.elasticsearch_url

    @property
    def resolved_gemini_api_key(self) -> str | None:
        return self.gemini_api_key or self.google_genai_api_key

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_allow_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
