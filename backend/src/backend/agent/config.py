"""Configuration for the weather agent and the HTTP API."""

import os

from pydantic import BaseModel, ConfigDict, Field


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() not in {"0", "false", "no", "off"}


class Settings(BaseModel):
    """Validated runtime settings, loaded from the environment once."""

    model_config = ConfigDict(frozen=True)

    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:4b"
    llm_think: bool = True
    llm_timeout_s: float = Field(900, gt=0)
    llm_max_tokens: int = Field(3072, gt=0)
    llm_num_ctx: int = Field(8192, gt=0)
    agent_max_steps: int = Field(4, ge=1, le=10)

    cache_enabled: bool = True
    redis_url: str = "redis://localhost:6379/0"
    cache_ttl_s: int = Field(900, gt=0)
    redis_timeout_s: float = Field(1.0, gt=0)

    api_title: str = "Weather Agent API"
    api_version: str = "1.0.0"
    api_prefix: str = "/api/v1"
    cors_origins: tuple[str, ...] = ("*",)

    @classmethod
    def from_env(cls) -> "Settings":
        origins = tuple(
            origin.strip()
            for origin in os.getenv("CORS_ORIGINS", "*").split(",")
            if origin.strip()
        )
        return cls(
            ollama_url=os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/"),
            ollama_model=os.getenv("OLLAMA_MODEL", "qwen3:4b"),
            llm_think=_env_bool("QWEN_THINK", True),
            llm_timeout_s=float(os.getenv("LLM_TIMEOUT_S", "900")),
            llm_max_tokens=int(os.getenv("LLM_MAX_TOKENS", "3072")),
            llm_num_ctx=int(os.getenv("LLM_NUM_CTX", "8192")),
            agent_max_steps=int(os.getenv("AGENT_MAX_STEPS", "4")),
            cache_enabled=_env_bool("CACHE_ENABLED", True),
            redis_url=os.getenv("REDIS_URL", "redis://localhost:6379/0"),
            cache_ttl_s=int(os.getenv("CACHE_TTL_S", "900")),
            redis_timeout_s=float(os.getenv("REDIS_TIMEOUT_S", "1.0")),
            api_title=os.getenv("API_TITLE", "Weather Agent API"),
            api_version=os.getenv("API_VERSION", "1.0.0"),
            api_prefix=os.getenv("API_PREFIX", "/api/v1"),
            cors_origins=origins or ("*",),
        )
