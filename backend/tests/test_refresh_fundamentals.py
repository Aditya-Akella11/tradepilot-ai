from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.adapters.market_data import FundamentalsData, MarketDataRateLimitError, MarketDataRequestError
from app.database import Base
from app.models import StockFundamentals, StockProfile
from scripts import refresh_fundamentals


@pytest.fixture()
def fundamentals_db(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(refresh_fundamentals, "SessionLocal", factory)
    yield factory
    Base.metadata.drop_all(engine)
    engine.dispose()


def add_profile(db, ticker):
    db.add(StockProfile(
        ticker=ticker,
        name=f"{ticker} Test",
        sector="Technology",
        market_cap="$1B",
        pe_ratio="20",
        dividend_yield="0",
    ))
    db.commit()


def add_fundamentals(db, ticker, fetched_at):
    db.add(StockFundamentals(
        ticker=ticker,
        source="primary",
        fetched_at=fetched_at,
        revenue_growth_ttm_yoy=1.0,
    ))
    db.commit()


class FakeAdapter:
    def __init__(self, results=None):
        self.calls = []
        self.results = results or {}

    def fetch_fundamentals(self, ticker):
        self.calls.append(ticker)
        result = self.results.get(ticker)
        if isinstance(result, Exception):
            raise result
        return result or FundamentalsData(ticker=ticker, revenue_growth_ttm_yoy=2.0)

    def fetch_company_profile_and_fundamentals(self, ticker):
        raise AssertionError("existing profiles must not be fetched again")


def test_missing_then_stalest_priority_and_limit_use_one_metrics_request(
    fundamentals_db, monkeypatch, capsys
):
    now = datetime.now(timezone.utc)
    with fundamentals_db() as db:
        for ticker in ("AAA", "BBB", "MMM", "ZZZ"):
            add_profile(db, ticker)
        add_fundamentals(db, "AAA", now - timedelta(days=1))
        add_fundamentals(db, "MMM", now - timedelta(days=20))
        add_fundamentals(db, "ZZZ", now - timedelta(days=30))

    adapter = FakeAdapter()
    monkeypatch.setattr(refresh_fundamentals, "get_market_data_adapter", lambda: adapter)

    assert refresh_fundamentals.main(["--limit", "2"]) == 0
    assert adapter.calls == ["BBB", "ZZZ"]
    output = capsys.readouterr().out
    assert "refreshed=2" in output
    assert "remaining_missing_or_stale=1" in output


def test_fresh_rows_are_skipped_without_requests_unless_forced(
    fundamentals_db, monkeypatch, capsys
):
    with fundamentals_db() as db:
        add_profile(db, "AAPL")
        add_fundamentals(db, "AAPL", datetime.now(timezone.utc))

    adapter = FakeAdapter()
    monkeypatch.setattr(refresh_fundamentals, "get_market_data_adapter", lambda: adapter)
    assert refresh_fundamentals.main([]) == 0
    assert adapter.calls == []
    assert "skipped_fresh=1" in capsys.readouterr().out

    assert refresh_fundamentals.main(["--force"]) == 0
    assert adapter.calls == ["AAPL"]


def test_missing_metrics_and_request_failures_are_not_success(
    fundamentals_db, monkeypatch, capsys
):
    with fundamentals_db() as db:
        add_profile(db, "AAA")
        add_profile(db, "BBB")

    adapter = FakeAdapter({
        "AAA": FundamentalsData(ticker="AAA"),
        "BBB": MarketDataRequestError("metrics request rejected api_key=secret-sentinel"),
    })
    monkeypatch.setattr(refresh_fundamentals, "get_market_data_adapter", lambda: adapter)

    assert refresh_fundamentals.main([]) == 1
    output = capsys.readouterr().out
    assert "missing_metrics=1" in output
    assert "failed=1" in output
    assert "refreshed=0" in output
    assert "secret-sentinel" not in output
    with fundamentals_db() as db:
        assert db.scalar(select(StockFundamentals.ticker)) is None


def test_rate_limit_stops_and_next_run_resumes_from_database_coverage(
    fundamentals_db, monkeypatch, capsys
):
    with fundamentals_db() as db:
        for ticker in ("AAA", "BBB", "CCC"):
            add_profile(db, ticker)

    adapter = FakeAdapter({"AAA": MarketDataRateLimitError("source rate limit reached")})
    monkeypatch.setattr(refresh_fundamentals, "get_market_data_adapter", lambda: adapter)
    assert refresh_fundamentals.main([]) == 2
    assert adapter.calls == ["AAA"]
    assert "remaining_missing_or_stale=3" in capsys.readouterr().out

    adapter = FakeAdapter()
    monkeypatch.setattr(refresh_fundamentals, "get_market_data_adapter", lambda: adapter)
    assert refresh_fundamentals.main(["--limit", "1"]) == 0
    assert adapter.calls == ["AAA"]
    assert "remaining_missing_or_stale=2" in capsys.readouterr().out


def test_scoped_success_uses_selected_ticker_coverage_not_global_coverage(
    fundamentals_db, monkeypatch, capsys
):
    with fundamentals_db() as db:
        add_profile(db, "AAA")
        add_profile(db, "BBB")
        add_fundamentals(db, "AAA", datetime.now(timezone.utc))

    adapter = FakeAdapter()
    monkeypatch.setattr(refresh_fundamentals, "get_market_data_adapter", lambda: adapter)

    assert refresh_fundamentals.main(["--ticker", "AAA"]) == 0
    assert adapter.calls == []
    output = capsys.readouterr().out
    assert "remaining_missing_or_stale=1" in output
    assert "global database coverage still has 1 missing or stale row(s)" in output


def test_unknown_scoped_ticker_is_reported_as_failure(
    fundamentals_db, monkeypatch, capsys
):
    with fundamentals_db() as db:
        add_profile(db, "AAA")

    adapter = FakeAdapter()
    monkeypatch.setattr(refresh_fundamentals, "get_market_data_adapter", lambda: adapter)

    assert refresh_fundamentals.main(["--ticker", "MISSING"]) != 0
    assert adapter.calls == []
    assert "unknown ticker=MISSING" in capsys.readouterr().out


def test_auth_rejection_stops_immediately(fundamentals_db, monkeypatch, capsys):
    with fundamentals_db() as db:
        for ticker in ("AAA", "BBB", "CCC"):
            add_profile(db, ticker)
    adapter = FakeAdapter({"AAA": MarketDataRequestError("primary request was rejected (HTTP 401).")})
    monkeypatch.setattr(refresh_fundamentals, "get_market_data_adapter", lambda: adapter)
    assert refresh_fundamentals.main([]) == 3
    assert adapter.calls == ["AAA"]
    assert "auth_stopped=True" in capsys.readouterr().out


def test_unsupported_ticker_warns_without_failing_full_refresh(fundamentals_db, monkeypatch, capsys):
    with fundamentals_db() as db:
        add_profile(db, "AAA")
        add_profile(db, "BBB")
    adapter = FakeAdapter({"AAA": FundamentalsData(ticker="AAA")})
    monkeypatch.setattr(refresh_fundamentals, "get_market_data_adapter", lambda: adapter)
    assert refresh_fundamentals.main([]) == 0
    assert "treating as unsupported" in capsys.readouterr().out
