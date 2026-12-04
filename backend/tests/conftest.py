"""Test fixtures.

Market data in tests comes from a fake adapter (test infrastructure only -
the production code has no offline data source). The fake adapter returns
deterministic bars for any requested range so the database-first flow,
onboarding, and per-user isolation can be exercised without real API keys.
"""
from collections.abc import Generator
from datetime import date, timedelta

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.adapters.market_data import (
    CompanyProfileData,
    DailyBarData,
    ProviderRequestError,
    QuoteData,
)
from app.database import Base, get_db
from app.main import app
from app.models import PriceBarDaily, StockProfile
from scripts.seed import seed_database

FAKE_VALID_TICKERS = {"AAPL", "SHOP", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "KO", "JPM", "JNJ", "AMD", "NFLX"}


class FakeAdapter:
    """Deterministic test double for the live composite adapter."""

    name = "test_fake_adapter"
    last_bars_provider = "test_fake_adapter"
    bars_calls: int = 0
    profile_calls: int = 0

    def fetch_daily_bars(self, ticker, start_date, end_date, last_known_close=None):
        FakeAdapter.bars_calls += 1
        bars = []
        day = start_date
        while day <= end_date:
            if day.weekday() < 5:
                close = 100.0 + (day.toordinal() % 40)
                bars.append(DailyBarData(
                    ticker=ticker.upper(), date=day,
                    open=close - 0.5, high=close + 1.0, low=close - 1.0,
                    close=close, volume=1_000_000,
                ))
            day += timedelta(days=1)
        return bars

    def fetch_company_profile(self, ticker):
        FakeAdapter.profile_calls += 1
        t = ticker.upper()
        if t not in FAKE_VALID_TICKERS:
            raise ProviderRequestError(f"no profile for {t}")
        return CompanyProfileData(
            ticker=t, name=f"{t} Test Corp", sector="Technology",
            market_cap="$1.0B", pe_ratio="20.0x", dividend_yield="0.50%",
            exchange="NASDAQ", currency="USD", web_url="",
        )

    def fetch_quote(self, ticker):
        t = ticker.upper()
        if t not in FAKE_VALID_TICKERS:
            raise ProviderRequestError(f"no quote for {t}")
        return QuoteData(ticker=t, price=150.0, change=1.0, change_percent=0.67,
                         high=151.0, low=149.0, open=150.0, previous_close=149.0)

    def fetch_general_news(self):
        return [], "test news status"

    def fetch_economic_events(self, start, end):
        return [], "test events status"

    def fetch_intraday_candles(self, ticker, day):
        return [], "no intraday data in tests"


def _seed_aapl_history(db: Session) -> None:
    """Insert an AAPL profile + stored daily bars up to the 2026-11-30 cutoff."""
    from sqlalchemy import select
    existing = db.scalar(select(StockProfile).where(StockProfile.ticker == "AAPL"))
    if existing is None:
        db.add(StockProfile(
            ticker="AAPL", name="Apple Inc.", sector="Consumer Technology",
            market_cap="$3.0T", pe_ratio="30.0x", dividend_yield="0.50%",
            exchange="NASDAQ", currency="USD", web_url="",
        ))
        db.commit()
    day = date(2026, 1, 5)
    rows = []
    while day <= date(2026, 11, 30):
        if day.weekday() < 5:
            close = 180.0 + (day.toordinal() % 50)
            rows.append(PriceBarDaily(
                ticker="AAPL", date=day, open=close - 0.5, high=close + 1.0,
                low=close - 1.0, close=close, volume=2_000_000,
            ))
        day += timedelta(days=1)
    db.add_all(rows)
    db.commit()


TEST_ALLOWED_DOMAINS = "alpha.example:2,beta.example:25,admin.example:5"


@pytest.fixture(autouse=True)
def test_allowed_domains(monkeypatch):
    """The signup allowlist is env-only configuration (ALLOWED_DOMAINS) -
    domains are never stored in the database. Tests set the variable on
    the cached settings object (the same override pattern test_simulator.py
    uses for ADMIN_DOMAIN), using reserved .example domains (RFC 2606; the
    .test TLD is rejected by email validation). No domain rows exist in
    the test database at all."""
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "allowed_domains", TEST_ALLOWED_DOMAINS)


@pytest.fixture(autouse=True)
def pin_reference_today_for_tests(monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "reference_today", date(2026, 12, 1))


@pytest.fixture(autouse=True)
def fake_adapter(monkeypatch):
    FakeAdapter.bars_calls = 0
    FakeAdapter.profile_calls = 0
    monkeypatch.setattr(
        "app.services.market_service.get_market_data_adapter",
        lambda: FakeAdapter(),
    )
    return FakeAdapter


@pytest.fixture()
def db_session_factory():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(
        bind=engine, autocommit=False, autoflush=False, expire_on_commit=False,
    )
    with TestingSessionLocal() as db:
        seed_database(db)  # production seed: market data only - domains are env config
        _seed_aapl_history(db)

    try:
        yield TestingSessionLocal
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client_factory(db_session_factory):
    def override_get_db() -> Generator[Session, None, None]:
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    created_clients: list[TestClient] = []

    def make_client() -> TestClient:
        c = TestClient(app)
        created_clients.append(c)
        return c

    try:
        yield make_client
    finally:
        for c in created_clients:
            c.close()
        app.dependency_overrides.clear()


@pytest.fixture()
def client(client_factory) -> TestClient:
    return client_factory()
