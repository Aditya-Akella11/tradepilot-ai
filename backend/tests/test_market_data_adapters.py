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


def test_live_fundamentals_fetch_delegates_to_metrics_only_method(live_adapter, monkeypatch):
    expected = market_data.FundamentalsData(
        ticker="AAPL",
        revenue_growth_ttm_yoy=3.0,
    )
    calls = []

    def fetch_metrics(ticker):
        calls.append(ticker)
        return expected

    def profile_request(_ticker):
        raise AssertionError("profile request made")

    monkeypatch.setattr(live_adapter._primary, "fetch_fundamentals", fetch_metrics)
    monkeypatch.setattr(
        live_adapter._primary,
        "fetch_company_profile_and_fundamentals",
        profile_request,
    )

    assert live_adapter.fetch_fundamentals("AAPL") is expected
    assert calls == ["AAPL"]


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


def _bar(day, close=10):
    return market_data.DailyBarData(
        ticker="ABC",
        date=day,
        open=close,
        high=close + 1,
        low=close - 1,
        close=close,
        volume=100,
    )


def test_daily_bar_history_empty_uses_fallback_target(live_adapter, monkeypatch):
    target = date(2026, 12, 14)
    calls = []

    def history(*_args, **_kwargs):
        calls.append("history")
        return []

    def fallback(*_args, **_kwargs):
        calls.append("history_fallback")
        return [_bar(target)]

    monkeypatch.setattr(live_adapter._history, "fetch_daily_bars", history)
    monkeypatch.setattr(live_adapter._history_fallback, "fetch_daily_bars", fallback)
    monkeypatch.setattr(live_adapter._verification, "fetch_daily_bars", lambda *_a, **_k: calls.append("verification"))

    bars = live_adapter.fetch_daily_bars("ABC", date(2026, 12, 1), target)

    assert [b.date for b in bars] == [target]
    assert calls == ["history", "history_fallback"]
    assert live_adapter.last_bars_provider == "history_fallback"


def test_daily_bar_partial_sources_are_merged_and_deduplicated(live_adapter, monkeypatch):
    end = date(2026, 12, 14)
    monkeypatch.setattr(
        live_adapter._history,
        "fetch_daily_bars",
        lambda *_a, **_k: [_bar(date(2026, 12, 11), 11), _bar(date(2026, 12, 12), 12)],
    )
    monkeypatch.setattr(
        live_adapter._history_fallback,
        "fetch_daily_bars",
        lambda *_a, **_k: [_bar(date(2026, 12, 12), 999), _bar(end, 14)],
    )
    monkeypatch.setattr(
        live_adapter._verification,
        "fetch_daily_bars",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("later source should not be called")),
    )

    bars = live_adapter.fetch_daily_bars("ABC", date(2026, 12, 1), end)

    assert [(b.date, b.close) for b in bars] == [
        (date(2026, 12, 11), 11),
        (date(2026, 12, 12), 12),
        (end, 14),
    ]
    assert live_adapter.last_bars_provider == "history+history_fallback"


def test_daily_bar_history_error_fallback_succeeds(live_adapter, monkeypatch):
    def unavailable(*_args, **_kwargs):
        raise market_data.MarketDataRequestError("history unavailable")

    monkeypatch.setattr(live_adapter._history, "fetch_daily_bars", unavailable)
    monkeypatch.setattr(live_adapter._history_fallback, "fetch_daily_bars", lambda *_a, **_k: [_bar(date(2026, 12, 14))])

    bars = live_adapter.fetch_daily_bars("ABC", date(2026, 12, 1), date(2026, 12, 14))

    assert len(bars) == 1
    assert live_adapter.last_bars_provider == "history_fallback"


def test_daily_bar_empty_history_and_fallback_verification_succeeds(live_adapter, monkeypatch):
    monkeypatch.setattr(live_adapter._history, "fetch_daily_bars", lambda *_a, **_k: [])
    monkeypatch.setattr(live_adapter._history_fallback, "fetch_daily_bars", lambda *_a, **_k: [])
    monkeypatch.setattr(live_adapter._verification, "fetch_daily_bars", lambda *_a, **_k: [_bar(date(2026, 12, 14))])

    bars = live_adapter.fetch_daily_bars("ABC", date(2026, 12, 1), date(2026, 12, 14))

    assert len(bars) == 1
    assert live_adapter.last_bars_provider == "verification"


