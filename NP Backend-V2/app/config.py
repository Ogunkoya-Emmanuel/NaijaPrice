from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    database_url: str
    # Claude (Anthropic API) writes the forecast explanations. Optional: without
    # a key the app uses template explanations instead.
    anthropic_api_key: str = ""
    claude_model: str = "claude-haiku-5-5"
    app_env: str = "development"
    data_dir: str = "./data"

    # ── Crowd-price protection (see app/services/spam_detection.py) ─────────
    # Secret mixed into device/IP hashes so they can't be reversed or matched
    # across other sites. SET A LONG RANDOM VALUE IN PRODUCTION.
    submitter_salt: str = "dev-only-change-me"
    # How many reverse proxies sit in front of the app (Render = 1). Used to
    # read the real client IP from X-Forwarded-For without trusting spoofed values.
    trusted_proxy_count: int = 1
    # A new price more than this far from the city's recent median is flagged.
    city_price_band_pct: float = 40.0
    # Wider band used when a city has too few reports to compare against.
    national_price_band_pct: float = 60.0
    # Speed limits (submissions per rolling hour).
    max_submissions_per_device_hour: int = 20
    max_submissions_per_ip_hour: int = 60

    class Config:
        # .env.local (if it exists) overrides .env - used for local testing
        # against a copy of the database. Render has no .env.local, so the
        # live site is never affected. Both files are git-ignored.
        env_file = (".env", ".env.local")
        case_sensitive = False
        # ignore settings this version no longer uses (e.g. an old GEMINI_API_KEY
        # left in .env) instead of refusing to start
        extra = "ignore"


@lru_cache
def get_settings() -> Settings:
    return Settings()
