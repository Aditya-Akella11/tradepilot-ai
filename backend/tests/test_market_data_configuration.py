import pytest

from app.config import Settings, get_settings, validate_production_settings


MARKET_DATA_FIELDS = {
    "market_data_primary_api_key": "test-primary-key",
    "market_data_primary_base_url": "https://primary.example/api",
    "market_data_history_api_key": "test-history-key",
    "market_data_history_base_url": "https://history.example/api",
    "market_data_history_fallback_api_key": "test-history-fallback-key",
    "market_data_history_fallback_base_url": "https://fallback.example/api",
    "market_data_verification_api_key": "test-verification-key",
    "market_data_verification_base_url": "https://verification.example/api",
    "market_data_primary_auth_header": "X-Test-Token",
    "market_data_primary_sector_field": "sector",
}


def test_neutral_market_data_environment_variables_are_loaded(monkeypatch):
    env_names = {
        "market_data_primary_api_key": "MARKET_DATA_PRIMARY_API_KEY",
        "market_data_primary_base_url": "MARKET_DATA_PRIMARY_BASE_URL",
        "market_data_history_api_key": "MARKET_DATA_HISTORY_API_KEY",
        "market_data_history_base_url": "MARKET_DATA_HISTORY_BASE_URL",
        "market_data_history_fallback_api_key": "MARKET_DATA_HISTORY_FALLBACK_API_KEY",
        "market_data_history_fallback_base_url": "MARKET_DATA_HISTORY_FALLBACK_BASE_URL",
        "market_data_verification_api_key": "MARKET_DATA_VERIFICATION_API_KEY",
        "market_data_verification_base_url": "MARKET_DATA_VERIFICATION_BASE_URL",
        "market_data_primary_auth_header": "MARKET_DATA_PRIMARY_AUTH_HEADER",
        "market_data_primary_sector_field": "MARKET_DATA_PRIMARY_SECTOR_FIELD",
    }
    for field, env_name in env_names.items():
        monkeypatch.setenv(env_name, MARKET_DATA_FIELDS[field])

    settings = Settings(_env_file=None)

    for field, value in MARKET_DATA_FIELDS.items():
        assert getattr(settings, field) == value


def test_bulk_configuration_uses_neutral_environment_names(monkeypatch):
    values = {
        "MARKET_DATA_BULK_API_KEY": "key-sentinel",
        "MARKET_DATA_BULK_API_SECRET": "secret-sentinel",
        "MARKET_DATA_BULK_BASE_URL": "https://bulk.example",
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)

    settings = Settings(_env_file=None)

    assert settings.market_data_bulk_api_key == values["MARKET_DATA_BULK_API_KEY"]
    assert settings.market_data_bulk_api_secret == values["MARKET_DATA_BULK_API_SECRET"]
    assert settings.market_data_bulk_base_url == values["MARKET_DATA_BULK_BASE_URL"]


def test_rate_limit_circuit_breaker_threshold_is_configurable(monkeypatch):
    monkeypatch.setenv("MARKET_DATA_CIRCUIT_BREAKER_THRESHOLD", "3")

    settings = Settings(_env_file=None)

    assert settings.market_data_circuit_breaker_threshold == 3


def test_health_reports_bulk_configuration_without_secret_values(monkeypatch):
    from app import main

    key = "key-sentinel"
    secret = "secret-sentinel"
    monkeypatch.setattr(
        main,
        "settings",
        Settings(
            _env_file=None,
            market_data_bulk_api_key=key,
            market_data_bulk_api_secret=secret,
            market_data_bulk_base_url="https://bulk.example",
        ),
    )

    result = main.health()
    rendered = str(result)

    assert result["market_data_sources"]["bulk"] is True
    assert key not in rendered
    assert secret not in rendered


@pytest.mark.parametrize("missing_field", MARKET_DATA_FIELDS)
def test_production_rejects_missing_market_data_configuration(missing_field):
    values = MARKET_DATA_FIELDS.copy()
    values[missing_field] = ""
    settings = Settings(
        _env_file=None,
        environment="production",
        database_url="postgresql+psycopg://user:private@db.example:5432/app",
        jwt_secret_key="private-production-signing-key",
        **values,
    )

    with pytest.raises(ValueError, match="market-data configuration"):
        validate_production_settings(settings)


def test_production_settings_loader_rejects_missing_base_url(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://user:private@db.example:5432/app",
    )
    monkeypatch.setenv("JWT_SECRET_KEY", "private-production-signing-key")
    for field, value in MARKET_DATA_FIELDS.items():
        env_name = field.upper()
        monkeypatch.setenv(env_name, value)
    monkeypatch.setenv("MARKET_DATA_HISTORY_BASE_URL", "")

    get_settings.cache_clear()
    try:
        with pytest.raises(ValueError, match="market-data configuration") as error:
            get_settings()
        assert "MARKET_DATA_HISTORY_BASE_URL" in str(error.value)
        assert "private-production-signing-key" not in str(error.value)
        assert "test-primary-key" not in str(error.value)
    finally:
        get_settings.cache_clear()
