from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Sodhnus AI"
    env: str = "development"
    frontend_url: str = "http://localhost:5173"
    backend_url: str = "http://localhost:8000"

    jwt_secret: str = "change-me"
    session_secret: str = "change-me-too"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    cookie_secure: bool = False

    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/auth/google/callback"

    database_url: str = "postgresql+asyncpg://sodhnus:sodhnus@localhost:5432/sodhnus"
    redis_url: str = "redis://localhost:6379/0"

    storage_backend: str = "local"
    storage_path: str = "./storage"
    s3_endpoint: str = "http://localhost:9000"
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_bucket: str = "sodhnus"

    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "sodhnus_chunks"

    llm_provider: str = "openai"
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    openrouter_api_url: str = ""
    openrouter_api_key: str = ""

    # Embeddings: "openai_compatible" (OpenRouter/OpenAI/HF router/Ollama etc.) or "huggingface" (local sentence-transformers)
    embedding_provider: str = "openai_compatible"
    embedding_api_url: str = ""   # falls back to openrouter_api_url / provider default
    embedding_api_key: str = ""   # falls back to openrouter_api_key / openai_api_key
    embedding_model: str = "text-embedding-3-small"

    chat_model: str = "gpt-4o-mini"


settings = Settings()
