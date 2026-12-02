"""Central, server-only StudySphere integration configuration.

Values are read from the process environment. Secrets never leave this module
or appear in API responses; only boolean configuration status is exposed.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


def _path_env(name: str, default: str) -> Path:
    value = os.getenv(name, default)
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


@dataclass(frozen=True)
class Settings:
    app_env: str = os.getenv("APP_ENV", "development")
    app_secret_key: str = os.getenv("APP_SECRET_KEY", "")
    debug: bool = os.getenv("DEBUG", "false").lower() in {"1", "true", "yes"}
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./data/studysphere.db")
    storage_root: Path = _path_env("STORAGE_ROOT", "./data")
    upload_directory: Path = _path_env("UPLOAD_DIRECTORY", "./data/uploads")
    processed_directory: Path = _path_env("PROCESSED_DIRECTORY", "./data/processed")
    vector_directory: Path = _path_env("VECTOR_DIRECTORY", "./data/vectors")
    max_upload_size_mb: int = int(os.getenv("MAX_UPLOAD_SIZE_MB", "25"))
    allowed_upload_extensions: frozenset[str] = frozenset(
        item.strip().lower().lstrip(".")
        for item in os.getenv("ALLOWED_UPLOAD_EXTENSIONS", "pdf,docx,pptx,txt").split(",")
        if item.strip()
    )
    allowed_origins: tuple[str, ...] = tuple(
        item.strip() for item in os.getenv(
            "ALLOWED_ORIGINS",
            "http://localhost:3000,http://localhost:5173,http://127.0.0.1:3000,http://127.0.0.1:5173",
        ).split(",") if item.strip()
    )
    groq_api_key: str = os.getenv("GROQ_API_KEY", "")
    groq_model: str = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
    groq_max_completion_tokens: int = int(os.getenv("GROQ_MAX_COMPLETION_TOKENS", "4096"))
    exa_api_key: str = os.getenv("EXA_API_KEY", "")
    exa_api_url: str = os.getenv("EXA_API_URL", "https://api.exa.ai/search")
    embedding_provider: str = os.getenv("EMBEDDING_PROVIDER", "local_tfidf")
    embedding_model: str = os.getenv("EMBEDDING_MODEL", "")
    monitoring_api_key: str = os.getenv("MONITORING_API_KEY", "")
    mlflow_tracking_uri: str = os.getenv("MLFLOW_TRACKING_URI", "")
    dvc_repository_url: str = os.getenv("DVC_REPOSITORY_URL", "")
    artifact_storage_url: str = os.getenv("ARTIFACT_STORAGE_URL", "")
    docker_registry_url: str = os.getenv("DOCKER_REGISTRY_URL", "")

    def prepare_directories(self) -> None:
        for path in (self.storage_root, self.upload_directory, self.processed_directory, self.vector_directory):
            path.mkdir(parents=True, exist_ok=True)

    def integration_status(self) -> dict[str, dict[str, bool | str]]:
        return {
            "groq": {"configured": bool(self.groq_api_key), "provider": "Groq"},
            "exa": {"configured": bool(self.exa_api_key), "provider": "Exa"},
            "database": {"configured": bool(self.database_url), "provider": "SQLite"},
            "document_processing": {"configured": True, "provider": "Local extractors"},
            "vector_index": {"configured": True, "provider": self.embedding_provider},
            "mlflow": {"configured": bool(self.mlflow_tracking_uri), "provider": "MLflow"},
            "dvc": {"configured": bool(self.dvc_repository_url), "provider": "DVC"},
            "artifacts": {"configured": bool(self.artifact_storage_url), "provider": "Configured storage"},
            "docker": {"configured": bool(self.docker_registry_url), "provider": "Docker"},
        }


settings = Settings()
settings.prepare_directories()
