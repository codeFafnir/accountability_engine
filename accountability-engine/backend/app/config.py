from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    api_key: str = "dev-api-key-change-me"
    database_url: str = "postgresql+psycopg2://accountability:accountability@localhost:5433/accountability"
    redis_url: str = "redis://localhost:6380/0"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_model_stage1: str = ""
    gemini_model_stage2: str = ""
    gemini_model_stage3: str = ""
    gemini_model_stage4: str = ""

    discord_bot_token: str = ""
    discord_guild_id: str = ""
    discord_commitments_channel_id: str = ""
    discord_rag_enabled: bool = True
    discord_rag_top_k: int = 5
    discord_rag_max_reply_chars: int = 1800

    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/v1/oauth/google/callback"

    leann_index_dir: str = "./data/leann"
    leann_backend: str = "hnsw"

    workspace_tz: str = "America/Los_Angeles"
    frontend_url: str = "http://localhost:5173"
    # Comma-separated extra origins allowed for CORS beyond frontend_url.
    # Example: CORS_EXTRA_ORIGINS=https://myapp.example.com
    cors_extra_origins: str = ""
    upload_dir: str = "./data/uploads"
    prompts_dir: str = "../prompts"

    @property
    def cors_origins(self) -> list[str]:
        origins = [self.frontend_url.rstrip("/")]
        for o in self.cors_extra_origins.split(","):
            o = o.strip()
            if o:
                origins.append(o)
        # Always permit localhost variants for local dev convenience.
        for local in ("http://localhost:5173", "http://127.0.0.1:5173"):
            if local not in origins:
                origins.append(local)
        return origins

    @property
    def resolved_prompts_dir(self) -> str:
        path = Path(self.prompts_dir)
        if path.is_absolute():
            return str(path)
        return str((Path(__file__).resolve().parent.parent.parent / "prompts").resolve())

    @property
    def model_for_stage1(self) -> str:
        return self.gemini_model_stage1 or self.gemini_model

    @property
    def model_for_stage2(self) -> str:
        return self.gemini_model_stage2 or self.gemini_model

    @property
    def model_for_stage3(self) -> str:
        return self.gemini_model_stage3 or self.gemini_model

    @property
    def model_for_stage4(self) -> str:
        return self.gemini_model_stage4 or self.gemini_model

    def ensure_dirs(self) -> None:
        Path(self.leann_index_dir).mkdir(parents=True, exist_ok=True)
        Path(self.upload_dir).mkdir(parents=True, exist_ok=True)


settings = Settings()
