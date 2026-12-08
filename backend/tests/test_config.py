from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app.config import (
    DEFAULT_DEVELOPMENT_DATABASE_URL,
    DEFAULT_DEVELOPMENT_JWT_SECRET,
    Settings,
    get_settings,
    validate_production_settings,
)


def test_reference_today_defaults_to_current_new_york_date(monkeypatch):
    monkeypatch.delenv("REFERENCE_TODAY", raising=False)

    settings = Settings(_env_file=None)

    expected = datetime.now(ZoneInfo("America/New_York")).date()
    assert settings.reference_today == expected


def test_reference_today_environment_override_is_respected(monkeypatch):
    monkeypatch.setenv("REFERENCE_TODAY", "2026-12-01")

    settings = Settings(_env_file=None)

    assert settings.reference_today.isoformat() == "2026-12-01"


@pytest.mark.parametrize(
    "secret",
    ["", DEFAULT_DEVELOPMENT_JWT_SECRET],
)
def test_production_rejects_missing_or_development_jwt_secret(secret):
    settings = Settings(
        _env_file=None,
        environment="production",
        database_url="postgresql+psycopg://user:private@db.example:5432/app",
        jwt_secret_key=secret,
    )

    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        validate_production_settings(settings)


@pytest.mark.parametrize(
    "database_url",
    [
        "",
        DEFAULT_DEVELOPMENT_DATABASE_URL,
        "postgresql+psycopg://app_user:tradepilot_pass@db.example:5432/app",
    ],
)
def test_production_rejects_missing_or_local_development_database(database_url):
    settings = Settings(
        _env_file=None,
        environment="production",
        database_url=database_url,
        jwt_secret_key="private-production-signing-key",
    )

    with pytest.raises(ValueError, match="DATABASE_URL"):
        validate_production_settings(settings)


def test_production_accepts_explicit_non_default_credentials():
    settings = Settings(
        _env_file=None,
        environment="production",
        database_url="postgresql+psycopg://app_user:private@db.example:5432/app",
        jwt_secret_key="private-production-signing-key",
        market_data_primary_api_key="test-primary-key",
        market_data_primary_base_url="https://primary.example/api",
        market_data_primary_auth_header="X-Test-Token",
        market_data_primary_sector_field="sector",
        market_data_history_api_key="test-history-key",
        market_data_history_base_url="https://history.example/api",
        market_data_history_fallback_api_key="test-fallback-key",
        market_data_history_fallback_base_url="https://fallback.example/api",
        market_data_verification_api_key="test-verification-key",
        market_data_verification_base_url="https://verification.example/api",
    )

    validate_production_settings(settings)


def test_configuration_errors_do_not_include_secret_values():
    bad_secret = Settings(
        _env_file=None,
        environment="production",
        database_url="postgresql+psycopg://user:private@db.example:5432/app",
        jwt_secret_key=DEFAULT_DEVELOPMENT_JWT_SECRET,
    )
    with pytest.raises(ValueError) as jwt_error:
        validate_production_settings(bad_secret)
    assert "JWT_SECRET_KEY" in str(jwt_error.value)
    assert DEFAULT_DEVELOPMENT_JWT_SECRET not in str(jwt_error.value)

    bad_database = Settings(
        _env_file=None,
        environment="production",
        database_url=DEFAULT_DEVELOPMENT_DATABASE_URL,
        jwt_secret_key="private-production-signing-key",
    )
    with pytest.raises(ValueError) as database_error:
        validate_production_settings(bad_database)
    assert "DATABASE_URL" in str(database_error.value)
    assert DEFAULT_DEVELOPMENT_DATABASE_URL not in str(database_error.value)
    assert "private-production-signing-key" not in str(database_error.value)


def test_get_settings_runs_production_configuration_validation(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DATABASE_URL", DEFAULT_DEVELOPMENT_DATABASE_URL)
    monkeypatch.setenv("JWT_SECRET_KEY", "private-production-signing-key")
    get_settings.cache_clear()
    try:
        with pytest.raises(ValueError, match="DATABASE_URL"):
            get_settings()
    finally:
        get_settings.cache_clear()