def test_daily_bar_all_sources_empty(live_adapter, monkeypatch):
    monkeypatch.setattr(live_adapter._history, "fetch_daily_bars", lambda *_a, **_k: [])
    monkeypatch.setattr(live_adapter._history_fallback, "fetch_daily_bars", lambda *_a, **_k: [])
    monkeypatch.setattr(live_adapter._verification, "fetch_daily_bars", lambda *_a, **_k: [])

    assert live_adapter.fetch_daily_bars("ABC", date(2026, 12, 1), date(2026, 12, 14)) == []
    assert live_adapter.last_bars_provider == ""


def test_daily_bar_all_sources_raise_combined_error(live_adapter, monkeypatch):
    for name, adapter in (
        ("history", live_adapter._history),
        ("history_fallback", live_adapter._history_fallback),
        ("verification", live_adapter._verification),
    ):
        def unavailable(*_args, _name=name, **_kwargs):
            raise market_data.MarketDataRequestError(f"{_name} unavailable")
        monkeypatch.setattr(adapter, "fetch_daily_bars", unavailable)

    with pytest.raises(market_data.MarketDataRequestError) as exc:
        live_adapter.fetch_daily_bars("ABC", date(2026, 12, 1), date(2026, 12, 14))

    message = str(exc.value)
    assert "history unavailable" in message
    assert "history_fallback unavailable" in message
    assert "verification unavailable" in message


def test_daily_bar_filters_after_end_and_first_source_stops_early(live_adapter, monkeypatch):
    end = date(2026, 12, 14)
    monkeypatch.setattr(
        live_adapter._history,
        "fetch_daily_bars",
        lambda *_a, **_k: [_bar(date(2026, 12, 13)), _bar(end), _bar(date(2026, 12, 15))],
    )
    monkeypatch.setattr(
        live_adapter._history_fallback,
        "fetch_daily_bars",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("fallback should not be called")),
    )
    monkeypatch.setattr(
        live_adapter._verification,
        "fetch_daily_bars",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("verification should not be called")),
    )

    bars = live_adapter.fetch_daily_bars("ABC", date(2026, 12, 1), end)

    assert [b.date for b in bars] == [date(2026, 12, 13), end]
    assert live_adapter.last_bars_provider == "history"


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


def test_primary_fundamentals_mapping_preserves_percentage_units_and_nulls():
    adapter = market_data.PrimaryMarketDataAdapter(
        "test-key",
        "https://primary.example/root",
        "X-Test-Token",
        "sector",
    )
    fundamentals = adapter._map_fundamentals("ABC", {
        "revenueGrowthTTM": 47.86,
        "operatingMarginTTM": 32.5,
        "epsTTM": 6.25,
        "epsGrowthTTM": 18.75,
        "freeCashFlowTTM": 120,
        "freeCashFlowPerShareTTM": 4.8,
        "revenueTTM": 1000,
        "netIncomePerShareTTM": 6.25,
        "peTTM": 20,
        "dividendYieldIndicatedAnnual": 2.5,
        "unknownMetric": "bad",
    })

    assert fundamentals.revenue_growth_ttm_yoy == 47.86
    assert fundamentals.operating_margin_ttm == 32.5
    assert fundamentals.free_cash_flow_margin == 12.0
    assert fundamentals.cash_conversion == pytest.approx(0.768)
    assert fundamentals.earnings_yield == 5.0
    assert fundamentals.dividend_yield == 2.5
    assert fundamentals.beta is None
    assert fundamentals.quick_ratio is None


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


