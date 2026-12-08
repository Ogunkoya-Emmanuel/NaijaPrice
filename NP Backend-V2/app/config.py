from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings

DEV_SALT = "dev-only-change-me"


class Settings(BaseSettings):
    database_url: str
    # Optional: without a key, template explanations are used.
    anthropic_api_key: str = ""
    claude_model: str = "claude-haiku-5-5"
    app_env: str = "development"
    data_dir: str = "./data"

    # Crowd-price protection
    # Secret salt for device/IP hashes; must be set in production.
    submitter_salt: str = DEV_SALT
    # Reverse proxies in front of the app (Render = 1), for X-Forwarded-For.
    trusted_proxy_count: int = 1
    # Flag prices further than this from the city's recent median.
    city_price_band_pct: float = 40.0
    # Used when the city has too few reports.
    national_price_band_pct: float = 60.0
    # Submissions per rolling hour.
    max_submissions_per_device_hour: int = 20
    max_submissions_per_ip_hour: int = 60

    @model_validator(mode="after")
    def _require_real_salt_in_production(self):
        if self.app_env == "production" and self.submitter_salt == DEV_SALT:
            raise ValueError("SUBMITTER_SALT must be set to a long random value in production")
        return self

    class Config:
        # .env.local overrides .env for local testing.
        env_file = (".env", ".env.local")
        case_sensitive = False
        # ignore unknown variables in .env
        extra = "ignore"


@lru_cache
def get_settings() -> Settings:
    return Settings()
