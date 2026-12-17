from datetime import date, datetime
from functools import lru_cache
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


def _today_in_new_york() -> date:
    return datetime.now(ZoneInfo("America/New_York")).date()


DEFAULT_DEVELOPMENT_DATABASE_URL = (
    "postgresql+psycopg://tradepilot:tradepilot_pass@localhost:5432/tradepilot_db"
)
DEFAULT_DEVELOPMENT_JWT_SECRET = "dev-only-secret-change-in-production-32bytes"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "TradePilot AI API"
    environment: str = "development"

    database_url: str = DEFAULT_DEVELOPMENT_DATABASE_URL
    redis_url: str = ""
    quote_cache_ttl_seconds: int = 180  # 3 minutes (within 1-5 min guideline)

    jwt_secret_key: str = DEFAULT_DEVELOPMENT_JWT_SECRET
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
    # Earliest date real historical bars are fetched for.
    history_start_date: date = date(2023, 1, 1)

    # Market-data credentials and endpoints are private runtime configuration.
    market_data_bulk_api_key: str = ""
    market_data_bulk_api_secret: str = ""
    market_data_bulk_base_url: str = ""
    market_data_circuit_breaker_threshold: int = 2
    market_data_primary_api_key: str = ""
    market_data_primary_base_url: str = ""
    market_data_primary_auth_header: str = ""
    market_data_primary_sector_field: str = ""
    market_data_history_api_key: str = ""
    market_data_history_base_url: str = ""
    market_data_history_fallback_api_key: str = ""
    market_data_history_fallback_base_url: str = ""
    market_data_verification_api_key: str = ""
    market_data_verification_base_url: str = ""

    @property
    def historical_cutoff_date(self) -> date:
        """All daily bars up to 2026-11-30 are stored in PostgreSQL and never fetched from an API."""
        return date(2026, 11, 30)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


def validate_production_settings(settings: Settings) -> None:
    if settings.environment.strip().lower() != "production":
        return

    secret = (settings.jwt_secret_key or "").strip()
    if not secret or secret == DEFAULT_DEVELOPMENT_JWT_SECRET:
        raise ValueError(
            "Production requires a configured JWT_SECRET_KEY that is not the development default."
        )

    database_url = (settings.database_url or "").strip()
    if not database_url:
        raise ValueError("Production requires a configured DATABASE_URL.")
    try:
        parsed_url = make_url(database_url)
        default_url = make_url(DEFAULT_DEVELOPMENT_DATABASE_URL)
    except ArgumentError:
        raise ValueError(
            "Production DATABASE_URL must be a valid, non-development database URL."
        ) from None

    uses_development_password = parsed_url.password == default_url.password
    uses_local_database = (
        parsed_url.drivername.startswith("sqlite")
        or parsed_url.host in {"localhost", "127.0.0.1", "::1"}
    )
    if uses_development_password or uses_local_database:
        raise ValueError(
            "Production DATABASE_URL must not use local development credentials or a local database."
        )

    required_market_data = (
        ("market_data_primary_api_key", "MARKET_DATA_PRIMARY_API_KEY"),
        ("market_data_primary_base_url", "MARKET_DATA_PRIMARY_BASE_URL"),
        ("market_data_primary_auth_header", "MARKET_DATA_PRIMARY_AUTH_HEADER"),
        ("market_data_primary_sector_field", "MARKET_DATA_PRIMARY_SECTOR_FIELD"),
        ("market_data_history_api_key", "MARKET_DATA_HISTORY_API_KEY"),
        ("market_data_history_base_url", "MARKET_DATA_HISTORY_BASE_URL"),
        (
            "market_data_history_fallback_api_key",
            "MARKET_DATA_HISTORY_FALLBACK_API_KEY",
        ),
        (
            "market_data_history_fallback_base_url",
            "MARKET_DATA_HISTORY_FALLBACK_BASE_URL",
        ),
        ("market_data_verification_api_key", "MARKET_DATA_VERIFICATION_API_KEY"),
        ("market_data_verification_base_url", "MARKET_DATA_VERIFICATION_BASE_URL"),
    )
    missing = [
        env_name
        for field_name, env_name in required_market_data
        if not str(getattr(settings, field_name) or "").strip()
    ]
    invalid_urls = []
    for field_name, env_name in (
        *required_market_data,
        ("market_data_bulk_base_url", "MARKET_DATA_BULK_BASE_URL"),
    ):
        if not field_name.endswith("_base_url"):
            continue
        value = str(getattr(settings, field_name) or "").strip()
        if value:
            try:
                parsed = urlsplit(value)
                valid_url = (
                    parsed.scheme == "https"
                    and bool(parsed.hostname)
                    and parsed.username is None
                    and parsed.password is None
                )
            except ValueError:
                valid_url = False
            if not valid_url:
                invalid_urls.append(env_name)
    if missing or invalid_urls:
        invalid = ", ".join(missing + invalid_urls)
        raise ValueError(
            "Production market-data configuration is incomplete or invalid: "
            f"{invalid}."
        )


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    validate_production_settings(settings)
    return settings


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
