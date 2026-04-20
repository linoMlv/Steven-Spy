from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class LLMSettings(BaseModel):
    provider: str = "nvidia_nim"
    model: str
    temperature: float = 0.2
    max_tokens: int = 4096
    max_iterations: int = 15
    api_key: str = ""
    base_url: str = ""


class MemorySettings(BaseModel):
    vector_db: str = "chromadb"
    persist_dir: str = "data/chroma"
    collection: str = "news"
    dedup_threshold: float = 0.92
    embedding_model: str = "paraphrase-multilingual-MiniLM-L12-v2"


class DatabaseSettings(BaseModel):
    # URL SQLAlchemy. SQLite par défaut (chemin relatif au projet).
    # Postgres: "postgresql+psycopg://user:pwd@host:5432/steven"
    url: str = "sqlite:///data/steven.db"


class ObservabilitySettings(BaseModel):
    # console (lisible humain) ou json (structuré, pour ingestion log).
    log_format: str = "console"
    log_level: str = "INFO"
    # Port d'exposition Prometheus. 0 = désactivé.
    prometheus_port: int = 9100
    # OTLP collector endpoint (gRPC). Vide = tracing désactivé.
    otel_endpoint: str = ""
    otel_service_name: str = "steven"


class AlertSettings(BaseModel):
    threshold: int = 7
    recap_cron: str = "0 8 * * 1"


class NotifierSettings(BaseModel):
    active_channels: list[str] = Field(default_factory=lambda: ["discord"])
    alert_poll_interval_seconds: float = 5.0
    discord_token: str = ""
    discord_channel_id: str = ""
    discord_user_id: str = ""


class SandboxSettings(BaseModel):
    image: str = "steven-sandbox"
    timeout_seconds: int = 60
    memory_limit: str = "512m"
    cpus: str = "1.0"
    network: str = "none"


class PathSettings(BaseModel):
    scripts_dir: str = "scripts"
    tmp_scripts_dir: str = "tmp_scripts"
    prompts_dir: str = "prompts"
    logs_dir: str = "logs"

    def abs(self, key: str) -> Path:
        return PROJECT_ROOT / getattr(self, key)


class Settings(BaseModel):
    llm: LLMSettings
    memory: MemorySettings
    database: DatabaseSettings
    alerts: AlertSettings
    notifiers: NotifierSettings
    sandbox: SandboxSettings
    paths: PathSettings
    observability: ObservabilitySettings
    project_root: Path = PROJECT_ROOT


def _load_yaml() -> dict:
    cfg_path = PROJECT_ROOT / "config.yaml"
    with cfg_path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    load_dotenv(PROJECT_ROOT / ".env")
    raw = _load_yaml()

    llm_raw = raw.get("llm", {})
    llm = LLMSettings(
        provider=os.getenv("LLM_PROVIDER", llm_raw.get("provider", "nvidia_nim")),
        model=os.getenv("LLM_MODEL", llm_raw.get("model", "")),
        temperature=llm_raw.get("temperature", 0.2),
        max_tokens=llm_raw.get("max_tokens", 4096),
        max_iterations=llm_raw.get("max_iterations", 15),
        api_key=os.getenv("NVIDIA_API_KEY", ""),
        base_url=os.getenv("LLM_BASE_URL", llm_raw.get("base_url", "")),
    )

    notifiers_raw = raw.get("notifiers", {})
    notifiers = NotifierSettings(
        active_channels=notifiers_raw.get("active_channels", ["discord"]),
        alert_poll_interval_seconds=notifiers_raw.get("alert_poll_interval_seconds", 5.0),
        discord_token=os.getenv("DISCORD_BOT_TOKEN", ""),
        discord_channel_id=os.getenv("DISCORD_CHANNEL_ID", ""),
        discord_user_id=os.getenv("DISCORD_USER_ID", ""),
    )

    db_raw = dict(raw.get("database", {}))
    if "sqlite_path" in db_raw and "url" not in db_raw:
        # backcompat config legacy
        db_raw["url"] = f"sqlite:///{db_raw.pop('sqlite_path')}"
    if env_url := os.getenv("DATABASE_URL"):
        db_raw["url"] = env_url

    obs_raw = dict(raw.get("observability", {}))
    if env := os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
        obs_raw["otel_endpoint"] = env
    if env := os.getenv("LOG_FORMAT"):
        obs_raw["log_format"] = env
    if env := os.getenv("LOG_LEVEL"):
        obs_raw["log_level"] = env

    return Settings(
        llm=llm,
        memory=MemorySettings(**raw.get("memory", {})),
        database=DatabaseSettings(**db_raw),
        alerts=AlertSettings(**raw.get("alerts", {})),
        notifiers=notifiers,
        sandbox=SandboxSettings(**raw.get("sandbox", {})),
        paths=PathSettings(**raw.get("paths", {})),
        observability=ObservabilitySettings(**obs_raw),
    )
