"""Runtime configuration. Every value can be overridden by an environment variable."""

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(ROOT / ".env"), extra="ignore")

    database_url: str = f"sqlite:///{ROOT / 'genie.db'}"
    data_dir: Path = ROOT / "data"
    frontend_dist: Path = ROOT / "frontend" / "dist"

    # Public origin, used in MCP client snippets and to accept the session cookie on /mcp.
    public_url: str = "http://localhost:8000"
    cookie_secure: bool = False
    cors_origins: str = ""

    session_days: int = 7
    mcp_token_days: int = 90
    eval_token_hours: int = 48
    eval_tokens_enabled: bool = True

    confirmation_ttl_seconds: int = 600
    high_value_threshold: int = 2000

    # Seconds after placement at which the simulator moves an order to each stage.
    sim_accepted_s: int = 15
    sim_preparing_s: int = 45
    sim_out_for_delivery_s: int = 100
    sim_delivered_s: int = 180
    sim_tick_s: float = 1.0

    road_factor: float = 1.3
    rider_kmph: float = 25.0

    # Any OpenAI-compatible chat-completions endpoint: a cloud provider, or a model on your own machine
    # (Ollama, LM Studio, llama.cpp, vLLM, or scripts/serve_local_model.py). Local addresses need no key.
    llm_api_key: str = ""
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    llm_model: str = "gemini-3.8-flash"
    llm_timeout_s: float = 45.0
    llm_max_steps: int = 8
    # Retries after a rate limit or a server error, waiting base, then 3 x base seconds.
    llm_retries: int = 2
    llm_retry_base_s: float = 1.0
    # Sent as reasoning_effort when set ("low" keeps thinking models quick). Leave blank if the provider rejects it.
    llm_reasoning_effort: str | None = None
    # "native" uses the provider's tool calling. "prompt" describes the tools in the system message and reads a JSON
    # reply instead, for models that were never taught tool calling (many small or self-trained models).
    llm_tool_mode: Literal["native", "prompt"] = "native"
    # USD per million tokens, for the cost estimate in the eval report. Set these from
    # your provider's current price list; they are never guessed.
    llm_price_in: float | None = None
    llm_price_out: float | None = None

    # Speech to text on the server, for browsers without built-in speech recognition. Any OpenAI-compatible
    # /audio/transcriptions endpoint: Groq or OpenAI Whisper in the cloud, or a local Whisper server. Off when blank.
    stt_base_url: str = ""
    stt_api_key: str = ""
    stt_model: str = "whisper-large-v3"

    @property
    def llm_on(self) -> bool:
        """A key was given, or the model runs on this machine or network and needs none."""
        return bool(self.llm_api_key) or _local(self.llm_base_url)

    @property
    def stt_on(self) -> bool:
        return bool(self.stt_base_url) and (bool(self.stt_api_key) or _local(self.stt_base_url))

    @model_validator(mode="after")
    def _render_address(self):
        # Render tells each service its own https address; use it unless PUBLIC_URL was set.
        if self.public_url == "http://localhost:8000" and os.environ.get("RENDER_EXTERNAL_URL"):
            self.public_url = os.environ["RENDER_EXTERNAL_URL"].rstrip("/")
        return self

    @field_validator("database_url")
    @classmethod
    def _driver(cls, v: str) -> str:
        # Hosting providers hand out postgres:// or postgresql:// URLs.
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix) :]
        return v

    @field_validator("llm_price_in", "llm_price_out", "llm_reasoning_effort", mode="before")
    @classmethod
    def _blank(cls, v):
        return None if v == "" else v


def _local(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    if host in {"localhost", "127.0.0.1", "::1", "host.docker.internal"} or host.endswith(".local"):
        return True
    return host.startswith(("192.168.", "10."))  # another machine on your own network


@lru_cache
def get_settings() -> Settings:
    return Settings()
