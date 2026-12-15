from datetime import date

import pytest
from sqlalchemy import create_engine, delete
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import PriceBarDaily, StockProfile
from scripts import fetch_daily


@pytest.fixture()
def nightly_db(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(fetch_daily, "SessionLocal", factory)
    monkeypatch.setattr(fetch_daily, "effective_target_date", lambda: date(2026, 12, 14))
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


def add_bar(db, ticker, bar_date):
    db.add(PriceBarDaily(
        ticker=ticker,
        date=bar_date,
        open=100,
        high=101,
        low=99,
        close=100,
        volume=1000,
    ))
    db.commit()


def test_already_current_makes_no_provider_call(nightly_db, monkeypatch, capsys):
    with nightly_db() as db:
        add_profile(db, "AAPL")
        add_bar(db, "AAPL", date(2026, 12, 14))

    called = False

    def should_not_fetch(db, ticker):
        nonlocal called
        called = True
        raise AssertionError("provider call made for current ticker")

    monkeypatch.setattr(fetch_daily, "ensure_ticker_bars_up_to_today", should_not_fetch)

    assert fetch_daily.main() == 0
    assert not called
    assert "Outcome counts: 0 updated, 1 already_current" in capsys.readouterr().out


def test_stale_target_bar_is_updated(nightly_db, monkeypatch, capsys):
    with nightly_db() as db:
        add_profile(db, "AAPL")
        add_bar(db, "AAPL", date(2026, 12, 11))

    def fetch_and_save(db, ticker):
        add_bar(db, ticker, date(2026, 12, 14))
        return [], "fetched_live_and_saved"

    monkeypatch.setattr(fetch_daily, "ensure_ticker_bars_up_to_today", fetch_and_save)

    assert fetch_daily.main() == 0
    assert "1 updated, 0 already_current" in capsys.readouterr().out


def test_no_bars_returned_is_incomplete(nightly_db, monkeypatch, capsys):
    with nightly_db() as db:
        add_profile(db, "AAPL")
        add_bar(db, "AAPL", date(2026, 12, 11))

    monkeypatch.setattr(
        fetch_daily,
        "ensure_ticker_bars_up_to_today",
        lambda db, ticker: ([], "from_database"),
    )

    assert fetch_daily.main() != 0
    out = capsys.readouterr().out
    assert "1 no_bars_returned" in out
    assert "AAPL | no_bars_returned | 2026-12-11" in out
    assert "Coverage incomplete:" in out


def test_still_stale_after_fetch_is_incomplete(nightly_db, monkeypatch, capsys):
    with nightly_db() as db:
        add_profile(db, "AAPL")
        add_bar(db, "AAPL", date(2026, 12, 11))

    def stale_fetch(db, ticker):
        add_bar(db, ticker, date(2026, 12, 12))
        return [], "fetched_live_and_saved"

    monkeypatch.setattr(fetch_daily, "ensure_ticker_bars_up_to_today", stale_fetch)

    assert fetch_daily.main() != 0
    out = capsys.readouterr().out
    assert "1 still_stale_after_fetch" in out
    assert "AAPL | still_stale_after_fetch | 2026-12-12" in out


def test_profile_without_bars_is_detected(nightly_db, monkeypatch, capsys):
    with nightly_db() as db:
        add_profile(db, "MSFT")

    monkeypatch.setattr(
        fetch_daily,
        "ensure_ticker_bars_up_to_today",
        lambda db, ticker: ([], "from_database"),
    )

    assert fetch_daily.main() != 0
    out = capsys.readouterr().out
    assert "MSFT | no_bars_returned | no bars" in out
    assert "Coverage incomplete:" in out


def test_exception_does_not_stop_other_tickers(nightly_db, monkeypatch, capsys):
    with nightly_db() as db:
        add_profile(db, "AAPL")
        add_profile(db, "MSFT")
        add_bar(db, "AAPL", date(2026, 12, 11))
        add_bar(db, "MSFT", date(2026, 12, 11))

    def sometimes_fail(db, ticker):
        if ticker == "AAPL":
            raise RuntimeError("provider unavailable")
        add_bar(db, ticker, date(2026, 12, 14))
        return [], "fetched_live_and_saved"

    monkeypatch.setattr(fetch_daily, "ensure_ticker_bars_up_to_today", sometimes_fail)

    assert fetch_daily.main() != 0
    out = capsys.readouterr().out
    assert "1 failed" in out
    assert "AAPL | failed | 2026-12-11 | provider unavailable" in out
    assert "1 updated" in out


def test_outcome_counts_and_complete_coverage(nightly_db, monkeypatch, capsys):
    with nightly_db() as db:
        add_profile(db, "AAPL")
        add_profile(db, "MSFT")
        add_bar(db, "AAPL", date(2026, 12, 14))
        add_bar(db, "MSFT", date(2026, 12, 13))

    def fetch_msft(db, ticker):
        add_bar(db, ticker, date(2026, 12, 14))
        return [], "fetched_live_and_saved"

    monkeypatch.setattr(fetch_daily, "ensure_ticker_bars_up_to_today", fetch_msft)

    assert fetch_daily.main() == 0
    out = capsys.readouterr().out
    assert "Outcome counts: 1 updated, 1 already_current, 0 no_bars_returned, 0 still_stale_after_fetch, 0 failed" in out
    assert "Coverage complete: 2/2 tickers current through 2026-12-14" in out


def test_latest_dates_are_loaded_with_grouped_query_only(nightly_db, monkeypatch):
    with nightly_db() as db:
        add_profile(db, "AAPL")
        add_bar(db, "AAPL", date(2026, 12, 11))
        add_profile(db, "MSFT")
        add_bar(db, "MSFT", date(2026, 12, 14))

    calls = []
    original = fetch_daily.latest_stored_dates

    def counted_latest(db):
        calls.append("grouped")
        return original(db)

    monkeypatch.setattr(fetch_daily, "latest_stored_dates", counted_latest)

    def update_aapl(db, ticker):
        add_bar(db, ticker, date(2026, 12, 14))
        return [], "fetched_live_and_saved"

    monkeypatch.setattr(fetch_daily, "ensure_ticker_bars_up_to_today", update_aapl)

    assert fetch_daily.main() == 0
    assert len(calls) == 2
