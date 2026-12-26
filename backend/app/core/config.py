"""Application configuration (TZ §11 — secrets via env)."""
from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- App ---
    app_name: str = "MedServicePrice.kz API"
    environment: str = Field(default="development")
    debug: bool = Field(default=True)
    # Echo every SQL statement to logs — opt-in only (floods stdout/ELK when on).
    sql_echo: bool = Field(default=False)

    # --- Database ---
    postgres_user: str = "msp"
    postgres_password: str = "msp_password"
    postgres_host: str = "db"
    postgres_port: int = 5432
    postgres_db: str = "medserviceprice"
    postgres_sslmode: str = ""  # require for hosted PostgreSQL (Neon)

    # --- Redis ---
    redis_host: str = "redis"
    redis_port: int = 6379
    redis_db: int = 0
    redis_connection_url: str = ""  # optional hosted Redis URL

    # --- Security (TZ §11) ---
    admin_api_key: str = Field(default="change-me-in-prod")
    cors_origins: str = Field(default="http://localhost:5173,http://localhost")
    # Per-IP ceiling for every public endpoint. Generous on purpose: a whole
    # classroom / office behind one NAT address shares a single bucket.
    rate_limit_per_minute: int = Field(default=600, ge=0)  # 0 disables the limit
    # Tighter per-IP bucket for the anonymous analytics endpoint, so one machine
    # cannot flood the events table or inflate the visitor count unnoticed.
    track_rate_per_minute: int = Field(default=240, ge=1)

    # --- First boot ---
    # Queue a parse of all sources when the database has no prices yet, so a
    # fresh deployment is not empty until the nightly schedule fires.
    auto_parse_on_empty: bool = Field(default=True)

    # --- Search ---
    # Semantic search is heavy (loads a multilingual transformer). Off by default so
    # the API container stays light; lexical (pg_trgm) always works, hybrid degrades
    # gracefully to lexical when this is false. Set true in the worker / when desired.
    enable_semantic: bool = Field(default=False)
    embedding_model: str = Field(default="paraphrase-multilingual-MiniLM-L12-v2")
    embedding_dim: int = 384

    # --- Parser (TZ §5.4) ---
    parser_user_agent: str = (
        "MedServicePriceBot/2.0 (+https://medserviceprice.kz; price aggregator; respects robots.txt)"
    )
    parser_delay_seconds: float = 1.5
    parser_max_retries: int = 3
    parser_timeout_seconds: float = 30.0
    fx_usd_kzt_fallback: float = 470.0

    # --- Cache TTLs (seconds, TZ §9) ---
    cache_ttl_autocomplete: int = 3600
    cache_ttl_offers: int = 600
    cache_ttl_clinic: int = 1800
    cache_ttl_fx: int = 86400

    # --- Data freshness (TZ §4) — offers older than this are "stale" ---
    stale_after_days: int = 30

    # --- File uploads (TZ §3.1) ---
    upload_dir: str = "/app/data/uploads"

    # --- Geocoding (TZ §3.4 map) — OSM Nominatim (public, no key) ---
    geocode_enabled: bool = True
    geocode_url: str = "https://nominatim.openstreetmap.org/search"

    # --- Places API (ratings/reviews/photos) — official, OFF by default ---
    # Reviews/ratings/photos must come from an official API, never scraped from
    # maps (ToS) — see clinic_enrich.py for the safe own-site enrichment path.
    places_provider: str = Field(default="none")  # 'none' | '2gis' | 'google'  (ratings/reviews/address)
    places_photo_provider: str = Field(default="none")  # 'none' | 'google' | '2gis'  (clinic photo only)
    twogis_api_key: str = ""
    google_places_key: str = ""
    places_reviews_limit: int = 5
    # Quota guards — each clinic is looked up AT MOST ONCE (result cached in DB).
    places_budget: int = 1000        # hard lifetime ceiling on Places API calls
    places_max_per_run: int = 50     # per-run cap so you enrich in controlled batches

    # --- Operational alerts ---
    # Where to email alerts (parse failed / no records / stale source). Empty = log only.
    alert_email: str = Field(default="")
    # A source with no successful parse in this many hours is flagged "stale".
    source_stale_hours: int = Field(default=48)

    # --- Logging / ELK observability ---
    # JSON logs always go to stdout (Filebeat-friendly). When ELASTIC_ENABLED is
    # true the app ALSO ships them straight to Elasticsearch (non-blocking) so the
    # admin Logs panel + Kibana work without extra shippers.
    elastic_enabled: bool = Field(default=False)
    elasticsearch_url: str = Field(default="http://elasticsearch:9200")
    elastic_index: str = Field(default="msp-logs")
    elastic_user: str = ""
    elastic_password: str = ""
    kibana_url: str = Field(default="")  # shown as a deep-link in the admin panel

    # --- AI assistant (OpenAI) — domain-scoped chatbot behind a safety gateway ---
    # OFF by default and useless without a key: the endpoint returns 503 when the
    # assistant is disabled or the key is missing. The key lives ONLY on the backend
    # (never shipped to the browser); every call passes through app/services/assistant.py
    # which validates the user prompt AND the model's reply (moderation + scope + leak checks).
    assistant_enabled: bool = Field(default=False)
    openai_api_key: str = Field(default="")
    openai_base_url: str = Field(default="https://api.openai.com/v1")
    # Cheap model for the answer + the scope/intent classifier. Keep them small: the
    # assistant only answers narrow questions about this product.
    openai_model: str = Field(default="gpt-4o-mini")
    openai_classifier_model: str = Field(default="gpt-4o-mini")
    openai_timeout_seconds: float = Field(default=20.0)
    # Catalog AI-suggest clusters many names into a big JSON reply — it legitimately
    # takes minutes, so it gets its own generous timeout (separate from the chat one).
    openai_batch_timeout_seconds: float = Field(default=240.0)
    openai_max_output_tokens: int = Field(default=500)
    # Guardrails / abuse limits.
    assistant_max_input_chars: int = Field(default=1000)
    assistant_max_history: int = Field(default=6)          # prior turns kept for context
    assistant_rate_per_minute: int = Field(default=12)     # per-IP burst guard
    assistant_rate_per_day: int = Field(default=200)       # per-IP daily guard
    assistant_daily_budget_calls: int = Field(default=5000)  # global OpenAI call ceiling / day

    # --- Email notifications (TZ §3.4) — optional; logs if SMTP_HOST unset ---
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "MedServicePrice.kz <noreply@medserviceprice.kz>"
    smtp_tls: bool = True

    def _postgres_url(self, driver: str, ssl_key: str) -> str:
        query = {ssl_key: self.postgres_sslmode} if self.postgres_sslmode else {}
        return URL.create(
            driver,
            username=self.postgres_user,
            password=self.postgres_password,
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
            query=query,
        ).render_as_string(hide_password=False)

    @property
    def database_url(self) -> str:
        return self._postgres_url("postgresql+asyncpg", "ssl")

    @property
    def sync_database_url(self) -> str:
        """Used by Alembic and Celery (sync engines)."""
        return self._postgres_url("postgresql+psycopg2", "sslmode")

    @property
    def redis_url(self) -> str:
        return self.redis_connection_url or f"redis://{self.redis_host}:{self.redis_port}/{self.redis_db}"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


DEFAULT_ADMIN_API_KEY = "change-me-in-prod"
DEFAULT_POSTGRES_PASSWORD = "msp_password"
MIN_ADMIN_API_KEY_LENGTH = 16


def production_config_errors(s: Settings) -> list[str]:
    """Insecure settings that must block a production start. Empty outside production."""
    if s.environment.strip().lower() != "production":
        return []
    errors: list[str] = []
    if s.admin_api_key == DEFAULT_ADMIN_API_KEY or len(s.admin_api_key) < MIN_ADMIN_API_KEY_LENGTH:
        errors.append(
            f"ADMIN_API_KEY must be a unique secret of at least {MIN_ADMIN_API_KEY_LENGTH} characters"
        )
    if s.postgres_password == DEFAULT_POSTGRES_PASSWORD:
        errors.append("POSTGRES_PASSWORD must be changed from the development default")
    if s.debug:
        errors.append("DEBUG must be false in production")
    if "*" in s.cors_origins_list:
        errors.append("CORS_ORIGINS must list explicit origins, not '*'")
    return errors


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
