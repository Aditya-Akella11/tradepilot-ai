from datetime import date, datetime
from functools import lru_cache
from zoneinfo import ZoneInfo
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _today_in_new_york() -> date:
    return datetime.now(ZoneInfo("America/New_York")).date()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "TradePilot AI API"
    environment: str = "development"

    database_url: str = (
        "postgresql+psycopg://tradepilot:tradepilot_pass@localhost:5432/tradepilot_db"
    )
    redis_url: str = ""
    quote_cache_ttl_seconds: int = 180  # 3 minutes (within 1-5 min guideline)

    jwt_secret_key: str = "dev-only-secret-change-in-production-32bytes"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440  # 24 hours
    cookie_name: str = "tradepilot_access_token"
    cookie_secure: bool = False
    cookie_samesite: str = "lax"

    cors_origins: str = "http://localhost:4200,http://localhost:80"

    # Private signup allowlist, read by the running API at runtime from
    # this variable ONLY. Format in backend/.env:
    # ALLOWED_DOMAINS="example.com:2,example.org:1".
    # The list is never stored in code (this repo may be pushed to Git) and
    # never stored in the database - the .env file on the server is the
    # single source of truth. Empty/unset means signup is closed.
    # Changing it = edit backend/.env and restart the backend.
    allowed_domains: str = ""

    # Email domain whose users may use the admin Historical Signal
    # Simulator (point-in-time backtest tool). Read ONLY from the
    # ADMIN_DOMAIN variable in backend/.env - never hardcoded. Empty
    # (the default) disables the simulator entirely. This is separate
    # from the signup allowlist above: it grants no accounts and no
    # admin rights, only access to the simulator endpoint/page.
    admin_domain: str = ""

    # The trading day the app treats as "today" for the database-first rule.
    reference_today: date = Field(default_factory=_today_in_new_york)
    # Earliest date real historical bars are fetched for (from Tiingo).
    history_start_date: date = date(2023, 1, 1)

    # Real market-data provider keys. Server-side only; never sent to Angular.
    # There is deliberately no provider-mode switch and no offline fallback:
    # if a required key is missing, the adapters raise a configuration error.
    finnhub_api_key: str = ""
    tiingo_api_key: str = ""
    massive_api_key: str = ""
    alphavantage_api_key: str = ""

    @property
    def historical_cutoff_date(self) -> date:
        """All daily bars up to 2026-11-30 are stored in PostgreSQL and never fetched from an API."""
        return date(2026, 11, 30)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


def can_use_simulator(email: str) -> bool:
    """True when the simulator is enabled (ADMIN_DOMAIN set) and the
    email's domain matches it (case-insensitive). The configured domain
    value itself is never returned to clients - only this boolean."""
    admin_domain = (get_settings().admin_domain or "").strip().lower()
    if not admin_domain or "@" not in (email or ""):
        return False
    return email.strip().lower().rsplit("@", 1)[1] == admin_domain


def parse_allowed_domains(raw: str) -> list[tuple[str, int, bool]]:
    """Parse "example.com:2,example.org:1" into [(domain, max_accounts, True)].

    Malformed entries are skipped; an empty string yields an empty list.
    (The third tuple element is kept for backwards compatibility with the
    old seeded-row shape; env-configured domains are always active.)
    """
    result: list[tuple[str, int, bool]] = []
    for part in (raw or "").split(","):
        part = part.strip()
        if not part or ":" not in part:
            continue
        domain, _, limit = part.rpartition(":")
        domain = domain.strip().lower()
        try:
            max_accounts = int(limit.strip())
        except ValueError:
            continue
        if domain and max_accounts > 0:
            result.append((domain, max_accounts, True))
    return result


def get_allowed_domains() -> list[tuple[str, int]]:
    """The signup allowlist as [(domain, max_accounts)], parsed fresh from
    the ALLOWED_DOMAINS env variable on every call.

    Env-only by design: allowed domains are configuration, not data - they
    are never read from or written to the database. An empty list means
    signup is closed.
    """
    return [
        (domain, max_accounts)
        for domain, max_accounts, _active in parse_allowed_domains(
            get_settings().allowed_domains
        )
    ]
