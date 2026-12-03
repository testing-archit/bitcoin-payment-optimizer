"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration for the local research simulator."""

    app_name: str = "Intelligent Bitcoin Payment Optimization"
    environment: str = "development"
    database_url: str = "sqlite:///./bitcoin_optimizer.db"
    data_directory: Path = Path(__file__).resolve().parents[2] / "data"
    cors_origins: list[str] = ["http://localhost:3000"]
    default_random_seed: int = 42
    max_branch_and_bound_nodes: int = 100_000
    branch_and_bound_timeout_seconds: float = 2.0
    max_experiment_runs: int = 100
    gemini_api_key: str | None = None
    gemini_text_model: str = "gemini-3.8-flash"
    gemini_live_model: str = "gemini-3.8-live"
    gemini_tts_model: str = "gemini-3.8-flash-tts"
    gemini_tts_voice: str = "Kore"
    # Optional real test-network mode. Mainnet keys and addresses are always rejected.
    testnet_network: str = "mutinynet"
    testnet_wallet_wif: str | None = None
    testnet_esplora_url: str | None = None
    testnet_max_send_sat: int = 5_000_000
    testnet_max_fee_rate_sat_vb: float = 100.0
    testnet_max_fee_sat: int = 100_000

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        """Accept a comma-separated environment value as well as a JSON list."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    """Return the cached process-wide settings instance."""
    return Settings()
