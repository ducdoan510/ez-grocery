from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_database_url(url: str) -> str:
    """Ensure Postgres URLs use the psycopg v3 SQLAlchemy dialect automatically."""
    cleaned = url.strip()
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg://" + cleaned[len("postgres://") :]
    if cleaned.startswith("postgresql://"):
        return "postgresql+psycopg://" + cleaned[len("postgresql://") :]
    return cleaned


def _https_origin(host_or_url: str) -> str:
    cleaned = host_or_url.strip().rstrip("/")
    if not cleaned:
        return ""
    if cleaned.startswith(("http://", "https://")):
        return cleaned
    return f"https://{cleaned}"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "sqlite:///./ez_grocery.db"
    secret_key: str = "ez-grocery-dev-secret-change-in-production"

    # Optional explicit production URL (takes priority over Vercel system URLs)
    public_url: str = ""
    frontend_url: str = "http://localhost:5173"
    backend_url: str = "http://localhost:8000"
    static_dir: str = ""

    # Vercel system environment variables (populated automatically on Vercel)
    vercel: str = ""
    vercel_project_production_url: str = ""
    vercel_url: str = ""

    # Google OAuth 2.0
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = ""

    # Local Dev Sign-In fallback (disable in production with ALLOW_DEV_AUTH=false)
    allow_dev_auth: bool = True

    # Optional AI brainstorming providers
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    session_cookie_name: str = "ez_grocery_session"
    session_max_age_seconds: int = 60 * 60 * 24 * 14  # 14 days

    @property
    def is_vercel(self) -> bool:
        return self.vercel.strip().lower() in ("1", "true", "yes")

    @property
    def effective_database_url(self) -> str:
        return normalize_database_url(self.database_url)

    def _inferred_public_url(self) -> str:
        if self.public_url.strip():
            return _https_origin(self.public_url)
        if self.vercel_project_production_url.strip():
            return _https_origin(self.vercel_project_production_url)
        if self.vercel_url.strip():
            return _https_origin(self.vercel_url)
        return ""

    @property
    def effective_frontend_url(self) -> str:
        inferred = self._inferred_public_url()
        if inferred:
            return inferred
        return self.frontend_url.strip().rstrip("/")

    @property
    def effective_backend_url(self) -> str:
        inferred = self._inferred_public_url()
        if inferred:
            return inferred
        return self.backend_url.strip().rstrip("/")

    @property
    def effective_google_redirect_uri(self) -> str:
        if self.google_redirect_uri.strip():
            return self.google_redirect_uri.strip()
        return f"{self.effective_backend_url}/api/auth/google/callback"

    @property
    def google_oauth_enabled(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)

    @property
    def ai_providers(self) -> list[str]:
        providers: list[str] = []
        if self.gemini_api_key:
            providers.append("gemini")
        if self.openai_api_key:
            providers.append("openai")
        return providers


settings = Settings()
