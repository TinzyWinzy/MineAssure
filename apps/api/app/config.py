from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = (
        "postgresql+psycopg://mineassure:mineassure@localhost:5432/mineassure"
    )
    # Hosted override for the direct application role connection. The
    # Vercel Neon integration owns DATABASE_URL (pooled) and supplies
    # DATABASE_URL_UNPOOLED (direct). Setting this variable lets the app
    # use the direct mineassure_app connection without fighting the
    # integration managed variable.
    app_database_url: str | None = None
    secret_key: str = "change-me"
    signing_key_secret: str | None = None
    metrics_token: str | None = None
    environment: str = "development"
    api_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:5173"
    worker_in_process: bool = False
    worker_poll_seconds: int = 15
    worker_lazy: bool = False
    # Synthetic demonstration hosts only. Outside development/test this is the
    # single switch that permits password login, and it is further limited to
    # @demo.local accounts so it cannot mint a token for a real customer.
    allow_demo_login: bool = False
    cron_secret: str | None = None
    storage_backend: str = "local"
    storage_root: str = "storage"
    s3_bucket: str | None = None
    s3_region: str | None = None
    s3_endpoint_url: str | None = None
    s3_access_key_id: str | None = None
    s3_secret_access_key: str | None = None
    # Vercel Blob private store. Vercel injects these when the store is
    # connected to the project. No defaults, because a missing token must
    # fail storage operations loudly instead of writing to a wrong store.
    blob_read_write_token: str | None = None
    blob_store_id: str | None = None
    # Document intake. No scanner is bundled. ClamAV is used only when
    # explicitly configured, and an unscanned document is refused unless
    # the development flag below is set. Production rejects the flag.
    malware_scanner: str = "none"
    clamav_path: str | None = None
    defender_path: str | None = None
    allow_unscanned_documents: bool = False
    tesseract_path: str | None = None
    ocr_timeout_seconds: int = 60
    max_document_pages: int = 50
    max_image_pixels: int = 40_000_000
    max_image_dimension: int = 10_000
    pdf_render_dpi: int = 150
    # Argon2id work factors (RFC 9106). Tests lower these; production
    # must not, which is why they are settings rather than constants.
    argon2_time_cost: int = 3
    argon2_memory_cost: int = 65536
    argon2_parallelism: int = 4
    # OpenID Connect. Unset means the development login path only.
    oidc_issuer: str | None = None
    oidc_client_id: str | None = None
    oidc_client_secret: str | None = None
    oidc_redirect_uri: str | None = None

    @model_validator(mode="after")
    def _require_secrets_in_production(self):
        if self.app_database_url:
            self.database_url = self.app_database_url
        if self.oidc_issuer and not (self.oidc_client_id and self.oidc_redirect_uri):
            raise ValueError(
                "oidc_client_id and oidc_redirect_uri are required when oidc_issuer is set"
            )
        if self.environment == "production":
            if self.allow_unscanned_documents:
                raise ValueError(
                    "allow_unscanned_documents must not be enabled in production"
                )
            if self.secret_key == "change-me":
                raise ValueError("secret_key must be set in production")
            # RFC 7518 section 3.2, an HMAC key for HS256 must be at least
            # 32 bytes. A shorter key weakens every session token.
            if len(self.secret_key.encode("utf-8")) < 32:
                raise ValueError("secret_key must be at least 32 bytes")
            if not self.signing_key_secret or self.signing_key_secret == "change-me":
                raise ValueError("signing_key_secret must be set in production")
            if len(self.signing_key_secret.encode("utf-8")) < 32:
                raise ValueError("signing_key_secret must be at least 32 bytes")
            if self.signing_key_secret == self.secret_key:
                raise ValueError(
                    "signing_key_secret must differ from secret_key; session and "
                    "signature key material must not share one secret"
                )
            # Prometheus exposition is not tenant scoped, so it must require
            # an operator token rather than being readable anonymously.
            if not self.metrics_token or len(self.metrics_token.encode("utf-8")) < 32:
                raise ValueError(
                    "metrics_token must be set to at least 32 bytes in production"
                )
            if self.metrics_token in (self.secret_key, self.signing_key_secret):
                raise ValueError("metrics_token must differ from signing secrets")
            if "mineassure:mineassure@" in self.database_url:
                raise ValueError(
                    "default database credentials must not be used in production"
                )
        return self


settings = Settings()