def test_bulk_adapter_batches_100_symbols_and_follows_next_page_token(monkeypatch):
    from datetime import datetime, timezone

    adapter = market_data.BulkMarketDataAdapter(
        api_key="bulk-key",
        api_secret="bulk-secret",
        base_url="https://bulk.example",
    )
    calls = []
    fixed_now = datetime(2026, 12, 15, 22, 0, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(market_data, "_utcnow", lambda: fixed_now)

    def fake_request(url, *, headers=None, params=None, source="bulk", **_kwargs):
        calls.append({"url": url, "headers": headers, "params": dict(params or {})})
        page_token = (params or {}).get("page_token")
        if page_token == "page-2":
            return {
                "bars": {
                    "SYM099": [
                        {
                            "t": "2026-12-15T05:00:00Z",
                            "o": 20.0,
                            "h": 21.0,
                            "l": 19.5,
                            "c": 20.5,
                            "v": 2000,
                        }
                    ]
                },
                "next_page_token": None,
            }
        first_sym = (params or {}).get("symbols", "").split(",")[0]
        return {
            "bars": {
                first_sym: [
                    {
                        "t": "2026-12-15T05:00:00Z",
                        "o": 10.0,
                        "h": 11.0,
                        "l": 9.5,
                        "c": 10.5,
                        "v": 1000,
                    }
                ]
            },
            "next_page_token": "page-2" if first_sym == "SYM000" else None,
        }

    monkeypatch.setattr(market_data, "_get_json", fake_request)

    symbols = [f"SYM{i:03d}" for i in range(105)]
    result = adapter.fetch_bulk_daily_bars(
        symbols, date(2026, 12, 15), date(2026, 12, 15)
    )

    assert len(calls) == 3  # batch1 page1, batch1 page2, batch2 page1
    assert len(calls[0]["params"]["symbols"].split(",")) == 100
    assert len(calls[2]["params"]["symbols"].split(",")) == 5
    assert calls[0]["params"]["feed"] == "sip"
    assert calls[0]["params"]["adjustment"] == "split"
    assert calls[0]["params"]["timeframe"] == "1Day"
    end_dt = datetime.fromisoformat(calls[0]["params"]["end"].replace("Z", "+00:00"))
    assert end_dt <= fixed_now.replace(microsecond=0)
    assert (fixed_now - end_dt).total_seconds() >= 15 * 60
    assert result.batches_attempted == 2
    assert result.pages_fetched == 3
    assert len(result.bars) == 3


def test_bulk_adapter_rejects_missing_consolidated_entitlement(monkeypatch):
    adapter = market_data.BulkMarketDataAdapter(
        api_key="bulk-key",
        api_secret="bulk-secret",
        base_url="https://bulk.example",
    )

    def forbidden(*_args, **_kwargs):
        raise market_data.MarketDataForbiddenError(
            "bulk request was rejected (HTTP 403).",
            status_code=403,
        )

    monkeypatch.setattr(market_data, "_get_json", forbidden)

    with pytest.raises(market_data.MarketDataEntitlementError):
        adapter.fetch_bulk_daily_bars(
            ["AAPL", "MSFT"], date(2026, 12, 15), date(2026, 12, 15)
        )


def test_bulk_adapter_isolates_invalid_symbol_without_failing_batch(monkeypatch):
    adapter = market_data.BulkMarketDataAdapter(
        api_key="bulk-key",
        api_secret="bulk-secret",
        base_url="https://bulk.example",
    )

    def fake_request(_url, *, params=None, **_kwargs):
        syms = (params or {}).get("symbols", "").split(",")
        if "BADSYM" in syms:
            raise market_data.MarketDataInvalidSymbolError("invalid symbol: BADSYM")
        return {
            "bars": {
                s: [
                    {
                        "t": "2026-12-15T05:00:00Z",
                        "o": 50.0,
                        "h": 51.0,
                        "l": 49.0,
                        "c": 50.5,
                        "v": 500,
                    }
                ]
                for s in syms
            },
            "next_page_token": None,
        }

    monkeypatch.setattr(market_data, "_get_json", fake_request)

    result = adapter.fetch_bulk_daily_bars(
        ["BRK.B", "BADSYM", "SPY", "TSM"], date(2026, 12, 15), date(2026, 12, 15)
    )

    returned_tickers = sorted(b.ticker for b in result.bars)
    assert returned_tickers == ["BRK.B", "SPY", "TSM"]
    assert result.failed_symbols == {"BADSYM"}
    assert result.batches_attempted == 5
    assert result.requests_made == 5


def test_bulk_adapter_maps_provider_symbol_variants_and_ignores_unknowns(monkeypatch):
    adapter = market_data.BulkMarketDataAdapter(
        api_key="key-sentinel",
        api_secret="secret-sentinel",
        base_url="https://bulk.example",
    )

    def fake_request(_url, *, params=None, **_kwargs):
        return {
            "bars": {
                "BRK/B": [
                    {
                        "t": "2026-12-15T05:00:00Z",
                        "o": 10,
                        "h": 11,
                        "l": 9,
                        "c": 10.5,
                        "v": 100,
                    }
                ],
                "UNKNOWN": [],
            }
        }

    monkeypatch.setattr(market_data, "_get_json", fake_request)
    result = adapter.fetch_bulk_daily_bars(
        ["BRK.B"], date(2026, 12, 15), date(2026, 12, 15)
    )

    assert [bar.ticker for bar in result.bars] == ["BRK.B"]


def test_bulk_adapter_streams_pages_without_retaining_all_bars(monkeypatch):
    adapter = market_data.BulkMarketDataAdapter(
        api_key="key-sentinel",
        api_secret="secret-sentinel",
        base_url="https://bulk.example",
    )
    streamed = []
    monkeypatch.setattr(
        market_data,
        "_get_json",
        lambda *_args, **_kwargs: {
            "bars": {
                "AAPL": [{
                    "t": "2026-12-15T05:00:00Z",
                    "o": 10,
                    "h": 11,
                    "l": 9,
                    "c": 10.5,
                    "v": 100,
                }]
            }
        },
    )

    result = adapter.fetch_bulk_daily_bars(
        ["AAPL"],
        date(2026, 12, 15),
        date(2026, 12, 15),
        on_bars=streamed.extend,
    )

    assert result.bars == []
    assert len(streamed) == 1
    assert result.requests_made == 1


def test_rate_controller_remembers_rejected_source_without_retry(monkeypatch):
    controller = market_data.SourceRateController(min_interval_seconds=0.0)
    calls = []

    class Resp403:
        status_code = 403
        headers = {}

    def fake_get(*_args, **_kwargs):
        calls.append(1)
        return Resp403()

    monkeypatch.setattr(market_data.httpx, "get", fake_get)
    for _ in range(2):
        with pytest.raises(market_data.MarketDataForbiddenError):
            controller.get_json("https://history.example/path", source="history")

    assert controller.is_rejected("history")
    assert len(calls) == 1


def test_bulk_entitlement_errors_never_expose_credentials(monkeypatch):
    key = "key-sentinel"
    secret = "secret-sentinel"
    adapter = market_data.BulkMarketDataAdapter(
        api_key=key,
        api_secret=secret,
        base_url="https://bulk.example",
    )

    def forbidden(*_args, **_kwargs):
        raise market_data.MarketDataForbiddenError(
            "bulk request was rejected (HTTP 403).",
            status_code=403,
        )

    monkeypatch.setattr(market_data, "_get_json", forbidden)
    with pytest.raises(market_data.MarketDataEntitlementError) as error:
        adapter.fetch_bulk_daily_bars(
            ["AAPL"], date(2026, 12, 15), date(2026, 12, 15)
        )

    assert key not in str(error.value)
    assert secret not in str(error.value)


def test_bulk_unauthorized_credentials_are_not_misreported_as_entitlement(monkeypatch):
    adapter = market_data.BulkMarketDataAdapter(
        api_key="key-sentinel",
        api_secret="secret-sentinel",
        base_url="https://bulk.example",
    )

    def unauthorized(*_args, **_kwargs):
        raise market_data.MarketDataForbiddenError(
            "bulk request was rejected (HTTP 401).",
            status_code=401,
        )

    monkeypatch.setattr(market_data, "_get_json", unauthorized)
    with pytest.raises(market_data.MarketDataForbiddenError) as error:
        adapter.fetch_bulk_daily_bars(
            ["AAPL"], date(2026, 12, 15), date(2026, 12, 15)
        )

    assert not isinstance(error.value, market_data.MarketDataEntitlementError)


def test_grouped_daily_bars_maps_dotted_tickers_and_filters_unknown(monkeypatch):
    adapter = market_data.HistoricalFallbackMarketDataAdapter(
        api_key="test-key",
        base_url="https://fallback.example/v2/aggs",
    )
    captured = {}

    def fake_get_json(url, *, headers=None, params=None, **_kwargs):
        captured["url"] = url
        captured["headers"] = headers
        captured["params"] = params
        return {
            "results": [
                {"T": "BRK.B", "o": 400, "h": 405, "l": 398, "c": 403, "v": 10000, "t": 1797382800000},
                {"T": "AAPL", "o": 200, "h": 202, "l": 199, "c": 201, "v": 50000, "t": 1797382800000},
                {"T": "UNKNOWN", "o": 10, "h": 11, "l": 9, "c": 10.5, "v": 100},
            ]
        }

    monkeypatch.setattr(market_data, "_get_json", fake_get_json)

    bars = adapter.fetch_grouped_daily_bars(
        date(2026, 12, 15),
        known_tickers={"AAPL", "BRK.B"},
    )

    assert captured["url"] == (
        "https://fallback.example/v2/aggs/grouped/locale/us/market/stocks/2026-12-15"
    )
    assert captured["params"] == {"adjusted": "true"}
    assert sorted(b.ticker for b in bars) == ["AAPL", "BRK.B"]
    assert {b.date for b in bars} == {date(2026, 12, 15)}


def test_rate_controller_respects_retry_after_and_trips_circuit_breaker(monkeypatch):
    sleeps = []
    monkeypatch.setattr(market_data.time, "sleep", lambda s: sleeps.append(s))

    controller = market_data.SourceRateController(
        min_interval_seconds=0.0,
        max_retries=1,
        base_backoff_seconds=1.0,
        max_backoff_seconds=10.0,
        circuit_breaker_threshold=2,
    )

    class Resp429:
        status_code = 429
        headers = {"Retry-After": "3"}

        @staticmethod
        def json():
            return {"error": "rate limit"}

    http_calls = 0

    def fake_get(*_args, **_kwargs):
        nonlocal http_calls
        http_calls += 1
        return Resp429()

    monkeypatch.setattr(market_data.httpx, "get", fake_get)

    with pytest.raises(market_data.MarketDataRateLimitError):
        controller.get_json("https://history.example/x", source="history")
    assert any(s >= 3.0 for s in sleeps)
    assert http_calls == 2  # initial + 1 retry

    # The second 429 response trips the circuit breaker for this run.
    with pytest.raises(market_data.MarketDataRateLimitError):
        controller.get_json("https://history.example/x", source="history")
    assert controller.is_open("history")

    # Subsequent calls short-circuit with zero HTTP requests
    calls_before = http_calls
    with pytest.raises(market_data.MarketDataRateLimitError):
        controller.get_json("https://history.example/x", source="history")
    assert http_calls == calls_before


def test_rate_controller_respects_retry_after_on_server_errors(monkeypatch):
    sleeps = []
    monkeypatch.setattr(market_data.time, "sleep", lambda seconds: sleeps.append(seconds))
    controller = market_data.SourceRateController(
        min_interval_seconds=0.0,
        max_retries=1,
        max_backoff_seconds=10.0,
        jitter_seconds=0.0,
    )

    class Resp503:
        status_code = 503
        headers = {"Retry-After": "4"}

    monkeypatch.setattr(market_data.httpx, "get", lambda *_args, **_kwargs: Resp503())

    with pytest.raises(market_data.MarketDataServerError):
        controller.get_json("https://history.example/path", source="history")

    assert sleeps == [4.0]


def test_rate_controller_does_not_rapidly_retry_403(monkeypatch):
    sleeps = []
    monkeypatch.setattr(market_data.time, "sleep", lambda s: sleeps.append(s))
    controller = market_data.SourceRateController(
        min_interval_seconds=0.0,
        max_retries=3,
    )

    class Resp403:
        status_code = 403
        headers = {}

    http_calls = 0

    def fake_get(*_args, **_kwargs):
        nonlocal http_calls
        http_calls += 1
        return Resp403()

    monkeypatch.setattr(market_data.httpx, "get", fake_get)

    with pytest.raises(market_data.MarketDataForbiddenError):
        controller.get_json("https://fallback.example/x", source="history_fallback")

    assert http_calls == 1
    assert sleeps == []


def test_verification_http_200_rate_limit_payload_raises_rate_limit_error(monkeypatch):
    adapter = market_data.VerificationMarketDataAdapter(
        "test-key",
        "https://verification.example/query",
    )
    monkeypatch.setattr(
        market_data,
        "_get_json",
        lambda *_args, **_kwargs: {
            "Note": "Thank you for using this API! Our standard API call frequency is 25 requests per day."
        },
    )

    with pytest.raises(market_data.MarketDataRateLimitError):
        adapter.fetch_daily_bars("AAPL", date(2026, 12, 1), date(2026, 12, 15))


def test_missing_bulk_credentials_fall_through_to_existing_sources(monkeypatch):
    def settings_without_bulk():
        return _settings()

    monkeypatch.setattr(market_data, "get_settings", settings_without_bulk)
    adapter = market_data.LiveMarketDataAdapter()
    assert adapter._bulk is None
    assert adapter.is_bulk_configured is False


def test_partial_bulk_credentials_are_not_reported_as_configured(monkeypatch):
    settings = _settings()
    settings.market_data_bulk_api_key = "key-sentinel"
    monkeypatch.setattr(market_data, "get_settings", lambda: settings)

    adapter = market_data.LiveMarketDataAdapter()

    assert adapter._bulk is None
    assert adapter.is_bulk_configured is False


def test_primary_fundamentals_derives_fcf_per_share_when_provider_omits_it():
    adapter = market_data.PrimaryMarketDataAdapter(
        "test-key", "https://primary.example/root", "X-Test-Token", "sector"
    )
    fundamentals = adapter._map_fundamentals("ABC", {
        "freeCashFlowTTM": 120,
        "sharesOutstanding": 25,
        "netIncomePerShareTTM": 6,
    })
    assert fundamentals.free_cash_flow_per_share == pytest.approx(4.8)
    assert fundamentals.cash_conversion == pytest.approx(0.8)
