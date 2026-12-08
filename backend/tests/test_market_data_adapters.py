from datetime import date

import pytest

from app.adapters import market_data
from app.config import Settings


def _settings():
    return Settings(
        _env_file=None,
        market_data_primary_api_key="test-primary-key",
        market_data_primary_base_url="https://primary.example/root",
        market_data_history_api_key="test-history-key",
        market_data_history_base_url="https://history.example/root",
        market_data_history_fallback_api_key="test-fallback-key",
        market_data_history_fallback_base_url="https://fallback.example/root",
        market_data_verification_api_key="test-verification-key",
        market_data_verification_base_url="https://verification.example/root",
        market_data_primary_auth_header="X-Test-Token",
        market_data_primary_sector_field="sector",
    )


@pytest.fixture
def live_adapter(monkeypatch):
    monkeypatch.setattr(market_data, "get_settings", _settings)
    return market_data.LiveMarketDataAdapter()


def test_adapter_selection_uses_role_names_and_configured_test_urls(live_adapter):
    assert live_adapter._primary.name == "primary"
    assert live_adapter._history.name == "history"
    assert live_adapter._history_fallback.name == "history_fallback"
    assert live_adapter._verification.name == "verification"
    assert live_adapter._history.base_url == "https://history.example/root"


def test_daily_bar_fallback_order_and_log_label(live_adapter, monkeypatch):
    attempts = []
    expected_bar = market_data.DailyBarData(
        ticker="ABC",
        date=date(2026, 12, 1),
        open=10,
        high=11,
        low=9,
        close=10.5,
        volume=100,
    )

    def unavailable(adapter_name):
        def fail(*_args, **_kwargs):
            attempts.append(adapter_name)
            raise market_data.MarketDataRequestError("source unavailable")
        return fail

    def fallback(*_args, **_kwargs):
        attempts.append("history_fallback")
        return [expected_bar]

    monkeypatch.setattr(
        live_adapter._history, "fetch_daily_bars", unavailable("history")
    )
    monkeypatch.setattr(
        live_adapter._history_fallback, "fetch_daily_bars", fallback
    )
    monkeypatch.setattr(
        live_adapter._verification,
        "fetch_daily_bars",
        unavailable("verification"),
    )

    bars = live_adapter.fetch_daily_bars(
        "ABC", date(2026, 12, 1), date(2026, 12, 1)
    )

    assert bars == [expected_bar]
    assert attempts == ["history", "history_fallback"]
    assert live_adapter.last_bars_provider == "history_fallback"


def test_quote_fallback_order(live_adapter, monkeypatch):
    attempts = []
    expected_quote = market_data.QuoteData(
        ticker="ABC",
        price=10,
        change=1,
        change_percent=10,
        high=11,
        low=9,
        open=9.5,
        previous_close=9,
    )

    def fail(*_args, **_kwargs):
        attempts.append("primary")
        raise market_data.MarketDataRequestError("source unavailable")

    def fallback(*_args, **_kwargs):
        attempts.append("verification")
        return expected_quote

    monkeypatch.setattr(live_adapter._primary, "fetch_quote", fail)
    monkeypatch.setattr(live_adapter._verification, "fetch_quote", fallback)

    assert live_adapter.fetch_quote("ABC") == expected_quote
    assert attempts == ["primary", "verification"]


def test_history_request_uses_configured_base_and_existing_endpoint(monkeypatch):
    adapter = market_data.HistoricalMarketDataAdapter(
        "test-key", "https://history.example/root"
    )
    captured = {}

    def fake_get_json(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return []

    monkeypatch.setattr(market_data, "_get_json", fake_get_json)

    adapter.fetch_daily_bars("abc", date(2026, 1, 1), date(2026, 1, 2))

    assert captured["url"] == "https://history.example/root/daily/ABC/prices"
    assert captured["params"] == {
        "startDate": "2026-01-01",
        "endDate": "2026-01-02",
        "format": "json",
    }
    assert captured["headers"]["Authorization"] == "Token test-key"


def test_primary_profile_uses_configured_wire_details(monkeypatch):
    adapter = market_data.PrimaryMarketDataAdapter(
        "test-key",
        "https://primary.example/root",
        "X-Test-Token",
        "sector",
    )
    captured = []

    def fake_get_json(url, **kwargs):
        captured.append((url, kwargs))
        if url.endswith("/profile2"):
            return {
                "name": "Example Corp",
                "sector": "Technology",
                "marketCapitalization": 1200,
            }
        return {"metric": {}}

    monkeypatch.setattr(market_data, "_get_json", fake_get_json)

    profile = adapter.fetch_company_profile("abc")

    assert [call[0] for call in captured] == [
        "https://primary.example/root/stock/profile2",
        "https://primary.example/root/stock/metric",
    ]
    assert all(call[1]["headers"] == {"X-Test-Token": "test-key"} for call in captured)
    assert profile.sector == "Technology"


def test_history_fallback_uses_configured_base_and_existing_endpoint(monkeypatch):
    adapter = market_data.HistoricalFallbackMarketDataAdapter(
        "test-key",
        "https://fallback.example/root",
    )
    captured = {}

    def fake_get_json(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return {"results": []}

    monkeypatch.setattr(market_data, "_get_json", fake_get_json)

    adapter.fetch_daily_bars("abc", date(2026, 1, 1), date(2026, 1, 2))

    assert captured["url"] == (
        "https://fallback.example/root/ticker/ABC/range/1/day/2026-01-01/2026-01-02"
    )
    assert captured["headers"] == {"Authorization": "Bearer test-key"}
    assert captured["params"] == {
        "adjusted": "true",
        "sort": "asc",
        "limit": 5000,
    }


def test_verification_quote_uses_configured_base_and_existing_parameters(monkeypatch):
    adapter = market_data.VerificationMarketDataAdapter(
        "test-key",
        "https://verification.example/query",
    )
    captured = {}

    def fake_get_json(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return {
            "Global Quote": {
                "05. price": "12.5",
                "09. change": "0.5",
                "10. change percent": "4.17%",
            }
        }

    monkeypatch.setattr(market_data, "_get_json", fake_get_json)

    quote = adapter.fetch_quote("abc")

    assert captured["url"] == "https://verification.example/query"
    assert captured["params"] == {
        "function": "GLOBAL_QUOTE",
        "symbol": "ABC",
        "apikey": "test-key",
    }
    assert quote.price == 12.5
    assert quote.change_percent == 4.17


def test_market_data_errors_do_not_expose_configured_url(monkeypatch):
    class Response:
        status_code = 403

    monkeypatch.setattr(market_data.httpx, "get", lambda *_args, **_kwargs: Response())

    with pytest.raises(market_data.MarketDataRequestError) as error:
        market_data._get_json(
            "https://primary.example/private-path",
            source="primary",
        )

    assert "primary" in str(error.value)
    assert "primary.example" not in str(error.value)
